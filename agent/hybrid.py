"""Hybrid agent: the LLM understands and talks; code owns the state and the next step.

Uses the OpenAI Responses API: reasoning models such as gpt-6.2-sol only allow
function tools together with reasoning there (chat completions refuses it).

One caller turn:
  1. add the caller's words
  2. call the model with: rules + fresh CURRENT STATE (as `instructions`) +
     trimmed history + this turn (as `input`)
  3. if it asks for tools: run them, add the results, go back to 2
  4. if it answers with text: that is the reply
At most MAX_MODEL_CALLS model calls per turn. Any failure ends in SAFE_REPLY and
leaves the state as the successful tool calls left it.

Three guards check the reply before it is returned (so before TTS would speak it):
  - change claim: the reply says the order was changed but the version did not move
    this turn -> retry the model once with a correction
  - read-back claim: the reply gives a total and asks to confirm, but get_order_summary
    did not succeed this turn -> retry the model once with a correction
  - transfer claim: the reply says "بحولك" but no handoff is recorded -> call
    request_human from code (a human is never refused)
All are logged as `guard` events.
"""
import json
import re

import openai

from agent.log import CallLog
from agent.prompt import system_text
from agent.tool_specs import build_tool_specs
from restaurant.normalize import normalize
from restaurant.tools import Tools

SAFE_REPLY = "المعذرة، ما وصلني كلامك زين. ممكن تعيد؟"
MAX_MODEL_CALLS = 6
HISTORY_TURNS = 8  # earlier turns kept as caller words + final reply only


class HybridAgent:
    def __init__(self, tools: Tools, client, model: str, log: CallLog,
                 reasoning_effort: str = "low"):
        self.tools = tools
        self.client = client  # openai.OpenAI, or a fake in tests
        self.model = model
        self.reasoning_effort = reasoning_effort
        self.log = log
        self.specs = build_tool_specs()
        self.tool_names = {spec["name"] for spec in self.specs}
        self.history: list[list[dict]] = []  # one list of input items per finished turn
        self.ok_tools_this_turn: set[str] = set()  # tools that succeeded in the current turn

    def turn(self, user_text: str) -> str:
        self.log.user(user_text)
        current = [{"role": "user", "content": user_text}]
        version_before = self.tools.state.version
        self.ok_tools_this_turn = set()

        reply = self._respond(current)
        if claims_change(reply) and self.tools.state.version == version_before:
            self.log.guard(f"reply claimed an order change but the version did not move "
                           f"(still {version_before}); retrying once", draft=reply)
            current.append({"role": "assistant", "content": reply})
            current.append({"role": "developer", "content": CHANGE_CORRECTION})
            reply = self._respond(current)
            if claims_change(reply) and self.tools.state.version == version_before:
                self.log.guard("retry still claims a change without a tool; returned as is",
                               draft=reply)
        if self._unbacked_read_back(reply):
            self.log.guard("reply read the order back without get_order_summary this turn; "
                           "retrying once", draft=reply)
            current.append({"role": "assistant", "content": reply})
            current.append({"role": "developer", "content": READ_BACK_CORRECTION})
            reply = self._respond(current)
            if self._unbacked_read_back(reply):
                self.log.guard("retry still reads back without get_order_summary; returned as is",
                               draft=reply)
        self._guard_transfer_claim(reply, user_text)

        current.append({"role": "assistant", "content": reply})
        self.history.append(current)
        self.log.agent(reply, self.tools.state)
        return reply

    def _respond(self, current: list[dict]) -> str:
        """Model calls and tool runs until the model answers with text (adds to `current`)."""
        for _ in range(MAX_MODEL_CALLS):
            try:
                response = self._call_model(current)
            except openai.APIError as e:  # timeouts, connection, rate limit, bad request, ...
                self.log.error(f"LLM call failed after retries: {type(e).__name__}: {_redact(str(e))}")
                return SAFE_REPLY

            tool_calls = [item for item in response.output if item.type == "function_call"]
            if tool_calls:
                for item in response.output:
                    if item.type == "reasoning":  # pass the model's reasoning back to itself
                        current.append(item.model_dump(exclude_none=True))
                for call in tool_calls:
                    current.append({"type": "function_call", "call_id": call.call_id,
                                    "name": call.name, "arguments": call.arguments})
                    result = self._run_tool(call.name, call.arguments)
                    current.append({"type": "function_call_output", "call_id": call.call_id,
                                    "output": json.dumps(result, ensure_ascii=False)})
                continue  # let the model see the results (and the new state)

            if response.output_text and response.output_text.strip():
                return response.output_text.strip()
            self.log.error("model returned no text and no tool calls")
            return SAFE_REPLY
        self.log.error(f"stopped after {MAX_MODEL_CALLS} model calls in one turn")
        return SAFE_REPLY

    def _unbacked_read_back(self, reply: str) -> bool:
        """A read-back the caller would hear, but code never recorded (so confirm would fail).
        Not after confirmation: "تم تأكيد طلبك، المجموع ..." is a receipt, not a read-back."""
        return (looks_like_read_back(reply) and self.tools.state.status != "confirmed"
                and "get_order_summary" not in self.ok_tools_this_turn)

    def _guard_transfer_claim(self, reply: str, user_text: str) -> None:
        """If the reply tells the caller they are being transferred but no handoff is recorded,
        call request_human from code and log it. This runs before the reply is returned, so
        the caller hasn't heard it yet; calling the tool (instead of retrying) is fine because
        a human is never refused."""
        if self.tools.state.handoff_requested or not claims_transfer(reply):
            return
        args = {"reason": f"auto (code guard): agent said it was transferring; caller said: {user_text}"}
        self.log.guard("reply claimed a transfer without request_human; called it from code",
                       draft=reply)
        self.log.tool("request_human", args, self.tools.request_human(**args))

    def input_for_model(self, current: list[dict]) -> list[dict]:
        """Last turns as plain text + this turn in full.

        Earlier turns lose their tool calls and results: the state block already holds
        every fact, and dropping whole turns can never split a tool call from its result.
        """
        items = []
        for turn in self.history[-HISTORY_TURNS:]:
            items.append(turn[0])   # caller's words
            items.append(turn[-1])  # agent's final reply
        return items + current

    def _call_model(self, current: list[dict]):
        return self.client.responses.create(
            model=self.model,
            instructions=system_text(self.tools),  # rules + CURRENT STATE, rebuilt every call
            input=self.input_for_model(current),
            tools=self.specs,
            reasoning={"effort": self.reasoning_effort},
            # Don't keep conversations on OpenAI's side; carry the reasoning ourselves instead.
            store=False,
            include=["reasoning.encrypted_content"],
        )

    def _run_tool(self, name: str, raw_arguments: str) -> dict:
        """Run one tool call safely. Returns what the model sees (no summary: the state block has it)."""
        args: dict = {}
        if name not in self.tool_names:  # also blocks private methods like _changed
            result = {"ok": False, "error": f"there is no tool called {name!r}"}
        else:
            try:
                args = json.loads(raw_arguments or "{}")
            except json.JSONDecodeError:
                args = {"_raw": raw_arguments}
                result = {"ok": False, "error": "arguments were not valid JSON; send them again"}
            else:
                if not isinstance(args, dict):
                    result = {"ok": False, "error": "arguments must be a JSON object"}
                else:
                    try:
                        result = getattr(self.tools, name)(**args)
                    except TypeError as e:  # unknown or missing parameter names
                        result = {"ok": False, "error": f"wrong arguments: {e}"}
                    except Exception as e:  # a bug in a tool must not end the call
                        result = {"ok": False, "error": f"tool failed: {type(e).__name__}: {e}"}

        self.log.tool(name, args, result)
        if result.get("ok"):
            self.ok_tools_this_turn.add(name)
        return {key: result[key] for key in ("ok", "error", "data", "next_needed") if key in result}


