"""A guard ring may enclose two stacked rows, and only two stacked rows.

The saving is real -- every row otherwise pays `2 * ring_allowance` =
3.380 um of its own -- and the rule it must not break is that one ring is
one implant, and for pfets one well. So the test that matters is not that
grouping saves height but that it refuses the groups that would be a short
rather than a ring.
"""

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / p) for p in ("tech", "layout")]

import device_strap  # noqa: E402
import input_switch_guard as guard  # noqa: E402


def test_stacked_same_flavour_rows_pair_and_the_rest_stand_alone():
    """The DAC's own eight rows, by the y the placer gives them."""
    baseline = {
        "n0": 0.000,
        "n1": 5.180,
        "p0": 10.360,
        "p1": 17.380,
        "nl0": 24.400,
        "pl0": 34.330,
        "nl1": 44.350,
        "pl1": 55.200,
    }
    groups = guard.pair_rows(sorted(baseline), baseline)
    assert groups == [("n0", "n1"), ("p0", "p1"), ("nl0",), ("pl0",), ("nl1",), ("pl1",)], (
        "n0+n1 and p0+p1 are adjacent and same-flavour; the logic rows interleave"
    )
    assert sum(len(g) for g in groups) == len(baseline), "every row is ringed once"


def test_rows_that_interleave_by_flavour_cannot_pair():
    """The control: pairing is the stack's doing, not the namer's.

    `nl0` and `nl1` are both nfet rows and could share a ring if they were
    adjacent. They are not -- a pfet row sits between them -- so a ring
    around the two would enclose that pfet row's devices in p-implant. The
    grouping has to see the geometry and not the names.
    """
    baseline = {"nl0": 0.0, "pl0": 10.0, "nl1": 20.0}
    assert guard.pair_rows(sorted(baseline), baseline) == [("nl0",), ("pl0",), ("nl1",)]

    # and when the same three are restacked so the nfets touch, they pair
    restacked = {"nl0": 0.0, "nl1": 10.0, "pl0": 20.0}
    assert guard.pair_rows(sorted(restacked), restacked) == [("nl0", "nl1"), ("pl0",)]


def test_a_group_of_two_flavours_is_refused_rather_than_drawn():
    """One ring is one implant, so a mixed group is a short and not a ring.

    `add_rings` cannot check this against geometry -- it is handed the
    groups -- so it checks the flavours, and this is the mutation that
    proves the check is live.
    """
    # both rows must be present, or the partition check fires first and the
    # flavour check is never reached -- which is how this test failed when it
    # was first written, and is why the arrangement names both.
    arranged = {"a": ("n0", 0.0), "b": ("p0", 0.0)}
    with pytest.raises(ValueError, match="mixes flavours"):
        guard.add_rings(None, arranged, {}, {}, groups=[("n0", "p0")])


def test_groups_that_do_not_partition_the_rows_are_refused():
    """A row left out of every group is a row with no substrate tie.

    Silent, because nothing downstream asks whether a row was ringed -- it
    reads `rung[row]` and would raise a KeyError far from the cause, or
    worse find the row under someone else's ring.
    """
    with pytest.raises(ValueError, match="do not partition"):
        guard.add_rings(None, {"d": ("n0", 0.0)}, {}, {}, groups=[("n1",)])
    # and a row named twice is refused as well, which would put one row's
    # devices inside two rings
    arranged = {"a": ("n0", 0.0), "b": ("n1", 0.0)}
    with pytest.raises(ValueError, match="do not partition"):
        guard.add_rings(None, arranged, {}, {}, groups=[("n0", "n0")])


def test_what_a_pair_saves_is_the_allowance_less_the_gap_the_rails_need():
    """The arithmetic the decision rests on, against the rules it reads.

    **The first version of this test asserted 3.380 and 4.630**, taking the
    inner gap to be the implant spacing. It is not. Each device's metal2
    rails run *outside* it -- `device_strap.outside_reach()` is 0.46 um a
    side -- so two stacked rows are held apart rail to rail, 2 x 0.46 plus
    metal2's own 0.14, which is 1.060 and not 0.380. The saving is the
    allowance a pair stops paying twice **less** that gap, so it is 2.700
    and 3.950, and the two safe pairs on this block are worth 6.650 um
    rather than 8.010.

    Asserted from the modules rather than as literals, so a rail that grows
    moves this with it. The literals are here only as the figures the
    floorplan quotes, which is the pair of numbers that went wrong.
    """
    inner = 2 * device_strap.outside_reach() + device_strap.RAIL_GAP
    assert inner == pytest.approx(1.060, abs=0.001), (
        "the gap between two rows inside one ring is set by their rails, not "
        "by the implant -- which is the error this test was written with"
    )
    assert inner > guard.IMPLANT_SPACING["n"], (
        "if the implant ever became the binding term this test is measuring "
        "the wrong rule and the saving is larger than it says"
    )

    for row, expected in (("n0", 2.700), ("p0", 3.950)):
        allowance, gap = guard.ring_allowance(row), guard.row_gap(row)
        separate = 2 * allowance + gap + 2 * allowance
        shared = 2 * allowance + inner
        assert separate - shared == pytest.approx(expected, abs=0.001)

    # the pfet pair saves more because `nwell.2a` makes its row gap 1.630
    assert guard.row_gap("p0") > guard.row_gap("n0")


def test_the_two_pairs_this_block_can_share_are_worth_the_floorplan_figure():
    """What the floorplan is allowed to quote, in one place.

    Only `n0+n1` and `p0+p1` are adjacent same-flavour rows in this block's
    stack, and only those two are taken: the logic rows alternate, so
    pairing them needs a reorder, and that is where latch-up margin is
    thinnest -- about 2.2x against Magic's 15 um `LU.2` reach, against 5.6x
    and 4.6x for the switch pairs.
    """
    inner = 2 * device_strap.outside_reach() + device_strap.RAIL_GAP
    total = 0.0
    for row in ("n0", "p0"):
        allowance = guard.ring_allowance(row)
        total += (2 * allowance + guard.row_gap(row) + 2 * allowance) - (2 * allowance + inner)
    assert total == pytest.approx(6.650, abs=0.001)
