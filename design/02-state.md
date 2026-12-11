# State (the notepad)

## Golden rule
Store facts the caller gives. Calculate everything else fresh, every time. Calculated values can never be stale.

## Fields
**Call**
- intent: order / info / complaint
- handoff_requested: yes/no
- caller_phone (mock caller ID)
- customer_name (for pickup)

**Service**
- service_type: delivery / pickup / unknown
- delivery_location: area_id, source (area / landmark / short_code), landmark note, building note
- pickup_branch
- 🧮 branch (from zone for delivery, chosen for pickup)
- 🧮 delivery_fee, eta

**Cart lines**
- line_id, item_id, quantity, options, notes
- 🧮 unit price, line total, available_at_branch, missing_required_options

**Confirmation**
- version (goes up on every change)
- read_back_version (version when the order was read back)
- status: draft / read_back / confirmed / cancelled
- order_id (created once)

## Chain reaction
service type -> location/branch -> availability + fee + ETA -> prices -> total -> read-back

## Key cases
- Delivery -> pickup: clear location and fee, keep cart, ask/suggest branch
- New location: new branch, recheck every cart line, new fee/ETA/total
- Change after read-back: version != read_back_version, so must read back again
- Duplicate confirm: same order_id returned

## 🔸 Open decisions
- [ ] Keep a history of changes (an event log) for debugging and the video?

## My notes

