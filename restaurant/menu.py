"""Load the restaurant menu CSV into items, option groups and options.

The CSV has one row per option, so the item and group details repeat on many
rows. We group the rows by item_id, then by option_group_id, and check that
the repeated details agree. A broken CSV fails loudly at load time instead of
giving a wrong price in the middle of a call.
"""
import csv
from dataclasses import dataclass, field
from pathlib import Path

BRANCHES = ("ruh_olaya", "ruh_narjis", "ruh_malqa", "jed_rawdah")

DEFAULT_MENU_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "restaurant-menu-complex.csv"
)


@dataclass
class Option:
    id: str
    name_ar: str
    name_en: str
    price_delta: int  # SAR added to the item's base price


@dataclass
class OptionGroup:
    id: str
    name_ar: str
    required: bool
    min_select: int
    max_select: int
    options: dict[str, Option] = field(default_factory=dict)  # keeps CSV order


@dataclass
class Item:
    id: str
    name_ar: str
    name_en: str
    category_id: str
    category_ar: str
    base_price: int  # SAR
    available_at: frozenset[str]  # branch ids where the item can be ordered
    option_groups: dict[str, OptionGroup] = field(default_factory=dict)


def _parse_bool(value: str, column: str, row_num: int) -> bool:
    if value == "true":
        return True
    if value == "false":
        return False
    raise ValueError(f"row {row_num}: {column} must be 'true' or 'false', got {value!r}")


def _check_same(label: str, existing, new, row_num: int) -> None:
    """Repeated details (item name, group max, ...) must match the first row."""
    if existing != new:
        raise ValueError(f"row {row_num}: {label} is {new!r} here but {existing!r} earlier")


def load_menu(path: Path = DEFAULT_MENU_PATH) -> dict[str, Item]:
    """Read the CSV and return {item_id: Item}."""
    items: dict[str, Item] = {}

    with open(path, encoding="utf-8", newline="") as f:
        # Row 1 is the header, so the first data row is row 2 (matches a spreadsheet).
        for row_num, row in enumerate(csv.DictReader(f), start=2):
            item = Item(
                id=row["item_id"],
                name_ar=row["item_name_ar"],
                name_en=row["item_name_en"],
                category_id=row["category_id"],
                category_ar=row["category_ar"],
                base_price=int(row["base_price_sar"]),
                available_at=frozenset(
                    b for b in BRANCHES
                    if _parse_bool(row[f"available_{b}"], f"available_{b}", row_num)
                ),
            )
            if item.id in items:
                # Compare everything except the groups, which are filled in below.
                first = items[item.id]
                for attr in ("name_ar", "name_en", "category_id", "category_ar",
                             "base_price", "available_at"):
                    _check_same(f"{item.id}.{attr}", getattr(first, attr),
                                getattr(item, attr), row_num)
                item = first
            else:
                items[item.id] = item

            group = OptionGroup(
                id=row["option_group_id"],
                name_ar=row["option_group_name_ar"],
                required=_parse_bool(row["option_group_required"],
                                     "option_group_required", row_num),
                min_select=int(row["option_group_min_select"]),
                max_select=int(row["option_group_max_select"]),
            )
            if group.id in item.option_groups:
                first_group = item.option_groups[group.id]
                for attr in ("name_ar", "required", "min_select", "max_select"):
                    _check_same(f"{item.id}.{group.id}.{attr}",
                                getattr(first_group, attr), getattr(group, attr), row_num)
                group = first_group
            else:
                item.option_groups[group.id] = group

            option = Option(
                id=row["option_id"],
                name_ar=row["option_name_ar"],
                name_en=row["option_name_en"],
                price_delta=int(row["option_price_delta_sar"]),
            )
            if option.id in group.options:
                raise ValueError(f"row {row_num}: duplicate option {item.id}.{group.id}.{option.id}")
            group.options[option.id] = option

            # Our price rule is base + sum of deltas. Check it agrees with the CSV's own column.
            _check_same(f"{item.id}.{option.id} price with option",
                        int(row["item_price_with_option_sar"]),
                        item.base_price + option.price_delta, row_num)

    _check_group_rules(items)
    return items


def _check_group_rules(items: dict[str, Item]) -> None:
    """Group limits must make sense once all options are loaded."""
    for item in items.values():
        for group in item.option_groups.values():
            name = f"{item.id}.{group.id}"
            if group.required and group.min_select < 1:
                raise ValueError(f"{name}: required group needs min_select >= 1")
            if not 0 <= group.min_select <= group.max_select:
                raise ValueError(f"{name}: min_select must be between 0 and max_select")
            if group.max_select > len(group.options):
                raise ValueError(f"{name}: max_select is more than the number of options")
