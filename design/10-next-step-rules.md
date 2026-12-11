# Next-step rules (draft)

The next step is worked out from the state, not remembered. First rule that matches wins.

1. handoff requested -> hand off
2. complaint-only call -> send ticket WhatsApp (`send_complaint_whatsapp`), then finish complaint
3. intent unknown -> ask what they need
4. service type unknown -> ask delivery or pickup
5. delivery and no valid location -> ask location
6. pickup and no branch -> ask branch
7. cart empty -> help them order
8. a cart line has problems (unavailable, missing options) -> fix it
9. caller hasn't said they're done ordering -> ask "anything else?" (`ask_anything_else`)
10. pickup and no name -> ask their name
11. not read back at current version -> read back
12. read back, not confirmed -> ask for confirmation
13. confirmed -> send WhatsApp (`send_order_whatsapp`), then give order ID and close

### "Anything else?" (added Fri 11 Dec, after the Hybrid spike)
- State has `ordering_done`. The tool `finish_ordering` sets it when the caller says they want nothing else.
- `add_item` resets it, so a new dish (even after the read-back) brings "anything else?" back.
- Other changes after the read-back (quantity, options, remove, delivery/pickup) keep it, so the agent reads back again without asking "anything else?".
- `finish_ordering` is not a change to the order: no new version. It needs a non-empty cart.
- Confirm is blocked until `ordering_done`, so a mid-order "كم المجموع؟" never counts as the read-back.
- Why: in the spike the agent read the whole order back after every dish, because rule "not read back -> read back" fired as soon as the cart was valid.

## 🔸 Open decisions
- [x] Where pickup name fits: after "anything else?", before the read-back
- [ ] Info questions: answered anytime, then rules continue

## My notes

