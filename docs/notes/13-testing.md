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

Release rule (Sat 12 Dec): a change is kept if it is **no worse than a fresh baseline with the same checks**, both run with `--repeat 3` on the same model and settings. Not a fixed 27/27: the model varies, and new checks can find old problems, so the baseline must be rerun with the current checks right before the change is measured.

Built (Fri 11 Dec): `evals/` (separate from the free `tests/`, because it calls the real API).
- Run: `uv run python -m evals.run` (all), `--repeat 3` (each 3 times), or scenario names.
- 9 scenarios in `evals/scenarios.py`: the 5 above plus info-only, out-of-zone, closed branch (mock clock 03:00), cancel mid-call.
- Checks look at facts: final state, state after each turn, tool calls per turn, outbox. Wording only for a few words (e.g. no refund promise, "closed").
- Common checks for every scenario: no LLM/API errors; every "N ريال" said appears in a tool result; "sent on WhatsApp" only after a successful send; confirm only after a read-back.
- Output: `evals/results/<timestamp>.md` (table with pass counts, failed checks, guard events, turns, s/turn; plus transcripts) and `.json`. Tool logs in `logs/eval-<timestamp>/`.
- Limits: the price check only sees "N ريال"; word-list checks can miss other phrasings; the model varies, so run with `--repeat`.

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

**Not completed.** I didn't finish the ElevenLabs vs OpenAI benchmark for lack of time: no WER, key-info or naturalness scores were measured. OpenAI stays the default for STT and TTS (ElevenLabs works through the same setting). What I did instead with real speech is in the real-voice findings under Known findings (Sun 13 Dec).

## Known findings
- Fri 11 Dec, Hybrid spike (log `logs/20261211-155716-scenario.jsonl`, turn 4): after "تبي شي ثاني؟" the caller said "لا، خلها استلام من فرع العليا". The model read "لا" as "nothing else" and called `finish_ordering`. Harmless (a new dish resets it; the read-back still happens), but wrong. Fix: prompt rule now says `finish_ordering` only on a clear end ("بس كذا", "لا شكرًا", "خلاص"), not on a "لا" that starts a correction. Re-check in the scripted conversations.

