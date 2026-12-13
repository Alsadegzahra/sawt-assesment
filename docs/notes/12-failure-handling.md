# Failure handling

| Failure | What happens | Who decides |
|---|---|---|
| AI calls a tool with invalid input (unknown item, wrong option) | Tool refuses with a clear error; AI explains or asks again | Code |
| AI returns a malformed tool call (unknown tool, arguments not valid JSON, not a JSON object, wrong or missing parameter names) | Nothing runs. The call gets an error result ("arguments were not valid JSON; send them again", "wrong arguments: ...") that the model sees in the same turn and can correct. Logged like any tool call | Code (`_run_tool`) |
| A tool raises an unexpected exception (a bug) | Turned into an error result ("tool failed: ..."); the call goes on | Code |
| Model returns no text and no tool calls, or keeps calling tools | Safe reply ("المعذرة، ما وصلني كلامك زين. ممكن تعيد؟"); at most 6 model calls per turn | Code |
| LLM API times out or fails | 10 s timeout, 1 retry (OpenAI SDK); then the safe reply; state untouched; error logged with keys redacted | Code |
| STT / TTS API times out or fails | 30 s timeout (`VOICE_TIMEOUT_S`); OpenAI SDK retries once, ElevenLabs calls are not retried. STT failure -> ask to repeat; TTS failure -> reply text kept and logged, no audio | Code |
| STT hears nothing (empty text) | Ask the caller to repeat; the agent is not called, so nothing is done on a guess | Code |
| Same tool call repeated (e.g. confirm twice) | Idempotent: same result, no duplicate order or WhatsApp | Code |
| AI says something not backed by state (e.g. a price) | Prevented by rule + prices only come from tools; tested in scripted tests | Prompt + tests |
| WhatsApp mock fails | Order still valid; read details aloud | Code |
| AI says "بحولك" (transfer) without calling request_human | Code guard calls request_human itself and logs a `guard` event. It runs before the reply is returned (so before TTS: the caller has not heard it yet). Calling it rather than retrying is fine because a human is never refused, and the model was about to promise one | Code |
| AI says it changed the order ("أعدّل", "غيّرت", "شلت", "أضفت"...) but the version did not change this turn | Code guard retries the model once with a correction before returning the reply; logs a `guard` event (and another if the retry still claims a change) | Code |
| AI reads the order back (a total + "تأكد الطلب؟") without calling get_order_summary this turn | Code guard retries the model once with a correction; logs a `guard` event (and another if the retry still does it). Without it the caller hears a read-back that code never recorded, and confirm later fails | Code |

## Principle
A failure never changes the order by itself. The state only changes through a successful, validated tool call.

## Not built
- **Caller misunderstood twice in a row -> offer options or a human** (a code counter). Planned, not built: today the agent can offer a human at any time, but nothing counts misunderstandings.
- **Low-confidence STT.** Only empty text is caught; the providers' confidence scores are not used yet.

## 🔸 Open decisions
- [x] Timeouts: LLM 10 s, STT/TTS 30 s
- [x] Retries: 1 for OpenAI calls (LLM, and STT/TTS through the SDK); ElevenLabs none yet

## My notes

