# State (the notepad)

## Golden rule
Store facts the caller gives. Calculate everything else fresh, every time. Calculated values can never be stale.

## Fields
**Call**
- intent: unknown / order / info / complaint (starts unknown; becomes order on the first successful change)
- handoff_requested: yes/no; handoff_reason (the summary for the human is calculated)
- complaint: details, ticket_id, order_ref, branch (one per call)
- whatsapp_sent: events already sent (each once)
- caller_phone (mock caller ID)
- customer_name (for pickup; set by set_customer_name, asked before read-back)

**Service**
- service_type: delivery / pickup / unknown
- delivery_location: area_id, source (area / landmark / short_code), landmark note, building note
- pickup_branch
- 🧮 branch (from zone for delivery, chosen for pickup)
- 🧮 delivery_fee, eta

**Cart lines**
- line_id, item_id, quantity, options, notes
- next_line_id: line ids are never reused, so "line 2" always means the same line
- ordering_done: caller said they want nothing else (set by finish_ordering, reset by add_item); not a version change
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

