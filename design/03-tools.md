# Tools (the agent's hands)

Rule 1: the AI can only change state through tools.
Rule 2: every tool validates before acting.

Every tool returns: ok, error, data, state summary, next_needed.
- data: what the tool looked up (search matches, item details, suggested branch); empty for most change tools
- A failed call changes nothing; a call that repeats the current value is not a change (version stays)

## Service and location
- set_service_type(delivery | pickup)
- set_delivery_location(area | short_code, landmark?, building_note?): must match a zone; sets branch, fee, ETA; rechecks cart
- set_pickup_branch(branch): must be one of 4; rechecks cart
- set_customer_name(name): not empty, max 40 characters; needed before confirming a pickup order

## Menu (keeps the 144 items out of the prompt)
- search_menu(query): top ~5 matches; handles Saudi spelling, digits, English words; shows availability at current branch
- get_item_details(item_id): option groups, required, min/max

## Cart
- add_item(item_id, quantity, options, notes): item exists, available at branch, quantity 1-20, options belong to item, required groups chosen, max not exceeded
- update_item(line_id, changes): same checks
- remove_item(line_id)

## Finishing
- finish_ordering(): caller wants nothing else; needs a non-empty cart; no new version
- get_order_summary(): fresh prices, fee, total, problems; saves read_back_version
- confirm_order(): only if service/location complete, cart valid, minimum met, read back at current version; order_id created once
- cancel_order()

## Info (read-only, never change the order)
- get_branch_info(branch?): address, hours, open_now (mock clock); empty = all branches
- check_zone(area) without setting it: delivers yes/no, branch, fee, ETA, minimum, branch open now. An unknown area is an answer (`delivers: false`), not an error
- Both set intent unknown -> info (call metadata, no new version) and leave an order's intent alone

## Support
- log_complaint(details, order_id?, branch?) -> ticket ID
- request_human(reason) -> summary for the human
- send_whatsapp(event, data) -> mock outbox

## 🔸 Open decisions
- [ ] Quantity limit per line (1-20?)

## My notes

