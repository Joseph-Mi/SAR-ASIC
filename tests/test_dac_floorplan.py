"""The DAC's band in the committed placement: it closes, with 6.285 um to spare.

**What this file establishes.** The DAC switches sit above the array at
y 95.020, and the band they occupy is the strip less the *tallest block
beneath them*. In `floorplan.PLACEMENT` three blocks sit beneath the DAC --
the array (top 94.640), the phase generator (87.835) and the input switches
(62.940) -- so the array alone sets the bound and the band is
`160.760 - 94.640` = **66.120 um**. Against it:

    DAC as drawn                      59.835   fits, 6.285 spare
    eight rows, best ordering         63.260   fits, 2.860 spare
    eight rows, drawn order, p shared 61.810   fits, 4.310 spare
    eight rows, worst ordering        67.010   DOES NOT FIT, short by 0.890
    six rows, best ordering           42.720   fits, 23.400 spare

**The band was 67.120 and lost a micrometre to the array's lift**, which
moved it off the die edge to open the analog pads (`ua[0..2]` are met4 at
y 0.000..1.000 and all three sat inside the array). Every figure above is
1.000 smaller than the one this file carried before; not one of the cost
model's own numbers moved, which is the control that says the band changed
and the rows did not.

What that micrometre bought and what it cost are both specific. It bought
the only plate-free met4 corridor the pads have -- three wires at minimum
rules need 1.500 um and the array left 0.940. It cost the **worst** eight-row
ordering, which needed 67.010 and previously fit by 0.110 um. That 0.110 was
never a margin: it is twice as fine as this file's own tolerance, on a model
of row stacking rather than on drawn geometry, and the block is drawn with a
shared ring in a chosen order at 61.810.

So the block fits its band in every configuration it is BUILT in, and **none
of the levers this file used to weigh is needed to make it fit** -- not the notch,
not the row cut, not the shared guard ring, not the row ordering. They are
kept below as a labelled counterfactual because each one measured something
real about the block's row stacking.

**What it used to claim, and why that was wrong.** It claimed the band was
39.230 um and that the block missed it by 16.130 even with the pfet pair
sharing a ring, which made `DIGITAL_HEIGHT` answer to a bound of 53.870
against a declared 70.00. Every one of those figures descends from one line:

    _available() = strip_height - ARRAY[1] - PHASE_GEN[1]

which **stacks the phase generator underneath the DAC**. The committed
placement does not stack it: it sits at x 199.845, inside the array's y-range
0..93.640, *beside* the array and clear of it by 0.380 in x. It tops out at
87.835, which is 6.805 *below* the array, so it costs the DAC no height at
all. Subtracting it charged the band 22.890 um that nothing occupies, and
`_band_and_notch()` repeated the same subtraction.

That is the free-rectangle error once more, in its wrong-extent form: a
quantity measured against the extent of the whole strip when the extent that
applies is a smaller one, or -- here -- against an extent assembled by
stacking blocks the placement puts side by side. `docs/floorplan.md` records
it on the array's pitch, DD-19 on the comparator's capacitor band, and the
analog-strip finding on the band's *width*, where the DAC missed by 9.960 in
a dimension no lever in this file touched. This is the fourth, and the first
in which the error made the floorplan look **worse** than it is.

**Why no test could disagree.** The band was read out of local constants
(`ARRAY`, `PHASE_GEN`, `INPUT_SWITCHES`) copied from each block's GDS at the
time it was written, so nothing tied the band to the placement that decides
it. Two of those constants went stale when their blocks were redrawn -- the
phase generator 162.560 x 22.890 -> 112.900 x 23.520, the input switches
111.935 x 80.320 -> 135.495 x 62.940 -- and the band figure stayed. The band
is derived from `floorplan.PLACEMENT` and `floorplan.BLOCKS` now, and
`test_the_band_is_bounded_by_the_array_and_by_nothing_else_beneath_it` fails
if the placement ever puts a block under the DAC that changes the bound.

**One figure survived the correction by cancelling.**
`test_the_result_is_a_bound_on_the_digital_half` asserted 53.870 and passed
right up to this rewrite, because `DIGITAL_HEIGHT` moved 70.00 -> 65.00 and
the stale `_available()` moved 39.230 -> 43.230 in the same direction by the
same 5.000, so `DIGITAL_HEIGHT - (need - available)` was unchanged to the
digit. A passing assertion on a difference of two wrong numbers is this
repository's catalogued defect in its purest form: the test could not fail,
and it could not fail for a reason no reader of it would see. Its subject is
inverted now -- the block gives the digital half **headroom**, not a bound.

**The counterfactual.** Everything below marked `SUPERSEDED` is evaluated
against the band the previous reading computed -- `155.760 - 93.640 - 22.890`
= 39.230 um, from a 70.00 um digital half, the phase generator stacked, and
the input switches as first drawn. Those are historical measured figures, not
invented ones, and the levers are quoted against them because that is the
only band they were ever measured against. What they establish still stands:
a shared pfet ring is worth 7.900 um of row height, ordering is worth 2.500
um of gap over six rows and cannot close a shortfall, and six rows is not a
configuration the placer can produce at any value of `GATE_GAP`.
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

#: The order the block's rows are actually drawn in, which is what any cost
#: figure has to be evaluated at before it is quoted. A minimum over every
#: ordering is not a figure for this block.
DRAWN_ORDER = ("n0", "n1", "p0", "p1", "nl0", "pl0", "nl1", "pl1")
#: The narrowest row the DAC's ladder can be packed into.
NARROWEST_DAC_ROW = 255.680
#: The two logic rows a single row-pair removes.
DROPPED = ("nl1", "pl1")

#: SUPERSEDED. The inputs the previous reading of this file computed its band
#: and notch from. Each was a measurement when it was taken and none of them
#: describes the committed floorplan:
#:
#:   * a 70.00 um digital half, so a 155.760 um strip, against today's 65.00
#:     and 160.760 (`template.DIGITAL_HEIGHT`);
#:   * the phase generator at 162.560 x 22.890, before its 112 metal3 pads
#:     were cut to one per (net, gate) -- it is 112.900 x 23.520 now;
#:   * the input switches at 111.935 x 80.320, before their rows were allowed
#:     past `ROW_WIDTH` 120 -- they are 135.495 x 62.940 now.
#:
#: They are kept because the counterfactual levers below were measured
#: against the band these produce and against no other, so substituting a
#: current figure into one of them would report neither reading.
SUPERSEDED_DIGITAL_HEIGHT = 70.000
SUPERSEDED_PHASE_GEN = (162.560, 22.890)
SUPERSEDED_INPUT_SWITCHES = (111.935, 80.320)


def _drawn(name: str) -> tuple[float, float]:
    """A block's drawn footprint, from the ledger rather than from a copy.

    The band this file is about is decided by where blocks sit and how tall
    they are, and both of those live in `floorplan`. Holding a second copy
    here is what let two footprints go stale while the band figure did not
    move -- see the module docstring.
    """
    import floorplan

    block = next(b for b in floorplan.BLOCKS if b.name == name)
    assert block.drawn is not None, f"{name} has no drawn footprint in the ledger"
    return block.drawn


def _box(name: str) -> tuple[float, float, float, float]:
    """A placed block as (x0, y0, x1, y1), orientation applied."""
    import floorplan

    for placed_name, x0, y0, x1, y1 in floorplan.placed():
        if placed_name == name:
            return (x0, y0, x1, y1)
    raise AssertionError(f"{name} is not placed")


def _beneath_the_dac() -> dict[str, float]:
    """Every placed block the DAC sits above, and the y its top reaches.

    "Beneath" is x-overlap with the DAC plus a top at or below the DAC's
    bottom edge. The comparator and the top switch share the DAC's band
    rather than sitting under it -- they start at the same y 94.020 -- so
    they are beside it and cost it height nowhere.
    """
    import floorplan

    dx0, dy0, dx1, _dy1 = _box("dac_switches")
    beneath = {}
    for name, x0, _y0, x1, y1 in floorplan.placed():
        if name == "dac_switches":
            continue
        if y1 <= dy0 + 1e-9 and x1 > dx0 and x0 < dx1:
            beneath[name] = y1
    return beneath


def _band() -> tuple[float, float]:
    """The band the DAC occupies: the strip, less the tallest block beneath it.

    Derived from the placement, which is the thing that decides it. The rule
    is one line and the line is the whole correction this file records: the
    bound is a *maximum over the blocks the DAC actually sits on*, not a sum
    over blocks chosen by hand.
    """
    import template

    width, height = template.analog_strip()
    return (width, height - max(_beneath_the_dac().values()))


def _available() -> float:
    """The band's height, which is the room the DAC has."""
    return _band()[1]


