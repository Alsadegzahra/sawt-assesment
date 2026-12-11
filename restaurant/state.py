"""The order state (the notepad) and the calculations made from it.

Golden rule (design/02-state.md): store only facts the caller gives. Branch,
fee, ETA, prices, availability, problems and totals are calculated fresh by
`calculate()` every time, so they can never be stale.

This module does not know about the LLM or about Hybrid vs Graph. Tools
(tools.py, next step) validate input, change these fields, then call
`mark_changed()`.
"""
from dataclasses import dataclass, field
from datetime import time

from restaurant.menu import Item
from restaurant.zones import ZoneData

INTENTS = ("unknown", "order", "info", "complaint")
SERVICE_TYPES = ("unknown", "delivery", "pickup")
LOCATION_SOURCES = ("area", "landmark", "short_code")
STATUSES = ("draft", "read_back", "confirmed", "cancelled")
WHATSAPP_EVENTS = ("order_confirmed", "location_pin", "pickup_details", "complaint_ticket")


# --- stored facts --------------------------------------------------------------

@dataclass
class DeliveryLocation:
    area_id: str
    source: str  # one of LOCATION_SOURCES
    landmark_note: str = ""  # saved exactly as said, not validated
    building_note: str = ""  # free text for the driver


@dataclass
class Complaint:
    details: str  # what happened, in the caller's words
    ticket_id: str
    order_ref: str = ""  # a past order ID if the caller gave one (not checked: no order history)
    branch: str | None = None


@dataclass
class CartLine:
    line_id: int
    item_id: str
    quantity: int
    options: dict[str, list[str]]  # group_id -> chosen option_ids
    notes: str = ""


@dataclass
class OrderState:
    # Call
    intent: str = "unknown"
    handoff_requested: bool = False
    handoff_reason: str = ""  # the summary for the human is calculated from the state
    caller_phone: str = ""  # mock caller ID
    customer_name: str = ""  # needed for pickup
    # Service
    service_type: str = "unknown"
    delivery_location: DeliveryLocation | None = None
    pickup_branch: str | None = None
    # Cart
    lines: list[CartLine] = field(default_factory=list)
    next_line_id: int = 1  # never reused, so "line 2" always means the same line
    ordering_done: bool = False  # caller said they want nothing else; a new item resets it
    # Confirmation
    version: int = 0
    read_back_version: int | None = None
    status: str = "draft"
    order_id: str | None = None
    # Support
    complaint: Complaint | None = None  # one per call; logging again returns the same ticket
    whatsapp_sent: list[str] = field(default_factory=list)  # events already sent (once each)


def mark_changed(state: OrderState) -> None:
    """Call after every successful change: new version, so the read-back is out of date."""
    state.version += 1
    state.status = "draft"


# --- calculated values -----------------------------------------------------------

def current_branch(state: OrderState, zd: ZoneData) -> str | None:
    """Delivery: the branch of the caller's area. Pickup: the chosen branch."""
    if state.service_type == "delivery" and state.delivery_location:
        return zd.zones[state.delivery_location.area_id].branch
    if state.service_type == "pickup":
        return state.pickup_branch
    return None


def delivery_fee(state: OrderState, zd: ZoneData) -> int | None:
    """0 for pickup; the zone's fee for delivery; None while not known yet."""
    if state.service_type == "pickup":
        return 0
    if state.service_type == "delivery" and state.delivery_location:
        return zd.zones[state.delivery_location.area_id].fee_sar
    return None


def eta_min(state: OrderState, zd: ZoneData) -> int | None:
    """Delivery: the zone's ETA. Pickup: the branch's prep time. None while not known."""
    if state.service_type == "delivery" and state.delivery_location:
        return zd.zones[state.delivery_location.area_id].eta_min
    if state.service_type == "pickup" and state.pickup_branch:
        return zd.branches[state.pickup_branch].pickup_prep_min
    return None


def option_problems(item: Item, options: dict[str, list[str]]) -> list[str]:
    """Everything wrong with a set of chosen options. Empty list = valid.

    Used here for cart problems and by add_item/update_item to refuse bad input.
    """
    problems = []
    for group_id, chosen in options.items():
        group = item.option_groups.get(group_id)
        if group is None:
            problems.append(f"{item.id} has no option group '{group_id}'")
            continue
        if len(set(chosen)) != len(chosen):
            problems.append(f"'{group_id}': an option is chosen twice")
        for option_id in chosen:
            if option_id not in group.options:
                problems.append(f"'{group_id}' has no option '{option_id}'")
        if len(chosen) > group.max_select:
            problems.append(f"'{group_id}': at most {group.max_select} allowed, got {len(chosen)}")
    for group in item.option_groups.values():
        if len(options.get(group.id, [])) < group.min_select:
            problems.append(f"'{group.id}' is required: choose {group.min_select}")
    return problems


def unit_price(item: Item, options: dict[str, list[str]]) -> int:
    """Base price + the delta of every chosen option (unknown ids are skipped)."""
    price = item.base_price
    for group_id, chosen in options.items():
        group = item.option_groups.get(group_id)
        if group:
            price += sum(group.options[o].price_delta for o in chosen if o in group.options)
    return price


@dataclass
class LineView:
    line_id: int
    item_id: str
    name_ar: str
    quantity: int
    options: dict[str, list[str]]
    notes: str
    unit_price: int
    line_total: int
    available: bool | None  # None while no branch is known
    problems: list[str]


@dataclass
class OrderView:
    """Everything calculated from the state at one moment. Never stored."""
    branch: str | None
    delivery_fee: int | None
    eta_min: int | None
    lines: list[LineView]
    subtotal: int
    total: int  # subtotal + fee (fee counted as 0 while unknown)
    problems: list[str]  # line problems + order problems (e.g. below minimum)


def calculate(state: OrderState, menu: dict[str, Item], zd: ZoneData,
              now: time | None = None) -> OrderView:
    """Everything derived from the state. With `now`, a closed branch is a problem."""
    branch = current_branch(state, zd)
    fee = delivery_fee(state, zd)

    lines = []
    for line in state.lines:
        item = menu.get(line.item_id)
        if item is None:  # should not happen: add_item checks the id
            lines.append(LineView(line.line_id, line.item_id, "", line.quantity, line.options,
                                  line.notes, 0, 0, None, [f"unknown item '{line.item_id}'"]))
            continue
        problems = option_problems(item, line.options)
        available = None if branch is None else branch in item.available_at
        if available is False:
            problems.insert(0, f"{item.name_ar} is not available at {branch}")
        price = unit_price(item, line.options)
        lines.append(LineView(line.line_id, item.id, item.name_ar, line.quantity, line.options,
                              line.notes, price, price * line.quantity, available, problems))

    subtotal = sum(lv.line_total for lv in lines)
    problems = [f"line {lv.line_id}: {p}" for lv in lines for p in lv.problems]
    if state.service_type == "delivery" and lines and subtotal < zd.min_delivery_order_sar:
        problems.append(
            f"delivery minimum is {zd.min_delivery_order_sar} SAR, subtotal is {subtotal} SAR"
        )
    if now is not None and branch is not None and not zd.branches[branch].is_open(now):
        problems.append(f"{branch} is closed now ({now:%H:%M}); hours {zd.branches[branch].hours}")

    return OrderView(branch=branch, delivery_fee=fee, eta_min=eta_min(state, zd), lines=lines,
                     subtotal=subtotal, total=subtotal + (fee or 0), problems=problems)
