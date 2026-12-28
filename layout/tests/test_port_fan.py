"""A port has to be somewhere a router's landing fits, not merely apart."""

from __future__ import annotations

import pytest

import comparator_route
import port_fan
import sky130

HALF = 0.165
LANDING = port_fan.landing(sky130.METAL4_MIN_AREA)
CLEAR = LANDING / 2 + sky130.METAL4_SPACING
#: Two short lanes under a long one that covers where the upper of them is.
SPANS = {"a": (2.0, 2.7), "b": (59.0, 60.0), "c": (19.0, 115.0)}
PREFERRED = {"a": 2.25, "b": 59.5, "c": 19.15}
BOUNDS = (0.25, 130.0)


def extended(net, at):
    return port_fan.reach(SPANS[net], at[net], HALF) if net in at else SPANS[net]


def assert_clear_of_neighbours(at):
    order = list(SPANS)
    for below, above in zip(order, order[1:], strict=False):
        for net, other in ((below, above), (above, below)):
            lo, hi = extended(other, at)
            assert at[net] <= lo - CLEAR + 1e-6 or at[net] >= hi + CLEAR - 1e-6, (net, other)


def test_a_landing_is_wider_than_the_lane_it_lands_on():
    """Which is why a stack at minimum spacing cannot be landed on at all."""
    assert LANDING**2 >= sky130.METAL4_MIN_AREA
    assert LANDING > 2 * HALF


def test_every_port_ends_up_clear_of_the_lanes_beside_it():
    at = port_fan.fan(SPANS, PREFERRED, BOUNDS, HALF, CLEAR)
    assert_clear_of_neighbours(at)
    assert at["a"] == pytest.approx(2.25), "a port with room does not move"
    assert at["b"] != pytest.approx(59.5), "the lane above covered this one"


def test_the_positions_it_was_given_do_not_already_pass():
    """The control: without moving anything the check must report a failure."""
    with pytest.raises(AssertionError):
        assert_clear_of_neighbours(PREFERRED)


def test_a_blocked_range_is_respected():
    free = port_fan.fan(SPANS, PREFERRED, BOUNDS, HALF, CLEAR)
    shut = {"b": [(free["b"] - 1.0, free["b"] + 1.0)]}
    at = port_fan.fan(SPANS, PREFERRED, BOUNDS, HALF, CLEAR, shut)
    assert not shut["b"][0][0] + 1e-6 < at["b"] < shut["b"][0][1] - 1e-6
    assert_clear_of_neighbours(at)


def test_it_refuses_rather_than_answering_at_a_bound():
    with pytest.raises(ValueError, match="no port position"):
        port_fan.fan(
            {"a": (0.0, 10.0), "b": (0.0, 10.0)}, {"a": 5.0, "b": 5.0}, (1, 9), HALF, CLEAR
        )


@pytest.mark.parametrize("ports", [(True, True), (True, False), (False, True)])
def test_a_port_trunk_leaves_room_for_the_landing(ports):
    step = comparator_route.trunk_step(*ports)
    reach = sum(
        comparator_route.PORT_LANDING / 2 if p else comparator_route.TRUNK_WIDTH / 2 for p in ports
    )
    assert step - reach >= sky130.METAL3_SPACING - 1e-9
    assert comparator_route.TRUNK_PITCH - reach < sky130.METAL3_SPACING
