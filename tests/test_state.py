"""Tests for restaurant/state.py (no AI).

Tools don't exist yet, so these tests set state fields directly, the way a
tool will after validating its input.
"""
import pytest

from restaurant.clock import parse_hhmm
from restaurant.menu import load_menu
from restaurant.state import (
    CartLine, DeliveryLocation, OrderState, calculate, mark_changed, option_problems,
    unit_price,
)
from restaurant.zones import load_zones

SHAKSHUKA = "breakfast_01"
SHAKSHUKA_SIMPLE = {"portion": ["regular"], "bread": ["tamees"]}  # 22 SAR
SHAKSHUKA_FULL = {"portion": ["large"], "bread": ["brown"], "extras": ["cheese", "honey"]}


@pytest.fixture(scope="module")
def menu():
    return load_menu()


@pytest.fixture(scope="module")
def zd():
    return load_zones()


def delivery_to(area_id):
    return DeliveryLocation(area_id=area_id, source="area")


def state_with_shakshuka(options, quantity=1, **fields):
    return OrderState(lines=[CartLine(1, SHAKSHUKA, quantity, options)], next_line_id=2, **fields)


# --- prices --------------------------------------------------------------------

def test_price_example_39(menu):
    # 22 base + 8 large + 2 brown bread + 4 cheese + 3 honey
    assert unit_price(menu[SHAKSHUKA], SHAKSHUKA_FULL) == 39


def test_simple_shakshuka_is_base_price(menu):
    assert unit_price(menu[SHAKSHUKA], SHAKSHUKA_SIMPLE) == 22


def test_line_total_and_order_total(menu, zd):
    state = state_with_shakshuka(SHAKSHUKA_FULL, quantity=2,
                                 service_type="delivery", delivery_location=delivery_to("narjis"))
    view = calculate(state, menu, zd)
    assert view.lines[0].unit_price == 39
    assert view.lines[0].line_total == 78
    assert view.subtotal == 78
    assert view.delivery_fee == 10
    assert view.total == 88
    assert view.problems == []


# --- options -------------------------------------------------------------------

def test_valid_options_have_no_problems(menu):
    assert option_problems(menu[SHAKSHUKA], SHAKSHUKA_FULL) == []


def test_missing_required_option(menu):
    problems = option_problems(menu[SHAKSHUKA], {"portion": ["large"]})
    assert problems == ["'bread' is required: choose 1"]


def test_too_many_extras(menu):
    options = {**SHAKSHUKA_SIMPLE, "extras": ["cheese", "honey", "cream", "eggs"]}
    assert option_problems(menu[SHAKSHUKA], options) == ["'extras': at most 3 allowed, got 4"]


def test_two_choices_in_single_choice_group(menu):
    options = {"portion": ["regular", "large"], "bread": ["tamees"]}
    assert option_problems(menu[SHAKSHUKA], options) == ["'portion': at most 1 allowed, got 2"]


def test_unknown_group_option_and_duplicate(menu):
    item = menu[SHAKSHUKA]
    assert "has no option group 'sauce'" in option_problems(item, {**SHAKSHUKA_SIMPLE, "sauce": ["x"]})[0]
    assert option_problems(item, {"portion": ["huge"], "bread": ["tamees"]}) == [
        "'portion' has no option 'huge'"]
    assert option_problems(item, {**SHAKSHUKA_SIMPLE, "extras": ["cheese", "cheese"]}) == [
        "'extras': an option is chosen twice"]


# --- branch, fee and ETA are calculated fresh -----------------------------------

def test_location_change_recalculates_branch_fee_eta(menu, zd):
    state = state_with_shakshuka(SHAKSHUKA_FULL,
                                 service_type="delivery", delivery_location=delivery_to("narjis"))
    view = calculate(state, menu, zd)
    assert (view.branch, view.delivery_fee, view.eta_min) == ("ruh_narjis", 10, 30)

    state.delivery_location = delivery_to("sahafa")  # caller gives a new area
    view = calculate(state, menu, zd)
    assert (view.branch, view.delivery_fee, view.eta_min) == ("ruh_malqa", 12, 35)
    assert view.total == 39 + 12


