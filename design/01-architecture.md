# Architecture

## Options considered
1. Single agent + tools: simple, natural, but the AI controls the flow (weak on "don't rely on the prompt")
2. Pure state machine: reliable but robotic
3. Hybrid: AI talks and calls tools; code owns state, validation and the next step
4. Graph (e.g. LangGraph): structured nodes and edges; jumping back needs many edges
5. Multi-agent: overkill, handovers can lose data
6. Platform workflow (ElevenLabs/Vapi): state hidden, not a local pipeline

## Plan
Spike both 3 (Hybrid) and 4 (Graph) on Friday on top of the same foundation.
Same test for both: delivery to Narjis -> add 2 items -> switch to pickup at Olaya -> one item unavailable -> remove an item -> confirm.
Time limit: Hybrid 1.5h, Graph 2.5h.

Compare: correct final state? natural? amount of code? easy to debug?

## Code vs AI
| Code (deterministic) | AI |
|---|---|
| Prices, fees, totals | Understanding what the caller means |
| Branch from location | Matching loose words to menu items |
| Availability per branch | Choosing which tool to call |
| Required options, min/max | Wording replies in Saudi Arabic |
| Order ID, duplicate prevention | Questions and small talk |

## Decision (Fri 11 Dec): Hybrid, Graph spike skipped
The Hybrid spike passed the full test against the real API (Shakshuka flagged at Olaya, fee 0 after the switch, read-back before confirm, every spoken price from tools, one order ID).
Non-linear journeys (switching delivery to pickup, removing items, changing mind after the read-back) are handled because the next step is recalculated from state after every tool call; nothing assumes a fixed order.
A graph would need extra edges for every jump back, and the 2.5h spike is better spent on the remaining features and voice.
What we keep from the graph idea: the next step is deterministic code (`next_step.py`), not the LLM's choice.

## 🔸 Open decisions
- [x] Final choice: Hybrid (Graph spike skipped, see above)

## My notes