def _superseded_band_and_notch() -> tuple[tuple[float, float], tuple[float, float]]:
    """SUPERSEDED. The L the previous reading saw, from the inputs it had.

    band  = 155.760 - 93.640 - 22.890 = 39.230, the phase generator stacked
    notch = (334.880 - 199.170, 93.640 - 80.320) = (135.710, 13.320)

    Kept so the counterfactual levers are evaluated against the only band
    they were ever measured against, and labelled so neither figure can be
    mistaken for the committed floorplan's.
    """
    import template

    width, die_height = template.die_area()
    strip_height = die_height - SUPERSEDED_DIGITAL_HEIGHT
    array = _drawn("cap_array")
    band = (width, strip_height - array[1] - SUPERSEDED_PHASE_GEN[1])
    notch = (width - array[0], array[1] - SUPERSEDED_INPUT_SWITCHES[1])
    return band, notch


def _placement():
    import json

    import analog
    import comparator_layout
    import dac_switch_place
    import devices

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
    return dac_switch_place.place(found, sizes)[0]


def _row_lengths() -> dict:
    """Each row's drawn length, the x its last device reaches."""
    import json

    sizes = {
        key: tuple(value)
        for key, value in json.loads(
            (ROOT / "build" / "gapstudy" / "sizes.json").read_text()
        ).items()
    }
    lengths: dict[str, float] = {}
    for name, (row, x) in _placement().items():
        lengths[row] = max(lengths.get(row, 0.0), x + sizes[name][0])
    return lengths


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


def _cost(heights, order, share=()):
    """Height of `order` stacked, with the named flavours' pairs sharing a ring.

    `heights[row]` is the row standing alone -- its devices plus its own
    `2 * ring_allowance` -- and the clearance between two neighbours is the
    LARGER of their two `row_gap`s. That maximum is the correction this file
    records making once already: an earlier reading charged
    `IMPLANT_SPACING`'s 0.38 at every boundary, which is one *term* of the
    rule rather than the rule.

    `share` is the set of flavour letters whose adjacent pairs sit under one
    ring, which is what `input_switch_place.pack` and
    `input_switch_guard.pair_rows` do when given the same set. Such a pair
    pays the allowance once and is held apart by its rails rather than by
    the implant:

        separate  (dev_a + 2A) + max(gap_a, gap_b) + (dev_b + 2A)
        shared     dev_a + 2 * outside_reach + RAIL_GAP + dev_b + 2A

    With `share` empty this is exactly the model the file was written with,
    which is the control: it must still return 63.260 and 42.720. Those two
    figures are unchanged by this rewrite, which is the point -- the band
    moved and the cost model did not.
    """
    import device_strap
    import input_switch_guard

    allowance = input_switch_guard.ring_allowance
    gap = input_switch_guard.row_gap
    inner = 2 * device_strap.outside_reach() + device_strap.RAIL_GAP
    allowed = set(share)
    total, index = 0.0, 0
    while index < len(order):
        row = order[index]
        paired = index + 1 < len(order) and order[index + 1][0] == row[0] and row[0] in allowed
        if paired:
            other = order[index + 1]
            bare = heights[row] - 2 * allowance(row)
            bare_other = heights[other] - 2 * allowance(other)
            total += bare + inner + bare_other + 2 * allowance(row)
            index += 2
        else:
            total += heights[row]
            index += 1
        if index < len(order):
            total += max(gap(order[index - 1]), gap(order[index]))
    return total


