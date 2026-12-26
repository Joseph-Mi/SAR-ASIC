"""Three blocks must stack, and their sum is what the strip has to hold.

**The floorplan's binding constraint is not any block's size.** It is that
`cap_array`, `dac_switches` and `phase_gen` are mutually too wide: no two of
them fit side by side in the strip, so all three stack, and the stack is
176.365 um against 155.760 of strip at the declared split.

This is worth a test of its own because every other statement of the problem
in this repository is local to one block -- the DAC is 20.605 um over *its
band*, the band is 39.230 tall, the comparator costs 9.960 um of *its
width*. Those are all consequences. The band is *defined* as the strip less
the other two blocks, so "the DAC is over its band" and "the three do not
stack" are the same fact stated from different ends, and only the second
says what could fix it.

What it rules out, and the reason an exhaustive placement search returns
INFEASIBLE at every digital height tried: the stack permits a digital half
of **49.395 um**, against a hardened floor of 61 and a declared 70. No
ordering, rotation or choice of which block goes where changes a sum.
"""

from __future__ import annotations

import itertools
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


def test_no_two_of_the_three_fit_side_by_side():
    """The premise. Each pair is checked, because it is the *pairwise*
    failure that forces a stack -- one pair fitting would be enough to
    break it."""
    import template

    width = template.analog_strip()[0]
    drawn = _drawn()
    for a, b in itertools.combinations(STACKED, 2):
        together = drawn[a][0] + drawn[b][0]
        assert together > width, (
            f"{a} and {b} are {together:.3f} um wide together against a {width:.3f} um "
            f"strip, so they could share a row and the stack is not forced -- this "
            f"test is the premise of the whole floorplan argument and it has changed"
        )
    # The narrowest pair, so a reader knows how far from fitting this is.
    closest = min(drawn[a][0] + drawn[b][0] for a, b in itertools.combinations(STACKED, 2))
    assert closest - width == pytest.approx(26.850, abs=0.05)


def test_the_stack_does_not_fit_the_strip_at_any_committed_split():
    import template

    drawn = _drawn()
    stack = sum(drawn[name][1] for name in STACKED)
    assert stack == pytest.approx(176.365, abs=0.05)

    die_height = template.analog_strip()[1] + template.DIGITAL_HEIGHT
    for digital in (70.0, 65.0, 61.0):
        strip = die_height - digital
        assert stack > strip, (
            f"the stack is {stack:.3f} um and the strip {strip:.3f} at a {digital:.0f} um "
            f"digital half -- if this now fits, the floorplan closes and the finding "
            f"should be withdrawn rather than this test relaxed"
        )
    assert stack - (die_height - 70.0) == pytest.approx(20.605, abs=0.05)


def test_the_digital_half_the_stack_would_permit():
    """The figure that says the stack cannot be paid for out of the digital
    half, which is where every other shortfall in this project has been
    paid from."""
    import template

    drawn = _drawn()
    stack = sum(drawn[name][1] for name in STACKED)
    die_height = template.analog_strip()[1] + template.DIGITAL_HEIGHT
    permits = die_height - stack
    assert permits == pytest.approx(49.395, abs=0.05)
    # 61 um is the tightest die the digital half has actually hardened into.
    assert permits < 61.0, (
        "the stack now permits a digital half at or above the hardened floor, so "
        "shrinking the digital half is a live option again"
    )


def test_which_of_the_three_could_leave_the_stack_is_decided_by_width():
    """Which of the three to attack, measured rather than chosen.

    **Removing any one of them closes the height**, which is the thing this
    test was first written to deny and which it caught: 82.725, 116.530 and
    153.475 um are all inside 155.760. So the arithmetic of the stack does
    not choose, and a test that said only the phase generator closes it was
    asserting a preference as a measurement.

    What chooses is whether the removed block has anywhere to go, and that
    is width: beside the array there are 135.710 um. The array is the anchor
    and does not move. The DAC is 319.070 wide, over by 183.360, and
    narrowing it is measured to add height rather than remove it. The phase
    generator is 162.560, over by **26.850** -- an order of magnitude closer
    than the alternative and on the smallest of the three at 3,721 um2.

    So the lever is a reshape of one logic block. It is **not** a placement
    that exists: `strongarm` still needs a home, and the notch left above
    the input switches is 13.320 um tall against the generator's 22.890.
    """
    import template

    strip_w, strip_h = template.analog_strip()
    drawn = _drawn()

    without = {name: sum(drawn[n][1] for n in STACKED if n != name) for name in STACKED}
    assert all(height <= strip_h for height in without.values()), (
        "some removal no longer closes the height, so the stack is over by more than "
        "its smallest member and the reasoning below needs redoing"
    )
    assert without["phase_gen"] == pytest.approx(153.475, abs=0.05)

    # The discriminator: how far each is from fitting beside the array.
    beside = strip_w - drawn["cap_array"][0]
    assert beside == pytest.approx(135.710, abs=0.01)
    over = {name: drawn[name][0] - beside for name in STACKED if name != "cap_array"}
    assert over["phase_gen"] == pytest.approx(26.850, abs=0.05)
    assert over["dac_switches"] == pytest.approx(183.360, abs=0.05)
    assert min(over, key=lambda n: over[n]) == "phase_gen"
    # An order of magnitude, which is what makes this a choice and not a toss-up.
    assert over["dac_switches"] / over["phase_gen"] > 6.0