def _redact(text: str) -> str:
    """Hide anything that looks like an API key before it reaches the log."""
    return re.sub(r"sk-[A-Za-z0-9_\-*]+", "sk-***", text)


# Phrases that TELL the caller a transfer is happening (normalised: no shadda, أ -> ا).
# Offers such as "تبي احولك؟" are questions, not claims, so they are not listed.
TRANSFER_CLAIM = re.compile(r"بحولك|بنحولك|راح احولك|رح احولك|حولتك|جاري تحويلك|سيتم تحويلك|ساحولك")


def claims_transfer(reply: str) -> bool:
    return bool(TRANSFER_CLAIM.search(normalize(reply)))


CHANGE_CORRECTION = (
    "Correction from code: your reply says the order was changed, but no tool changed it in "
    "this turn (the version did not move). If the caller asked for a change, call the right "
    "tool now and then reply. Otherwise reply again without claiming a change."
)

# Words that CLAIM a change to the order (normalised: no shadda, أ/إ -> ا).
# "حولت" is not followed by "ك" (that is "حولتك", a transfer, handled by its own guard).
CHANGE_CLAIM = re.compile(r"اعدل|عدلت|غيرت|اغير|شلت|اشيل|ضفت|اضفت|زدت|نقصت|حذفت|بدلت|حولت(?!ك)")
# A claim word right after these is an offer or a question ("تبي اغير العنوان؟"), not a claim.
OFFER_BEFORE = ("تبي ", "تبغى ", "تبغي ", "ودك ", "تحب ", "اقدر ", "ابي ", "لو ")


def claims_change(reply: str) -> bool:
    text = normalize(reply)
    for match in CHANGE_CLAIM.finditer(text):
        before = text[max(0, match.start() - 6):match.start()]
        if not any(before.endswith(word) for word in OFFER_BEFORE):
            return True
    return False


READ_BACK_CORRECTION = (
    "Correction from code: your reply reads the order back (a total and a confirm question), "
    "but get_order_summary was not called in this turn, so the read-back is not recorded and "
    "the order cannot be confirmed. If the caller is done ordering, call finish_ordering if "
    "needed, then get_order_summary, and read back from its result. Otherwise reply again "
    "without a total and without asking to confirm."
)

# A read-back: a total word followed by a number, plus a confirm question (normalised text).
TOTAL_WITH_NUMBER = re.compile(r"(الاجمالي|المجموع|الحساب|المبلغ|total)\D{0,25}\d")
CONFIRM_WORD = re.compile(r"اكد|تاكيد|اثبت|ثبت|اعتمد")


def looks_like_read_back(reply: str) -> bool:
    asks = "؟" in reply or "?" in reply
    text = normalize(reply)
    return asks and bool(TOTAL_WITH_NUMBER.search(text)) and bool(CONFIRM_WORD.search(text))
