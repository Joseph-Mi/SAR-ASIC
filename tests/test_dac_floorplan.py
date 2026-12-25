"""Whether the DAC fits the array's y-complement, and by how much it misses.

The DAC block is short of **height**, not area. It is inside the strip's area
budget -- 19,112.9 um2 placed against 19,894.1 free -- and that is the wrong
budget: four measured premises force every DAC row and the phase generator to
stack in the band the array leaves, and there they do not fit.

The chain, each step arithmetic on a drawn block:

    array 93.640 + input switches 80.320 = 173.960 > 155.76
        -> the two are x-disjoint, leaving 23.775 um contiguous
    narrowest DAC row 255.680 > 23.775 + 111.935 = 135.710
        -> every DAC row overlaps the array in x, so it is y-disjoint
    255.680 + phase_gen 162.560 = 418.240 > 334.88
        -> no DAC row sits beside the phase generator either; they stack

so the DAC has `strip height - array - phase_gen` = 39.230 um, and eight
guard-ringed rows standing alone need 55.600.

**Two levers together close it and neither does alone.** Splitting the block
into separate ringed rows recovers area and not height. Packing the logic into
one row-pair instead of two (`test_dac_logic_gap`) removes `nl1` and `pl1`,
18.530 um, and takes the requirement to 37.070 -- inside 39.230 with 2.160 to
spare.

**What is deliberately not asserted here is the verdict.** The 2.160 um has to
absorb the spacing between six separately ringed pieces, and that rule is not
pinned: `IMPLANT_SPACING` is 0.38 um and governs two rings of the *same*
flavour, which is four of the five boundaries; what separates a psdm ring from
an nsdm one has not been measured, and at five boundaries the answer is worth
more than the margin. So this file holds the two requirements and the budget,
and records the gap in the evidence rather than closing it with a guess. The
figures also use `ring_allowance`'s **reserved** 3.380 um per row where the
drawn ring measures about 2.640, so the pessimistic accounting is the one that
fits.
"""

from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
for part in ("tech", "reference", "model", "sim", "layout", "studies"):
    sys.path.insert(0, str(ROOT / part))

needs_pdk = pytest.mark.skipif(
    not (ROOT / "build" / "gapstudy" / "sizes.json").exists(),
    reason="the measured cell sizes come from a Magic run",
)

#: Drawn footprints, read from each block's own streamed GDS.
ARRAY = (199.170, 93.640)
INPUT_SWITCHES = (111.935, 80.320)
PHASE_GEN = (162.560, 22.890)
#: The narrowest row the DAC's ladder can be packed into.
NARROWEST_DAC_ROW = 255.680
#: The two logic rows a single row-pair removes.
DROPPED = ("nl1", "pl1")


def _standalone_heights() -> dict:
    """Each row's drawn height standing alone: its devices plus its own ring."""
    import json

    import analog
    import comparator_layout
    import dac_switch_place
    import devices
    import input_switch_guard

    scheme = analog.NonOverlap(devices=devices.Sky130("tt"))
    netlist = (
        f".subckt {analog.DAC_SWITCHES_NAME} {' '.join(analog.dac_switch_terminals())}\n"
        + "\n".join(analog.dac_switch_devices(scheme=scheme))
        + "\n.ends\n"
    )
    found = comparator_layout.devices_from(netlist)
    sizes = {
        key: tuple(value)
        for key, value in json.loads(
            (ROOT / "build" / "gapstudy" / "sizes.json").read_text()
        ).items()
    }
    placed, _ = dac_switch_place.place(found, sizes)
    tallest: dict[str, float] = {}
    for name, (row, _x) in placed.items():
        tallest[row] = max(tallest.get(row, 0.0), sizes[name][1])
    return {
        row: height + 2 * input_switch_guard.ring_allowance(row) for row, height in tallest.items()
    }


def _available() -> float:
    import template

    return template.analog_strip()[1] - ARRAY[1] - PHASE_GEN[1]


def test_the_array_and_the_input_switches_cannot_share_a_line():
    """Step one of the chain. Without it nothing below is forced."""
    import template

    width, height = template.analog_strip()
    assert ARRAY[1] + INPUT_SWITCHES[1] > height
    contiguous = width - ARRAY[0] - INPUT_SWITCHES[0]
    assert contiguous == pytest.approx(23.775, abs=0.01)


def test_every_dac_row_is_forced_into_the_arrays_y_complement():
    """Steps two and three: no DAC row clears the array or the generator."""
    import template

    width, _height = template.analog_strip()
    beside = (width - ARRAY[0] - INPUT_SWITCHES[0]) + INPUT_SWITCHES[0]
    assert NARROWEST_DAC_ROW > beside, (
        f"the narrowest DAC row is {NARROWEST_DAC_ROW} um against {beside:.3f} "
        "of clear width, so it could sit beside the array and the premise fails"
    )
    assert NARROWEST_DAC_ROW + PHASE_GEN[0] > width


@needs_pdk
def test_eight_ringed_rows_do_not_fit_and_six_do():
    heights = _standalone_heights()
    assert set(DROPPED) <= set(heights)
    eight = sum(heights.values())
    six = sum(h for row, h in heights.items() if row not in DROPPED)
    available = _available()

    assert available == pytest.approx(39.230, abs=0.01)
    assert eight > available, (
        f"eight ringed rows come to {eight:.3f} um against {available:.3f} "
        "available, so the overflow this rests on is gone"
    )
    assert six < available, (
        f"six ringed rows come to {six:.3f} um against {available:.3f} "
        "available, so one logic row-pair no longer closes it"
    )
    # Both levers are needed: dropping the two rows alone is not what closes
    # it, the split is too -- a monolith of six rows still carries its
    # inter-row channels and is taller than the sum of the standalone rows.
    assert eight - six == pytest.approx(18.530, abs=0.05)


@needs_pdk
def test_the_margin_is_thinner_than_the_spacing_nobody_has_measured():
    """The honest limit of the result above, asserted rather than written.

    Five boundaries separate six stacked pieces. Four are same-flavour and
    `IMPLANT_SPACING` gives 0.38; the fifth is a psdm ring against an nsdm one
    and no constant here states it. If that one rule exceeds the slack, the
    verdict flips -- so the test records that the margin cannot absorb an
    arbitrary answer, which is what makes measuring it the next step.
    """
    import input_switch_guard

    heights = _standalone_heights()
    six = sum(h for row, h in heights.items() if row not in DROPPED)
    slack = _available() - six
    same = input_switch_guard.IMPLANT_SPACING
    assert set(same.values()) == {0.38}, (
        "IMPLANT_SPACING now differs by flavour, so the four same-flavour "
        "boundaries are no longer one number and this accounting must change"
    )
    four_same = 4 * 0.38
    assert slack > four_same, (
        f"{slack:.3f} um of slack cannot even carry the four same-flavour "
        f"boundaries at {four_same:.3f}"
    )
    # And the control: it cannot carry an unbounded fifth.
    assert slack - four_same < 1.0, (
        "the slack now absorbs any plausible cross-flavour ring spacing, so "
        "this caveat is closed and the finding should say the floorplan fits"
    )
