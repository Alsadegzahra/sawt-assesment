# Sawt challenge: design overview

## Goal
An Arabic voice agent for a restaurant. A caller can order, change their mind, and finish naturally.
Pipeline: Arabic audio -> STT -> agent and tools -> TTS -> Arabic audio.

## How we're graded (25% each)
1. Journey and state design
2. Working implementation
3. Arabic model judgment (EVALUATION.md)
4. Safe-change product design

## What we submit
- GitHub repo with working code
- README.md (exact setup and run commands)
- DESIGN.md (architecture, journey diagram, their 10 questions)
- EVALUATION.md (open-source STT, LLM, TTS choices)
- 10-minute video
- Email to basim@sawt.sa, cc careers@sawt.sa, subject: Sawt Challenge — Zahra Alsadeg
- Deadline: end of day Sunday 13 Dec

## Guiding rules
- Anything that must be correct every time = code. Language and understanding = AI.
- The order lives in state (the notepad), never in the AI's memory.
- Focused and working beats big and unfinished.
- Honest testing. Say what doesn't work.

## Files in this folder
01 architecture · 02 state · 03 tools · 04 delivery · 05 pickup · 06 info · 07 complaints and handoff
08 WhatsApp mock · 09 mock data · 10 next-step rules · 11 prompt and context · 12 failure handling
13 testing · 14 voice providers. EVALUATION.md and PRODUCT.md (repo root) replaced the evaluation and product stubs.

## Decisions log
| Date | Decision | Why |
|---|---|---|
| Thu 10 Dec | Mock WhatsApp as an outbox file | Realistic follow-up, matches how voice agents work, no real API needed |
| Thu 10 Dec | Location by area, area + landmark, or national code | How Saudis actually give addresses |
| Thu 10 Dec | Fee and ETA from a zone table (code, not AI) | Must be the same every time |
| Fri 11 Dec | Contact = caller ID (mock) | Real call systems know the number |
| Fri 11 Dec | Payment skipped (pay on delivery/pickup) | Not in the brief; keeps scope focused |
| Fri 11 Dec | Opening hours checked with a mock clock | Realistic, and lets us test a closed branch |
| Fri 11 Dec | Ask a name for pickup orders | Branch needs to know whose order it is |
| Fri 11 Dec | Complaints: log ticket + offer human | Agent can record it but has no authority to resolve |
| Fri 11 Dec | LLM: OpenAI, provider kept switchable | Most examples; Claude can be compared later |
| Fri 11 Dec | Compare ElevenLabs vs Azure for STT and TTS | Pick per layer from evidence, not opinion |
| Fri 11 Dec | Skip Azure; compare ElevenLabs vs OpenAI | Azure signup blocked; same evidence with keys we have |
| Fri 11 Dec | Hybrid chosen; Graph spike skipped | Hybrid passed the spike and handles non-linear journeys (next step recalculated from state); time better spent on features and voice |
| Fri 11 Dec | Ask "anything else?" before the read-back | Spike read the whole order back after every dish; `finish_ordering` tool marks the caller is done |
| Fri 11 Dec | Closed branch = problem that blocks confirm | Same path as an unavailable dish; the agent explains and can suggest another branch |
| | | |

## My notes

