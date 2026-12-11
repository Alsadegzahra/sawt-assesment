# Complaints and human handoff

## Complaints
Types: past order (late, wrong, quality), service/branch, frustration during this call.
Collect: what happened, order ID (optional), branch, contact (caller ID).

Rules:
- Acknowledge first, collect briefly
- Log it -> ticket ID, read back
- Never promise refunds or compensation ("our team will contact you")
- Offer a human anytime
- Mid-order: keep the cart, ask afterwards if they want to continue

## Human handoff
- Never refuse or delay
- Pass a short summary: intent, service, location, cart, complaint
- Demo: print the summary, say "بحولك لأحد الزملاء", end

## 🔸 Open decisions
- [x] Complaints: log a ticket + offer a human

## Built (Fri 11 Dec)
- `log_complaint` / `request_human` (see 03-tools.md). Ticket and handoff are stored in state; the call log keeps them.
- Prompt: acknowledge, collect briefly, log, read the ticket back, never promise refunds/compensation ("فريقنا بيتواصل معك"), offer a human.
- Info not in the data (e.g. allergens): say so and offer a human.
- Next step for a complaint-only call: `send_complaint_whatsapp` -> `finish_complaint`. A complaint during an order keeps intent `order`, so the order step continues.
- CLI demo: after a handoff, prints the summary and starts a new call.
- Not built: complaint history across calls, real transfer.

## My notes

