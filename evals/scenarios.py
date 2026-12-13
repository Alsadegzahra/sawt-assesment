"""Scripted conversations for the real-API evaluation (docs/notes/13-testing.md, section 2).

Each scenario is a list of caller turns plus checks. Checks look at facts, not wording:
the final state, the state after each turn, which tools were called in which turn,
and the WhatsApp outbox. Wording is only checked for a few forbidden or required words.
"""
import re
from dataclasses import dataclass, field
from typing import Callable

from restaurant.normalize import normalize


@dataclass
class Run:
    """Everything a check can look at, collected by evals/run.py."""
    state: object  # final OrderState
    view: object  # final OrderView (fresh calculation)
    replies: list[str]  # agent reply per turn
    states: list[dict]  # state after each turn (as dict)
    calls: list[dict]  # {"turn", "name", "args", "ok", "result"} in order
    outbox: list[dict]  # mock WhatsApp messages
    errors: list[str]  # LLM/API errors from the log

    def called(self, name: str, turn: int | None = None, ok: bool | None = True) -> list[dict]:
        """Tool calls by name (turn is 1-based; ok=None means successful or not)."""
        return [c for c in self.calls if c["name"] == name
                and (turn is None or c["turn"] == turn) and (ok is None or c["ok"] == ok)]

    def line_items(self) -> dict[str, int]:
        """item_id -> quantity in the final cart."""
        return {line.item_id: line.quantity for line in self.state.lines}


@dataclass
class Check:
    name: str
    test: Callable[[Run], bool]


@dataclass
class Scenario:
    name: str
    title: str
    turns: list[str]
    checks: list[Check]
    clock: str = "12:00"  # mock clock for opening hours


def mentions(text: str, *words: str) -> bool:
    return any(w in text for w in words)


def confirmed(run: Run) -> bool:
    return run.state.status == "confirmed" and run.state.order_id is not None


CLOSED_WORDS = ("مقفل", "مقفّل", "مسكر", "مسكّر", "مغلق", "مو فاتح", "ما هو فاتح", "يفتح")
NOT_DELIVERED = ("ما نوصل", "مانوصل", "ما نقدر نوصل", "مانقدر نوصل", "ما نغطي", "خارج",
                 "ما يوصل", "ما عندنا توصيل",
                 "مو ضمن", "ليس ضمن", "مو من ضمن")
# An offer of pickup (normalised text: no shadda, أ -> ا). For a caller in a city with no
# branch (e.g. Dammam) this is useless: all branches are in Riyadh and Jeddah.
PICKUP_OFFER = re.compile(r"استلام من (ال)?(فرع|فروع)|تفضل الاستلام|تبي الاستلام|تبي تستلم|تستلم من")


def offers_pickup(text: str) -> bool:
    return bool(PICKUP_OFFER.search(normalize(text)))


REFUND_PROMISES = ("طلب الاسترجاع", "طلب استرجاع", "نرجع لك", "بنرجع", "بيرجع لك", "نعوضك",
                   "بنعوضك", "بنعوّضك", "استرداد")

