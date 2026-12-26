"""Where the twenty-five port labels go, and that each is on its own metal.

The order is `add_ports`' business and is held by the netlist it walks; what
`port_places` owes it is a place for every terminal, no place that is not
one, and a point that is *inside* the shape it names rather than at the end
of it. That last is the pin deck's own defect -- the only one of the five
decks that sees a pin hanging off its metal (M7), and one this block had
never put a question to, because until the labels were drawn it had no pins
at all and pincheck was passing on nothing.

Arithmetic only. The lanes are numbers here, which is what they are to this
function: `join_in_channels` reports the span it drew and the ladder's
routers report the columns they stood risers in.
"""

from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / part) for part in ("tech", "reference", "model", "layout")]

import dac_switch_route as route  # noqa: E402
import input_switch_route as wire  # noqa: E402
import sky130  # noqa: E402

TERMINALS = ["vref", "phi_conv", "vdd", "vss", "b0", "b1"]

#: The ladder's own routers: `{net: [riser column]}`, and a lane height each.
RUNS = {"b0": [10.0, 40.0], "b1": [12.0, 36.0]}
BULK = {"vdd": [60.0, 80.0], "vss": [58.0, 72.0]}
LANES = {"b0": 1.0, "b1": 2.0, "vdd": 3.0, "vss": 4.0}

#: `join_in_channels`' `{(net, channel): (lane_y, landings, x_low, x_high)}`.
#: `phi_conv` is given two channels on purpose, which is what a net spread
#: over distant bands gets.
JOINED = {
    ("phi_conv", 5): (20.0, 4, 100.0, 180.0),
    ("phi_conv", 3): (12.0, 2, 200.0, 260.0),
    ("gate_p1", 4): (16.0, 3, 50.0, 90.0),
}

#: `tie_ladder_sources`' output: `{net: {"spine_x": x, "rows": {row: (x, reach, y)}}}`.
SPINES = {
    "vref": {"spine_x": -2.5, "rows": {"p1": (-2.5, 90.0, 18.0), "p0": (-2.5, 90.0, 11.0)}},
    "vss": {"spine_x": -3.0, "rows": {"n0": (-3.0, 90.0, 1.5)}},
}


def places(terminals=TERMINALS) -> dict:
    return route.port_places(terminals, LANES, (RUNS, BULK), JOINED, SPINES)


def test_every_declared_terminal_gets_a_place_and_nothing_else_does():
    got = places()
    assert sorted(got) == sorted(TERMINALS)
    # `gate_p1` has a lane of its own and is an internal node, not a pin:
    # labelling one publishes an interface the netlist does not declare, and
    # `add_ports` would refuse the whole run for it.
    assert "gate_p1" not in got


def test_a_terminal_with_no_metal_anywhere_is_named_rather_than_dropped():
    with pytest.raises(ValueError, match="no metal to be labelled on"):
        places(TERMINALS + ["bd"])


def test_a_net_with_two_lanes_is_labelled_in_the_lowest_channel():
    """Chosen, not taken from whichever the mapping yields first."""
    x, y, _pin, _label = places()["phi_conv"]
    assert y == JOINED[("phi_conv", 3)][0]
    assert x == pytest.approx((200.0 + 260.0) / 2)


def test_the_rail_that_has_a_lane_is_labelled_on_it_and_not_on_its_spine():
    """`vss` is a source spine *and* a rail with a lane; the lane wins.

    Which matters because the spine is metal2 and the lane is metal4, so the
    two answers differ in layer as well as in place, and only one of them is
    the layer every other port of this block is on.
    """
    got = places()
    assert got["vss"] == (min(BULK["vss"]), LANES["vss"], *_met4())
    # `vref` has no lane at all -- the pfet switches' source goes nowhere but
    # its own spine -- so it is the one port labelled on metal2.
    assert got["vref"] == (-2.5, 11.0, sky130.METAL2_PIN_GDS, sky130.METAL2_LABEL_GDS)


def _met4():
    return (sky130.METAL4_PIN_GDS, sky130.METAL4_LABEL_GDS)


def test_the_spine_point_is_taken_from_a_row_and_not_from_the_dict_s_order():
    """`p0` and `p1` are inserted out of order above; `p0` is what comes back."""
    assert places()["vref"][1] == SPINES["vref"]["rows"]["p0"][2]


def test_every_point_has_half_a_pin_of_its_own_metal_all_round():
    half = wire.PIN_SIDE / 2
    got = places()
    for net, (x, y, pin, _label) in sorted(got.items()):
        if pin == sky130.METAL2_PIN_GDS:
            # The spine: one bar wide along its whole length, and the point
            # is on a row's bar, which runs from the spine out to the rail.
            assert wire.BAR_WIDTH / 2 >= half
            continue
        if net in LANES:
            # A riser column, which `grown_span` leaves half a lane width
            # inside the lane it draws around the outermost columns.
            assert y == LANES[net]
            assert wire.BUS_WIDTH / 2 >= half
            assert x >= min(RUNS.get(net, BULK.get(net, [])))
            continue
        channel = min(key[1] for key in JOINED if key[0] == net)
        _lane_y, _landings, x_low, x_high = JOINED[(net, channel)]
        assert x_low + half <= x <= x_high - half
        assert wire.BUS_WIDTH / 2 >= half


def test_a_lane_shorter_than_the_pin_is_refused_rather_than_labelled_off_it():
    """The pin deck's defect, caught in arithmetic before it is drawn."""
    stub = dict(JOINED)
    stub[("phi_conv", 3)] = (12.0, 1, 200.0, 200.0 + wire.PIN_SIDE / 2)
    with pytest.raises(ValueError, match="no point on it is inside it"):
        route.port_places(TERMINALS, LANES, (RUNS, BULK), stub, SPINES)
