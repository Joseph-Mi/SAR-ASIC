"""Why this block is not routed the way the input switches are.

The decision is a measurement, so it is asserted rather than described:
the scheme that works there overflows here, and these tests fail if
that stops being true in either direction.
"""

from __future__ import annotations

import analog
import devices as device_models
import phase_gen_place
import phase_gen_route


def body() -> list:
    return [
        line
        for line in analog.generator_devices(
            scheme=analog.NonOverlap(devices=device_models.Sky130("tt"))
        )
        if line.strip()
    ]


def order() -> list:
    lines = body()
    chosen, _ = phase_gen_place.annealed_order(lines, phase_gen_place.finger_widths(lines))
    return chosen


#: Columns the placed block has at the metal3 riser pitch: 63.05 um of
#: width at 0.680 um. Stated here rather than imported because the point
#: is to notice when the block outgrows it, and a figure that moves with
#: the block cannot do that.
COLUMNS_AVAILABLE = 92


def test_a_riser_for_every_terminal_does_not_fit() -> None:
    """The control, and the reason this module is not a copy.

    The input switches give every terminal a riser of its own. Ported
    here unexamined it would overflow the block by 22% -- and it would
    not overflow *obviously*: a column assignment that cannot place its
    last risers raises, so the failure would arrive as an exception
    halfway through writing a router, not as a design decision.

    Kept as a failing scheme beside the working ones because a number
    out of a feasibility check means nothing without one that does not
    fit.
    """
    demand = phase_gen_route.riser_demand(body())
    assert demand["per_terminal"] > COLUMNS_AVAILABLE, (
        f"{demand['per_terminal']} terminals now fit in {COLUMNS_AVAILABLE} "
        "columns -- the reason this block routes differently has gone away, "
        "and the simpler scheme should be reconsidered"
    )
    assert demand["per_net_and_gate"] <= COLUMNS_AVAILABLE
    assert demand["per_net"] <= COLUMNS_AVAILABLE
    assert demand["per_terminal"] > demand["per_net_and_gate"] > demand["per_net"]


def test_the_classification_is_a_partition() -> None:
    """Every net is routed exactly one way.

    A net in neither list is a net nobody draws, and a net in both is
    one drawn twice -- the first is an open circuit and the second is
    two shapes of one signal that may not touch.
    """
    lines = body()
    ports = set(analog.generator_terminals()) - phase_gen_place.RAILS
    split = phase_gen_route.classify(lines, order(), ports)
    every = set(phase_gen_place.nets(lines))
    assert set(split["local"]) | set(split["global"]) == every
    assert not set(split["local"]) & set(split["global"])


def test_a_local_net_really_is_local() -> None:
    """Nothing is joined in place that does not reach its neighbour."""
    lines = body()
    reaches = phase_gen_route.spread(lines, order())
    ports = set(analog.generator_terminals()) - phase_gen_place.RAILS
    split = phase_gen_route.classify(lines, order(), ports)
    far = {
        net: reaches[net] for net in split["local"] if reaches[net] > phase_gen_route.LOCAL_REACH
    }
    assert not far, f"nets to be joined in place that span more: {far}"


def test_a_port_gets_a_lane_however_short_it_is() -> None:
    """A terminal is global because it must reach a port, not because
    it is far.

    **This rule is inert today and the test says so rather than
    pretending otherwise.** The closest port spans two gate columns and
    `LOCAL_REACH` is one, so the reach test alone would already make
    every port global -- the first version of this test asserted that
    some port was short enough to need the rule, and that assertion was
    false. A rule nothing exercises is a rule nobody knows is broken.

    So it is exercised deliberately, at a reach wide enough to swallow
    the whole block: everything becomes local **except** exactly the
    five signal ports. That is the rule doing its work, visible, and it
    fails if the rule is ever dropped -- which matters because a port
    joined in place has nowhere to be labelled, and that extracts as a
    correct circuit which cannot be instantiated.
    """
    lines = body()
    ports = set(analog.generator_terminals()) - phase_gen_place.RAILS
    reaches = phase_gen_route.spread(lines, order())

    assert ports <= set(phase_gen_route.classify(lines, order(), ports)["global"])
    assert min(reaches[port] for port in ports) > phase_gen_route.LOCAL_REACH, (
        "a port is now short enough for the reach test to call it local, so "
        "the port rule has stopped being inert -- which is fine, but this "
        "test's reasoning above is then stale"
    )

    swallowed = phase_gen_route.classify(lines, order(), ports, reach=len(order()) + 1)
    assert set(swallowed["global"]) == ports, (
        f"at a reach that swallows the block, {sorted(swallowed['global'])} "
        f"stay global where only the ports {sorted(ports)} should -- the "
        "port rule is not what is keeping them there"
    )
    assert swallowed["local"], "nothing went local, so the reach was not widened"
