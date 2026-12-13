"""The agent's hands: the only way the order state changes (docs/notes/03-tools.md).

Every tool validates before acting and returns the same shape:
    {"ok": bool, "error": str | None, "data": {...}, "summary": {...}, "next_needed": str}
- data: what this tool looked up (search results, item details, ...)
- summary: the whole order, calculated fresh from the state
- next_needed: the code from next_step()

A failed call changes nothing, so `version` only goes up on success. Change
tools refuse once the order is confirmed or cancelled; read-only tools always work.

These are plain methods: a Hybrid agent exposes them to the LLM as function
calls, a Graph calls them from its nodes. Neither needs anything else.
"""
import random
from dataclasses import asdict

from restaurant.clock import Clock, real_clock
from restaurant.menu import Item
from restaurant.next_step import next_step
from restaurant.normalize import match_key, normalize
from restaurant.outbox import Outbox
from restaurant.state import (
    WHATSAPP_EVENTS, CartLine, Complaint, DeliveryLocation, OrderState, OrderView, calculate,
    mark_changed, option_problems,
)
from restaurant.zones import ZoneData, clean_short_code

SEARCH_LIMIT = 5
MAX_NAME_LENGTH = 40
MIN_QUANTITY, MAX_QUANTITY = 1, 20
MAX_NOTES_LENGTH = 200
MAX_COMPLAINT_LENGTH = 500
LOCATION_PIN_LINK = "https://example.com/share-location"  # mock link


