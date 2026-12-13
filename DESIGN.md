# Design

One rule shapes everything: **anything that must be correct every time is code; language
and understanding is the LLM.** The LLM understands the caller and talks. Code owns the
order, the prices, the validation and the next step.

## Architecture

```mermaid
flowchart LR
    A[Caller audio] --> STT[STT<br/>OpenAI or ElevenLabs]
    STT -->|Arabic text| AG[LLM agent<br/>gpt-6.2-sol]
    AG <-->|function calls| T[Tools<br/>validate, then change]
    T <--> S[(Order state)]
    S --> C[Fresh calculation<br/>branch, fee, ETA, prices,<br/>problems, next step]
    C -->|CURRENT STATE + NEXT NEEDED<br/>rebuilt every model call| AG
    AG -->|reply| G[Guards<br/>change claim, transfer claim]
    G --> P[Pronunciation prep<br/>numbers, IDs, times]
    P --> TTS[TTS<br/>OpenAI or ElevenLabs]
    TTS --> B[Reply audio]
    T -.-> W[Mock WhatsApp outbox]
    T -.-> L[Call log .jsonl]
```

| Part | Code | What it does |
|---|---|---|
| Order state | `restaurant/state.py` | Stores only facts the caller gave; `calculate()` derives everything else |
| Tools | `restaurant/tools.py` | 18 tools; the only way the state changes |
| Next step | `restaurant/next_step.py` | First matching rule wins; returns a code such as `ask_location` |
| Agent loop | `agent/hybrid.py` | OpenAI Responses API with function tools; guards |
| Prompt | `agent/prompt.py` | Fixed rules + a CURRENT STATE block rebuilt by code |
| Voice | `voice/` | STT/TTS behind one setting each; pronunciation prep |

## Journey

```mermaid
flowchart TD
    G[Greeting] --> I{What do they need?}
    I -->|order| SV{Delivery or pickup?}
    I -->|question| INFO[Answer from tools:<br/>branch info, zone check, menu]
    INFO --> I
    I -->|complaint| CP[Log complaint → ticket ID<br/>WhatsApp ticket, offer human]
    SV -->|delivery| LOC[Area / short code / landmark<br/>→ branch, fee, ETA]
    SV -->|pickup| BR[Choose branch]
    LOC -->|"① switch to pickup<br/>after giving an address"| BR
    LOC --> ORD[Add dishes<br/>required options asked]
    BR --> ORD
    ORD --> PR{Problems?<br/>unavailable, missing option,<br/>below minimum, branch closed}
    PR -->|yes| FIX[Fix with the caller] --> ORD
    PR -->|no| AE{Anything else?}
    ORD -->|"② new location after adding dishes:<br/>branch, availability, fee, ETA recalculated"| LOC
    AE -->|new dish| ORD
    AE -->|that's all| NM[Pickup: ask name]
    NM --> RB[Read back: items, total,<br/>fee + ETA or branch]
    RB -->|"③ change after hearing the total"| CH[Change / remove item,<br/>switch service or location]
    CH -->|read back again| RB
    RB -->|new dish| ORD
    RB -->|yes| CF[Confirm → order ID once<br/>WhatsApp confirmation]
    RB -->|cancel| X[Cancelled]
    ORD -. "⑤ human, any time" .-> H[Human requested<br/>→ handoff with summary]
    ORD -. "⑤ complaint, any time" .-> CP
    CP -->|wants a human| H
    N4["④ Info given early, e.g. order + area in one sentence: saved at once,<br/>that question is skipped. Corrections at any step update the state<br/>and everything is recalculated."] -.- SV
```

①–⑤ mark the brief's five situations. The diagram shows the usual path; the caller can jump anywhere. Nothing assumes a fixed
order: after every tool call the next step is recalculated from the state, so "switch to
pickup" after the read-back simply means the next step is a new read-back.

## The 10 questions

### Architecture

**1. Is this one agent, multiple agents, a state machine, a graph, or a hybrid?**
A hybrid: one LLM agent with tools on top of a deterministic core, because it sounds
natural but can't get the order wrong. The LLM understands loose Saudi Arabic, picks tools
and words replies; code owns the state, validation, prices and the next step. The options I
compared (free agent, state machine, graph, multi-agent, platform workflows) are in
[docs/notes/01-architecture.md](docs/notes/01-architecture.md).

