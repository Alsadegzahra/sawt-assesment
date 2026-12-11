# Tools (the agent's hands)

Rule 1: the AI can only change state through tools.
Rule 2: every tool validates before acting.

Every tool returns: ok, error, state summary, next_needed.

## Service and location
- set_service_type(delivery | pickup)
- set_delivery_location(area | short_code, landmark?, building_note?): must match a zone; sets branch, fee, ETA; rechecks cart
- set_pickup_branch(branch): must be one of 4; rechecks cart

## Menu (keeps the 144 items out of the prompt)
- search_menu(query): top ~5 matches; handles Saudi spelling, digits, English words; shows availability at current branch
- get_item_details(item_id): option groups, required, min/max

## Cart
- add_item(item_id, quantity, options, notes): item exists, available at branch, quantity 1-20, options belong to item, required groups chosen, max not exceeded
- update_item(line_id, changes): same checks
- remove_item(line_id)

## Finishing
- get_order_summary(): fresh prices, fee, total, problems; saves read_back_version
- confirm_order(): only if service/location complete, cart valid, minimum met, read back at current version; order_id created once
- cancel_order()

## Info (read-only, never change the order)
- get_branch_info(branch?)
- check_zone(area) without setting it

## Support
- log_complaint(details, order_id?, branch?) -> ticket ID
- request_human(reason) -> summary for the human
- send_whatsapp(event, data) -> mock outbox

## 🔸 Open decisions
- [ ] Quantity limit per line (1-20?)

## My notes

