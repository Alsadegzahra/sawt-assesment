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

## 🔸 Open decisions
- [ ] Final choice: Hybrid or Graph (after the spike)

## My notes

