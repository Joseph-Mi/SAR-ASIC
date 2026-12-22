"""The array's net names, held to being one set of names and not two.

`sim/analog.py` netlists the array and `layout/` streams it, in layers that
cannot import each other. Before `plates` each named its own nets, and they
disagreed on the one net the array has that is not a branch: the schematic's
`top` against the layout's `TOP_PLATE`. That is a top-level port mismatch --
what LVS exists to catch -- and nothing in the repository caught it, because
every check compared a side against itself.

These tests are deliberately about the *names* and not about the geometry or
the netlist, so they fail in seconds on a machine with no tools at all. The
geometry is held to the golden permutation by `layout/tests/`, and the netlist
to the sheet by `sim/tests/test_cap_array.py`; neither can see this.
"""

from __future__ import annotations

import pytest

import plates
from interface import N_BITS


def test_the_upper_plate_is_the_first_terminal():
    """Port order is electrical: a SPICE instance wires by position."""
    assert plates.terminals()[0] == plates.TOP_PLATE


def test_every_branch_has_a_name_and_the_dummy_is_last():
    assert plates.terminals() == (
        [plates.TOP_PLATE]
        + [plates.branch_label(k) for k in range(N_BITS + 1)]
        + [plates.DUMMY_TIE]
    )
    assert plates.branch_label(N_BITS).endswith(plates.DUMMY_TAG)


def test_the_dummies_tie_is_a_rail_and_not_a_plate():
    """It carries no charge and is named for the net, so it must not collide
    with any plate's name -- a tie that answered to `branch_label` would be
    wired by weight and reach a live branch."""
    assert plates.DUMMY_TIE not in {plates.branch_label(k) for k in range(N_BITS + 1)} | {
        plates.TOP_PLATE
    }
    assert plates.terminals()[-1] == plates.DUMMY_TIE


def test_the_terminating_unit_is_not_branch_n_bits():
    """A tag rather than an index, so it cannot be read as a branch that does
    not exist -- the layout counts it one past the weighted branches."""
    assert plates.branch_label(N_BITS) not in {plates.branch_label(k) for k in range(N_BITS)}


def test_no_two_terminals_share_a_name():
    """Two nets with one name is a short that draws and netlists correctly."""
    names = plates.terminals()
    assert len(set(names)) == len(names)


@pytest.mark.parametrize("n_bits", [4, 8, 10, 12])
def test_the_boundary_is_one_wider_than_the_resolution(n_bits):
    """Every bit's branch, the terminating unit, the upper plate, the tie."""
    assert len(plates.terminals(n_bits)) == n_bits + 3


def test_the_layout_and_the_schematic_name_the_same_nets():
    """The check that did not exist, and the reason this module does.

    Imported here rather than asserted against literals, so that renaming a
    net in one place and not the other fails instead of needing this test
    updated to agree with the mistake. Skips where the layout's dependencies
    are absent, which is the bare CI runner.
    """
    analog = pytest.importorskip("analog")
    array_bottom = pytest.importorskip("array_bottom")
    array_gds = pytest.importorskip("array_gds")

    assert analog.array_terminals() == plates.terminals()
    assert array_gds.UPPER_NET_LABEL == plates.TOP_PLATE
    assert array_gds.UPPER_NET_LABEL == analog.array_terminals()[0]
    assert [array_bottom.branch_label(k, N_BITS) for k in range(N_BITS + 1)] == [
        plates.branch_label(k) for k in range(N_BITS + 1)
    ]


def test_the_schematic_counts_the_dummies_the_layout_draws():
    """The one number this module states that geometry decides.

    `TIED_DUMMY_UNITS` is the multiplier on the schematic's tie element, so it
    is what LVS compares a device count against: if the placement ever draws a
    different number of dummies, the schematic says 183 and the layout says
    something else, and the only symptom is a netgen property error. Imported
    and compared rather than asserted against a literal, for the reason the net
    names are.
    """
    array_place = pytest.importorskip("array_place")
    drawn = array_place.placement()
    assert sum(unit.slot is None for unit in drawn.units) == plates.TIED_DUMMY_UNITS


def test_the_tie_is_not_counted_among_the_electrical_units():
    """183 dummies and 1024 live units, and the total is the placement's.

    Guards the arithmetic the count above could satisfy while being wrong --
    a placement that drew fewer live units and more dummies would keep the
    dummy count right and the array broken.
    """
    array_place = pytest.importorskip("array_place")
    drawn = array_place.placement()
    live = sum(unit.slot is not None for unit in drawn.units)
    assert live == 2**N_BITS
    assert live + plates.TIED_DUMMY_UNITS == len(drawn.units)
