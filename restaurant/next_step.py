"""Work out what the agent should do next, from the state alone (docs/notes/10-next-step-rules.md).

The next step is never remembered by the LLM; it is calculated after every tool
call. The first rule that matches wins. The result is a short code; the LLM (or
a graph node) turns it into a question in Saudi Arabic.
"""
from restaurant.state import OrderState, OrderView


def next_step(state: OrderState, view: OrderView) -> str:
    if state.handoff_requested:
        return "hand_off"
    if state.intent == "complaint":  # complaint-only call; mid-order complaints keep intent "order"
        if "complaint_ticket" not in state.whatsapp_sent:
            return "send_complaint_whatsapp"
        return "finish_complaint"
    if state.status == "cancelled":
        return "close_cancelled"
    if state.status == "confirmed":
        if "order_confirmed" not in state.whatsapp_sent:
            return "send_order_whatsapp"
        return "give_order_id_and_close"
    if state.intent != "order":  # unknown, or an info-only call so far
        return "ask_what_they_need"
    if state.service_type == "unknown":
        return "ask_delivery_or_pickup"
    if state.service_type == "delivery" and state.delivery_location is None:
        return "ask_location"
    if state.service_type == "pickup" and state.pickup_branch is None:
        return "ask_pickup_branch"
    if not state.lines:
        return "help_them_order"
    if view.problems:  # unavailable item, missing option, below minimum
        return "fix_problems"
    if not state.ordering_done:  # "anything else?" before the read-back
        return "ask_anything_else"
    if state.service_type == "pickup" and not state.customer_name:
        return "ask_pickup_name"
    if state.read_back_version != state.version:
        return "read_back_order"
    return "ask_confirmation"
