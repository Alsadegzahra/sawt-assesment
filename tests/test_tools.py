"""Tool tests (no AI): call tools directly, check results and state.

Part 1: service, location, customer name and menu tools.
"""
import pytest

from restaurant.menu import load_menu
from restaurant.tools import Tools
from restaurant.zones import load_zones


@pytest.fixture(scope="module")
def menu():
    return load_menu()


@pytest.fixture(scope="module")
def zd():
    return load_zones()


@pytest.fixture
def tools(menu, zd):
    return Tools(menu, zd)  # a fresh call for every test


def assert_refused(tools, result, version_before):
    assert result["ok"] is False
    assert result["error"]
    assert tools.state.version == version_before  # failed calls change nothing


def test_result_shape(tools):
    result = tools.search_menu("شكشوكة")
    assert set(result) == {"ok", "error", "data", "summary", "next_needed"}
    assert result["next_needed"] == "ask_what_they_need"


# --- set_service_type -----------------------------------------------------------

def test_set_service_type(tools):
    result = tools.set_service_type("delivery")
    assert result["ok"]
    assert tools.state.version == 1
    assert tools.state.intent == "order"
    assert result["next_needed"] == "ask_location"


def test_invalid_service_type_refused(tools):
    assert_refused(tools, tools.set_service_type("dine_in"), 0)
    assert tools.state.service_type == "unknown"


def test_same_service_type_is_not_a_change(tools):
    tools.set_service_type("pickup")
    assert tools.set_service_type("pickup")["ok"]
    assert tools.state.version == 1


def test_delivery_to_pickup_clears_location_and_suggests_branch(tools):
    tools.set_service_type("delivery")
    tools.set_delivery_location(area="الصحافة")
    result = tools.set_service_type("pickup")
    assert result["ok"]
    assert tools.state.delivery_location is None
    assert result["data"]["suggested_branch"] == "ruh_malqa"
    assert result["summary"]["delivery_fee"] == 0
    assert result["next_needed"] == "ask_pickup_branch"


def test_pickup_to_delivery_clears_branch(tools):
    tools.set_service_type("pickup")
    tools.set_pickup_branch("ruh_olaya")
    tools.set_service_type("delivery")
    assert tools.state.pickup_branch is None


# --- set_delivery_location -------------------------------------------------------

def test_location_by_alias(tools):
    tools.set_service_type("delivery")
    result = tools.set_delivery_location(area="حي النرجس", building_note="عمارة ٤")
    assert result["ok"]
    s = result["summary"]
    assert (s["branch"], s["delivery_fee"], s["eta_min"]) == ("ruh_narjis", 10, 30)
    assert s["building_note"] == "عمارة ٤"
    assert result["data"]["matched_by"] == "area"
    assert tools.state.version == 2


def test_location_by_short_code(tools):
    tools.set_service_type("delivery")
    result = tools.set_delivery_location(short_code="rnab ٢٩٣١")
    assert result["ok"]
    assert tools.state.delivery_location.area_id == "narjis"
    assert tools.state.delivery_location.source == "short_code"


def test_location_with_landmark(tools):
    tools.set_service_type("delivery")
    result = tools.set_delivery_location(area="الملقا", landmark="جنب مسجد الراجحي")
    assert tools.state.delivery_location.source == "landmark"
    assert result["summary"]["landmark_note"] == "جنب مسجد الراجحي"  # saved as said


def test_location_change_recalculates(tools):
    tools.set_service_type("delivery")
    tools.set_delivery_location(area="النرجس")
    result = tools.set_delivery_location(area="الصحافه")
    s = result["summary"]
    assert (s["branch"], s["delivery_fee"], s["eta_min"]) == ("ruh_malqa", 12, 35)
    assert tools.state.version == 3


def test_unknown_area_refused(tools):
    tools.set_service_type("delivery")
    tools.set_delivery_location(area="النرجس")
    assert_refused(tools, tools.set_delivery_location(area="الدمام"), 2)
    assert tools.state.delivery_location.area_id == "narjis"  # old location kept


def test_bad_or_unknown_short_code_refused(tools):
    tools.set_service_type("delivery")
    assert "not a short code" in tools.set_delivery_location(short_code="RNA2931")["error"]
    assert "not found" in tools.set_delivery_location(short_code="ABCD1234")["error"]
    assert tools.state.version == 1