**2. What controls movement between steps?**
Code. `next_step()` is a list of rules over the state, and the first match wins (e.g. no
service → ask delivery or pickup; a cart problem → fix it; not read back at this version →
read back). Every tool result and the prompt's CURRENT STATE carry `NEXT NEEDED`; the LLM
answers the caller, then steers towards it. Because the LLM still chooses the words and
when to call a tool, code also blocks what matters: `confirm_order` refuses unless the
order was read back at the current version.

**3. What data moves between steps, and what stays behind?**
What moves is the order state: the facts the caller gave, changed only by tools, and shown
to the model as a fresh CURRENT STATE block before every model call. What stays behind is
everything else: old tool calls and results (their effect is already in the state), turns
older than the last 8, and any derived value (recalculated, never stored). The path is
audio → STT → agent ⇄ tools ⇄ state → guards → pronunciation prep → TTS → audio. Each tool validates, changes the state only on
success, and returns `{ok, error, data, summary, next_needed}`. Every tool call, reply, guard event
and STT/agent/TTS time goes to a JSON-lines call log.

**4. How do you prevent stale data after the caller changes an earlier answer?**
Nothing derived is stored, so nothing can go stale. The state keeps only facts the caller
gave (service type, area, branch, cart lines, name); branch, fee, ETA, prices, totals,
availability and problems are calculated fresh by `calculate()` every time. Changing the area from Narjis to Sahafa
therefore changes the branch, fee (10 → 12), ETA and the availability of every cart line at
once. History can't go stale either: old turns keep only the caller's words and the final
reply, and the state block carries the facts.

**5. How do you prevent duplicate tool calls or duplicate orders?**
Code makes every action safe to repeat: changes are versioned, and IDs are created once.
- `version` goes up on every successful change; failed calls and repeats of the same value
  change nothing.
- `confirm_order` works only if the order was read back at the current version, and creates
  the `order_id` once; confirming again returns the same ID.
- `log_complaint` returns the same ticket if called again; each WhatsApp event is sent once.
- Quantity changes go through `update_item` on the existing line, not a second line.
- Line IDs are never reused, so "line 2" always means the same line.

### Context and reliability

