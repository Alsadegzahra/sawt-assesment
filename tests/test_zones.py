"""Tests for restaurant/zones.py (no AI)."""
import json

import pytest

from restaurant.zones import DEFAULT_ZONES_PATH, clean_short_code, load_zones


@pytest.fixture(scope="module")
def zd():
    return load_zones()


def test_counts(zd):
    assert len(zd.branches) == 4
    assert len(zd.zones) == 16
    assert len(zd.short_codes) == 8
    assert zd.min_delivery_order_sar == 30


@pytest.mark.parametrize("said", [
    "الصحافة", "الصحافه", "صحافة", "صحافه", "حي الصحافة", "حي الصحافه",
    "  الصَّحافة ", "sahafa", "Sahafa",
])
def test_spellings_of_sahafa(zd, said):
    zone = zd.find_by_name(said)
    assert zone is not None and zone.area_id == "sahafa"
    assert zone.branch == "ruh_malqa"
    assert (zone.fee_sar, zone.eta_min) == (12, 35)


def test_alef_and_hamza_variants(zd):
    assert zd.find_by_name("الزهرا").area_id == "zahra"
    assert zd.find_by_name("حي الزهراء").area_id == "zahra"


def test_unknown_area_is_none(zd):
    assert zd.find_by_name("الدمام") is None
    assert zd.find_by_name("") is None


@pytest.mark.parametrize("said", ["RNAB2931", "rnab 2931", "RNAB-2931", "RNAB ٢٩٣١"])
def test_short_code_forms(zd, said):
    assert zd.find_by_short_code(said).area_id == "narjis"


def test_short_code_wrong_pattern_or_unknown(zd):
    assert clean_short_code("RNA2931") is None  # 3 letters
    assert zd.find_by_short_code("RNA2931") is None
    assert zd.find_by_short_code("ABCD1234") is None  # right pattern, not in our data


def test_short_code_area_belongs_to_jeddah_branch(zd):
    zone = zd.find_by_short_code("JRWD6183")
    assert zone.area_id == "rawdah" and zone.branch == "jed_rawdah"


# --- broken zones files must fail loudly ------------------------------------

def _write_broken(tmp_path, change):
    raw = json.loads(DEFAULT_ZONES_PATH.read_text(encoding="utf-8"))
    change(raw)
    path = tmp_path / "zones.json"
    path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    return path


def test_unknown_branch_fails(tmp_path):
    path = _write_broken(tmp_path, lambda raw: raw["zones"][0].update(branch="ruh_nowhere"))
    with pytest.raises(ValueError, match="unknown branch"):
        load_zones(path)


def test_alias_shared_by_two_areas_fails(tmp_path):
    path = _write_broken(tmp_path, lambda raw: raw["zones"][1]["aliases"].append("العليا"))
    with pytest.raises(ValueError, match="matches both"):
        load_zones(path)


def test_short_code_to_unknown_area_fails(tmp_path):
    path = _write_broken(tmp_path, lambda raw: raw["short_addresses"].update(ABCD1234="nowhere"))
    with pytest.raises(ValueError, match="unknown area"):
        load_zones(path)
