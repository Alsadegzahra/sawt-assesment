"""Tool tests (no AI): call tools directly, check results and state.

Part 1: service, location, customer name and menu tools.
"""
import pytest

from restaurant.clock import fixed_clock
from restaurant.menu import load_menu
from restaurant.tools import Tools
from restaurant.zones import load_zones

NOON = fixed_clock("12:00")  # all branches open, so tests don't depend on the real time


@pytest.fixture(scope="module")
def menu():
    return load_menu()


@pytest.fixture(scope="module")
def zd():
    return load_zones()


@pytest.fixture
def tools(menu, zd):
    return Tools(menu, zd, clock=NOON)  # a fresh call for every test; open hours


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


# ======================================================================================
# Part 2: cart and finishing tools
# ======================================================================================

SHAKSHUKA = "breakfast_01"
SHAKSHUKA_FULL = {"portion": ["large"], "bread": ["brown"], "extras": ["cheese", "honey"]}  # 39
SHAKSHUKA_SIMPLE = {"portion": ["regular"], "bread": ["tamees"]}  # 22


def ready_delivery(tools):
    """Delivery to Narjis with one 39 SAR Shakshuka: ready to read back."""
    tools.set_service_type("delivery")
    tools.set_delivery_location(area="النرجس")
    tools.add_item(SHAKSHUKA, 1, SHAKSHUKA_FULL)
    tools.finish_ordering()
    return tools


# --- add_item ---------------------------------------------------------------------------

def test_add_item_price_and_line_id(tools):
    tools.set_service_type("delivery")
    tools.set_delivery_location(area="النرجس")
    result = tools.add_item(SHAKSHUKA, 2, SHAKSHUKA_FULL, notes=" بدون ملح ")
    assert result["ok"]
    assert result["data"]["line_id"] == 1
    line = result["summary"]["lines"][0]
    assert (line["unit_price"], line["line_total"], line["notes"]) == (39, 78, "بدون ملح")
    assert result["summary"]["total"] == 78 + 10
    assert tools.state.version == 3


@pytest.mark.parametrize("quantity", [0, 21, -1, "2", 1.5, True])
def test_bad_quantity_refused(tools, quantity):
    assert_refused(tools, tools.add_item(SHAKSHUKA, quantity, SHAKSHUKA_SIMPLE), 0)
    assert tools.state.lines == []


def test_missing_required_option_refused(tools):
    result = tools.add_item(SHAKSHUKA, 1, {"portion": ["large"]})
    assert_refused(tools, result, 0)
    assert "'bread' is required" in result["error"]


def test_too_many_extras_refused(tools):
    options = {**SHAKSHUKA_SIMPLE, "extras": ["cheese", "honey", "cream", "eggs"]}
    result = tools.add_item(SHAKSHUKA, 1, options)
    assert_refused(tools, result, 0)
    assert "at most 3" in result["error"]


def test_unknown_item_and_bad_options_shape_refused(tools):
    assert_refused(tools, tools.add_item("breakfast_99", 1, {}), 0)
    assert_refused(tools, tools.add_item(SHAKSHUKA, 1, {"portion": "large"}), 0)


def test_unavailable_at_branch_refused(tools):
    tools.set_service_type("pickup")
    tools.set_pickup_branch("ruh_olaya")
    result = tools.add_item(SHAKSHUKA, 1, SHAKSHUKA_SIMPLE)
    assert_refused(tools, result, 2)
    assert "not available at ruh_olaya" in result["error"]


def test_add_before_branch_known_then_flagged_after_location(tools):
    assert tools.add_item(SHAKSHUKA, 1, SHAKSHUKA_FULL)["ok"]  # no branch yet: allowed
    tools.set_service_type("delivery")
    result = tools.set_delivery_location(area="العليا")
    assert result["summary"]["problems"] == ["line 1: شكشوكة is not available at ruh_olaya"]
    assert result["next_needed"] == "fix_problems"


def test_switch_narjis_to_olaya_flags_shakshuka(tools):
    ready_delivery(tools)
    result = tools.set_delivery_location(area="العليا")
    assert result["summary"]["lines"][0]["available"] is False
    assert result["next_needed"] == "fix_problems"
    assert tools.remove_item(1)["next_needed"] == "help_them_order"


def test_line_ids_are_never_reused(tools):
    tools.add_item(SHAKSHUKA, 1, SHAKSHUKA_SIMPLE)
    tools.add_item(SHAKSHUKA, 1, SHAKSHUKA_FULL)
    tools.remove_item(2)
    assert tools.add_item(SHAKSHUKA, 1, SHAKSHUKA_SIMPLE)["data"]["line_id"] == 3


# --- update_item and remove_item ----------------------------------------------------------

def test_update_quantity(tools):
    ready_delivery(tools)
    result = tools.update_item(1, quantity=3)
    assert result["ok"]
    assert result["summary"]["subtotal"] == 117
    assert tools.state.lines[0].options == SHAKSHUKA_FULL  # untouched
    assert tools.state.version == 4


