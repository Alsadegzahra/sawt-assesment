# Next-step rules (draft)

The next step is worked out from the state, not remembered. First rule that matches wins.

1. handoff requested -> hand off
2. complaint in progress -> finish complaint
3. intent unknown -> ask what they need
4. service type unknown -> ask delivery or pickup
5. delivery and no valid location -> ask location
6. pickup and no branch -> ask branch
7. cart empty -> help them order
8. a cart line has problems (unavailable, missing options) -> fix it
9. not read back at current version -> read back
10. read back, not confirmed -> ask for confirmation
11. confirmed -> give order ID, send WhatsApp, close

## 🔸 Open decisions
- [ ] Where pickup name fits (before confirm?)
- [ ] Info questions: answered anytime, then rules continue

## My notes

