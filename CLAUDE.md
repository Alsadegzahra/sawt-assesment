# Sawt challenge: Arabic restaurant voice agent

## What this project is
A take-home challenge for Sawt (Saudi voice AI company). An Arabic voice agent for a restaurant: a caller can order, change their mind, and finish the order naturally.
Pipeline: Arabic audio -> STT -> agent and tools -> TTS -> playable Arabic audio. A CLI is enough; UI polish is not scored.
Deadline: end of day Sunday 13 Dec 2026.

Full design lives in `docs/notes/` (one file per feature). Read `docs/notes/00-overview.md` first, then the file for whatever you're working on. If code and design disagree, ask me before changing either.

## How to work with me (important)
- I must understand and be able to explain every line in a Q&A with the Sawt team. Work in small steps.
- Before writing code for a new part, explain the plan in a few plain sentences and wait for my OK.
- After writing code, explain what it does and why, briefly. Point out anything I should test myself.
- Keep code simple and readable over clever. No unnecessary frameworks.
- Don't add features that aren't in the design. Suggest them instead.
- Be honest when something doesn't work or is uncertain.

## Core design rules
- Hybrid architecture (pending a spike vs a graph approach): the LLM understands and talks; code owns state, validation, prices and the next step.
- The order lives in state, never in the LLM's memory or history. The LLM changes state only through tools.
- Store facts the caller gives; calculate everything else (branch, fee, ETA, prices, totals) fresh every time.
- Every tool validates before acting and returns: ok, error, state summary, next_needed.
- `version` increases on every change; `confirm_order` only works if the order was read back at the current version. `order_id` is created once (idempotent).
- The 144-item menu is never put in the prompt; it's reached only through `search_menu` / `get_item_details`.
- Anything that must be correct every time is code; language and understanding is the LLM.
- Pronunciation prep for TTS (numbers to words, codes letter by letter) is done in code.

## Data
- `data/restaurant-menu-complex.csv`: provided menu (144 items, 12 categories, 4 branches: ruh_olaya, ruh_narjis, ruh_malqa, jed_rawdah; option groups with required/min/max). One row per option.
- `data/zones.json`: mock delivery zones, fees, ETAs, branch info, fake national address short codes (created by us).

## Providers
- LLM: OpenAI (kept switchable via a setting).
- STT and TTS: ElevenLabs vs OpenAI, compared in a small benchmark; provider chosen via settings (e.g. STT_PROVIDER, TTS_PROVIDER).

## Tech
- Python. Keep dependencies minimal.
- Secrets in `.env` (OPENAI_API_KEY, ELEVENLABS_API_KEY, ...). NEVER commit `.env` or print keys. Provide `.env.example` with empty values.
- Tests: tool tests (no AI) and scripted conversation tests. Run tests after every change.

## Conversation language
The customer conversation is in Saudi Arabic. Code comments and docs in English.
