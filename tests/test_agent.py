"""Offline tests for agent/ (no API calls, no cost).

A FakeLLM replays scripted model messages, so we can test the loop, error
handling, history trimming and logging exactly.
"""
import json
from types import SimpleNamespace

import httpx2  # the HTTP library used by this openai SDK version
import openai
import pytest

from agent.hybrid import (
    HISTORY_TURNS, MAX_MODEL_CALLS, SAFE_REPLY, HybridAgent, claims_change,
    claims_transfer, looks_like_read_back,
)
from agent.log import CallLog
from agent.prompt import render_state_block
from agent.tool_specs import build_tool_specs, public_tool_names
from restaurant.clock import fixed_clock
from restaurant.menu import load_menu
from restaurant.tools import Tools
from restaurant.zones import load_zones

NOON = fixed_clock("12:00")  # all branches open, so tests don't depend on the real time

SHAKSHUKA_FULL = {"portion": ["large"], "bread": ["brown"], "extras": ["cheese", "honey"]}


# --- fake model (Responses API shape) -----------------------------------------------

def text(content):
    return SimpleNamespace(output=[SimpleNamespace(type="message")], output_text=content)


def calls(*tool_calls):
    """calls(("set_service_type", {"service_type": "delivery"}), ...); raw strings pass through."""
    return SimpleNamespace(output_text="", output=[
        SimpleNamespace(type="function_call", call_id=f"call_{i}", name=name,
                        arguments=args if isinstance(args, str) else json.dumps(args, ensure_ascii=False))
        for i, (name, args) in enumerate(tool_calls)
    ])