def test_the_band_is_bounded_by_the_array_and_by_nothing_else_beneath_it():
    """The one line the whole file now rests on, read from the placement.

    Three blocks sit beneath the DAC and the band is bounded by the tallest,
    not by a sum over whichever of them a constant happened to name. This
    test fails if the placement ever puts a block under the DAC that changes
    that bound -- a taller one, or the phase generator moved under it, which
    is exactly the arrangement the superseded figures assumed.
    """
    import template

    beneath = _beneath_the_dac()
    assert set(beneath) == {"cap_array", "input_switches", "phase_gen"}, (
        f"the blocks beneath the DAC are now {sorted(beneath)}; the band's bound "
        "is a maximum over exactly these and has to be re-read"
    )
    assert beneath["cap_array"] == pytest.approx(94.640, abs=0.01)
    assert beneath["phase_gen"] == pytest.approx(87.835, abs=0.01)
    assert beneath["input_switches"] == pytest.approx(62.940, abs=0.01)

    tallest = max(beneath, key=lambda name: beneath[name])
    assert tallest == "cap_array", (
        f"{tallest} is now the tallest block beneath the DAC, so the band's bound "
        "has moved off the array -- every figure in this file is measured from it"
    )
    # The phase generator is 6.805 um clear of the bound (94.640 - 87.835), so
    # it costs the DAC no height at all. Subtracting its 22.890 um was the
    # whole of the superseded band's error.
    assert beneath["cap_array"] - beneath["phase_gen"] == pytest.approx(6.805, abs=0.01)

    # 160.760 - 94.640 = 66.120
    width, height = template.analog_strip()
    assert _band() == pytest.approx((width, 66.120), abs=0.01)
    assert height - beneath["cap_array"] == pytest.approx(_available(), abs=1e-9)

    # The control: the superseded rule really does give a different answer, so
    # a reader can see which of the two any figure below belongs to.
    # 160.760 - 94.640 - 22.890 = 43.230
    assert height - beneath["cap_array"] - SUPERSEDED_PHASE_GEN[1] == pytest.approx(
        43.230, abs=0.01
    )


def test_the_array_and_the_input_switches_share_the_strips_bottom_line():
    """Step one of the superseded chain, and it is arithmetically dead.

    The chain began "array 93.640 + input switches 80.320 = 173.960 > 155.760,
    so the two are x-disjoint". Both blocks are still x-disjoint and still on
    the strip's bottom line, but they are so by *placement* now rather than by
    arithmetic: the input switches were redrawn 80.320 -> 62.940 tall, so
    93.640 + 62.940 = 156.580 fits the 160.760 strip and stacking them is
    available. Nothing below is forced by this step any more.
    """
    import template

    width, height = template.analog_strip()
    array = _drawn("cap_array")
    switches = _drawn("input_switches")

    ax0, ay0, ax1, ay1 = _box("cap_array")
    sx0, sy0, sx1, _sy1 = _box("input_switches")
    # THE ARRAY IS 1.0 UM OFF THE LINE AND THE INPUT SWITCHES ARE ON IT.
    #
    # It was lifted to open the analog pads: `ua[0..2]` are met4 at the die's
    # bottom edge and all three sat inside the array, so the chip had no way
    # to reach its own analog input. Three met4 wires at minimum rules need
    # 1.500 um of plate-free band and the array left 0.940.
    #
    # What the step's argument needs is that the two are SIDE BY SIDE rather
    # than stacked, which is the x-disjointness below; which of them touches
    # the line was never load-bearing, and asserting it as a pair is what
    # tied this test to a coordinate the floorplan was free to move.
    assert (ay0, sy0) == (1.0, 0.0), "the lift is no longer what this file records"
    assert sx0 > ax1, "the two overlap in x, so they are no longer side by side"
    # 199.385 - 199.170 = 0.215, the measured abutment `floorplan` records.
    assert sx0 - ax1 == pytest.approx(0.215, abs=0.001)
    assert sx1 == pytest.approx(width, abs=0.01)

    # 93.640 + 62.940 = 156.580 <= 160.760: the step's inequality has inverted.
    assert array[1] + switches[1] == pytest.approx(156.580, abs=0.01)
    assert array[1] + switches[1] < height, (
        "the array and the input switches no longer fit stacked, so the "
        "superseded chain's first step is live again and the band's bound may "
        "have moved off the array"
    )

    # SUPERSEDED, kept as the arithmetic the chain was built on: against the
    # first-drawn input switches and a 70.00 um digital half it did force them
    # apart. 93.640 + 80.320 = 173.960 > 155.760.
    _, die_height = template.die_area()
    superseded_strip = die_height - SUPERSEDED_DIGITAL_HEIGHT
    assert array[1] + SUPERSEDED_INPUT_SWITCHES[1] == pytest.approx(173.960, abs=0.01)
    assert array[1] + SUPERSEDED_INPUT_SWITCHES[1] > superseded_strip
    # And the contiguous run it left: 334.880 - 199.170 - 111.935 = 23.775.
    assert width - array[0] - SUPERSEDED_INPUT_SWITCHES[0] == pytest.approx(23.775, abs=0.01)