def test_update_options_replaces_the_choice(tools):
    ready_delivery(tools)
    result = tools.update_item(1, options=SHAKSHUKA_SIMPLE)
    assert result["summary"]["lines"][0]["unit_price"] == 22


def test_update_with_bad_values_refused(tools):
    ready_delivery(tools)
    assert_refused(tools, tools.update_item(1, quantity=0), 3)
    assert_refused(tools, tools.update_item(1, options={"portion": ["large"]}), 3)
    assert_refused(tools, tools.update_item(9, quantity=2), 3)
    assert tools.state.lines[0].quantity == 1


def test_update_with_same_values_is_not_a_change(tools):
    ready_delivery(tools)
    assert tools.update_item(1, quantity=1)["ok"]
    assert tools.state.version == 3


def test_remove_item(tools):
    ready_delivery(tools)
    assert_refused(tools, tools.remove_item(9), 3)
    assert tools.remove_item(1)["ok"]
    assert tools.state.lines == []
    assert tools.state.version == 4


# --- finish_ordering ("anything else?") ------------------------------------------------------

def test_after_adding_a_dish_ask_anything_else(tools):
    tools.set_service_type("delivery")
    tools.set_delivery_location(area="النرجس")
    result = tools.add_item(SHAKSHUKA, 1, SHAKSHUKA_FULL)
    assert result["next_needed"] == "ask_anything_else"
    summary = tools.get_order_summary()  # e.g. "كم المجموع؟" mid-order: not a read-back
    assert summary["data"]["blockers"] == ["caller has not said they are done ordering"]
    assert tools.state.read_back_version is None


def test_finish_ordering_then_read_back(tools):
    ready_delivery(tools)
    assert tools.state.ordering_done
    assert tools.state.version == 3  # saying "that's all" is not a change to the order
    assert tools.finish_ordering()["next_needed"] == "read_back_order"


def test_finish_ordering_with_empty_cart_refused(tools):
    tools.set_service_type("delivery")
    result = tools.finish_ordering()
    assert result["ok"] is False and result["error"] == "cart is empty"
    assert tools.state.ordering_done is False


def test_change_after_read_back_reads_back_again(tools):
    ready_delivery(tools)
    tools.get_order_summary()
    result = tools.update_item(1, quantity=2)
    assert result["next_needed"] == "read_back_order"  # no new "anything else?"
    result = tools.remove_item(1)
    assert result["next_needed"] == "help_them_order"  # empty cart wins


def test_new_item_after_read_back_asks_anything_else_again(tools):
    ready_delivery(tools)
    tools.get_order_summary()
    result = tools.add_item(SHAKSHUKA, 1, SHAKSHUKA_SIMPLE)
    assert result["next_needed"] == "ask_anything_else"
    assert tools.confirm_order()["ok"] is False


def test_finish_ordering_refused_after_confirm(tools):
    ready_delivery(tools)
    tools.get_order_summary()
    tools.confirm_order()
    assert tools.finish_ordering()["ok"] is False


# --- get_order_summary --------------------------------------------------------------------

def test_summary_of_incomplete_order_is_not_a_read_back(tools):
    tools.set_service_type("delivery")
    result = tools.get_order_summary()
    assert result["data"]["ready_to_confirm"] is False
    assert result["data"]["blockers"] == ["delivery location missing", "cart is empty"]
    assert tools.state.read_back_version is None
    assert tools.state.status == "draft"


def test_summary_below_minimum_is_not_ready(tools):
    tools.set_service_type("delivery")
    tools.set_delivery_location(area="النرجس")
    tools.add_item(SHAKSHUKA, 1, SHAKSHUKA_SIMPLE)  # 22 < 30
    tools.finish_ordering()
    result = tools.get_order_summary()
    assert result["data"]["blockers"] == ["delivery minimum is 30 SAR, subtotal is 22 SAR"]
    assert tools.state.read_back_version is None


def test_summary_of_ready_order_saves_read_back(tools):
    ready_delivery(tools)
    result = tools.get_order_summary()
    assert result["data"] == {"ready_to_confirm": True, "blockers": []}
    assert tools.state.read_back_version == tools.state.version == 3
    assert tools.state.status == "read_back"
    assert result["next_needed"] == "ask_confirmation"
    assert tools.state.version == 3  # reading back is not a change


# --- confirm_order --------------------------------------------------------------------------

def test_confirm_without_read_back_refused(tools):
    ready_delivery(tools)
    result = tools.confirm_order()
    assert result["ok"] is False and "read it back" in result["error"]
    assert tools.state.order_id is None


def test_change_after_read_back_needs_new_read_back(tools):
    ready_delivery(tools)
    tools.get_order_summary()
    tools.update_item(1, quantity=2)  # caller changes their mind after hearing the total
    assert tools.state.status == "draft"
    assert tools.confirm_order()["ok"] is False
    tools.get_order_summary()
    assert tools.confirm_order()["ok"]


