"""Loader tests for restaurant/menu.py (no AI)."""
import csv

import pytest

from restaurant.menu import DEFAULT_MENU_PATH, load_menu


@pytest.fixture(scope="module")
def menu():
    return load_menu()


def test_counts(menu):
    assert len(menu) == 144
    assert len({item.category_id for item in menu.values()}) == 12


def test_every_item_has_option_groups(menu):
    for item in menu.values():
        assert 3 <= len(item.option_groups) <= 4, item.id


def test_shakshuka_details(menu):
    item = menu["breakfast_01"]
    assert item.name_ar == "شكشوكة"
    assert item.base_price == 22
    assert list(item.option_groups) == ["portion", "bread", "extras"]

    portion = item.option_groups["portion"]
    assert (portion.required, portion.min_select, portion.max_select) == (True, 1, 1)
    assert portion.options["large"].price_delta == 8

    extras = item.option_groups["extras"]
    assert (extras.required, extras.min_select, extras.max_select) == (False, 0, 3)
    assert len(extras.options) == 4


def test_shakshuka_not_available_at_olaya(menu):
    item = menu["breakfast_01"]
    assert "ruh_olaya" not in item.available_at
    assert {"ruh_narjis", "ruh_malqa", "jed_rawdah"} <= item.available_at


# --- broken CSVs must fail loudly ---------------------------------------------

def _write_shakshuka_copy(tmp_path, change):
    """Copy the Shakshuka rows to a small CSV, letting `change(rows)` break them."""
    with open(DEFAULT_MENU_PATH, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames
        rows = [r for r in reader if r["item_id"] == "breakfast_01"]
    change(rows)
    path = tmp_path / "menu.csv"
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_unchanged_copy_loads(tmp_path):
    path = _write_shakshuka_copy(tmp_path, lambda rows: None)
    assert list(load_menu(path)) == ["breakfast_01"]


def test_inconsistent_base_price_fails(tmp_path):
    def change(rows):
        rows[3]["base_price_sar"] = "25"
    path = _write_shakshuka_copy(tmp_path, change)
    with pytest.raises(ValueError, match="base_price"):
        load_menu(path)


def test_bad_boolean_fails(tmp_path):
    def change(rows):
        rows[0]["available_ruh_olaya"] = "yes"
    path = _write_shakshuka_copy(tmp_path, change)
    with pytest.raises(ValueError, match="'true' or 'false'"):
        load_menu(path)


def test_price_with_option_mismatch_fails(tmp_path):
    def change(rows):
        rows[1]["item_price_with_option_sar"] = "31"  # large should be 22 + 8 = 30
    path = _write_shakshuka_copy(tmp_path, change)
    with pytest.raises(ValueError, match="price with option"):
        load_menu(path)
