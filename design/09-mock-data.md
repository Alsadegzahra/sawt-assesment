# Mock data

## Provided: menu CSV
144 dishes, 12 categories, 4 branches (ruh_olaya, ruh_narjis, ruh_malqa, jed_rawdah), option groups with required/min/max, price deltas. 1,728 rows, 20 columns.
Missing: delivery zones, fees, ETAs, branch addresses, hours, order IDs.

## Created: data/zones.json
- 4 branches with address, hours, pickup prep time
- 16 areas (4 per branch) with aliases, fee, ETA
- Minimum delivery order 30 SAR
- 8 fake national address short codes

## Assumptions (for DESIGN.md)
| Value | Choice | Why |
|---|---|---|
| Fee | 10-15 SAR | Rises with distance; realistic range |
| ETA | 30-45 min | Prep + travel |
| Minimum | 30 SAR | Small orders cover delivery cost |
| Areas | 4 per branch, one branch each | Simple, testable; overlap = future |
| Aliases | 3-4 per area | Saudi spelling differences (ة/ه, ال, English) |
| Short codes | 8 fake | Test digits, letters, read-back |
| Pickup prep | 15 min | Typical |

Honest note: values are realistic estimates, not real restaurant data. Some exist to create test cases (e.g. Shakshuka not available at Olaya).

## To do
- [ ] Check 2-3 delivery apps for typical fees
- [ ] Confirm real short-code region letters (Jeddah codes are mock)

## My notes