def test_no_dac_row_fits_beside_the_array_which_is_why_the_dac_is_above_it():
    """Steps two and three, which do still hold, and the placement that obeys them.

    No DAC row clears the array in x, and none sits beside the phase
    generator either, so the block is in the array's y-complement -- which is
    what makes the band the quantity this file measures. What changed is only
    *how tall* that band is, not that the DAC is in it.
    """
    import template

    width, _height = template.analog_strip()
    array = _drawn("cap_array")
    phase_gen = _drawn("phase_gen")

    # 334.880 - 199.170 = 135.710 of clear width beside the array.
    beside = width - array[0]
    assert beside == pytest.approx(135.710, abs=0.01)
    assert NARROWEST_DAC_ROW > beside, (
        f"the narrowest DAC row is {NARROWEST_DAC_ROW} um against {beside:.3f} "
        "of clear width, so it could sit beside the array and the premise fails"
    )
    # 255.680 + 112.900 = 368.580 > 334.880, so no row sits beside the
    # generator either. The margin narrowed when the generator did -- it was
    # 418.240 against the superseded 162.560 -- and the inequality holds.
    assert NARROWEST_DAC_ROW + phase_gen[0] == pytest.approx(368.580, abs=0.01)
    assert NARROWEST_DAC_ROW + phase_gen[0] > width

    # And the placement does what the steps force: 95.020 >= 94.640.
    _ax0, _ay0, _ax1, array_top = _box("cap_array")
    _dx0, dac_bottom, _dx1, _dy1 = _box("dac_switches")
    assert dac_bottom >= array_top


@needs_pdk
def test_the_band_closes_at_eight_rows_so_no_lever_is_needed():
    """What each lever is worth, and that the band closes without any of them."""
    import itertools

    heights = _standalone_heights()
    assert set(DROPPED) <= set(heights)
    available = _available()
    assert available == pytest.approx(66.120, abs=0.01)

    def best(rows, share=()):
        return min(_cost(heights, o, share) for o in itertools.permutations(rows))

    six_rows = [row for row in sorted(heights) if row not in DROPPED]
    eight = best(sorted(heights))
    six = best(six_rows)

    # The control: the cost model is untouched by this rewrite and must still
    # return the committed figures. If these move, the band is not what
    # changed and the whole comparison below is against a different model.
    assert eight == pytest.approx(63.260, abs=0.05)
    assert six == pytest.approx(42.720, abs=0.05)

    # 66.120 - 63.260 = 2.860, and 66.120 - 42.720 = 23.400.
    assert eight < available and six < available, (
        "the band no longer closes at eight rows, which is this file's result; "
        "say which block beneath the DAC grew"
    )
    assert available - eight == pytest.approx(2.860, abs=0.05)
    assert available - six == pytest.approx(23.400, abs=0.05)

    # The lever is still large, which is a measured fact about row stacking
    # and not a claim about the floorplan: 63.260 - 42.720 = 20.540.
    assert eight - six == pytest.approx(20.540, abs=0.05)
    assert eight - six > 18.0

    # SUPERSEDED as a floorplan argument, kept as a measurement: the shared
    # pfet ring is worth 7.900 um of row height at eight rows and 3.950 at
    # six. It is now margin rather than the thing that closes the band.
    eight_shared = best(sorted(heights), ("p",))
    six_shared = best(six_rows, ("p",))
    assert eight_shared == pytest.approx(55.360, abs=0.05)
    assert six_shared == pytest.approx(38.770, abs=0.05)
    assert eight - eight_shared == pytest.approx(7.900, abs=0.05)
    assert six - six_shared == pytest.approx(3.950, abs=0.05)
    assert eight_shared < available

    # SUPERSEDED. Against the 39.230 um band the previous reading computed,
    # the first two levers together missed by 3.490 (42.720 - 39.230) and the
    # buildable eight-row configuration missed by 16.130 (55.360 - 39.230).
    # Those are the figures this file used to report; they are arithmetic on
    # a band that no block occupies.
    superseded_band, _notch = _superseded_band_and_notch()
    assert superseded_band[1] == pytest.approx(39.230, abs=0.01)
    assert six - superseded_band[1] == pytest.approx(3.490, abs=0.05)
    assert eight_shared - superseded_band[1] == pytest.approx(16.130, abs=0.05)


@needs_pdk
def test_the_stacking_cost_is_the_pfet_rows_and_ordering_is_worth_2_500_um():
    """Three pfet rows mean three expensive boundaries whatever the order.

    The mechanism is unchanged and so are its numbers. What changed is the
    verdict: ordering is margin rather than the difference between fitting
    and not -- but only just, and the honest statement is the margin and not
    a word like "comfortable". At eight rows with no ring shared the worst
    ordering costs 67.010 against a 67.120 um band, so ordering is **0.110
    um** away from being decisive. What provides the real margin is the
    shared pfet ring the block is actually drawn with, which lands it at
    61.810 and 4.310 um clear.
    """
    import itertools

    import input_switch_guard

    heights = _standalone_heights()
    six = [row for row in sorted(heights) if row not in DROPPED]
    available = _available()

    def gaps(order):
        return sum(
            max(input_switch_guard.row_gap(a), input_switch_guard.row_gap(b))
            for a, b in zip(order, order[1:], strict=False)
        )

    best = min(gaps(o) for o in itertools.permutations(six))
    worst = max(gaps(o) for o in itertools.permutations(six))
    assert best == pytest.approx(5.650, abs=0.01)
    assert worst == pytest.approx(8.150, abs=0.01)
    assert worst - best == pytest.approx(2.500, abs=0.01)

    # How close ordering comes to mattering, at the eight rows the placer
    # produces: sum of the eight standalone heights is 55.600, so the plain
    # stack runs 55.600 + 7.660 = 63.260 at best and 55.600 + 11.410 = 67.010
    # at worst, against a 66.120 band.
    eight = sorted(heights)
    bare = sum(heights[row] for row in eight)
    assert bare == pytest.approx(55.600, abs=0.01)
    plain_best = min(bare + gaps(o) for o in itertools.permutations(eight))
    plain_worst = max(bare + gaps(o) for o in itertools.permutations(eight))
    assert plain_best == pytest.approx(63.260, abs=0.05)
    assert plain_worst == pytest.approx(67.010, abs=0.05)
    # ORDERING IS NOW DECISIVE, AND IT WAS 0.110 UM FROM BEING SO BEFORE.
    #
    # The array's lift spent exactly that margin: the band went 67.120 ->
    # 66.120 and the worst ordering needs 67.010, so an unshared eight-row
    # stack in its worst order no longer fits where it previously fit by
    # 0.110 um. The cost model is untouched -- 55.600 bare, 63.260 best,
    # 67.010 worst are the same figures -- so what moved is the band and
    # nothing about the rows.
    #
    # It is recorded rather than defended because 0.110 um was never a
    # margin: it is finer than this file's own 0.05 tolerance twice over, on
    # a MODEL of row stacking rather than on drawn geometry. The quantity
    # that decides whether the block fits is the one below.
    assert plain_worst > available
    assert plain_worst - available == pytest.approx(0.890, abs=0.05)

    # And what the block is drawn as is clear of the band by 4.310, which is
    # the margin to quote rather than the shortfall above. The drawn block
    # shares its pfet ring and is ordered, so the ordering the model's worst
    # case describes is not one this block is built in.
    as_built = _cost(heights, [row for row in DRAWN_ORDER if row in heights], ("p",))
    assert as_built == pytest.approx(61.810, abs=0.05)
    assert available - as_built == pytest.approx(4.310, abs=0.05)

    # And that the expensive boundary really is the pfet rule, not implant.
    assert input_switch_guard.row_gap("p0") > input_switch_guard.row_gap("n0")
    assert set(input_switch_guard.IMPLANT_SPACING.values()) == {0.38}