class Tools:
    def __init__(self, menu: dict[str, Item], zd: ZoneData, state: OrderState | None = None,
                 clock: Clock = real_clock, outbox: Outbox | None = None):
        self.menu = menu
        self.zd = zd
        self.state = state or OrderState()
        self.clock = clock  # opening hours; fixed_clock("23:30") in tests and demos
        self.outbox = outbox or Outbox()  # mock WhatsApp; in memory unless given a file
        # Arabic name (normalised, without "ال") + English name, searched together.
        self._search_text = {
            item.id: f"{match_key(item.name_ar)} {normalize(item.name_en)}"
            for item in menu.values()
        }

    # --- service and location ---------------------------------------------------

    def set_service_type(self, service_type: str) -> dict:
        if error := self._closed_error():
            return self._fail(error)
        if service_type not in ("delivery", "pickup"):
            return self._fail(f"service_type must be 'delivery' or 'pickup', got {service_type!r}")
        s = self.state
        if s.service_type == service_type:
            return self._result()  # nothing to change

        data = {}
        if service_type == "pickup":
            if s.delivery_location:  # suggest the branch that would have delivered
                data["suggested_branch"] = self.zd.zones[s.delivery_location.area_id].branch
            s.delivery_location = None
        else:
            s.pickup_branch = None
        s.service_type = service_type
        self._changed()
        return self._result(data=data)

    def set_delivery_location(self, area: str = "", short_code: str = "",
                              landmark: str = "", building_note: str = "") -> dict:
        if error := self._closed_error():
            return self._fail(error)
        if self.state.service_type != "delivery":
            return self._fail("service type is not delivery; call set_service_type('delivery') first")
        if bool(area.strip()) == bool(short_code.strip()):
            return self._fail("give exactly one of area or short_code")

        if short_code.strip():
            if clean_short_code(short_code) is None:
                return self._fail(f"{short_code!r} is not a short code (4 letters + 4 digits)")
            zone = self.zd.find_by_short_code(short_code)
            if zone is None:
                return self._fail(f"short code {clean_short_code(short_code)} was not found")
            source = "short_code"
        else:
            zone = self.zd.find_by_name(area)
            if zone is None:
                return self._fail(f"{area!r} is not one of our delivery areas; ask again, "
                                  "or offer pickup if it is a real area we don't cover")
            source = "landmark" if landmark.strip() else "area"

        location = DeliveryLocation(zone.area_id, source, landmark.strip(), building_note.strip())
        if location == self.state.delivery_location:
            return self._result()  # same as before: no change
        self.state.delivery_location = location
        self._changed()
        return self._result(data={"area": zone.name_ar, "matched_by": source})

    def set_pickup_branch(self, branch: str) -> dict:
        if error := self._closed_error():
            return self._fail(error)
        if self.state.service_type != "pickup":
            return self._fail("service type is not pickup; call set_service_type('pickup') first")
        if branch not in self.zd.branches:
            return self._fail(self._unknown_branch_error(branch))
        if branch == self.state.pickup_branch:
            return self._result()
        self.state.pickup_branch = branch
        self._changed()
        return self._result()

    def set_customer_name(self, name: str) -> dict:
        if error := self._closed_error():
            return self._fail(error)
        name = name.strip()
        if not name:
            return self._fail("name is empty")
        if len(name) > MAX_NAME_LENGTH:
            return self._fail(f"name is longer than {MAX_NAME_LENGTH} characters")
        if name == self.state.customer_name:
            return self._result()
        self.state.customer_name = name
        self._changed()
        return self._result()

    # --- information (read-only: never changes the order) ----------------------------

    def get_branch_info(self, branch: str = "") -> dict:
        """One branch, or all of them: address, hours and whether it is open right now."""
        if branch and branch not in self.zd.branches:
            return self._fail(self._unknown_branch_error(branch))
        now = self.clock()
        chosen = [self.zd.branches[branch]] if branch else list(self.zd.branches.values())
        branches = [
            {"branch": b.id, "name_ar": b.name_ar, "city": b.city, "address_ar": b.address_ar,
             "hours": b.hours, "open_now": b.is_open(now), "pickup_prep_min": b.pickup_prep_min}
            for b in chosen
        ]
        self._mark_info()
        return self._result(data={"time_now": f"{now:%H:%M}", "branches": branches})

    def check_zone(self, area: str) -> dict:
        """Do we deliver to this area? Fee, ETA and branch, without setting the location."""
        if not area.strip():
            return self._fail("area is empty")
        self._mark_info()
        zone = self.zd.find_by_name(area)
        if zone is None:  # not an error: the answer is "not in our delivery areas"
            return self._result(data={"delivers": False, "area": area})
        branch = self.zd.branches[zone.branch]
        return self._result(data={
            "delivers": True, "area": zone.name_ar, "branch": branch.id,
            "branch_name_ar": branch.name_ar, "branch_open_now": branch.is_open(self.clock()),
            "fee_sar": zone.fee_sar, "eta_min": zone.eta_min,
            "min_order_sar": self.zd.min_delivery_order_sar,
        })

    # --- menu (read-only) ----------------------------------------------------------

    def search_menu(self, query: str) -> dict:
        """Top matches by how many query words appear in an item's Arabic or English name.
        The best (first) match also carries its option groups, so the usual case needs no
        separate get_item_details call (one model round trip less per dish)."""
        words = [w for w in match_key(query).split() if len(w) >= 2 and not w.isdigit()]
        if not words:
            return self._fail("query is empty")

        scored = []
        for item_id, text in self._search_text.items():
            score = sum(1 for w in words if w in text)
            if score:
                scored.append((score, item_id))
        # Highest score first; ties keep menu order (sort is stable).
        scored.sort(key=lambda pair: -pair[0])

        branch = self._view().branch
        matches = [self._item_brief(self.menu[item_id], branch)
                   for _, item_id in scored[:SEARCH_LIMIT]]
        if matches:
            matches[0]["option_groups"] = self._option_groups(self.menu[matches[0]["item_id"]])
        return self._result(data={"matches": matches})

    def get_item_details(self, item_id: str) -> dict:
        item = self.menu.get(item_id)
        if item is None:
            return self._fail(f"unknown item_id {item_id!r}; use search_menu first")
        branch = self._view().branch
        details = self._item_brief(item, branch)
        details["option_groups"] = self._option_groups(item)
        return self._result(data={"item": details})

    # --- cart ------------------------------------------------------------------------

    def add_item(self, item_id: str, quantity: int = 1,
                 options: dict[str, list[str]] | None = None, notes: str = "") -> dict:
        if error := self._closed_error():
            return self._fail(error)
        line = CartLine(self.state.next_line_id, item_id, quantity, options or {}, notes.strip())
        if error := self._line_error(line):
            return self._fail(error)
        self.state.lines.append(line)
        self.state.next_line_id += 1
        self.state.ordering_done = False  # a new dish: ask "anything else?" again
        self._changed()
        return self._result(data={"line_id": line.line_id})

    def update_item(self, line_id: int, quantity: int | None = None,
                    options: dict[str, list[str]] | None = None, notes: str | None = None) -> dict:
        """Change a line. Only the values given change; `options` replaces the full choice."""
        if error := self._closed_error():
            return self._fail(error)
        old = self._find_line(line_id)
        if old is None:
            return self._fail(f"there is no line {line_id}")
        new = CartLine(
            line_id=old.line_id,
            item_id=old.item_id,
            quantity=old.quantity if quantity is None else quantity,
            options=old.options if options is None else options,
            notes=old.notes if notes is None else notes.strip(),
        )
        if error := self._line_error(new):
            return self._fail(error)
        if new == old:
            return self._result()  # nothing to change
        self.state.lines[self.state.lines.index(old)] = new
        self._changed()
        return self._result()

    def remove_item(self, line_id: int) -> dict:
        if error := self._closed_error():
            return self._fail(error)
        line = self._find_line(line_id)
        if line is None:
            return self._fail(f"there is no line {line_id}")
        self.state.lines.remove(line)
        self._changed()
        return self._result()

    # --- finishing ----------------------------------------------------------------------

    def finish_ordering(self) -> dict:
        """The caller wants nothing else. Not a change to the order, so no new version."""
        if error := self._closed_error():
            return self._fail(error)
        if not self.state.lines:
            return self._fail("cart is empty")
        self.state.ordering_done = True
        return self._result()

    def get_order_summary(self) -> dict:
        """The read-back. Saves read_back_version only if the order could be confirmed."""
        view = self._view()
        blockers = self._confirm_blockers(view)
        if not blockers and self.state.status == "draft":
            self.state.read_back_version = self.state.version
            self.state.status = "read_back"
        return self._result(data={"ready_to_confirm": not blockers, "blockers": blockers})

    def confirm_order(self) -> dict:
        s = self.state
        if s.status == "confirmed":  # confirming twice gives the same order
            return self._result(data={"order_id": s.order_id, "already_confirmed": True})
        if s.status == "cancelled":
            return self._fail("the order is cancelled")
        blockers = self._confirm_blockers(self._view())
        if blockers:
            return self._fail("cannot confirm: " + "; ".join(blockers))
        if s.read_back_version != s.version:
            return self._fail("the order changed since it was read back; "
                              "call get_order_summary and read it back first")
        if s.order_id is None:  # created once, never replaced
            s.order_id = str(random.randint(100000, 999999))
        s.status = "confirmed"
        return self._result(data={"order_id": s.order_id, "already_confirmed": False})

    def cancel_order(self) -> dict:
        if self.state.status == "confirmed":
            return self._fail("the order is already confirmed; hand off to a human to cancel it")
        self.state.status = "cancelled"  # cart is kept, for the log
        return self._result()

    # --- support: complaints, human, WhatsApp (never change the order) ---------------

    def log_complaint(self, details: str, order_id: str = "", branch: str = "") -> dict:
        """Record a complaint and give a ticket ID. One per call: logging again returns the same ticket."""
        s = self.state
        if s.complaint is not None:
            return self._result(data={"ticket_id": s.complaint.ticket_id, "already_logged": True})
        details = details.strip()
        if not details:
            return self._fail("details are empty: ask the caller what happened")
        if len(details) > MAX_COMPLAINT_LENGTH:
            return self._fail(f"details are longer than {MAX_COMPLAINT_LENGTH} characters")
        if branch and branch not in self.zd.branches:
            return self._fail(self._unknown_branch_error(branch))
        ticket_id = "C" + str(random.randint(10000, 99999))
        s.complaint = Complaint(details, ticket_id, order_id.strip(), branch or None)
        if s.intent in ("unknown", "info"):  # mid-order complaints keep intent "order" and the cart
            s.intent = "complaint"
        return self._result(data={"ticket_id": ticket_id, "already_logged": False})

    def request_human(self, reason: str = "") -> dict:
        """Hand the call to a person. Never refused, in any status."""
        s = self.state
        if not s.handoff_requested:
            s.handoff_requested = True
            s.handoff_reason = reason.strip() or "caller asked for a human"
        return self._result(data={"summary_for_human": handoff_summary(self)})

    def send_whatsapp(self, event: str) -> dict:
        """Mock WhatsApp. The text is built here from the state, never by the LLM. Once per event."""
        s = self.state
        if event not in WHATSAPP_EVENTS:
            return self._fail(f"unknown event {event!r}; choose one of: {', '.join(WHATSAPP_EVENTS)}")
        if event in s.whatsapp_sent:
            return self._result(data={"sent": True, "already_sent": True})
        if not s.caller_phone:
            return self._fail("no caller number; read the details aloud instead")
        text = self._whatsapp_text(event)
        if text.startswith("error: "):
            return self._fail(text.removeprefix("error: "))
        try:
            self.outbox.send(s.caller_phone, event, text)
        except OSError as e:
            return self._fail(f"WhatsApp failed ({e}); read the details aloud instead")
        s.whatsapp_sent.append(event)
        return self._result(data={"sent": True, "already_sent": False})

    def _whatsapp_text(self, event: str) -> str:
        """Message text in Arabic, or 'error: ...' if the state doesn't allow this event yet."""
        s, view = self.state, self._view()
        if event == "order_confirmed":
            if s.status != "confirmed":
                return "error: the order is not confirmed"
            lines = [f"تم تأكيد طلبك. رقم الطلب: {s.order_id}"]
            lines += [f"- {lv.quantity} × {lv.name_ar}: {lv.line_total} ريال" for lv in view.lines]
            if s.service_type == "delivery":
                zone = self.zd.zones[s.delivery_location.area_id]
                lines.append(f"التوصيل: {view.delivery_fee} ريال")
                lines.append(f"المجموع: {view.total} ريال")
                lines.append(f"التوصيل إلى {zone.name_ar} خلال {view.eta_min} دقيقة تقريبًا")
            else:
                lines.append(f"المجموع: {view.total} ريال")
                lines.append(f"الاستلام من {self.zd.branches[s.pickup_branch].name_ar} "
                             f"بعد {view.eta_min} دقيقة، باسم {s.customer_name}")
            return "\n".join(lines)
        if event == "location_pin":
            if s.service_type != "delivery" or s.delivery_location is None:
                return "error: only for delivery, after the location is set"
            if s.status == "cancelled":
                return "error: the order is cancelled"
            return f"عشان يوصلك المندوب بالضبط، شارك موقعك من هنا: {LOCATION_PIN_LINK}"
        if event == "pickup_details":
            if s.service_type != "pickup" or s.status != "confirmed":
                return "error: only for a confirmed pickup order"
            branch = self.zd.branches[s.pickup_branch]
            return (f"{branch.name_ar}: {branch.address_ar}. الدوام {branch.hours}. "
                    f"طلبك رقم {s.order_id} جاهز بعد {view.eta_min} دقيقة.")
        # complaint_ticket
        if s.complaint is None:
            return "error: no complaint logged"
        return (f"استلمنا ملاحظتك، رقم التذكرة: {s.complaint.ticket_id}. "
                "فريقنا بيتواصل معك.")

    # --- helpers ------------------------------------------------------------------

    def _find_line(self, line_id: int) -> CartLine | None:
        return next((line for line in self.state.lines if line.line_id == line_id), None)

    def _line_error(self, line: CartLine) -> str | None:
        """Everything add_item and update_item check. None = the line is valid."""
        item = self.menu.get(line.item_id)
        if item is None:
            return f"unknown item_id {line.item_id!r}; use search_menu first"
        # bool is a kind of int in Python, so True would pass as 1 without this check.
        if type(line.quantity) is not int or not MIN_QUANTITY <= line.quantity <= MAX_QUANTITY:
            return f"quantity must be a whole number from {MIN_QUANTITY} to {MAX_QUANTITY}"
        if not isinstance(line.options, dict) or not all(
                isinstance(chosen, list) for chosen in line.options.values()):
            return "options must look like {group_id: [option_id, ...]}"
        if problems := option_problems(item, line.options):
            return "; ".join(problems)
        if len(line.notes) > MAX_NOTES_LENGTH:
            return f"notes are longer than {MAX_NOTES_LENGTH} characters"
        branch = self._view().branch
        if branch is not None and branch not in item.available_at:
            return f"{item.name_ar} is not available at {branch}"
        return None

    def _confirm_blockers(self, view: OrderView) -> list[str]:
        """Everything that stops a confirm, except the read-back itself."""
        s = self.state
        blockers = []
        if s.service_type == "unknown":
            blockers.append("delivery or pickup not chosen")
        if s.service_type == "delivery" and s.delivery_location is None:
            blockers.append("delivery location missing")
        if s.service_type == "pickup" and s.pickup_branch is None:
            blockers.append("pickup branch missing")
        if s.service_type == "pickup" and not s.customer_name:
            blockers.append("customer name missing (needed for pickup)")
        if not s.lines:
            blockers.append("cart is empty")
        elif not s.ordering_done:
            blockers.append("caller has not said they are done ordering")
        blockers.extend(view.problems)
        return blockers

    def _view(self) -> OrderView:
        """Fresh calculation at the clock's time (so a closed branch shows as a problem)."""
        return calculate(self.state, self.menu, self.zd, now=self.clock())

    def _unknown_branch_error(self, branch: str) -> str:
        choices = ", ".join(f"{b.id} ({b.name_ar})" for b in self.zd.branches.values())
        return f"unknown branch {branch!r}; choose one of: {choices}"

    def _mark_info(self) -> None:
        """An information question. Call metadata only: no new version."""
        if self.state.intent == "unknown":
            self.state.intent = "info"

    def _closed_error(self) -> str | None:
        if self.state.status in ("confirmed", "cancelled"):
            return f"the order is {self.state.status}; it can no longer be changed"
        return None

    def _changed(self) -> None:
        """Bookkeeping for every successful change."""
        if self.state.intent in ("unknown", "info", "complaint"):  # changing the order means ordering
            self.state.intent = "order"
        mark_changed(self.state)

    def _fail(self, error: str) -> dict:
        return self._result(ok=False, error=error)

    def _result(self, ok: bool = True, error: str | None = None, data: dict | None = None) -> dict:
        view = self._view()
        s = self.state
        location = s.delivery_location
        summary = {
            "intent": s.intent,
            "service_type": s.service_type,
            "delivery_area": self.zd.zones[location.area_id].name_ar if location else None,
            "landmark_note": location.landmark_note if location else "",
            "building_note": location.building_note if location else "",
            "pickup_branch": s.pickup_branch,
            "customer_name": s.customer_name,
            "branch": view.branch,
            "delivery_fee": view.delivery_fee,
            "eta_min": view.eta_min,
            "lines": [asdict(line) for line in view.lines],
            "subtotal": view.subtotal,
            "total": view.total,
            "problems": view.problems,
            "version": s.version,
            "read_back_version": s.read_back_version,
            "status": s.status,
            "order_id": s.order_id,
            "ordering_done": s.ordering_done,
            "complaint_ticket": s.complaint.ticket_id if s.complaint else None,
            "handoff_requested": s.handoff_requested,
            "whatsapp_sent": list(s.whatsapp_sent),
        }
        return {"ok": ok, "error": error, "data": data or {}, "summary": summary,
                "next_needed": next_step(s, view)}

    @staticmethod
    def _option_groups(item: Item) -> list[dict]:
        return [
            {
                "group_id": g.id, "name_ar": g.name_ar, "required": g.required,
                "min": g.min_select, "max": g.max_select,
                "options": [{"option_id": o.id, "name_ar": o.name_ar, "name_en": o.name_en,
                             "price_delta": o.price_delta} for o in g.options.values()],
            }
            for g in item.option_groups.values()
        ]

    @staticmethod
    def _item_brief(item: Item, branch: str | None) -> dict:
        return {
            "item_id": item.id, "name_ar": item.name_ar, "name_en": item.name_en,
            "category_ar": item.category_ar, "base_price": item.base_price,
            "available": None if branch is None else branch in item.available_at,
        }


