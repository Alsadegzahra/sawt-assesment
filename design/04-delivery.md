# Delivery

## Collects
- Location: area, area + landmark, or national address short code
- Building/apartment note (free text for the driver)
- Cart

## Rules
- Area must match a zone (after spelling normalisation); never guess
- Landmark is saved exactly as said, no validation
- Unknown area: ask for the neighbourhood; real area we don't cover: offer pickup
- Short code: normalise what STT returns (spoken letter names in Arabic/English -> letters, Arabic/Western digits and number words -> digits), check the 4 letters + 4 digits pattern, look up (mock), read back letter by letter, allow correction; after 2 failed tries, fall back to asking the area
- Minimum order 30 SAR, checked at read-back
- Every cart item checked against the zone's branch

## Future (not built)
- Real Saudi Post National Address lookup
- WhatsApp location pin to confirm exact address
- Overlapping zones (pick nearest branch with all items available)
- Distance-based fees

## TODO
- [ ] Spoken short codes: map spoken letter names (Arabic/English) to letters and number words to digits. Postponed until we have real STT output to design against. Done so far (`zones.py`): uppercase, spaces/dashes removed, Arabic digits converted, pattern check.

## 🔸 Open decisions
- [x] Contact number: use caller ID (mock)
- [x] Payment: skipped ("pay on delivery"), future work

## My notes