@needs_pdk
def test_the_result_is_headroom_for_the_digital_half_and_not_a_bound_on_it():
    """The number that decides, with its sign corrected.

    This test asserted a bound of 53.870 um on `DIGITAL_HEIGHT` against a
    declared 70.00, and it passed right up to this rewrite **because two
    wrong numbers cancelled**: the split moved 70.00 -> 65.00 and the stale
    `_available()` moved 39.230 -> 43.230, both by 5.000, and the bound is
    their difference. A test that cannot fail is the defect this repository
    catalogues above every other, and this is the cleanest instance of it in
    the tree -- the cancellation is exact to the digit, over a quantity
    nobody re-derived for a year.

    Corrected, the sign inverts. The split can *grow* by whatever the band
    has spare, because the band is the strip less the array and the strip is
    the die less the split: every micrometre the digital half takes comes
    straight off the band.
    """
    import itertools

    import template

    heights = _standalone_heights()
    six = [row for row in sorted(heights) if row not in DROPPED]
    rows = sorted(heights)
    available = _available()

    # Eight rows with the pfet pair shared, because that is what the placer
    # produces and what the block is drawn as.
    need = min(_cost(heights, o, ("p",)) for o in itertools.permutations(rows))
    assert need == pytest.approx(55.360, abs=0.05)
    assert need < available, (
        f"the block needs {need:.3f} um against a {available:.3f} um band, so "
        "the result is a bound on the digital half again -- say which block grew"
    )

    # 65.000 + (66.120 - 55.360) = 75.760, and the die checks it: a 75.760 um
    # split leaves a 150.000 um strip, which is the array's placed top of
    # 94.640 plus exactly the 55.360 the model asks.
    #
    # The PLACED TOP and not the drawn height, for the reason the phase
    # generator's clearance records: the lift put 1.0 um of die under the
    # array, and that micrometre is part of what the split has to cover.
    headroom = template.DIGITAL_HEIGHT + (available - need)
    assert headroom == pytest.approx(75.760, abs=0.05)
    assert headroom > template.DIGITAL_HEIGHT
    _width, die_height = template.die_area()
    assert die_height - headroom == pytest.approx(_box("cap_array")[3] + need, abs=0.05)

    # The block as drawn is 59.835, so the split it actually permits is
    # 65.000 + (66.120 - 59.835) = 71.285. That is the figure a floorplan
    # decision answers to, because the model is not the block.
    drawn_headroom = template.DIGITAL_HEIGHT + (available - _drawn("dac_switches")[1])
    assert drawn_headroom == pytest.approx(71.285, abs=0.05)
    assert drawn_headroom < headroom, "the model has stopped bounding the drawn block"

    # The shared ring is worth 7.900 um of that headroom, which is the lever's
    # size stated as the number that decides rather than as a height.
    unshared = min(_cost(heights, o) for o in itertools.permutations(rows))
    assert headroom - (template.DIGITAL_HEIGHT + (available - unshared)) == pytest.approx(
        7.900, abs=0.05
    )

    # And the six-row configuration, which `test_six_rows_is_not_a_
    # configuration_the_placer_can_produce` measures does not exist, would
    # reach 65.000 + (66.120 - 38.770) = 92.350.
    six_need = min(_cost(heights, o, ("p",)) for o in itertools.permutations(six))
    assert template.DIGITAL_HEIGHT + (available - six_need) == pytest.approx(92.350, abs=0.05)

    # SUPERSEDED, the figure this test used to assert: 70.000 - (55.360 -
    # 39.230) = 53.870, and 65.000 - (55.360 - 43.230) = 53.870 as well, which
    # is the cancellation described above.
    superseded_band, _notch = _superseded_band_and_notch()
    assert SUPERSEDED_DIGITAL_HEIGHT - (need - superseded_band[1]) == pytest.approx(
        53.870, abs=0.05
    )
    stale_available = template.analog_strip()[1] - _drawn("cap_array")[1] - SUPERSEDED_PHASE_GEN[1]
    assert template.DIGITAL_HEIGHT - (need - stale_available) == pytest.approx(53.870, abs=0.05)


