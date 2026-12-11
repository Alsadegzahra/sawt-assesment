# Failure handling

| Failure | What happens | Who decides |
|---|---|---|
| AI calls a tool with invalid input (unknown item, wrong option) | Tool refuses with a clear error; AI explains or asks again | Code |
| AI returns malformed output (broken tool call / not JSON) | Retry once with a short "fix your output" note; then fall back to a safe line ("ممكن تعيد؟") | Code |
| LLM / STT / TTS API times out | Retry once with a short timeout; then apologise and ask the caller to repeat; state is untouched | Code |
| STT gives empty or very low-confidence text | Ask the caller to repeat; never act on a guess | Code |
| Caller misunderstood twice in a row | Offer options or a human | Code counter |
| Same tool call repeated (e.g. confirm twice) | Idempotent: same result, no duplicate order or WhatsApp | Code |
| AI says something not backed by state (e.g. a price) | Prevented by rule + prices only come from tools; tested in scripted tests | Prompt + tests |
| WhatsApp mock fails | Order still valid; read details aloud | Code |
| AI says "بحولك" (transfer) without calling request_human | Code guard calls request_human itself and logs a `guard` event. It runs before the reply is returned (so before TTS: the caller has not heard it yet). Calling it rather than retrying is fine because a human is never refused, and the model was about to promise one | Code |
| AI says it changed the order ("أعدّل", "غيّرت", "شلت", "أضفت"...) but the version did not change this turn | Code guard retries the model once with a correction before returning the reply; logs a `guard` event (and another if the retry still claims a change) | Code |

## Principle
A failure never changes the order by itself. The state only changes through a successful, validated tool call.

## 🔸 Open decisions
- [ ] Timeout values (e.g. LLM 10s, STT 10s, TTS 10s)
- [ ] Max retries (1?)

## My notes