**6. How do you keep the 100+ item menu out of the main prompt?**
It's only reachable through tools: the 144-item menu (1,728 option rows) is never in the
prompt. The model uses `search_menu` (top 5 matches, with the best match's option groups)
and `get_item_details`, and must look a dish up before asking about its options (added
after a real call where it asked about a drink the menu doesn't offer). It can't invent an
ID: `add_item` rejects unknown items and options, missing required options and min/max
violations.

**7. How do you manage conversation history and context size?**
The order lives in state, so history can be short. The prompt is fixed rules + the CURRENT
STATE block (a few lines). History keeps the last 8 turns as the caller's words and the agent's final reply only; tool calls and results
from earlier turns are dropped, because their effect is already in the state. Trimming
history can't lose the order.

**8. What happens when a model returns invalid output or times out?**
A failure never changes the order: bad output comes back as an error the model can fix,
timeouts end in "ممكن تعيد؟", and code guards check every reply.
- Invalid tool calls (unknown tool, broken JSON, wrong arguments) become an error result the
  model sees and can correct; nothing changes.
- LLM timeout 10 s with 1 retry; then a safe reply ("ممكن تعيد؟"), state untouched.
- At most 6 model calls per turn, then the safe reply.
- STT fails or hears nothing → the agent is not called; the caller is asked to repeat.
  Garbled text → the agent asks to repeat or clarify instead of guessing. One exception: a
  lone "E"/"Ee" after a yes/no question means "إي" (yes), which STT often writes that way.
  TTS fails → the reply text is kept and logged.
- WhatsApp fails → the order stays confirmed; the agent reads the details aloud.
- Guards check every reply before it is returned (so before TTS speaks it):
  - **Change claim**: the reply says "غيّرت / شلت / أضفت…" but the version didn't move →
    retry the model once with a correction.
  - **Read-back claim**: the reply gives a total and asks "تأكد الطلب؟" but `get_order_summary`
    didn't succeed this turn → retry once with a correction. Found in a real-voice call: the
    model read the total from the state block, so code never recorded the read-back.
  - **Transfer claim**: the reply says "بحولك" but no handoff is recorded → code calls
    `request_human` (a human is never refused).
  All are logged with the rejected draft.

**9. Which decisions are deterministic, and which use the LLM?**
Anything that must be right every time is code; understanding and wording are the LLM's.

| Code (same answer every time) | LLM |
|---|---|
| Prices, fees, totals, ETA, delivery minimum | Understanding what the caller means |
| Branch from location; availability per branch | Matching loose words to dishes |
| Required options, min/max, quantity 1–20 | Choosing which tool to call |
| Opening hours (mock clock) | Wording replies in Saudi Arabic |
| Next step, read-back rule, order ID once | Small talk and questions |
| Handoff summary and WhatsApp text | When to offer a human |
| Numbers and IDs for TTS | |

**10. What would you improve before using this with real customers?**
Real data and integrations, real Saudi speech on phone audio, and speed. In detail:

*Data and integrations*
- **Validate the mock data with a real restaurant.** Fees, ETAs, zones and hours are my
  estimates, branch hours have no holidays, and allergens aren't in the data (today the agent
  says so and offers a human).
- **Real integrations:** telephony, WhatsApp Business API, National Address lookup, order IDs
  from the restaurant's database, and a real handoff to staff.
- **Send confirmed orders to the kitchen or POS;** today they stay in the call's state and log.
- **Payment:** send a payment link over WhatsApp; never read card numbers on a call.
- **"Where's my order?" calls:** order status isn't supported yet.

*Speech*
- **Test with real Saudi speakers** on 8 kHz phone audio across dialects. So far it has heard
  one speaker (me): very short answers were misheard ("إي" → "E", "لا بس كذا" → Greek
  letters), and "خلها استلام" often became "خليها السلام", though the agent still
  understood from the rest of the sentence.
- **Detect non-Arabic script in STT output.** With `language="ar"` set, OpenAI STT still
  returned Amharic once for a clip starting with "Actually…" (an English word mid-sentence,
  like "meal", was fine in 5 of 5 runs), and Greek once for a very short answer. I'd check
  the transcript's script, retry STT once, then ask the caller to repeat.
- **TTS sometimes cuts off the last sentence** (e.g. "أأكد لك الطلب؟") although it is in the
  reply text. I'd find whether TTS or playback drops it, and send long replies to TTS sentence
  by sentence.
- **"العليا" still varies from run to run**, even respelled as "العليّا". I'd test more spellings
  or a Saudi-specific TTS; callers need place names said the same way every time.
- **Speaking pace varies** (sometimes slow or unclear, sometimes faster). I'd set a fixed
  speed if the TTS model supports it, and test with Saudi listeners.
- **Spoken national address codes and STT confidence.** Understand codes when callers say them
  and read them back letter by letter; ask again when the STT is unsure (today only empty
  text is caught).

*Speed*
- **Cut response time.** A voice turn takes about 6 s today in my real demo call (STT 0.9 s,
  agent 3.2–3.7 s, TTS 2.0 s; the slowest turn 8.9 s). I'd add streaming STT and TTS, fewer model round trips, and a faster model if
  it proves reliable on the eval set.

*Reliability and evaluation*
- **A "misunderstood twice → human" rule** in code. I'd also widen the guards: they use word
  lists, so other phrasings can slip through.
- **Grow the test set** with real calls and short answers ("إيه", "لا", "كذا"), and monitor
  the call logs in production.
- **Compare LLMs more deeply:** more models and more runs, weighing correctness against speed
  and cost.
- **Run the open-source picks** (Jais-ASR, Jais-3-7B, NAMAA-Saudi-TTS) through the test plans
  in [EVALUATION.md](EVALUATION.md).
- **Build a first version of the release tool** ([PRODUCT.md](PRODUCT.md)) from the eval runner:
  version comparison, small rollout, one-click undo.

## Reliability evidence

Nine scripted scenarios run against the real API (`evals/`). The checks look at facts (final
state, state after each turn, tool calls, outbox), not wording, plus four checks on every
scenario: no API errors, every "N ريال" said appears in a tool result, "sent on WhatsApp"
only after a successful send, and confirm only after a read-back.

| Run | Result | What changed |
|---|---|---|
| First run, 1× each | 7/9 | Found: "anything else?" asked instead of a read-back; "بحولك" said without calling `request_human` |
| After prompt fixes + transfer guard, 3× | 26/27 | Found: "أعدّل التوصيل" said without calling the tool |
| After location rule + change-claim guard, 3× | 27/27 | The guard fired once and caught a real case |
| Sun 13 Dec: baseline → two new prompt rules, 3× each | 27/27 → 27/27 | Look a dish up before asking options; lone "E" = "إي". Kept (no worse) |
| Sun 13 Dec: baseline → read-back guard, 3× each | 27/27 → 27/27 | First scored 25/27: an out_of_zone check missed "ما نقدر نوصل" (a correct reply). Check fixed, **both runs re-scored**. Kept |

Later runs with stricter checks found two more issues: an out-of-zone check bug, and the
agent offering pickup to a caller in Dammam (no branch there). Both are fixed; out_of_zone
passed 3/3 after the fix. `gpt-6-luna` is faster (2.9 vs 4.2–4.6 s per turn) but passed
21/27, so `gpt-6.2-sol` stays the default. All results are in `evals/results/`.

**Real voice.** My 11-clip demo call (my own recordings, OpenAI STT/TTS) completed 6 of 7
runs since the two prompt rules (6 of 8 counting the very first run, with the old clips and
prompt): read-back 94 SAR, switch to pickup at Olaya with the wings flagged unavailable,
56 SAR, order ID; about 6–7 s per turn. Line 08 shows recovery from an STT error: "خلها
استلام" was often heard as "خليها السلام", and the agent still switched to pickup. The one
failure since the rules: line 08 started with the English "Actually", and STT returned it in
Amharic script; the agent asked to repeat, but the scripted clips can't, so the call ended
as a delivery order. I re-recorded line 08 with "actually" mid-sentence, and it then
completed 3 of 3 runs (heard as "اكشري", in Arabic script). Details in
[docs/notes/13-testing.md](docs/notes/13-testing.md).

**Release rule.** A change is kept if it is no worse than a fresh baseline run with the same
checks, both `--repeat 3` on the same model and settings. Not a fixed 27/27: the model
varies, and new checks can find old problems, so the baseline is rerun right before
measuring a change.

## Mock data and assumptions

The menu CSV was provided. Everything else is mock data we made (`data/zones.json`):

| Value | Choice | Why |
|---|---|---|
| Branches | 4 (3 Riyadh, 1 Jeddah), with address and hours | From the menu's availability columns |
| Delivery zones | 16 areas, 4 per branch, 3–4 spelling aliases each | Saudi spelling differences (ة/ه, ال, English) |
| Fee | 10–15 SAR | Rises with distance |
| ETA | 30–45 min delivery, 15 min pickup | Prep + travel |
| Minimum order | 30 SAR, delivery only | Small orders cover delivery cost |
| National address short codes | 9 fake codes | Test letters and digits |
| Payment | Not handled (pay on delivery/pickup) | Not in the brief |
| Caller number | Mock caller ID | Real call systems know the number |

Some values exist to create test cases (e.g. Shakshuka is not available at Olaya). They are
realistic estimates, not real restaurant data.

## Why we skipped the Graph spike

The plan was to spike both the hybrid and a graph (LangGraph) on the same foundation. The
hybrid spike passed the full test against the real API first: Shakshuka flagged at Olaya,
fee 0 after switching to pickup, read-back before confirm, every spoken price from tools,
one order ID. Non-linear journeys work because the next step is recalculated from state
after every tool call. A graph would need extra edges for every jump back, and the 2.5 hours
were better spent on the remaining features and voice. The useful part of the graph idea
is kept: the next step is deterministic code, not the LLM's choice.