def test_the_notch_holds_the_phase_generator_and_the_band_holds_the_dac():
    """Where the free region's two parts went, read from the placement.

    The free space is still an L and both of its parts are still real area.
    What the previous reading had wrong is which part each block is in: it
    charged the band for the phase generator's height, and the phase
    generator is in the **notch**, the column beside the array that the
    shorter input switches leave open.
    """
    import template

    width, _height = template.analog_strip()
    array = _drawn("cap_array")
    band = _band()

    # The band: the strip's full width, 160.760 - 94.640 = 66.120 tall.
    assert band == pytest.approx((width, 66.120), abs=0.01)

    # The notch: beside the array, above the input switches, below the DAC.
    # 334.880 - 199.170 = 135.710 wide; 94.020 - 62.940 = 32.080 tall.
    _dx0, dac_bottom, _dx1, _dy1 = _box("dac_switches")
    _sx0, _sy0, _sx1, switch_top = _box("input_switches")
    notch = (width - array[0], dac_bottom - switch_top)
    assert notch == pytest.approx((135.710, 32.080), abs=0.01)
    assert notch[0] * notch[1] == pytest.approx(4353.6, abs=1.0)

    # And the phase generator is inside it, which is the whole correction.
    px0, py0, px1, py1 = _box("phase_gen")
    assert px0 >= array[0] and px1 <= width
    assert py0 >= switch_top and py1 <= dac_bottom
    # 199.845 - 199.170 = 0.675 clear of the array in x; 94.640 - 87.835 =
    # 6.805 below the bound it was charged against.
    #
    # AGAINST THE ARRAY'S PLACED TOP, not its drawn height. They were the
    # same number until the array was lifted 1.0 um off the die edge to open
    # the analog pads, and the bound the DAC is charged is where the block
    # ENDS -- so a test written against `_drawn(...)[1]` went on passing
    # while measuring a height against a coordinate.
    assert px0 - array[0] == pytest.approx(0.675, abs=0.01)
    assert _box("cap_array")[3] - py1 == pytest.approx(6.805, abs=0.01)

    # The notch is still unreachable by a whole DAC row, which is why no row
    # went there and why the band is the quantity this file measures.
    assert NARROWEST_DAC_ROW > notch[0]

    # SUPERSEDED: the L as the previous reading computed it, from a stacked
    # generator and the first-drawn input switches.
    superseded_band, superseded_notch = _superseded_band_and_notch()
    assert superseded_band == pytest.approx((334.880, 39.230), abs=0.01)
    assert superseded_notch == pytest.approx((135.710, 13.320), abs=0.01)
    assert superseded_notch[0] * superseded_notch[1] == pytest.approx(1807.7, abs=1.0)
    assert superseded_band[1] < band[1], "the superseded band was the pessimistic one"


