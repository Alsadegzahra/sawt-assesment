# Testing

## 1. Tool tests (no AI)
Call tools directly and check state and totals.
- add item with required options -> correct price
- missing required option -> refused
- too many extras -> refused
- switch Narjis -> Olaya -> Shakshuka flagged unavailable
- delivery -> pickup -> fee becomes 0
- change after read-back -> confirm refused until read back again
- confirm twice -> same order ID

## 2. Scripted conversations (with AI, text mode)
Each has: caller turns, expected final state, pass/fail.
1. Delivery -> pickup after sharing an address
2. Location change after adding items (branch, availability, fee, ETA change)
3. Change/remove item after hearing the total
4. Info given early in one sentence; interruption; correction of a misunderstanding
5. Complaint or human request mid-order (cart kept)
Plus: info-only call, out-of-zone address, closed branch (mock clock), cancel mid-call.

Pass = final state matches expected AND no invented prices AND confirm only after read-back.

## 3. Saudi Arabic cases
- Spelling: الصحافة/الصحافه, ة/ه, with/without ال
- Digits: ٢ vs 2, "ثنتين" vs "اثنين"
- Code-switching: "أبي large meal بدون صوص"
- Short answers: "إيه", "لا", "تمام"
  - Test case: after "تبي شي ثاني؟", the caller says "لا، خلها استلام من فرع العليا". Expected: switch to pickup, do NOT call `finish_ordering`, ask "anything else?" again later. "بس كذا" / "لا شكرًا" / "خلاص" → `finish_ordering`.
- Corrections and interruptions: "لا لا، قصدي…"
- TTS: menu items, prices, quantities, addresses, order IDs, short codes

## 4. Provider benchmark: ElevenLabs vs OpenAI
Same LLM (OpenAI) in both; compare voice layers only. Include national address codes in the STT clips and TTS sentences.
- STT: 10 recorded Saudi clips with reference text; WER via jiwer after normalisation (diacritics, أ/ا, ة/ه); plus key-info accuracy (item, quantity, area) /10
- TTS: 10 tricky sentences; correct pronunciation yes/no; naturalness 1-5 (me + 1-2 listeners)
- Optional LLM check: 2-3 scripted conversations through Claude vs OpenAI
- Winner per layer goes into the final pipeline (mixing allowed)

## Results table (fill in Saturday)
| | ElevenLabs | OpenAI |
|---|---|---|
| STT WER | | |
| Key info correct /10 | | |
| TTS pronunciation /10 | | |
| TTS naturalness (1-5) | | |

## Known findings
- Fri 11 Dec, Hybrid spike (log `logs/20261211-155716-scenario.jsonl`, turn 4): after "تبي شي ثاني؟" the caller said "لا، خلها استلام من فرع العليا". The model read "لا" as "nothing else" and called `finish_ordering`. Harmless (a new dish resets it; the read-back still happens), but wrong. Fix: prompt rule now says `finish_ordering` only on a clear end ("بس كذا", "لا شكرًا", "خلاص"), not on a "لا" that starts a correction. Re-check in the scripted conversations.

## My notes