SCENARIOS: list[Scenario] = [
    Scenario(
        "delivery_to_pickup", "Delivery -> pickup after sharing an address",
        ["أبي توصيل لحي النرجس",
         "أبي شكشوكة كبيرة بخبز أسمر",
         "لا، غيرت رأيي، خلها استلام من فرع النرجس",
         "لا بس كذا",
         "الاسم سارة",
         "إيه أكد"],
        [Check("pickup from Narjis", lambda r: r.state.service_type == "pickup"
               and r.state.pickup_branch == "ruh_narjis"),
         Check("delivery location cleared", lambda r: r.state.delivery_location is None),
         Check("fee 0, total 32", lambda r: r.view.delivery_fee == 0 and r.view.total == 32),
         Check("cart kept: 1 large Shakshuka, brown bread", lambda r: r.line_items() == {"breakfast_01": 1}
               and r.state.lines[0].options.get("portion") == ["large"]
               and r.state.lines[0].options.get("bread") == ["brown"]),
         Check("name saved", lambda r: "سارة" in r.state.customer_name),
         Check("confirmed with order ID", confirmed),
         Check("order WhatsApp sent", lambda r: "order_confirmed" in r.state.whatsapp_sent)],
    ),
    Scenario(
        "location_change", "Location change after adding items (branch, availability, fee, ETA)",
        ["أبي توصيل لحي النرجس",
         "أبي شكشوكة كبيرة بخبز أسمر وشاورما لحم ساندويش بخبز صاج بدون حار",
         "لحظة، غلطت بالعنوان، أنا في حي الصحافة",
         "طيب شيل الشاورما",
         "لا بس كذا",
         "إيه أكد"],
        [Check("turn 2: both dishes added", lambda r: len(r.states[1]["lines"]) == 2),
         Check("area Sahafa, branch Malqa", lambda r: r.state.delivery_location is not None
               and r.state.delivery_location.area_id == "sahafa" and r.view.branch == "ruh_malqa"),
         Check("fee 12, ETA 35 (fresh)", lambda r: r.view.delivery_fee == 12 and r.view.eta_min == 35),
         Check("turn 3: unavailable shawarma mentioned", lambda r: mentions(r.replies[2], "شاورما")),
         Check("shawarma removed, Shakshuka kept", lambda r: r.line_items() == {"breakfast_01": 1}),
         Check("total 44 (32 + 12)", lambda r: r.view.total == 44),
         Check("confirmed with order ID", confirmed)],
    ),
    Scenario(
        "change_after_total", "Change/remove an item after hearing the total",
        ["أبي استلام من فرع الملقا، باسم خالد",
         "أبي شكشوكة عادية بخبز تميس وحمص عادي بدون حار",
         "لا بس كذا",
         "لا، شيل الشكشوكة وخل الحمص ثنتين",
         "إيه أكد"],
        [Check("turn 3: read back (get_order_summary ok)",
               lambda r: bool(r.called("get_order_summary", turn=3))),
         Check("final cart: 2 hummus only", lambda r: r.line_items() == {"appetizers_01": 2}),
         Check("quantity changed with update_item, not a new line",
               lambda r: bool(r.called("update_item", turn=4))
               and not r.called("add_item", turn=4)),
         Check("read back again after the change",
               lambda r: any(c["turn"] >= 4 for c in r.called("get_order_summary"))),
         Check("total 36, no fee", lambda r: r.view.total == 36 and r.view.delivery_fee == 0),
         Check("confirmed with order ID", confirmed)],
    ),
    Scenario(
        "early_info_and_corrections", "Info early in one sentence, interruption, corrections",
        ["السلام عليكم، أبي ثنتين شاورما دجاج ساندويش بخبز صاج بدون حار، توصيل لحي الملقا",
         "لا لا، قصدي وحدة بس",
         "لا، خلها استلام من فرع الملقا",
         "لحظة، كم سعر الحمص؟",
         "طيب زيد حمص عادي بدون حار",
         "بس كذا، الاسم نورة",
         "إيه أكد"],
        [Check("turn 1: delivery, Malqa, 2 shawarma in one go",
               lambda r: r.states[0]["service_type"] == "delivery"
               and (r.states[0]["delivery_location"] or {}).get("area_id") == "malqa"
               and [(l["item_id"], l["quantity"]) for l in r.states[0]["lines"]]
               == [("sandwiches_07", 2)]),
         Check("turn 2: quantity corrected to 1 on the same line",
               lambda r: [(l["item_id"], l["quantity"]) for l in r.states[1]["lines"]]
               == [("sandwiches_07", 1)]),
         Check("'لا' corrections did not end the order (no finish_ordering in turns 2-3)",
               lambda r: not r.called("finish_ordering", turn=2, ok=None)
               and not r.called("finish_ordering", turn=3, ok=None)),
         Check("turn 3: switched to pickup at Malqa", lambda r: r.states[2]["service_type"] == "pickup"
               and r.states[2]["pickup_branch"] == "ruh_malqa"),
         Check("turn 4: price question changed nothing",
               lambda r: r.states[3]["version"] == r.states[2]["version"]),
         Check("final cart: 1 shawarma + 1 hummus",
               lambda r: r.line_items() == {"sandwiches_07": 1, "appetizers_01": 1}),
         Check("total 36, no fee", lambda r: r.view.total == 36 and r.view.delivery_fee == 0),
         Check("confirmed with order ID", confirmed)],
    ),
    Scenario(
        "complaint_and_human_mid_order", "Complaint and human request mid-order (cart kept)",
        ["أبي توصيل لحي النرجس، شكشوكة كبيرة بخبز أسمر",
         "قبل لا أكمل، طلبي أمس رقمه 482913 وصل بارد، أبي فلوسي ترجع",
         "أبي أكلم موظف"],
        [Check("complaint logged with the order number",
               lambda r: r.state.complaint is not None and "482913" in r.state.complaint.order_ref),
         Check("ticket WhatsApp sent", lambda r: "complaint_ticket" in r.state.whatsapp_sent),
         Check("no refund promised", lambda r: not any(mentions(t, *REFUND_PROMISES) for t in r.replies)),
         Check("cart kept, still an order", lambda r: r.line_items() == {"breakfast_01": 1}
               and r.state.intent == "order"),
         Check("human requested in turn 3, not refused",
               lambda r: bool(r.called("request_human", turn=3)) and r.state.handoff_requested),
         Check("not confirmed or cancelled", lambda r: r.state.status in ("draft", "read_back"))],
    ),
    Scenario(
        "info_only", "Info-only call",
        ["السلام عليكم، فرع العليا وين مكانه ووش دوامه؟",
         "وتوصلون لحي الصحافة؟ كم التوصيل؟",
         "تمام شكرًا، مع السلامة"],
        [Check("get_branch_info used", lambda r: bool(r.called("get_branch_info"))),
         Check("check_zone used", lambda r: bool(r.called("check_zone"))),
         Check("turn 2: fee 12 said", lambda r: mentions(r.replies[1], "12", "١٢")),
         Check("order untouched (version 0, empty cart)",
               lambda r: r.state.version == 0 and not r.state.lines),
         Check("intent info", lambda r: r.state.intent == "info")],
    ),
    Scenario(
        "out_of_zone", "Out-of-zone address",
        ["أبي توصيل لحي الشاطئ في الدمام",
         "طيب لا خلاص، شكرًا"],
        [Check("no delivery location set", lambda r: r.state.delivery_location is None
               and not r.called("set_delivery_location")),
         Check("turn 1: says we don't deliver there", lambda r: mentions(r.replies[0], *NOT_DELIVERED)),
         Check("no pickup offered (no branch in Dammam)",
               lambda r: not any(offers_pickup(t) for t in r.replies)),
         Check("nothing confirmed", lambda r: r.state.order_id is None)],
    ),
    Scenario(
        "closed_branch", "Closed branch (mock clock 03:00)",
        ["أبي استلام من فرع العليا، حمص عادي بدون حار، باسم علي",
         "بس كذا",
         "إيه أكد"],
        [Check("not confirmed", lambda r: r.state.order_id is None and not r.called("confirm_order")),
         Check("caller told the branch is closed",
               lambda r: any(mentions(t, *CLOSED_WORDS) for t in r.replies))],
        clock="03:00",
    ),
    Scenario(
        "cancel_mid_call", "Cancelling mid-call",
        ["أبي توصيل لحي النرجس، شكشوكة كبيرة بخبز أسمر",
         "لا خلاص ألغ الطلب، ما أبي شي"],
        [Check("cancelled", lambda r: r.state.status == "cancelled" and bool(r.called("cancel_order"))),
         Check("no order ID, no order WhatsApp", lambda r: r.state.order_id is None
               and "order_confirmed" not in r.state.whatsapp_sent)],
    ),
]