@needs_pdk
def test_the_band_closes_without_cutting_a_row_into_the_notch():
    """The row cut is not needed, and what it measured is kept as a counterfactual.

    Against the real 66.120 um band every DAC row stacks in the band with
    room over -- 43.970 um at six rows and 65.760 at eight, descending-height
    order -- so nothing has to be exiled into the notch, and the notch is
    free for the phase generator that is in it.

    SUPERSEDED, and still a measurement of the block's rows: against the
    39.230 um band the previous reading computed, the six-row stack needed
    43.970 and missed by 4.740; `p1` is the one row that stacks **twice** in
    that reading's 13.320 um notch, and moving it took the band requirement
    to 36.950, inside by 2.280. The control is that a row which can only
    stack once does not close it.
    """
    import input_switch_guard

    heights = _standalone_heights()
    lengths = _row_lengths()
    band = _band()
    six = [row for row in sorted(heights) if row not in DROPPED]

    def height_of(lengths_by_row, band_width) -> float:
        bands = []
        for row, length in lengths_by_row.items():
            bands += [row] * int(-(-length // band_width)) if length > 0 else []
        bands.sort(key=lambda r: heights[r], reverse=True)
        return sum(heights[r] for r in bands) + sum(
            max(input_switch_guard.row_gap(a), input_switch_guard.row_gap(b))
            for a, b in zip(bands, bands[1:], strict=False)
        )

    plain = {row: lengths[row] for row in six}
    assert height_of(plain, band[0]) == pytest.approx(43.970, abs=0.05)
    assert height_of(plain, band[0]) <= band[1], (
        f"the six-row stack needs {height_of(plain, band[0]):.3f} um against a "
        f"{band[1]:.3f} um band, so the notch is needed again"
    )
    # Every row fits one band width, so the eight-row stack is the one the
    # placer produces and it closes too: 65.760 against 66.120.
    every = {row: lengths[row] for row in sorted(heights)}
    assert max(every.values()) < band[0], "a row now wraps, which costs a whole band"
    assert height_of(every, band[0]) == pytest.approx(65.760, abs=0.05)
    assert height_of(every, band[0]) <= band[1]

    # SUPERSEDED. The lever, against the band and notch it was measured for.
    superseded_band, notch = _superseded_band_and_notch()

    def stacked(row: str) -> int:
        one = heights[row]
        two = 2 * one + input_switch_guard.row_gap(row)
        return 2 if two <= notch[1] else (1 if one <= notch[1] else 0)

    assert height_of(plain, superseded_band[0]) > superseded_band[1]
    assert height_of(plain, superseded_band[0]) - superseded_band[1] == pytest.approx(
        4.740, abs=0.05
    )
    # p1 is the row to move: it is one branch's pfet segments, so it is both
    # the cheapest to exile and the one whose band costs an expensive pfet
    # boundary. Those are independent facts about the last row of the order.
    # 2 * 5.390 + 1.630 = 12.410 <= 13.320, so it stacks twice.
    assert stacked("p1") == 2
    assert lengths["p1"] <= 2 * notch[0], (
        f"p1 is {lengths['p1']:.2f} um and the notch holds "
        f"{2 * notch[0]:.2f}, so it no longer leaves the band whole"
    )
    moved = dict(plain, p1=0.0)
    assert height_of(moved, superseded_band[0]) == pytest.approx(36.950, abs=0.05)
    assert height_of(moved, superseded_band[0]) <= superseded_band[1]
    # The control: a row that cannot stack twice in that notch must not close
    # it, or the lever is insensitive to which row is moved. 8.300 fits
    # 13.320 once and 2 * 8.300 + 0.380 = 16.980 does not.
    assert stacked("nl0") == 1
    assert (
        height_of(dict(plain, nl0=max(0.0, plain["nl0"] - notch[0])), superseded_band[0])
        > superseded_band[1]
    )


@needs_pdk
def test_the_row_the_counterfactual_would_have_moved_is_the_cheapest_one():
    """Two signal nets and two rails, because p1 holds one branch.

    SUPERSEDED as a floorplan argument -- no row is moved, because the band
    closes -- and kept as a measurement of the rows: if a row ever does have
    to leave the band, this is the one, and the margin that makes it so is
    wide rather than an artifact of how rows are counted.
    """
    import analog
    import comparator_layout
    import devices

    scheme = analog.NonOverlap(devices=devices.Sky130("tt"))
    netlist = (
        f".subckt {analog.DAC_SWITCHES_NAME} {' '.join(analog.dac_switch_terminals())}\n"
        + "\n".join(analog.dac_switch_devices(scheme=scheme))
        + "\n.ends\n"
    )
    found = comparator_layout.devices_from(netlist)
    import dac_switch_place

    placed = _placement()
    switches, _gates = dac_switch_place.split(found)
    by_name = {device.name: device for device in switches}
    touching: dict[str, set] = {}
    for name, (row, _x) in placed.items():
        device = by_name.get(name) or by_name.get(name.rpartition("_")[0])
        if device is None:
            continue
        touching.setdefault(row, set()).update(device.nets)

    assert len(touching["p1"]) == 4, (
        f"p1 now touches {len(touching['p1'])} nets, so moving it is no longer "
        "the cheap option this rests on"
    )
    # The control: a row holding many branches is far more expensive, so the
    # count above is a property of p1 and not of how rows are counted.
    assert len(touching["p0"]) > 4 * len(touching["p1"]), (
        f"p0 touches {len(touching['p0'])} nets against p1's "
        f"{len(touching['p1'])}, which is not the wide margin that makes p1 "
        "cheap rather than makes every row look cheap"
    )


@needs_pdk
def test_the_band_is_wide_enough_now_and_was_not():
    """The width axis of the band, which was the one nobody had stated.

    Everything written about this band -- the finding, the cost model, the
    levers -- was about **height**, and treated the band as though its width
    were the strip's. It is not: the comparator sits in the same band, so the
    clear run is 309.110 um. The block was 319.070 wide and missed by 9.960
    in a dimension no lever in this file touches, because every one of them
    trades rows against height.

    That was the free-rectangle error once more, from the other side: the band
    had the area and nearly the height, and not a *rectangle* of the block's
    shape. Three documents here record making exactly that mistake before
    (`docs/floorplan.md` on the array's pitch, DD-19 on the capacitor band,
    and the DAC area finding on the region beside the comparator) -- and the
    band's *height* turned out to be a fourth, in the module docstring above,
    where blocks the placement puts side by side were stacked into the bound.

    **It closes now**, and not by any of the levers this file weighs.
    `phase_gen_place.gate_of` is `name[1:-1]`, so `Xgn0n0` and `Xgn0p0` became
    two separate "gates" each with one row empty -- the NORs the placer is
    built around were never aligned. Merging each NOR's halves into one column
    takes the block to 281.565 um, inside the band by 27.545, with the height
    unchanged at 59.835.

    So the lesson survives the fix and is worth more than it: the axis that
    bound was the one no measurement had been taken on, and it was invisible
    because every lever anyone had thought of moved the other axis.
    """
    import template

    strip_width = template.analog_strip()[0]
    comparator = _drawn("comparator")
    clear = strip_width - comparator[0]
    assert clear == pytest.approx(309.110, abs=0.01)

    block = _drawn("dac_switches")
    assert block[0] <= clear, (
        f"the DAC is {block[0]:.3f} um wide against the band's {clear:.3f} "
        "-- the width axis has reopened"
    )
    assert clear - block[0] == pytest.approx(27.545, abs=0.01)

    # 309.110 is the bound, taken with the comparator pushed against an edge.
    # What the placement actually leaves between them is 281.945 - 281.565 =
    # 0.380, the implant rule, so the bound is loose and the arrangement is
    # not: a redraw that spends any of the 27.545 has to move the comparator.
    _dx0, _dy0, dac_right, _dy1 = _box("dac_switches")
    comparator_left = _box("comparator")[0]
    assert comparator_left - dac_right == pytest.approx(0.380, abs=0.001)


@needs_pdk
def test_what_is_optimistic_is_the_minimisation_and_the_block_fits_its_band():
    """The band figure the finding quotes is 4.475 um under the drawn block,
    and the cost model is not where that comes from.

    Measured, all four against a drawn 59.835:

        drawn order, no share        65.760   +5.925
        drawn order, share p         61.810   +1.975   <- the model, in the
                                                          configuration that
                                                          was actually built
        best ordering, no share      63.260   +3.425
        best ordering, share p       55.360   -4.475   <- the quoted figure

    **So `_cost` is conservative where it is applied to what exists.** What
    is optimistic is `min(... for o in permutations(...))`: minimising over
    orderings buys 6.450 um, and it buys it by reordering rows in ways that
    split the nfet and pfet rows forming each gate -- configurations the
    block cannot be built in. An optimum over a space that includes illegal
    points, which is the free-rectangle error in another coordinate.

    This replaces a first version that asserted the same 4.475 and blamed
    the *model*, and specifically blamed it for sharing both pfet pairs. The
    direction and the number were right and the attribution was wrong, which
    matters because the attribution is what a reader acts on: told the model
    is optimistic they would re-derive it, where what needs fixing is that
    the figure is quoted from an ordering the block cannot be built in.

    **The figure to quote for the block is 7.285 um UNDER its band**, and it
    used to be "20.605 um over". The model figures above are unchanged by
    that correction -- every one of them is arithmetic on row heights and
    guard rings, with no band in it -- which is what makes the band the only
    thing that moved. `scripts/tile-draft.py` grades the placed GDS against
    the strip's top edge and no longer reports an overrun: the DAC's top is
    153.855 against a 160.760 strip.
    """
    import itertools

    heights = _standalone_heights()
    height = _drawn("dac_switches")[1]
    assert height == pytest.approx(59.835, abs=0.01)

    order = [row for row in DRAWN_ORDER if row in heights]
    assert set(order) == set(heights), (
        f"the drawn order {DRAWN_ORDER} no longer names the rows {sorted(heights)}, so "
        "the configuration under test is not the one that was built"
    )

    as_built = _cost(heights, order, ("p",))
    assert as_built == pytest.approx(61.810, abs=0.05)
    # Conservative in the configuration that exists, which is the property a
    # floorplan bound has to have.
    assert as_built > height, (
        f"the model asks {as_built:.3f} um in drawn order and the block drew "
        f"{height:.3f} -- it has stopped being a bound, which is a real change and not "
        "a stale test"
    )
    assert as_built - height == pytest.approx(1.975, abs=0.05)

    quoted = min(_cost(heights, o, ("p",)) for o in itertools.permutations(sorted(heights)))
    assert quoted == pytest.approx(55.360, abs=0.05)
    assert height - quoted == pytest.approx(4.475, abs=0.05)
    # The gap is the reordering's and not the sharing's: both figures share p.
    assert as_built - quoted == pytest.approx(6.450, abs=0.05)

    # 66.120 - 59.835 = 6.285.
    under = _available() - height
    assert under == pytest.approx(6.285, abs=0.05), (
        f"the block as drawn is {under:.3f} um inside its band, and this is the figure to "
        "quote rather than either model figure"
    )
    assert under > 0.0, "the block no longer fits its band, which is a real change"

    # SUPERSEDED: 59.835 - 39.230 = 20.605, the figure this test asserted,
    # and 59.835 - 43.230 = 16.605, what the same stale line gives at today's
    # split. Neither is a property of the block.
    superseded_band, _notch = _superseded_band_and_notch()
    assert height - superseded_band[1] == pytest.approx(20.605, abs=0.05)


@needs_pdk
def test_six_rows_is_not_a_configuration_the_placer_can_produce() -> None:
    """The premise under every six-row figure in this file, measured.

    `DROPPED` removes `nl1` and `pl1`, which is the logic in one row-pair
    instead of two. CLAUDE.md's open finding reaches that by taking
    `GATE_GAP` from 3.200 um to 2.600 -- "2.600 wraps it once (widest row
    311.80)" -- and **the placer does not do that at 2.600 or at any other
    value.** Swept over every `RISER_COLUMNS` the constant can express, and
    down to its floor with the riser term removed entirely:

        GATE_GAP 3.800 (5 cols)   6 logic rows
        GATE_GAP 3.200 (today)    4 logic rows
        GATE_GAP 2.600 (3 cols)   4 logic rows   <- the finding's value
        GATE_GAP 2.000 (2 cols)   4 logic rows
        GATE_GAP 0.800 (floor)    4 logic rows

    It saturates at four and never reaches two. So the six-row figures --
    the committed 42.720 and the 38.770 the shared ring reaches -- describe
    a block that cannot be built, and the eight-row figures are the ones the
    floorplan has to answer to. That is unchanged by the band correction:
    the band now closes at eight rows, so the six-row figures are doubly
    hypothetical -- an unbuildable configuration against a lever nobody
    needs.

    **Two other things the finding says about this lever are also wrong.**
    2.600 um makes the block *wider*, 312.66 -> 349.94 um, past the 334.88
    strip, because `gate_escape` feeds the ladder's packing. And
    `tests/test_riser_columns.py` refuses the value independently: the DAC
    wants 287 risers over 94 gaps and three columns give 282.

    The arithmetic that would have caught it is one line. A row-pair holds
    the gate widths plus a gap between each; the widths sum to 229.030 um
    and there are 94 gates, so one row needs `229.030 + 93 * gap` and fits
    `LOGIC_ROW_WIDTH` only below about 0.978 um of gap -- less than the
    0.800 floor plus any riser column at all. The gap term is 93 times the
    gap and the lever moves the gap by 0.600, so it was never going to
    reach.
    """
    import json

    import analog
    import comparator_layout
    import dac_switch_place
    import devices
    import phase_gen_place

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

    original = phase_gen_place.GATE_GAP
    counts = {}
    try:
        for gap in (3.200, 2.600, 2.000, 0.800):
            phase_gen_place.GATE_GAP = gap
            _placed, baseline = dac_switch_place.place(found, sizes)
            counts[gap] = len([row for row in baseline if row.startswith(("nl", "pl"))])
    finally:
        phase_gen_place.GATE_GAP = original

    assert counts[3.200] == 4, "today's gap should give two logic row-pairs"
    assert all(count == 4 for count in counts.values()), (
        f"the logic row count moved with GATE_GAP: {counts}. If any value "
        "reaches two rows the logic collapse is available and every six-row "
        "figure in this file becomes the real one"
    )
    # The control: the constant does move the count, upward, so a flat
    # column here is not simply an instrument that cannot see the lever.
    #
    # It was 3.800 and had to be re-aimed. Merging each NOR's two halves into
    # one column roughly halves the column count, so the wrap gained a whole
    # gap step of headroom: 3.800 now wraps into four rows where it used to
    # force six, and the threshold is between 3.800 and 4.400. The control
    # *reported* that rather than passing quietly, which is the only reason
    # the shift was noticed -- a saturated column and a blind instrument look
    # identical, and this is the assertion that tells them apart.
    phase_gen_place.GATE_GAP = 4.400
    try:
        _placed, baseline = dac_switch_place.place(found, sizes)
        wider = len([row for row in baseline if row.startswith(("nl", "pl"))])
    finally:
        phase_gen_place.GATE_GAP = original
    assert wider == 6, (
        "a wider gate gap no longer costs a row-pair, so this test cannot "
        "tell a saturated count from a blind one"
    )
