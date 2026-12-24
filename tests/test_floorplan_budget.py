"""The running total the analog half never had, and what it currently says.

Four blocks are drawn and each checked that it fits before writing itself --
against the *whole* strip, which is why four passing checks sum to 119% of it.
This file is the check none of them could be: one total, against one box.

**It pins the overrun rather than demanding it close.** 1.190 is where the half
stands today, and a gate asserting 1.0 would be red on arrival and would hold
every other branch hostage to a floorplan decision nobody has made yet. So the
figure is recorded the way `threshold_baseline.txt` records an expensive
measurement: asserted as what it is, with a bound that fails if it gets worse.
Closing it is then a deliberate edit that makes this test fail and get updated,
which is the behaviour wanted -- the number moving silently is not.
"""

from __future__ import annotations

import sys

import pytest

sys.path[:0] = ["tech", "reference"]

import floorplan  # noqa: E402
import template  # noqa: E402

#: Where the half stands at the declared split, and the direction that is
#: allowed to move.
#:
#: **1.190 sat here first and was too low, in two ways at once.** It read the
#: phase generator at 159.74 x 16.43 -- the generator's own reported extent,
#: which leaves out the outermost ring allowance and understates that block by
#: 1,096 um2, 42% of what it prints -- and it omitted the top switch entirely,
#: which is drawn, is 39.1 um2, and had no row. Both are now read as the
#: written GDS's bounding box, which is the only figure a floorplan question
#: can use.
UTILISATION = 1.225


def test_the_analog_half_does_not_hold_the_blocks_already_drawn():
    """The statement the per-block checks could not make.

    Not a prediction and not a budget: the sum of four measured bounding boxes
    against one measured strip. It is above one, which is the finding.
    """
    assert floorplan.utilisation() == pytest.approx(UTILISATION, abs=0.001), (
        f"the analog half is at {floorplan.utilisation():.3f} of its strip against a "
        f"recorded {UTILISATION:.3f}. If a block shrank, update this and say which; "
        "if one grew, it grew without anything noticing, which is the whole reason "
        "this file exists"
    )
    assert floorplan.utilisation() > 1.0, (
        "the drawn blocks now fit the strip -- delete this assertion and the finding "
        "it belongs to rather than leaving a gate that reads as a problem"
    )


def test_the_overrun_is_not_allowed_to_grow():
    """A bound in the direction that matters, since the floor is the finding.

    The DAC switch block is not in this total and is estimated at 10,699 to
    16,718 um2, so the half is already committed to going further over before
    any decision is taken. What this guards is the *drawn* total creeping while
    attention is on the decision.
    """
    assert floorplan.utilisation() < UTILISATION + 0.05, (
        f"the drawn blocks have grown to {floorplan.utilisation():.3f} of the strip"
    )


def test_no_block_is_carrying_an_unallocated_budget_as_though_it_were_allocated():
    """The control on this file's own honesty.

    `Block.budget` is `None` everywhere on purpose -- allocations wait on the
    floor measurements. The failure this prevents is a budget appearing for one
    block and the arithmetic below then reading as though the half were
    budgeted. When allocations land, this test is what has to be rewritten,
    deliberately, with every block given a row at once.
    """
    allocated = [b.name for b in floorplan.BLOCKS if b.budget is not None]
    assert not allocated, (
        f"{allocated} carry a budget while the rest do not. Allocate all of them or "
        "none: a partly budgeted floorplan reports the part that was easy"
    )


def test_every_drawn_footprint_names_what_produced_it():
    """A footprint with no command behind it is prose.

    This project has now withdrawn three figures that lived only in a document
    -- 4,095 fingers, 4,498 um2 and a 0.780 um construction floor. The cheap
    guard is that each row says which command prints it, so the next reader can
    re-measure instead of believing.
    """
    for b in floorplan.BLOCKS:
        assert b.source, f"{b.name} states no source"
        if b.drawn is not None:
            assert ".gds" in b.source, (
                f"{b.name}'s source is {b.source!r}, which does not name a written GDS. "
                "A generator's reported extent is not the block: the phase generator's "
                "own `block` line understates it by 42%, which is how this ledger's "
                "first total came out 1.190 instead of 1.225"
            )


def test_the_dac_switches_are_absent_from_the_total_rather_than_zero():
    """Absent and zero are the same number and very different claims."""
    dac = next(b for b in floorplan.BLOCKS if b.name == "dac_switches")
    assert dac.drawn is None and dac.area is None
    assert dac not in floorplan.drawn()
    assert len(floorplan.drawn()) == len(floorplan.BLOCKS) - 1


def test_the_split_is_the_lever_it_is_claimed_to_be():
    """What the digital half's reserve is worth, in analog area.

    It closed at 80 um against a declared 130, so this is the arithmetic that
    turns that reserve into strip. Asserted because the figure is quoted when
    the split is discussed and would otherwise be another number in prose.
    """
    assert floorplan.strip_area_at(template.DIGITAL_HEIGHT) == pytest.approx(
        floorplan.strip_area()
    ), "the hypothetical and the declared split disagree at the declared value"

    at_130 = floorplan.strip_area_at(130.0)
    at_110 = floorplan.strip_area_at(110.0)
    at_80 = floorplan.strip_area_at(80.0)
    assert at_110 - at_130 == pytest.approx(6697.6, abs=1.0), "20 um is about 6,700 um2"
    assert at_80 > floorplan.drawn_area() > at_130, (
        "the drawn blocks no longer sit between the declared strip and the one the "
        "digital half's full reserve would give, which is the fact that makes the "
        "split a live question rather than a settled one"
    )

    with pytest.raises(ValueError):
        floorplan.strip_area_at(0.0)
