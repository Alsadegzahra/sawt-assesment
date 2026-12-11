# Prompt and context

## What goes IN the prompt (short, stable)
- Persona: friendly restaurant agent, speaks natural Saudi Arabic, short sentences (it's a phone call)
- Language: reply in Saudi Arabic even if the caller mixes in English
- Hard rules:
  - Never state a price, fee, total, ETA or availability that didn't come from a tool
  - Change the order only through tools
  - Always read back before confirming; confirm only after a clear "yes"
  - Never refuse a request for a human
  - If information isn't in the data (e.g. allergens), say so
- Tool descriptions (short, one line each)
- A small CURRENT STATE block, rebuilt every turn by code (not the history):
  service, location, branch, fee, ETA, cart lines with problems, version, read-back status
- NEXT NEEDED: one line from the next-step rules (e.g. "size required for line 2")

## What stays OUT
- The menu (144 items, 1,728 option rows): only reachable through search_menu / get_item_details
- Zone table: only through tools
- Old tool results once they're reflected in the state block

## Conversation history
- Keep the last N turns (e.g. 8) word for word
- Older turns are dropped; the state block already holds every fact that matters
- Why it's safe: facts live in state, not in history, so trimming history can't lose the order

## Pronunciation prep for TTS (code, not AI)
- Prices and quantities formatted by code before TTS (e.g. 45 -> "خمسة وأربعين ريال")
- Order IDs read in short groups
- Short codes read letter by letter

## 🔸 Open decisions
- [ ] Write the prompt in English or Arabic? (rules in English, examples in Saudi Arabic is common)
- [ ] How many history turns to keep (6? 8? 10?)

## My notes