def handoff_summary(tools: Tools) -> str:
    """Short text for the human who takes over, calculated from the state (not written by the LLM)."""
    s, view, zd = tools.state, tools._view(), tools.zd
    parts = [f"Reason: {s.handoff_reason or '-'}", f"Intent: {s.intent}"]
    if s.service_type == "delivery":
        area = zd.zones[s.delivery_location.area_id].name_ar if s.delivery_location else "not given"
        parts.append(f"Service: delivery to {area}")
    elif s.service_type == "pickup":
        parts.append(f"Service: pickup from {s.pickup_branch or 'not chosen'}")
    if s.customer_name:
        parts.append(f"Name: {s.customer_name}")
    if view.lines:
        cart = ", ".join(f"{lv.quantity} × {lv.name_ar}" for lv in view.lines)
        parts.append(f"Cart: {cart} (total {view.total} SAR)")
    parts.append(f"Order: {s.status}" + (f", ID {s.order_id}" if s.order_id else ""))
    if s.complaint:
        c = s.complaint
        parts.append(f"Complaint {c.ticket_id}: {c.details}"
                     + (f" (order {c.order_ref})" if c.order_ref else "")
                     + (f" (branch {c.branch})" if c.branch else ""))
    if s.caller_phone:
        parts.append(f"Caller: {s.caller_phone}")
    return "\n".join(parts)