- Fri 11 Dec, first eval run (`evals/results/20261211-161051.md`, 7/9): (1) after a change following the read-back, the agent asked "anything else?" instead of reading back (NEXT NEEDED said read back); (2) the agent said "بحولك" without calling request_human. Fixes: prompt (NEXT NEEDED wins; "anything else?" only after a new dish; request_human before saying it) + a code guard for (2).
- Fri 11 Dec, after those fixes (`evals/results/20261211-173931.md`, 26/27 over 3 runs; guard fired 0 times): location_change run 2: caller corrected the address, the agent said "أعدّل التوصيل لحي الصحافة" without calling set_delivery_location (so it missed that the shawarma isn't at Malqa). Fixed next turn by luck. Fixes: prompt (call the tool in the same turn as an address/branch/service change; never claim a change a tool didn't make) + a change-claim guard (version didn't move -> retry once with a correction).
- Sat 12 Dec, model speed: gpt-6-luna 21/27 at 2.9 s/turn (3 of its failures were an out_of_zone check bug, since fixed) vs gpt-6.2-sol 27/27 at 4.6 s/turn. Sol stays the default. A lower reasoning effort for Sol is not possible: the Responses API accepts only low, medium, high, xhigh, max for gpt-6.2-sol (`none` is rejected), and low is already the default.
- Sat 12 Dec, search_menu with option groups on the best match (Sol, 3 runs, current checks): before `evals/results/20261212-185056.md` 26/27, 4.2 s/turn (fail: 6-model-call limit hit once); after `evals/results/20261212-185855.md` 26/27, 4.1 s/turn (fail: Sol offered pickup to a caller in Dammam, in a scenario that never calls search_menu). get_item_details calls 27 -> 0, tool calls 236 -> 211. First reverted under the old "27/27" rule, then restored under the new release rule (no worse than the fresh baseline). Sol offering pickup in a city with no branch is a real model issue the new check found.
- Sun 13 Dec, first real-voice run (my 11 recorded demo clips, `samples/real/`, OpenAI STT/TTS, log `logs/20261213-120055.jsonl`): the order did not complete. STT findings:
  - **Very short answers were misheard badly:** "لا، بس كذا" became Greek letters ("Λάβα σκέδαζεξα.") and "إي" (the natural Saudi "yes") became "E.". Short answers are the weakest case. Fix: a prompt rule that a whole message of just "E"/"Ee"/"Eh"/"Ei" right after a yes/no question means "إي" (yes); see the eval entry below. Risk: at "أأكد الطلب؟" a lone "E" now confirms the order.
  - **"خلها استلام" was heard as "خلاص سلام"** (and العليا as العلية), which sounds like a goodbye.
  - Other mishearings the agent coped with: أجنحة -> "ادنيحة"; "meal" -> "ميل"; النرجس was correct.
  - **The agent asked the caller to repeat or clarify instead of guessing**, every time: for the Greek and "E." lines it asked to repeat; for "خلاص سلام من فرعه العلية" it asked whether they meant cancel or pickup from Olaya. Nothing was changed on a garbled line. Good behaviour, but each one costs a turn.
  - Timing: STT 0.9 s, agent 2.6 s, TTS 1.5 s on average; 5.0 s per turn.
  - **Agent slip (line 2):** for "أبغى وجبة ميل برجر لحم كلاسيك…" the agent called no tool and asked "وش تبي المشروب مع الوجبة؟", but the menu has no drink choice for a meal. Cause: the rules said "ask for required options before add_item" but not "look the dish up first", so the model guessed options from general knowledge. Rare: 0/20 when the same text was replayed in text mode.
- Sun 13 Dec, two prompt rules from the real-voice run: (1) always look a dish up (search_menu) before asking about options, and ask only about option groups the menu returned; (2) a whole message of just "E"/"Ee"/"Eh"/"Ei" right after a yes/no question means "إي" (yes). Release rule (Sol, 3 runs each): fresh baseline `evals/results/20261213-121335.md` 27/27, 3.0 s/turn; after `evals/results/20261213-122602.md` 27/27, 3.2 s/turn. No worse, so kept. (Two earlier attempts the same day were invalid and deleted: the account ran out of credits, then the API key hit its spend limit.) Targeted check of rule 2, 5 runs each: "E." after the read-back confirmed the order 5/5; "E." after "anything else?" got "وش تبي تضيف؟" and did not finish the order 5/5. Rule 1 can't be shown by the eval set, since the slip was rare; it is kept because it is no worse.
- Sun 13 Dec, real-voice demo call after the two rules (my 11 clips in `samples/real/`, lines 07, 08 and 11 re-recorded; OpenAI STT/TTS; `MOCK_TIME=13:00`; run 3 times): **the order completed 3/3.** Each run read back 94 SAR (delivery to Narjis), switched to pickup at Olaya and flagged the wings as unavailable there, read back 56 SAR after the wings were removed, took the name and gave an order ID (490030, 547239, 333742). Logs `logs/20261213-123419.jsonl`, `-123539.jsonl`, `-123649.jsonl`.
  - Line 02: the agent looked the burger up and added it every time; no invented drink question. "meal" was still heard as "ميل".
  - Line 07 ("لا بس كذا شكراً") and line 11 ("إيه، أكّد") were heard correctly, so the "E" rule was not needed.
  - **Line 08, recovery from an STT error (kept on purpose for the demo):** "خلها استلام" was heard as "خليها السلام" / "السلامة الفرع" every time, and "Actually" once as "أكتشلي". The agent still switched to pickup at Olaya each time, using the rest of the sentence ("غيرت رايي … من فرع العليا").
  - Timing per turn (STT / agent / TTS): 0.8 / 3.2 / 2.2 = 6.2 s; 0.9 / 3.4 / 1.9 = 6.2 s; 0.9 / 3.7 / 2.0 = 6.6 s. Agent time is higher than in the failed run (2.6 s) because a completed call makes more tool calls.
- Sun 13 Dec, fourth run of the same call (after the docs cleanup; no behaviour change; log `logs/20261213-150331.jsonl`): **did not complete as the demo order, so 3 of 4 runs completed.** STT returned line 08 in Amharic script ("አክችዉሊ ገይር ተራዬ እህሌ ሀስላም ከንጽራህ ላይያ."), even though the request sets `language="ar"`. Probably triggered by the clip starting with the English word "Actually" (in earlier runs it came out as "Actually" or "أكتشلي"). The agent didn't guess: it asked the caller to repeat. The scripted clips can't repeat, so the call went on as delivery: line 09 removed the wings, and line 11 confirmed delivery to Narjis at 66 SAR (order 503397). Correct for what the agent heard, but not the demo order. Next: re-record line 08 without "Actually"; detect non-Arabic script in STT output (improvement listed in DESIGN.md).
- Sun 13 Dec, finding: **OpenAI STT sometimes returns the wrong script, even with `language="ar"`.** Across my 5 real-voice runs:
  - A clip that **starts with an English word** ("Actually غيرت رايي…", line 08) came back in Amharic script once in 4 runs (the other 3: "Actually" or "أكتشلي", then Arabic).
  - The same kind of English word **mid-sentence** ("meal" in line 02) came back in Arabic script ("ميل") in all 5 runs.
  - Greek script appeared once too, but on a very short Arabic answer with no English ("لا، بس كذا", first run), so short answers can trigger it as well.
  - In both cases the agent asked the caller to repeat instead of guessing. Improvement (listed in DESIGN.md Q10): detect non-Arabic script in the transcript, retry the STT once, then ask the caller to repeat.
- Sun 13 Dec, line 08 re-recorded with "actually" in the middle ("تدري، actually غيرت رايي، خليها استلام من فرع العليا"); the same 11-clip call run 3 times (OpenAI STT/TTS, `MOCK_TIME=13:00`): **completed 3/3.** Each run read back 94 SAR, switched to pickup at Olaya with the wings flagged, read back 56 SAR and gave an order ID (934463, 459552, 965697). Logs `logs/20261213-151946.jsonl`, `-152111.jsonl`, `-152226.jsonl`.
  - Line 08 was heard as: "تدري، اكشري غيرت رايي، خليها **استلام** من فرع العليا" / "تدري؟ عكشري غيرت رايي، خليها **سلام** من فرع العليا" / "تدري؟ اكشري غيرت رايي، خليها **السلام** من فرع العليا". Arabic script every time; "actually" became "اكشري"/"عكشري". "استلام" was heard correctly once (first time in any run) and as سلام/السلام twice; the agent switched to pickup in all three.
  - This fits the earlier finding: the English word mid-sentence didn't trigger the wrong script. The demo call has now completed 6 of 7 runs since the two prompt rules (6 of 8 counting the very first run, with the old clips and prompt).
  - Timing: 7.5, 6.6 and 6.3 s per turn on average (slowest turn 10.0 s).
- Sun 13 Dec, TTS loanwords (OpenAI `gpt-4o-mini-tts`, voice sage): listening to the demo, "برجر" came out once with an American accent and once as "borjer". Test: each borrowed word the agent says in the demo (برجر, بريوش, كلاسيك, دبل, واتساب) in a carrier sentence ("تمام، ضفت لك … وحدة."), generated 4 times, transcribed with no language hint (clips in `out/loanwords/`).
  - برجر: once heard as "برجير" (the "borjer" sound). Respelled "برقر": heard as "برجر" 3/4 and "برغر" 1/4, the Saudi hard g, no "borjer".
  - بريوش, كلاسيك, دبل, واتساب: at most one odd transcription in 4 each ("برييوشة", "دبدب", one garbled واتساب; "كلاسك" is just a spelling of the same sound). The carrier word "تمام" itself was misheard 3 times in 24, so these look like STT noise, not TTS mistakes. Not respelled.
  - "meal" is never said by the agent (it says "وجبة"), so it wasn't tested.
  - Fix: `LOANWORDS = {"برجر": "برقر"}` in `voice/pronounce.py`, applied only to the text sent to TTS. Limitation: a round trip through STT can't hear an accent; my ears are the real check.
- Sun 13 Dec, TTS place names: "فرع العليا" sounded wrong by ear; in Riyadh it's "العليّا" (al-Olayya). Test: all 16 areas in `data/zones.json` (they include the 4 branch districts) in "التوصيل لحي … بعشرة ريال.", 3 times each, transcribed with `language="ar"` (clips in `out/places/`); العليا, العليّا and العُلَيّا 5 more times each (`out/places-olaya/`).
  - Heard correctly every time, apart from STT noise in the carrier words: السليمانية (one "السلامانية"), المروج, الورود, النرجس, الياسمين, العارض, حطين, الصحافة, النخيل, الروضة, الزهراء, السلامة, الخالدية.
  - الملقا: "الملجا" 2/3, "الملقى" 1/3. القيروان: "الكيروان" 1/3. The ج may be STT spelling the Najdi g ("al-Malga" is how Riyadh says it), so not changed. **Ear check (Zahra): both sound fine.**
  - العليا: plain spelling heard as "العليا" 7/8 (once "الأولياء"). With shadda (العليّا): "العليا" 4/8, "العلية" 3/8, "العالية" 1/8. The ة may just be STT's way of writing "-ayya", so the round trip can't decide. Fully vowelled (العُلَيّا): the strangest results ("العينية", "الهنية"), dropped.
  - Fix: `PLACE_NAMES = {"العليا": "العليّا"}` in `voice/pronounce.py`, TTS text only. **Ear check (Zahra): العليّا sounds right (al-Olayya); kept.** The STT round trip couldn't tell the difference; listening could.
- Sun 13 Dec, real-voice run `logs/20261213-161615.jsonl` did not confirm: **at turn 7 ("لا بس كذا شكرا") the model read the order back (94 SAR, "تأكد الطلب؟") without calling any tool.** It took the total from the CURRENT STATE block, so it sounded right, but code never recorded it: `ordering_done` stayed False and `read_back_version` stayed None. No tool reset anything. So after the pickup switch and removing the wings, `next_step` correctly asked "تبي شي ثاني؟" again; my scripted name and confirm lines came one turn early, and the call ended read back but not confirmed. The safety rule held (confirm needs a real read-back); the weak spot was a read-back that only looked real.
  - Fix: a **read-back guard** in `agent/hybrid.py`. If a reply has a total with a number and a confirm question, but `get_order_summary` did not succeed this turn (and the order isn't confirmed yet), the model is retried once with a correction; logged as `guard`. 9 offline tests.
  - Release rule: full eval `--repeat 3`, baseline 20261213-122602 (27/27) vs with the guard 20261213-162843: first scored 25/27, both failures in out_of_zone where the agent correctly said "فما نقدر نوصل" but the check only accepted "ما نوصل", "خارج"… The guard never fired in any eval run. I added "ما نقدر نوصل" to the check and **re-scored both runs** from their saved replies: 27/27 vs 27/27, so the guard is kept. Noted in both result files.
  - Line 09 re-recorded as "طيب شيل الأجنحة، وبس كذا", so the caller says "done" right after removing the wings. 11-clip call run 3 times with the guard: **completed 3/3** (94 → Olaya with the wings flagged → 56 → orders 158416, 712106, 358627; logs `logs/20261213-163520.jsonl`, `-163643.jsonl`, `-163758.jsonl`; 6.6–7.3 s per turn, slowest 10.6 s). The guard didn't fire: turn 7 used the tools each time. Line 08 was Arabic script each time; استلام heard correctly 2/3.
- Sun 13 Dec, TTS findings from listening to the real-voice runs (OpenAI `gpt-4o-mini-tts`, voice sage):
  - The audio sometimes cuts off the last sentence (e.g. "أأكد لك الطلب؟") although it is in the reply text. Next: find whether TTS or playback drops it; send long replies to TTS sentence by sentence.
  - "العليا" is pronounced differently from run to run, even with the "العليّا" respelling. Next: test more spellings or a Saudi-specific TTS; callers need consistent place names.
  - The speaking pace varies: sometimes too slow or unclear, sometimes faster. Next: set a fixed speed if the model supports it, and test with Saudi listeners.

## My notes

