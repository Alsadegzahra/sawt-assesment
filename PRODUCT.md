# Product question: making agent changes safe

## The problem

The agent is live and taking real orders. The restaurant asks for a small change:

> If a caller orders a family meal, offer one relevant add-on before checkout. Do not repeat the offer after they decline.

A prompt edit like this can change behaviour far from the family meal: the agent might offer the add-on twice, offer it on every order, skip the read-back, call the wrong tool, or sound worse in Arabic. The worst outcome for a restaurant is **a customer getting the wrong order or the wrong price**, so the product is built around preventing that first.

## The product: a safe way to change a live agent

A tool for **Sawt's operations and product team** to change a live agent, test it against what already works, release it to a small share of calls, and undo it in one click. The restaurant only sends the request; it never edits the agent directly.

## 1. Workflow: from request to release

```mermaid
flowchart LR
    A[Request from restaurant] --> B[Draft version v13<br/>copy of live v12]
    B --> C[Add tests for the change]
    C --> D[Run all tests on v12 and v13<br/>several times each]
    D --> E{Order and price<br/>checks all pass?}
    E -- no --> B
    E -- yes --> F[Review: what improved,<br/>what got worse]
    F --> G[Small rollout<br/>10% of calls until 200 calls]
    G --> H{Live numbers no worse<br/>than v12?}
    H -- yes --> I[Release to all calls]
    H -- no --> J[Automatic undo to v12]
```

1. **Request:** the restaurant's request is logged with who asked and why.
2. **Draft version:** the team edits a copy (v13). The live version (v12) keeps serving every call.
3. **Add tests for the change:** for this request, at least three:
   - a family-meal order → the add-on is offered once
   - the caller declines → it is never offered again in that call
   - a normal order → no add-on is offered
4. **Test against the live version:** every existing test conversation plus the new ones runs on **both** v12 and v13, several times each, because AI results vary from run to run.
5. **Review:** the team sees the comparison screen (section 3) and approves or goes back to the draft.
6. **Small rollout:** v13 handles **10% of real calls until 200 calls** have used it. v12 handles the rest.
7. **Release or undo:** if v13's live numbers are no worse than v12's, it goes to all calls. If they are worse, it is undone automatically, and anyone can undo it manually in one click at any time.

**Who approves what:** the restaurant approves the offer's wording (what the agent says about its add-on); Sawt's team approves the release (tests, rollout and undo).

## 2. Versions, test conversations and expected results

- **A version is everything that shapes the agent's behaviour:** the prompt, the tool settings, the model and its settings. Versions are numbered and never edited in place, so any version can be restored exactly.
- **A test conversation** is a list of scripted caller turns plus **expected results**: the final order, the total, which tools were called, and safety rules (read back before confirming, never state a price that didn't come from a tool). It checks **outcomes, not exact wording**, because the agent's wording is allowed to vary.
- **Two kinds of checks:**
  - **Hard gates (block release on even one failure):** wrong order, wrong price or total, confirming without a read-back, claiming a change that didn't happen.
  - **Judgement checks (a person decides):** wording, tone in Saudi Arabic, speed.
- **The baseline rule:** a change is judged against a **fresh run of the live version with the same tests**, not against a perfect score. I learned this while building: the unchanged agent itself scored 26/27 on one run, so "must be 27/27" would have blocked a good change for a failure that wasn't caused by it.
- **How the change itself should be built:** not with the prompt alone. A state flag (e.g. `addon_offered`) records that the add-on was offered and whether it was declined, and code stops it being offered again. The prompt only decides how to phrase the offer. I learned this from my own guards (see the evidence below): a prompt rule alone didn't stop the agent claiming a change it hadn't made; a code check did.

## 3. How it shows what improved and what got worse

The main screen compares the two versions, one row per test conversation:

```
┌──────────────────────────────────────────────────────────────────────┐
│  Change: Family-meal add-on            v12 (live)  →  v13 (draft)    │
│  Requested by: Restaurant ops · Tests run 5× each                    │
├──────────────────────────────┬────────────┬────────────┬─────────────┤
│  Test conversation           │   v12      │   v13      │             │
├──────────────────────────────┼────────────┼────────────┼─────────────┤
│  Family meal: offer once     │    –       │   5/5      │  🆕 new     │
│  Declined: never repeat      │    –       │   5/5      │  🆕 new     │
│  Normal order: no offer      │    –       │   4/5      │  🔴 check   │
│  Delivery → pickup           │   5/5      │   5/5      │  ✅ same    │
│  Change after total          │   5/5      │   3/5      │  🔴 worse   │
│  Complaint mid-order         │   5/5      │   5/5      │  ✅ same    │
├──────────────────────────────┼────────────┼────────────┼─────────────┤
│  ORDER + PRICE GATE          │  0 errors  │  0 errors  │  ✅ passed  │
│  Avg seconds per turn        │   4.2      │   4.6      │  🟡 slower  │
├──────────────────────────────┴────────────┴────────────┴─────────────┤
│  [ View failing conversations side by side ]   [ Back to draft ]     │
│                                        [ Start rollout: 10% / 200 ]  │
└──────────────────────────────────────────────────────────────────────┘
```

- Red rows open both conversations side by side, with the tool calls and the order state after each turn, so the team can see exactly where v13 went wrong.
- During the rollout, the same screen shows **live** numbers for v13 vs v12: orders corrected after confirmation, transfers to a human, complaints, and guard events (the agent claiming something that didn't happen).

## 4. What I'd build first, and how I'd measure success

**Build order**

1. **Test runner + comparison report.** The core already exists in this project: `evals/` runs scripted conversations against the real model with `--repeat`, checks outcomes, and saves before/after results. Turning it into the comparison screen is the first step.
2. **Versions + one-click undo.** Save every version; switch the live one instantly.
3. **Small rollout with automatic undo.** Route 10% of calls to the new version and compare live numbers.

**Success metrics**

- **Zero wrong orders or prices caused by a change** (the main goal)
- Share of problems caught **before** release vs after
- Time from request to release
- Time to undo a bad release
- How often the team trusts the result without re-testing by hand

**Is the change good, not just safe?** During the rollout, compare v13 with v12 on: add-on acceptance rate (does the offer earn anything?), call length, hang-ups and complaints. A safe change that makes calls longer or annoys callers isn't worth releasing.

## Evidence from building this agent

I used this workflow on my own agent. I added an "anything else?" step, then ran my new test set for the first time: **7 of 9** passed. One failure came from that step: the agent asked "anything else?" when it should have read the changed order back. The other was a problem my earlier manual runs hadn't caught: the agent said it was transferring a caller without actually doing it. I fixed both with prompt rules, plus a first code guard for transfers (if the agent says it is transferring, code makes the handoff itself), and re-ran each test 3 times: **26/27**. The one failure was new: the agent said "أعدّل التوصيل لحي الصحافة" ("I'll change the delivery to Al-Sahafa") without calling the tool, so I added a second code guard for "claimed a change that didn't happen" and reached **27/27**. In one run the guard caught a real mistake that the prompt fix alone had not prevented. Without the test set, both problems would have reached real callers.

## Limits and risks

- Test conversations only cover what someone thought to write. Real calls will find new problems, which is why the small rollout and live comparison matter.
- 200 calls may be too few to see rare problems; for risky changes, a longer rollout is better.
- The rollout exposes some real customers to the new version. The hard gates make sure the most damaging mistakes (wrong orders and prices) are already ruled out before that.