def test_location_needs_delivery_and_exactly_one_input(tools):
    assert_refused(tools, tools.set_delivery_location(area="النرجس"), 0)
    tools.set_service_type("delivery")
    assert_refused(tools, tools.set_delivery_location(), 1)
    assert_refused(tools, tools.set_delivery_location(area="النرجس", short_code="RNAB2931"), 1)


# --- set_pickup_branch and set_customer_name ---------------------------------------

def test_pickup_branch(tools):
    tools.set_service_type("pickup")
    result = tools.set_pickup_branch("ruh_narjis")
    assert result["ok"]
    assert (result["summary"]["branch"], result["summary"]["eta_min"]) == ("ruh_narjis", 15)


def test_unknown_branch_lists_choices(tools):
    tools.set_service_type("pickup")
    result = tools.set_pickup_branch("ruh_dammam")
    assert_refused(tools, result, 1)
    assert "ruh_olaya (فرع العليا)" in result["error"]


def test_pickup_branch_needs_pickup(tools):
    tools.set_service_type("delivery")
    assert_refused(tools, tools.set_pickup_branch("ruh_narjis"), 1)


def test_customer_name(tools):
    assert tools.set_customer_name("  زهراء ")["ok"]
    assert tools.state.customer_name == "زهراء"
    assert_refused(tools, tools.set_customer_name("   "), 1)
    assert_refused(tools, tools.set_customer_name("ا" * 41), 1)


# --- search_menu and get_item_details --------------------------------------------------

def test_search_finds_both_shawarmas(tools):
    ids = [m["item_id"] for m in tools.search_menu("شاورما")["data"]["matches"]]
    assert "sandwiches_07" in ids and "pizza_flatbread_07" in ids


def test_search_spelling_and_article(tools):
    matches = tools.search_menu("الكنافه")["data"]["matches"]
    assert matches[0]["item_id"] == "desserts_01"


def test_search_english_and_best_match_first(tools):
    matches = tools.search_menu("chicken shawarma")["data"]["matches"]
    assert matches[0]["item_id"] == "sandwiches_07"
    assert len(matches) <= 5


def test_search_shows_availability_at_branch(tools):
    assert tools.search_menu("شكشوكة")["data"]["matches"][0]["available"] is None  # no branch yet
    tools.set_service_type("pickup")
    tools.set_pickup_branch("ruh_olaya")
    match = tools.search_menu("شكشوكة")["data"]["matches"][0]
    assert match["item_id"] == "breakfast_01" and match["available"] is False


def test_search_no_match_and_empty_query(tools):
    result = tools.search_menu("zzzz")
    assert result["ok"] and result["data"]["matches"] == []
    assert tools.search_menu("  ")["ok"] is False
    assert tools.search_menu("٢")["ok"] is False  # only a number, no dish


def test_search_does_not_change_state(tools):
    tools.search_menu("شاورما")
    tools.get_item_details("breakfast_01")
    assert tools.state.version == 0


def test_item_details(tools):
    item = tools.get_item_details("breakfast_01")["data"]["item"]
    assert [g["group_id"] for g in item["option_groups"]] == ["portion", "bread", "extras"]
    portion = item["option_groups"][0]
    assert (portion["required"], portion["min"], portion["max"]) == (True, 1, 1)
    assert {"option_id": "large", "name_ar": "كبير", "name_en": "Large",
            "price_delta": 8} in portion["options"]


def test_item_details_unknown_id(tools):
    assert tools.get_item_details("breakfast_99")["ok"] is False


# --- closed orders ------------------------------------------------------------------

@pytest.mark.parametrize("status", ["confirmed", "cancelled"])
def test_change_tools_refuse_when_closed(tools, status):
    tools.set_service_type("delivery")
    tools.state.status = status  # confirm/cancel tools come in part 2
    for result in (
        tools.set_service_type("pickup"),
        tools.set_delivery_location(area="النرجس"),
        tools.set_pickup_branch("ruh_narjis"),
        tools.set_customer_name("زهراء"),
    ):
        assert_refused(tools, result, 1)
        assert status in result["error"]
    assert tools.search_menu("شاورما")["ok"]  # read-only tools still work
