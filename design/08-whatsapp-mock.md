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

## Built (Fri 11 Dec)
- `restaurant/outbox.py`: in memory, plus `logs/whatsapp_outbox.jsonl` in the CLI (gitignored). The CLI prints each message.
- Caller number = mock caller ID (`MOCK_CALLER_ID` in `.env`).
- Next step after confirm: `send_order_whatsapp` -> `give_order_id_and_close`.
- Location pin is a fake link (`https://example.com/share-location`).

## Note
Sawt's site describes calls followed by WhatsApp updates. Phrase carefully; confirm on the official site.

## My notes