class FakeLLM:
    """Stands in for openai.OpenAI: returns scripted responses (or raises scripted errors)."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []  # the kwargs of every create() call
        self.responses = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def timeout_error():
    return openai.APITimeoutError(request=httpx2.Request("POST", "https://api.openai.com"))


@pytest.fixture(scope="module")
def menu():
    return load_menu()


@pytest.fixture(scope="module")
def zd():
    return load_zones()


@pytest.fixture
def make_agent(menu, zd, tmp_path):
    def make(script):
        log = CallLog(tmp_path / "call.jsonl", quiet=True)
        return HybridAgent(Tools(menu, zd, clock=NOON), FakeLLM(script), "fake-model", log)
    return make


def system_text(request):
    return request["instructions"]


def tool_outputs(request):
    return [json.loads(item["output"]) for item in request["input"]
            if item.get("type") == "function_call_output"]


# --- tool specs ---------------------------------------------------------------------------

def test_every_public_tool_has_a_spec():
    names = [spec["name"] for spec in build_tool_specs()]
    assert sorted(names) == sorted(public_tool_names())
    assert len(names) == 18


def test_add_item_spec_matches_signature():
    spec = next(s for s in build_tool_specs() if s["name"] == "add_item")
    assert spec["type"] == "function" and spec["strict"] is False
    params = spec["parameters"]
    assert params["required"] == ["item_id"]
    assert params["properties"]["quantity"]["type"] == "integer"
    assert params["properties"]["options"]["additionalProperties"]["items"] == {"type": "string"}


# --- state block ---------------------------------------------------------------------------

def test_state_block_new_call(menu, zd):
    block = render_state_block(Tools(menu, zd, clock=NOON))
    assert "Service: not chosen yet" in block
    assert "Cart: empty" in block
    assert "Time now: 12:00 (Riyadh)" in block
    assert "Cities we serve: jeddah, riyadh" in block  # from zones.json, not hard-coded
    assert block.endswith("NEXT NEEDED: ask_what_they_need")


def test_state_block_with_order(menu, zd):
    tools = Tools(menu, zd, clock=NOON)
    tools.set_service_type("delivery")
    tools.set_delivery_location(area="النرجس")
    tools.add_item("breakfast_01", 2, SHAKSHUKA_FULL)
    block = render_state_block(tools)
    assert "delivery to النرجس" in block and "fee 10 SAR" in block
    assert "line 1: 2 × شكشوكة" in block and "خبز أسمر" in block
    assert "39 SAR each · 78 SAR" in block
    assert "total 88 SAR" in block
    assert "Done ordering: no" in block
    assert block.endswith("NEXT NEEDED: ask_anything_else")


def test_state_block_shows_problems(menu, zd):
    tools = Tools(menu, zd, clock=NOON)
    tools.add_item("breakfast_01", 1, SHAKSHUKA_FULL)
    tools.set_service_type("delivery")
    tools.set_delivery_location(area="العليا")
    assert "PROBLEM: line 1: شكشوكة is not available at ruh_olaya" in render_state_block(tools)


# --- the loop ------------------------------------------------------------------------------

def test_tool_calls_then_reply(make_agent):
    agent = make_agent([
        calls(("set_service_type", {"service_type": "delivery"}),
              ("set_delivery_location", {"area": "النرجس"})),
        text("تمام، التوصيل للنرجس. وش تحب تطلب؟"),
    ])
    reply = agent.turn("أبي توصيل للنرجس")
    assert reply == "تمام، التوصيل للنرجس. وش تحب تطلب؟"
    assert agent.tools.state.delivery_location.area_id == "narjis"
    # The second model call sees the NEW state, rebuilt after the tools ran.
    second = agent.client.requests[1]
    assert "delivery to النرجس" in system_text(second)
    assert "NEXT NEEDED: help_them_order" in system_text(second)
    outputs = tool_outputs(second)
    assert len(outputs) == 2 and all(o["ok"] for o in outputs)
    assert "summary" not in outputs[0]  # the state block carries it
    # Each output follows its own call, matched by call_id.
    kinds = [(item.get("type"), item.get("call_id")) for item in second["input"][1:]]
    assert kinds == [("function_call", "call_0"), ("function_call_output", "call_0"),
                     ("function_call", "call_1"), ("function_call_output", "call_1")]


def test_model_sees_tool_error_and_state_is_unchanged(make_agent):
    agent = make_agent([
        calls(("add_item", {"item_id": "breakfast_01", "options": {"portion": ["large"]}})),
        text("أي خبز تبي؟ تميس، صاج ولا خبز أسمر؟"),
    ])
    agent.turn("أبي شكشوكة كبيرة")
    result = tool_outputs(agent.client.requests[1])[-1]
    assert result["ok"] is False and "'bread' is required" in result["error"]
    assert agent.tools.state.lines == []
    assert agent.tools.state.version == 0


@pytest.mark.parametrize("bad_call, error_text", [
    (("add_item", "{not json"), "not valid JSON"),
    (("make_coffee", {}), "no tool called"),
    (("_changed", {}), "no tool called"),  # private methods are not tools
    (("add_item", {"item": "breakfast_01"}), "wrong arguments"),
    (("add_item", "[1, 2]"), "must be a JSON object"),
])
def test_invalid_tool_calls_become_errors(make_agent, bad_call, error_text):
    agent = make_agent([calls(bad_call), text("ممكن تعيد؟")])
    assert agent.turn("...") == "ممكن تعيد؟"
    result = tool_outputs(agent.client.requests[1])[-1]
    assert result["ok"] is False and error_text in result["error"]
    assert agent.tools.state.version == 0


def test_api_failure_gives_safe_reply_and_keeps_state(make_agent):
    agent = make_agent([
        calls(("set_service_type", {"service_type": "pickup"})),
        timeout_error(),  # the SDK already retried; we get the final error
    ])
    assert agent.turn("استلام") == SAFE_REPLY
    assert agent.tools.state.service_type == "pickup"  # the successful tool call stays
    assert agent.history[-1][-1] == {"role": "assistant", "content": SAFE_REPLY}
    events = [json.loads(line) for line in agent.log.path.read_text(encoding="utf-8").splitlines()]
    error = next(e for e in events if e["type"] == "error")["message"]
    assert "APITimeoutError: Request timed out" in error  # the full message, not just the class


def test_redact_hides_api_keys():
    from agent.hybrid import _redact
    assert _redact("Incorrect API key provided: sk-proj-abc123***xyz.") == \
        "Incorrect API key provided: sk-***."


def test_empty_model_reply_gives_safe_reply(make_agent):
    agent = make_agent([text("")])
    assert agent.turn("هلا") == SAFE_REPLY


def test_loop_stops_after_max_model_calls(make_agent):
    looping = calls(("search_menu", {"query": "شاورما"}))
    agent = make_agent([looping] * MAX_MODEL_CALLS)
    assert agent.turn("شاورما") == SAFE_REPLY
    assert len(agent.client.requests) == MAX_MODEL_CALLS


# --- history ---------------------------------------------------------------------------------

def test_history_keeps_last_turns_as_text_only(make_agent):
    turns = 10
    script = []
    for i in range(turns):
        script += [calls(("search_menu", {"query": "شاورما"})), text(f"رد {i}")]
    script.append(text("آخر رد"))
    agent = make_agent(script)
    for i in range(turns):
        agent.turn(f"كلام {i}")
    agent.turn("آخر كلام")

    items = agent.client.requests[-1]["input"]
    contents = [item.get("content") for item in items]
    assert "كلام 0" not in contents and "كلام 1" not in contents  # dropped
    assert "كلام 2" in contents and "رد 9" in contents           # last 8 kept
    assert len(items) == 2 * HISTORY_TURNS + 1  # 8 × (user, reply) + current user words
    # Earlier turns carry no tool calls or results, so none can be split from its pair.
    assert all(item.get("role") in ("user", "assistant") for item in items)


# --- log file --------------------------------------------------------------------------------

def test_log_file_has_tool_calls_and_state(make_agent, tmp_path):
    agent = make_agent([calls(("set_service_type", {"service_type": "pickup"})), text("أي فرع؟")])
    agent.turn("استلام")
    agent.log.end(agent.tools.state)
    events = [json.loads(line) for line in (tmp_path / "call.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [e["type"] for e in events] == ["user", "tool", "agent", "end"]
    tool = events[1]
    assert tool["name"] == "set_service_type" and tool["result"]["ok"] is True
    assert "summary" in tool["result"]  # the file keeps the full result
    assert events[2]["state"]["service_type"] == "pickup"
    assert events[3]["state"]["version"] == 1


# --- transfer-claim guard ---------------------------------------------------------------------

@pytest.mark.parametrize("reply, claims", [
    ("أبشر، بحولك لأحد الزملاء", True),
    ("أبشر، بحوّلك لأحد الزملاء", True),  # with shadda
    ("لحظة، راح أحوّلك للموظف", True),
    ("جاري تحويلك", True),
    ("تبي أحوّلك لأحد الزملاء؟", False),  # an offer is a question, not a claim
    ("أضفت لك الشكشوكة", False),
])
def test_claims_transfer(reply, claims):
    assert claims_transfer(reply) is claims


def test_guard_calls_request_human_when_model_only_says_it(make_agent, tmp_path):
    agent = make_agent([text("أبشر، بحولك لأحد الزملاء.")])  # no request_human call
    agent.turn("أبي أكلم موظف")
    state = agent.tools.state
    assert state.handoff_requested
    assert state.handoff_reason.startswith("auto (code guard)") and "أبي أكلم موظف" in state.handoff_reason
    events = [json.loads(line) for line in (tmp_path / "call.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [e["type"] for e in events] == ["user", "guard", "tool", "agent"]
    assert events[2]["name"] == "request_human" and events[2]["result"]["ok"]
    assert events[1]["draft"] == "أبشر، بحولك لأحد الزملاء."


def test_guard_quiet_when_model_called_the_tool(make_agent, tmp_path):
    agent = make_agent([calls(("request_human", {"reason": "caller asked"})),
                        text("أبشر، بحولك لأحد الزملاء.")])
    agent.turn("أبي أكلم موظف")
    assert agent.tools.state.handoff_reason == "caller asked"
    types = [json.loads(line)["type"] for line in (tmp_path / "call.jsonl").read_text(encoding="utf-8").splitlines()]
    assert "guard" not in types


def test_guard_ignores_an_offer(make_agent):
    agent = make_agent([text("ما عندي معلومة عن المكسرات. تبي أحوّلك لأحد الزملاء؟")])
    agent.turn("فيه مكسرات؟")
    assert agent.tools.state.handoff_requested is False


# --- change-claim guard -----------------------------------------------------------------------

@pytest.mark.parametrize("reply, claims", [
    ("أبشر، أعدّل التوصيل لحي الصحافة.", True),  # the case from the eval run
    ("غيّرت لك الطلب لاستلام", True),
    ("شلت الشاورما", True),
    ("أضفت لك حمص", True),
    ("حوّلت الطلب لاستلام من فرع العليا", True),
    ("تبي أغير العنوان؟", False),  # offer
    ("تبي أشيل الشاورما؟", False),  # question
    ("أبشر، بحولك لأحد الزملاء", False),  # transfer, not an order change
    ("سجلت شكواك برقم C12345", False),  # complaint: not an order change
    ("تم تأكيد طلبك، رقمه ١٢٣٤٥٦", False),
    ("فرع العليا مقفل الحين", False),
])
def test_claims_change(reply, claims):
    assert claims_change(reply) is claims


def guard_events(tmp_path):
    return [json.loads(line) for line in (tmp_path / "call.jsonl").read_text(encoding="utf-8").splitlines()
            if json.loads(line)["type"] == "guard"]


def test_change_claim_without_tool_is_retried(make_agent, tmp_path):
    agent = make_agent([
        text("أبشر، أعدّل التوصيل لحي الصحافة."),  # claims a change, no tool call
        calls(("set_service_type", {"service_type": "delivery"}),
              ("set_delivery_location", {"area": "الصحافة"})),
        text("عدّلت التوصيل لحي الصحافة، الرسوم ١٢ ريال."),
    ])
    reply = agent.turn("أنا في حي الصحافة")
    assert reply == "عدّلت التوصيل لحي الصحافة، الرسوم ١٢ ريال."
    assert agent.tools.state.delivery_location.area_id == "sahafa"
    # The retry saw its own draft and the correction.
    retry = agent.client.requests[1]["input"]
    assert retry[-2] == {"role": "assistant", "content": "أبشر، أعدّل التوصيل لحي الصحافة."}
    assert retry[-1]["role"] == "developer" and "Correction from code" in retry[-1]["content"]
    events = guard_events(tmp_path)
    assert len(events) == 1 and "retrying once" in events[0]["message"]
    assert events[0]["draft"] == "أبشر، أعدّل التوصيل لحي الصحافة."  # the rejected reply is kept


def test_change_claim_with_tool_is_not_retried(make_agent, tmp_path):
    agent = make_agent([calls(("set_service_type", {"service_type": "pickup"})),
                        text("غيّرت لك الطلب لاستلام. أي فرع؟")])
    agent.turn("خلها استلام")
    assert len(agent.client.requests) == 2  # no extra model call
    assert guard_events(tmp_path) == []


def test_change_claim_retried_only_once(make_agent, tmp_path):
    agent = make_agent([text("شلت الشاورما."), text("شلت الشاورما خلاص.")])
    reply = agent.turn("شيل الشاورما")
    assert reply == "شلت الشاورما خلاص."  # returned as is after one retry
    assert len(agent.client.requests) == 2
    messages = [e["message"] for e in guard_events(tmp_path)]
    assert len(messages) == 2 and "returned as is" in messages[1]


def test_offer_is_not_a_change_claim(make_agent):
    agent = make_agent([text("تبي أغير العنوان؟")])
    agent.turn("العنوان غلط")
    assert len(agent.client.requests) == 1


# --- read-back guard ------------------------------------------------------------------------

UNBACKED_READ_BACK = "تمام، طلبك شكشوكة. الإجمالي ٥٠ ريال؛ تأكد الطلب؟"


@pytest.mark.parametrize("reply, is_read_back", [
    (UNBACKED_READ_BACK, True),
    ("يا زهرة، المجموع ٥٦ ريال والاستلام من فرع العليا. أأكد الطلب؟", True),
    ("أضفت لك أجنحة. تبي شي ثاني؟", False),           # no total
    ("الأجنحة بـ٢٤ ريال، تبيها؟", False),             # a price, not a total + confirm
    ("تم تأكيد طلبك، الإجمالي ٥٦ ريال.", False),      # no question
])
def test_looks_like_read_back(reply, is_read_back):
    assert looks_like_read_back(reply) is is_read_back


def ready_pickup_order(tools):
    tools.set_service_type("pickup")
    tools.set_pickup_branch("ruh_narjis")
    tools.set_customer_name("زهرة")
    assert tools.add_item("breakfast_01", 1, SHAKSHUKA_FULL)["ok"]


def test_read_back_without_summary_is_retried(make_agent, tmp_path):
    agent = make_agent([
        text(UNBACKED_READ_BACK),  # the turn-7 slip: reads back from the state block, no tools
        calls(("finish_ordering", {})),
        calls(("get_order_summary", {})),
        text("طلبك شكشوكة، المجموع ٥٠ ريال، استلام من فرع النرجس. أأكد الطلب؟"),
    ])
    ready_pickup_order(agent.tools)
    reply = agent.turn("لا بس كذا شكرا")
    assert reply.startswith("طلبك شكشوكة")
    state = agent.tools.state
    assert state.ordering_done and state.read_back_version == state.version  # now recorded
    retry = agent.client.requests[1]["input"]
    assert retry[-2] == {"role": "assistant", "content": UNBACKED_READ_BACK}
    assert retry[-1]["role"] == "developer" and "get_order_summary" in retry[-1]["content"]
    events = guard_events(tmp_path)
    assert len(events) == 1 and "retrying once" in events[0]["message"]
    assert events[0]["draft"] == UNBACKED_READ_BACK


def test_read_back_with_summary_is_not_retried(make_agent, tmp_path):
    agent = make_agent([calls(("finish_ordering", {}), ("get_order_summary", {})),
                        text(UNBACKED_READ_BACK)])
    ready_pickup_order(agent.tools)
    agent.turn("بس كذا")
    assert len(agent.client.requests) == 2  # no extra model call
    assert guard_events(tmp_path) == []


def test_failed_summary_does_not_count(make_agent, tmp_path):
    agent = make_agent([calls(("get_order_summary", {"bad": 1})),  # wrong arguments: ok False
                        text(UNBACKED_READ_BACK), text(UNBACKED_READ_BACK)])
    ready_pickup_order(agent.tools)
    agent.turn("بس كذا")
    messages = [e["message"] for e in guard_events(tmp_path)]
    assert len(messages) == 2 and "returned as is" in messages[1]  # retried once, then as is


def test_read_back_guard_quiet_after_confirmation(make_agent, tmp_path):
    agent = make_agent([text("تم تأكيد طلبك، المجموع ٥٠ ريال. تحتاج شي ثاني؟")])
    ready_pickup_order(agent.tools)
    agent.tools.finish_ordering()
    agent.tools.get_order_summary()
    agent.tools.confirm_order()
    agent.turn("شكرا")
    assert len(agent.client.requests) == 1
    assert guard_events(tmp_path) == []
