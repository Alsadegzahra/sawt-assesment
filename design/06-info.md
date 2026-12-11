# Information calls

## Questions and sources
| Question | Source |
|---|---|
| Hours / branch location | Branch info |
| Do you deliver to X? Fee? | Zone check (read-only) |
| Price, sizes, options | Menu search + item details |
| Is X available at a branch? | Menu availability columns |
| Ingredients / allergens | NOT in data |

## Rules
- Info never changes the order
- After answering, return to where they were, or ask if they want to order
- If it's not in the data, say so and offer a human. Never invent it (especially allergens)

## Built (Fri 11 Dec)
- `get_branch_info`, `check_zone` (see 03-tools.md); price/options/availability already via `search_menu` / `get_item_details`.
- The prompt shows "Time now" so the agent can answer "are you open now?".
- An info-only call has intent `info`; NEXT NEEDED is `ask_what_they_need`, so after answering the agent asks if they want to order. During an order, info questions don't change the step.
- Offering a human comes with `request_human` (next group).

## My notes

