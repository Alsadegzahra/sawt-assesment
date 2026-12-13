# Pickup

## Collects
- Branch
- Name for the order
- Cart

## Choosing a branch
- Caller names it
- Caller asks for nearest: ask area, suggest branch from zones
- Caller doesn't know: list branches in their city

## Rules
- No fee, no minimum
- ETA = prep time (15 min)
- Cart items checked against the branch
- Delivery -> pickup: keep cart, clear location and fee, suggest the branch that would have delivered

## Opening hours (mock clock)
- Hours come from `zones.json` ("06:00-01:00"); closing after midnight is allowed.
- Tools get a clock: real Riyadh time, or a fixed time from `MOCK_TIME` in `.env` (e.g. `03:00`) to demo a closed branch.
- A closed branch is a problem in the fresh calculation ("ruh_olaya is closed now (03:00); hours 06:00-01:00"), for pickup and delivery alike. Like an unavailable dish, it shows in the state and blocks confirm.
- Simplification: "open now" only; we don't check whether the order is ready before closing time.

## 🔸 Open decisions
- [x] Check opening hours with a mock clock (lets us test a closed branch)
- [x] Ask for a pickup name

## My notes

