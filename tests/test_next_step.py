"""Tests for restaurant/next_step.py (no AI). One test per rule, in rule order."""
import pytest

from restaurant.menu import load_menu
from restaurant.next_step import next_step
from restaurant.state import CartLine, DeliveryLocation, OrderState, calculate
from restaurant.zones import load_zones

SHAKSHUKA_FULL = {"portion": ["large"], "bread": ["brown"], "extras": ["cheese", "honey"]}  # 39


@pytest.fixture(scope="module")
def menu():
    return load_menu()


@pytest.fixture(scope="module")
def zd():
    return load_zones()


def ready_delivery(**fields):
    """A delivery order that is complete except for read-back and confirmation."""
    values = dict(intent="order", service_type="delivery",
                  delivery_location=DeliveryLocation("narjis", "area"),
                  lines=[CartLine(1, "breakfast_01", 1, SHAKSHUKA_FULL)], ordering_done=True,
                  version=3)
    values.update(fields)
    return OrderState(**values)


def step(state, menu, zd):
    return next_step(state, calculate(state, menu, zd))


def test_handoff_wins_over_everything(menu, zd):
    assert step(ready_delivery(handoff_requested=True, intent="complaint"), menu, zd) == "hand_off"


def test_complaint_sends_ticket_then_finishes(menu, zd):
    assert step(ready_delivery(intent="complaint"), menu, zd) == "send_complaint_whatsapp"
    sent = ready_delivery(intent="complaint", whatsapp_sent=["complaint_ticket"])
    assert step(sent, menu, zd) == "finish_complaint"


def test_cancelled_and_confirmed(menu, zd):
    assert step(ready_delivery(status="cancelled"), menu, zd) == "close_cancelled"
    confirmed = ready_delivery(status="confirmed", read_back_version=3, order_id="1234")
    assert step(confirmed, menu, zd) == "send_order_whatsapp"
    confirmed.whatsapp_sent.append("order_confirmed")
    assert step(confirmed, menu, zd) == "give_order_id_and_close"


def test_new_call_asks_what_they_need(menu, zd):
    assert step(OrderState(), menu, zd) == "ask_what_they_need"


def test_service_type_then_location_then_branch(menu, zd):
    assert step(OrderState(intent="order"), menu, zd) == "ask_delivery_or_pickup"
    assert step(OrderState(intent="order", service_type="delivery"), menu, zd) == "ask_location"
    assert step(OrderState(intent="order", service_type="pickup"), menu, zd) == "ask_pickup_branch"


def test_empty_cart(menu, zd):
    assert step(ready_delivery(lines=[]), menu, zd) == "help_them_order"


def test_problem_line(menu, zd):
    state = ready_delivery(delivery_location=DeliveryLocation("olaya", "area"))  # no Shakshuka there
    assert step(state, menu, zd) == "fix_problems"


def test_below_minimum_is_a_problem(menu, zd):
    cheap = CartLine(1, "breakfast_01", 1, {"portion": ["regular"], "bread": ["tamees"]})  # 22
    assert step(ready_delivery(lines=[cheap]), menu, zd) == "fix_problems"


def test_anything_else_before_read_back(menu, zd):
    assert step(ready_delivery(ordering_done=False), menu, zd) == "ask_anything_else"


def test_problems_before_anything_else(menu, zd):
    state = ready_delivery(ordering_done=False, delivery_location=DeliveryLocation("olaya", "area"))
    assert step(state, menu, zd) == "fix_problems"


def test_anything_else_before_pickup_name(menu, zd):
    state = ready_delivery(ordering_done=False, service_type="pickup", delivery_location=None,
                           pickup_branch="ruh_narjis")
    assert step(state, menu, zd) == "ask_anything_else"


def test_pickup_name_before_read_back(menu, zd):
    state = ready_delivery(service_type="pickup", delivery_location=None, pickup_branch="ruh_narjis")
    assert step(state, menu, zd) == "ask_pickup_name"
    state.customer_name = "زهراء"
    assert step(state, menu, zd) == "read_back_order"


def test_read_back_then_confirm(menu, zd):
    assert step(ready_delivery(), menu, zd) == "read_back_order"
    assert step(ready_delivery(read_back_version=3, status="read_back"), menu, zd) == "ask_confirmation"


def test_change_after_read_back_needs_new_read_back(menu, zd):
    # version moved on (4) since the read-back (3)
    assert step(ready_delivery(version=4, read_back_version=3), menu, zd) == "read_back_order"