def test_move_to_olaya_flags_shakshuka(menu, zd):
    state = state_with_shakshuka(SHAKSHUKA_FULL,
                                 service_type="delivery", delivery_location=delivery_to("narjis"))
    assert calculate(state, menu, zd).lines[0].available is True

    state.delivery_location = delivery_to("olaya")
    view = calculate(state, menu, zd)
    assert view.branch == "ruh_olaya"
    assert view.lines[0].available is False
    assert view.problems == ["line 1: شكشوكة is not available at ruh_olaya"]


def test_delivery_to_pickup_fee_zero_eta_prep(menu, zd):
    state = state_with_shakshuka(SHAKSHUKA_FULL,
                                 service_type="delivery", delivery_location=delivery_to("sahafa"))
    assert calculate(state, menu, zd).delivery_fee == 12

    state.service_type = "pickup"  # the tool will also clear delivery_location
    state.delivery_location = None
    state.pickup_branch = "ruh_malqa"
    view = calculate(state, menu, zd)
    assert (view.branch, view.delivery_fee, view.eta_min) == ("ruh_malqa", 0, 15)
    assert view.total == 39


def test_unknown_service_means_unknown_branch_fee_eta(menu, zd):
    view = calculate(state_with_shakshuka(SHAKSHUKA_FULL), menu, zd)
    assert (view.branch, view.delivery_fee, view.eta_min) == (None, None, None)
    assert view.lines[0].available is None  # not a problem yet: no branch to check against
    assert view.problems == []
    assert view.total == 39


def test_delivery_without_location_has_unknown_fee(menu, zd):
    state = state_with_shakshuka(SHAKSHUKA_FULL, service_type="delivery")
    view = calculate(state, menu, zd)
    assert (view.branch, view.delivery_fee, view.eta_min) == (None, None, None)


# --- minimum order (delivery only) ------------------------------------------------

def test_delivery_below_minimum_is_a_problem(menu, zd):
    state = state_with_shakshuka(SHAKSHUKA_SIMPLE,
                                 service_type="delivery", delivery_location=delivery_to("narjis"))
    assert calculate(state, menu, zd).problems == [
        "delivery minimum is 30 SAR, subtotal is 22 SAR"]


def test_pickup_has_no_minimum(menu, zd):
    state = state_with_shakshuka(SHAKSHUKA_SIMPLE, service_type="pickup", pickup_branch="ruh_narjis")
    assert calculate(state, menu, zd).problems == []


def test_empty_cart_is_not_a_minimum_problem(menu, zd):
    # An empty cart is next_needed's job ("help them order"), not a pricing problem.
    state = OrderState(service_type="delivery", delivery_location=delivery_to("narjis"))
    assert calculate(state, menu, zd).problems == []


# --- version ------------------------------------------------------------------------

def test_mark_changed_bumps_version_and_resets_status():
    state = OrderState(version=3, read_back_version=3, status="read_back")
    mark_changed(state)
    assert state.version == 4
    assert state.status == "draft"
    assert state.read_back_version == 3  # kept, so confirm can see it is out of date


# --- opening hours (with a time) ----------------------------------------------------------

def test_closed_branch_is_a_problem(menu, zd):
    state = state_with_shakshuka(SHAKSHUKA_SIMPLE, service_type="pickup", pickup_branch="ruh_olaya")
    view = calculate(state, menu, zd, now=parse_hhmm("03:00"))
    assert view.problems[-1] == "ruh_olaya is closed now (03:00); hours 06:00-01:00"


def test_open_branch_or_no_time_is_not_a_problem(menu, zd):
    state = state_with_shakshuka(SHAKSHUKA_SIMPLE, service_type="pickup", pickup_branch="ruh_narjis")
    assert calculate(state, menu, zd, now=parse_hhmm("12:00")).problems == []
    assert calculate(state, menu, zd).problems == []  # no time given: hours not checked
