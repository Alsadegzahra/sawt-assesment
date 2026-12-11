# WhatsApp (mocked)

Real integration needs WhatsApp Business API (Meta account, approved number, templates). Out of scope.
Mock: send_whatsapp writes messages to an outbox file shown in the demo.

## Messages
| When | Content |
|---|---|
| Order confirmed | Order ID, items, total, branch, ETA |
| Delivery | Link to share location pin |
| Pickup | Branch location + ready time |
| Complaint | Ticket number |

## Rules
- Agent says "أرسلت لك واتساب" only after the tool succeeds
- Order never depends on WhatsApp; if it fails, read details aloud
- Pin is a bonus check, not required
- One message per event (no duplicates)

## Note
Sawt's site describes calls followed by WhatsApp updates. Phrase carefully; confirm on the official site.

## My notes

