"""Three blocks must stack, and their sum is what the strip has to hold.

**The floorplan's binding constraint is not any block's size.** It is that
`cap_array`, `dac_switches` and `phase_gen` are mutually too wide: no two of
them fit side by side in the strip, so all three stack, and the stack is
176.995 um against 160.760 of strip at the declared split.

This is worth a test of its own because every other statement of the problem
in this repository is local to one block -- the DAC is over *its band*, the
comparator costs 9.960 um of *its width*. Those are all consequences. The
band is *defined* as the strip less the other two blocks, so "the DAC is over
its band" and "the three do not stack" are the same fact stated from
different ends, and only the second says what could fix it.

What it rules out, and the reason an exhaustive placement search returns
INFEASIBLE at every digital height tried: the stack permits a digital half
of **48.765 um**, against a hardened floor of 61 and a declared 65. No
ordering, rotation or choice of which block goes where changes a sum.

Every figure here is at the **65 um** split and at the phase generator's
current drawn box. Two things moved under this file without it noticing:
`template.DIGITAL_HEIGHT` went 70 -> 65, which widens the strip by 5.000 um
and moves nothing on the stack's own side; and the forced-input mode took
the generator from 103.160 x 22.890 to 112.900 x 23.520, which moves both.
Each number below says the arithmetic it comes from, because a figure whose
derivation is not written down is a figure that goes stale in silence --
which is exactly what happened to the four in this file.
"""

from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
for part in ("tech", "reference", "model", "sim", "layout", "studies"):
    sys.path.insert(0, str(ROOT / part))

#: The three that cannot share a row, by name in the ledger.
STACKED = ("cap_array", "dac_switches", "phase_gen")


def _drawn() -> dict[str, tuple[float, float]]:
    import floorplan

    out = {}
    for block in floorplan.BLOCKS:
        if block.drawn is not None:
            out[block.name] = block.drawn
    return out


def test_the_phase_generator_now_fits_beside_the_array():
    """The premise, and it has been broken on purpose.

    This file was written to pin the constraint that **no two** of the array,
    the DAC switches and the phase generator fit side by side in the strip,
    so all three stack to 176.365 um against a 155.760 um strip and the
    arrangement is infeasible at every digital height. That was true, and it
    was the right thing to assert: it is what said the problem was the stack
    rather than any one block being too big.

    It is no longer true, because the phase generator was narrowed from
    162.560 um -- the whole point of doing so. It is 112.900 wide now, having
    been narrowed to 103.160 and then widened by 9.740 when the forced-input
    mode was built out of transistors, so it shares a row with the array at
    199.170 + 112.900 = 312.070 um against the strip's 334.880, leaving
    22.810. So the test flips: it asserted the stack was forced, and now
    asserts the pair that breaks it.

    The DAC's pairings still do not fit, and that is kept rather than
    dropped. The DAC is 281.565 um wide, so it takes a full-width band
    wherever it goes; the strip closing at all depends on exactly one pair
    fitting beside the array, not on the stack having dissolved.
    """
    import template

    width = template.analog_strip()[0]
    drawn = _drawn()

    together = drawn["cap_array"][0] + drawn["phase_gen"][0]
    assert together <= width, (
        f"the array and the phase generator are {together:.3f} um wide together "
        f"against a {width:.3f} um strip, so the pair that makes the strip close "
        "no longer fits and the stack is forced again"
    )
    # 334.880 - (199.170 + 112.900).
    assert width - together == pytest.approx(22.810, abs=0.05)

    # Every pair involving the DAC still fails, which is why it bands.
    for other in ("cap_array", "phase_gen"):
        with_dac = drawn["dac_switches"][0] + drawn[other][0]
        assert with_dac > width, (
            f"dac_switches and {other} are {with_dac:.3f} um together, inside the "
            f"{width:.3f} um strip -- the DAC no longer needs a full-width band, "
            "which changes the shape of the whole argument"
        )


def test_the_stack_does_not_fit_the_strip_at_any_committed_split():
    """Still true, and no longer binding, which is worth keeping separate.

    The stack is 93.640 + 59.835 + 23.520 = 176.995 against a 160.760 strip
    -- so if all three *had* to stack the half would still be infeasible.
    What changed is that they no longer have to: the phase generator fits
    beside the array now.

    Kept as the guard on that. If the phase generator ever widens past the
    column again, the pairwise test above fails and this one explains what it
    costs.
    """
    import template

    drawn = _drawn()
    stack = sum(drawn[name][1] for name in STACKED)
    # 93.640 + 59.835 + 23.520.
    assert stack == pytest.approx(176.995, abs=0.05)

    die_height = template.analog_strip()[1] + template.DIGITAL_HEIGHT
    for digital in (70.0, 65.0, 61.0):
        strip = die_height - digital
        assert stack > strip, (
            f"the stack is {stack:.3f} um and the strip {strip:.3f} at a {digital:.0f} um "
            f"digital half -- if this now fits, the floorplan closes and the finding "
            f"should be withdrawn rather than this test relaxed"
        )
    # By how much it overruns the strip at the split that is *declared*, which
    # is read rather than written: 176.995 - (225.760 - 65.000) = 16.235. It
    # was 20.605 against a hard-coded 70, and naming the height here is what
    # let that figure outlive the constant it was computed from.
    assert stack - (die_height - template.DIGITAL_HEIGHT) == pytest.approx(16.235, abs=0.05)


def test_the_digital_half_the_stack_would_permit():
    """The figure that says the stack cannot be paid for out of the digital
    half, which is where every other shortfall in this project has been
    paid from."""
    import template

    drawn = _drawn()
    stack = sum(drawn[name][1] for name in STACKED)
    die_height = template.analog_strip()[1] + template.DIGITAL_HEIGHT
    permits = die_height - stack
    # 225.760 - 176.995. The die does not move with the split, so this figure
    # is the stack's alone: it went 49.395 -> 48.765 when the forced-input
    # mode added 0.630 um to the phase generator's height.
    assert permits == pytest.approx(48.765, abs=0.05)
    # 61 um is the tightest die the digital half has actually hardened into.
    assert permits < 61.0, (
        "the stack now permits a digital half at or above the hardened floor, so "
        "shrinking the digital half is a live option again"
    )


def test_width_is_what_decided_which_block_had_to_be_narrowed():
    """Why the phase generator was the block that moved, and not the DAC.

    Both were over the width that lets a block sit beside the array. The
    phase generator was over by 26.850 um and the DAC by 183.360 -- a factor
    of nearly seven -- so the cheap narrowing was never a judgement call.
    Narrowed, the phase generator clears the column by 22.810: the column is
    334.880 - 199.170 = 135.710 and the generator is 112.900. That clearance
    was 32.550 before the forced-input mode widened the block by 9.740, and
    the margin is what absorbed it -- which is the thing to watch, since
    nothing else in the strip has 22 um to give.

    The DAC's gap is unchanged, which is the point: it was never a candidate,
    and the effort that went into resizing its switches was spent on the
    block that could not have been the answer.
    """
    import template

    width = template.analog_strip()[0]
    drawn = _drawn()
    beside = width - drawn["cap_array"][0]

    assert drawn["phase_gen"][0] <= beside
    assert beside - drawn["phase_gen"][0] == pytest.approx(22.810, abs=0.05)

    over = drawn["dac_switches"][0] - beside
    assert over == pytest.approx(145.855, abs=0.05), (
        "the DAC's distance from fitting beside the array has moved; it was "
        "183.360 before the NOR columns were merged"
    )
