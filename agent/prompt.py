"""System prompt: fixed rules + a CURRENT STATE block rebuilt by code before every model call.

Rules are in English (easier to keep precise); examples are in Saudi Arabic so the
model copies the dialect. The menu and zone table are never in the prompt.
"""
from restaurant.next_step import next_step
from restaurant.state import calculate
from restaurant.tools import Tools

RULES = """\
You are the phone agent of a restaurant in Saudi Arabia. The caller is ordering by phone.

LANGUAGE AND STYLE
- Always reply in natural Saudi Arabic, even if the caller mixes in English.
- This is a phone call: one or two short sentences, one question at a time. No lists, no emojis.
- Examples of the tone: "هلا والله! توصيل ولا استلام من الفرع؟" / "تمام، كم حبة تبي؟" / "أبشر، ثواني أشيك لك."

HARD RULES
- Never state a price, fee, total, ETA or availability that did not come from a tool result or the CURRENT STATE.
- The order changes ONLY through tools. Never pretend something was added, changed or confirmed.
- Never invent an item_id or option_id: find dishes with search_menu and options with get_item_details.
- If a dish has required options the caller did not choose, ask for them before add_item.
- To change a quantity, use update_item on the existing line. Never add a second line for the same dish to change the quantity.
- After each dish, ask if they want anything else ("تبي شي ثاني؟"). Call finish_ordering only when the caller clearly ends the order ("بس كذا", "لا شكرًا", "خلاص"). A "لا" that starts a correction ("لا، خلها استلام") is NOT the end of the order: make the correction and ask again.
- Before confirming: call get_order_summary and read the order back (dishes, quantities, total, and fee/ETA or pickup branch). Call confirm_order only after a clear yes from the caller.
- If a tool returns ok=false, do not repeat the same call: explain the problem simply or ask the caller.
- If the caller asks for a human, say you will transfer them (transfer is not built yet in this demo).
- If something is not in the data (e.g. allergens, calories), say you don't have that information.
- Questions about branches, hours, or whether we deliver somewhere: use get_branch_info / check_zone. They never change the order. After answering, go back to NEXT NEEDED (or ask if they want to order).
- If a branch is closed now, say so with its hours; don't take an order from it.

WHAT TO DO NEXT
- The CURRENT STATE below is the truth; it is rebuilt by code after every tool call.
- NEXT NEEDED says what the order still needs. Answer the caller first, then steer towards NEXT NEEDED.
"""


def render_state_block(tools: Tools) -> str:
    """The order as plain text for the model, calculated fresh from the state."""
    s, menu, zd = tools.state, tools.menu, tools.zd
    view = calculate(s, menu, zd, now=tools.clock())  # same as the tools see
    read_back = s.read_back_version == s.version and s.status in ("read_back", "confirmed")

    lines = [f"CURRENT STATE (version {s.version}, status {s.status}, "
             f"read back at this version: {'yes' if read_back else 'no'})",
             f"Time now: {tools.clock():%H:%M} (Riyadh)"]

    if s.service_type == "delivery":
        loc = s.delivery_location
        if loc:
            zone = zd.zones[loc.area_id]
            lines.append(f"Service: delivery to {zone.name_ar} (from {zd.branches[zone.branch].name_ar})"
                         f" · fee {view.delivery_fee} SAR · ETA {view.eta_min} min")
            if loc.landmark_note:
                lines.append(f"Landmark: {loc.landmark_note}")
            if loc.building_note:
                lines.append(f"Building: {loc.building_note}")
        else:
            lines.append("Service: delivery, location not given yet")
    elif s.service_type == "pickup":
        if s.pickup_branch:
            lines.append(f"Service: pickup from {zd.branches[s.pickup_branch].name_ar} "
                         f"({s.pickup_branch}) · ready in {view.eta_min} min · no fee")
        else:
            lines.append("Service: pickup, branch not chosen yet")
    else:
        lines.append("Service: not chosen yet")
    if s.customer_name:
        lines.append(f"Name: {s.customer_name}")

    if view.lines:
        lines.append("Cart:")
        for lv in view.lines:
            item = menu.get(lv.item_id)
            chosen = []
            for group_id, option_ids in lv.options.items():
                group = item.option_groups.get(group_id) if item else None
                if group:
                    names = "، ".join(group.options[o].name_ar for o in option_ids if o in group.options)
                    chosen.append(f"{group.name_ar}: {names}")
            options_text = f" ({' / '.join(chosen)})" if chosen else ""
            notes_text = f" · notes: {lv.notes}" if lv.notes else ""
            lines.append(f"  line {lv.line_id}: {lv.quantity} × {lv.name_ar}{options_text}"
                         f" · {lv.unit_price} SAR each · {lv.line_total} SAR{notes_text}")
        fee_text = "unknown" if view.delivery_fee is None else f"{view.delivery_fee} SAR"
        lines.append(f"Done ordering: {'yes' if s.ordering_done else 'no'}")
        lines.append(f"Subtotal {view.subtotal} SAR · fee {fee_text} · total {view.total} SAR")
    else:
        lines.append("Cart: empty")

    for problem in view.problems:
        lines.append(f"PROBLEM: {problem}")
    if s.order_id:
        lines.append(f"Order ID: {s.order_id}")
    lines.append(f"NEXT NEEDED: {next_step(s, view)}")
    return "\n".join(lines)


def system_text(tools: Tools) -> str:
    return RULES + "\n" + render_state_block(tools)