def test_confirm_twice_gives_same_order_id(tools):
    ready_delivery(tools)
    tools.get_order_summary()
    first = tools.confirm_order()
    second = tools.confirm_order()
    assert first["ok"] and second["ok"]
    assert first["data"]["order_id"] == second["data"]["order_id"]
    assert len(first["data"]["order_id"]) == 6
    assert second["data"]["already_confirmed"] is True
    assert first["next_needed"] == "give_order_id_and_close"


def test_confirmed_order_cannot_change(tools):
    ready_delivery(tools)
    tools.get_order_summary()
    tools.confirm_order()
    version = tools.state.version
    assert_refused(tools, tools.add_item(SHAKSHUKA, 1, SHAKSHUKA_SIMPLE), version)
    assert_refused(tools, tools.update_item(1, quantity=2), version)
    assert_refused(tools, tools.remove_item(1), version)
    assert_refused(tools, tools.cancel_order(), version)
    assert tools.state.status == "confirmed"


def test_pickup_needs_name_before_read_back_and_confirm(tools):
    tools.set_service_type("pickup")
    tools.set_pickup_branch("ruh_narjis")
    tools.add_item(SHAKSHUKA, 1, SHAKSHUKA_SIMPLE)  # 22: no minimum for pickup
    tools.finish_ordering()
    result = tools.get_order_summary()
    assert result["data"]["blockers"] == ["customer name missing (needed for pickup)"]
    assert result["next_needed"] == "ask_pickup_name"
    tools.set_customer_name("زهراء")
    result = tools.get_order_summary()
    assert result["data"]["ready_to_confirm"]
    assert result["summary"]["total"] == 22  # no fee
    assert tools.confirm_order()["ok"]


# --- cancel_order ----------------------------------------------------------------------------

def test_cancel_keeps_cart_and_blocks_everything(tools):
    ready_delivery(tools)
    result = tools.cancel_order()
    assert result["ok"]
    assert result["next_needed"] == "close_cancelled"
    assert len(tools.state.lines) == 1  # kept for the log
    assert_refused(tools, tools.add_item(SHAKSHUKA, 1, SHAKSHUKA_SIMPLE), 3)
    assert tools.confirm_order()["ok"] is False


# ======================================================================================
# Information tools and opening hours
# ======================================================================================

def test_branch_info_all_branches(tools):
    result = tools.get_branch_info()
    assert result["ok"]
    assert result["data"]["time_now"] == "12:00"
    branches = result["data"]["branches"]
    assert [b["branch"] for b in branches] == ["ruh_olaya", "ruh_narjis", "ruh_malqa", "jed_rawdah"]
    assert all(b["open_now"] for b in branches)
    assert branches[0]["hours"] == "06:00-01:00"


def test_branch_info_at_night(menu, zd):
    tools = Tools(menu, zd, clock=fixed_clock("01:30"))
    open_now = {b["branch"]: b["open_now"] for b in tools.get_branch_info()["data"]["branches"]}
    assert open_now == {"ruh_olaya": False, "ruh_narjis": False, "ruh_malqa": True, "jed_rawdah": True}


def test_branch_info_unknown_branch(tools):
    result = tools.get_branch_info("ruh_nowhere")
    assert result["ok"] is False and "ruh_olaya (فرع العليا)" in result["error"]


def test_info_never_changes_the_order(tools):
    tools.get_branch_info("ruh_olaya")
    tools.check_zone("الصحافه")
    assert tools.state.version == 0
    assert tools.state.service_type == "unknown" and tools.state.delivery_location is None
    assert tools.state.intent == "info"


def test_info_keeps_order_intent(tools):
    ready_delivery(tools)
    result = tools.check_zone("الملقا")
    assert tools.state.intent == "order"
    assert result["next_needed"] == "read_back_order"  # back to where they were


def test_check_zone_known_area(tools):
    data = tools.check_zone("حي النرجس")["data"]
    assert data == {"delivers": True, "area": data["area"], "branch": "ruh_narjis",
                    "branch_name_ar": "فرع النرجس", "branch_open_now": True,
                    "fee_sar": 10, "eta_min": 30, "min_order_sar": 30}


def test_check_zone_unknown_area_is_an_answer_not_an_error(tools):
    result = tools.check_zone("الدمام")
    assert result["ok"] and result["data"] == {"delivers": False, "area": "الدمام"}


def test_check_zone_empty(tools):
    assert tools.check_zone("  ")["ok"] is False


def test_closed_branch_blocks_confirm(menu, zd):
    tools = Tools(menu, zd, clock=fixed_clock("03:00"))
    tools.set_service_type("pickup")
    tools.set_pickup_branch("ruh_narjis")
    tools.set_customer_name("زهراء")
    tools.add_item(SHAKSHUKA, 1, SHAKSHUKA_SIMPLE)
    tools.finish_ordering()
    result = tools.get_order_summary()
    assert result["data"]["blockers"] == ["ruh_narjis is closed now (03:00); hours 06:00-01:00"]
    assert result["next_needed"] == "fix_problems"
    assert tools.confirm_order()["ok"] is False
