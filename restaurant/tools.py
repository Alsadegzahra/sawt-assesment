"""The agent's hands: the only way the order state changes (design/03-tools.md).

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
from dataclasses import asdict

from restaurant.menu import Item
from restaurant.next_step import next_step
from restaurant.normalize import match_key, normalize
from restaurant.state import DeliveryLocation, OrderState, calculate, mark_changed
from restaurant.zones import ZoneData, clean_short_code

SEARCH_LIMIT = 5
MAX_NAME_LENGTH = 40


class Tools:
    def __init__(self, menu: dict[str, Item], zd: ZoneData, state: OrderState | None = None):
        self.menu = menu
        self.zd = zd
        self.state = state or OrderState()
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
            choices = ", ".join(f"{b.id} ({b.name_ar})" for b in self.zd.branches.values())
            return self._fail(f"unknown branch {branch!r}; choose one of: {choices}")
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

    # --- menu (read-only) ----------------------------------------------------------

    def search_menu(self, query: str) -> dict:
        """Top matches by how many query words appear in an item's Arabic or English name."""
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

        branch = calculate(self.state, self.menu, self.zd).branch
        matches = [self._item_brief(self.menu[item_id], branch)
                   for _, item_id in scored[:SEARCH_LIMIT]]
        return self._result(data={"matches": matches})

    def get_item_details(self, item_id: str) -> dict:
        item = self.menu.get(item_id)
        if item is None:
            return self._fail(f"unknown item_id {item_id!r}; use search_menu first")
        branch = calculate(self.state, self.menu, self.zd).branch
        details = self._item_brief(item, branch)
        details["option_groups"] = [
            {
                "group_id": g.id, "name_ar": g.name_ar, "required": g.required,
                "min": g.min_select, "max": g.max_select,
                "options": [{"option_id": o.id, "name_ar": o.name_ar, "name_en": o.name_en,
                             "price_delta": o.price_delta} for o in g.options.values()],
            }
            for g in item.option_groups.values()
        ]
        return self._result(data={"item": details})

    # --- helpers ------------------------------------------------------------------

    def _closed_error(self) -> str | None:
        if self.state.status in ("confirmed", "cancelled"):
            return f"the order is {self.state.status}; it can no longer be changed"
        return None

    def _changed(self) -> None:
        """Bookkeeping for every successful change."""
        if self.state.intent in ("unknown", "info"):  # changing the order means ordering
            self.state.intent = "order"
        mark_changed(self.state)

    def _fail(self, error: str) -> dict:
        return self._result(ok=False, error=error)

    def _result(self, ok: bool = True, error: str | None = None, data: dict | None = None) -> dict:
        view = calculate(self.state, self.menu, self.zd)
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
        }
        return {"ok": ok, "error": error, "data": data or {}, "summary": summary,
                "next_needed": next_step(s, view)}

    @staticmethod
    def _item_brief(item: Item, branch: str | None) -> dict:
        return {
            "item_id": item.id, "name_ar": item.name_ar, "name_en": item.name_en,
            "category_ar": item.category_ar, "base_price": item.base_price,
            "available": None if branch is None else branch in item.available_at,
        }
