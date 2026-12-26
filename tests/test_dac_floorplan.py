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

**Two levers help a great deal and do not close it; a third one does.**
Splitting the block into separately ringed rows recovers area and not
height. Packing the logic into one row-pair instead of two
(`test_dac_logic_gap`) removes `nl1` and `pl1`, 18.530 um of row. Together
they take the requirement from 63.260 to 42.720 um -- against 39.230
available, **over by 3.490**.

The third is a guard ring enclosing two stacked rows instead of one. The
block shares its pfet switch pair, which pays `2 * ring_allowance` once and
holds the two rows apart by their rails -- `2 * outside_reach + RAIL_GAP`
= 1.060 um -- rather than by `row_gap`'s 1.630. That is **7.900 um off the
eight-row requirement**, 63.260 -> 55.360, drawn and gated: the block
measures 319.07 x 59.835, DRC clean on all decks and LVS matching uniquely.

**It is not enough, because eight rows is what the block can be.** Against
39.230 um of band the eight-row requirement is over by **16.130**. The six-
row figures below -- the committed 42.720 and the 38.770 the shared ring
reaches, which would close it by 0.460 -- rest on collapsing the logic into
one row-pair, and
`test_six_rows_is_not_a_configuration_the_placer_can_produce` measures that
this does not happen at the value the finding names, at any value the
constant can express, or at its floor. The logic row count saturates at
four. So the six-row row of this table has always described a block nobody
can build; the previous version of this file reached the right conclusion
from it, and reading the shared ring into the same row briefly reached the
wrong one.

The arithmetic that settles it is one line: a row-pair holds 229.030 um of
gate width plus a gap between each of 94 gates, so one row needs
`229.030 + 93 * gap` and fits `LOGIC_ROW_WIDTH` only below about 0.978 um
of gap -- under the 0.800 floor plus a single riser column. The lever moves
the gap by 0.600 and the gap is multiplied by 93.

The nfet pair could share too, and does not. The gap a ring gives back is
also a metal4 routing channel: sharing both pairs takes the ladder's three
channels from 6, 6, 8 tracks to 2, 6, 2, and 13 nets want one. That would
be another 2.700 um if `ladder_lanes` ever packed its lanes instead of
giving each net a track -- its own docstring says the spans need only three
tracks and that "thirteen nets into twenty needs no cleverness", a premise
sharing has now falsified.

**The stacking cost is why, and it was the thing left unmeasured.** Six pieces
have five boundaries and `input_switch_guard.row_gap` is exactly "clearance
between this row's ring and the next row's": 0.380 for an n-flavour row, but
**1.630** for a p-flavour one, which owes `nwell.2a` plus the well reaching
past its own ring at each side. Three of the six rows are pfet rows, so no
ordering avoids three expensive boundaries: the best order costs 5.650 um and
the worst 8.150, and ordering is therefore worth 2.500 um rather than the
margin. An earlier reading of this charged `IMPLANT_SPACING`'s 0.38 at every
boundary and concluded the block fits with 2.160 to spare; that constant is
one *term* of `row_gap` and the maximum is what applies.

**So the result is still a bound on the digital half, and the declared split
does not clear it.** Eight rows with the pfet pair shared need 55.360 um, so
`DIGITAL_HEIGHT` must be **<= 53.870** against a declared 70.00. The shared
ring is worth 7.900 um of that bound. Six rows would put it at 70.460 and
clear the split, which is what makes the logic collapse worth having if a
route to it is ever found -- but no value of `GATE_GAP` is that route. The figures use
`ring_allowance`'s **reserved** 3.380 um per row where the drawn ring measures
about 2.640, so this is the pessimistic accounting and the real bound is
looser.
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
#: The comparator, which shares the DAC's band and is why that band's clear
#: width is not the strip's. Read from its own streamed GDS like the rest.
COMPARATOR = (25.770, 33.595)

#: The order the block's rows are actually drawn in, which is what any cost
#: figure has to be evaluated at before it is quoted. A minimum over every
#: ordering is not a figure for this block.
DRAWN_ORDER = ("n0", "n1", "p0", "p1", "nl0", "pl0", "nl1", "pl1")
#: The narrowest row the DAC's ladder can be packed into.
NARROWEST_DAC_ROW = 255.680
#: The two logic rows a single row-pair removes.
DROPPED = ("nl1", "pl1")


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


def _available() -> float:
    import template

    return template.analog_strip()[1] - ARRAY[1] - PHASE_GEN[1]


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
    which is the control: it must still return 63.260 and 42.720.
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
def test_neither_lever_alone_nor_both_together_close_the_band():
    """What each lever is worth, and that the pair still misses."""
    import itertools

    heights = _standalone_heights()
    assert set(DROPPED) <= set(heights)
    available = _available()
    assert available == pytest.approx(39.230, abs=0.01)

    def best(rows, share=()):
        return min(_cost(heights, o, share) for o in itertools.permutations(rows))

    six_rows = [row for row in sorted(heights) if row not in DROPPED]
    eight = best(sorted(heights))
    six = best(six_rows)

    # The control: with no ring shared this is the model the finding was
    # written with, and it must still return the committed figures. A third
    # lever that moves them would mean the lever is not what changed.
    assert eight == pytest.approx(63.260, abs=0.05)
    assert six == pytest.approx(42.720, abs=0.05)
    assert eight > available and six > available, (
        "the first two levers close the band on their own now, which they did "
        "not: over by 3.490. Something moved that is not the shared ring"
    )
    # The lever is large and is not enough, which was the whole result.
    assert eight - six > 18.0

    # The third lever, on the same six rows, would close it -- and the six
    # rows are the part that does not exist. See
    # `test_six_rows_is_not_a_configuration_the_placer_can_produce`.
    shared = best(six_rows, ("p",))
    assert shared == pytest.approx(38.770, abs=0.05)
    assert shared < available, (
        "six rows with the pfet pair shared no longer come in under the band, "
        "which is the hypothetical this file reports; the real figure is the "
        "eight-row one below"
    )

    # **What the block can actually be built as is eight rows**, and there the
    # shared ring is worth 7.900 um against a 24.030 um shortfall.
    eight_shared = best(sorted(heights), ("p",))
    assert eight_shared == pytest.approx(55.360, abs=0.05)
    assert eight_shared - available == pytest.approx(16.130, abs=0.05), (
        "the real, buildable requirement has moved; this is the number the "
        "floorplan is actually over by"
    )


@needs_pdk
def test_the_stacking_cost_is_the_pfet_rows_and_ordering_cannot_avoid_it():
    """Three pfet rows mean three expensive boundaries whatever the order."""
    import itertools

    import input_switch_guard

    heights = _standalone_heights()
    six = [row for row in sorted(heights) if row not in DROPPED]

    def gaps(order):
        return sum(
            max(input_switch_guard.row_gap(a), input_switch_guard.row_gap(b))
            for a, b in zip(order, order[1:], strict=False)
        )

    best = min(gaps(o) for o in itertools.permutations(six))
    worst = max(gaps(o) for o in itertools.permutations(six))
    assert best == pytest.approx(5.650, abs=0.01)
    assert worst == pytest.approx(8.150, abs=0.01)
    # The control: ordering matters, but far less than the shortfall, so it
    # is not the lever. If this ever inverts, ordering becomes the answer.
    shortfall = (
        min(sum(heights[r] for r in o) + gaps(o) for o in itertools.permutations(six))
        - _available()
    )
    assert worst - best < shortfall + 1.0, (
        "ordering now swings more than the shortfall, so choosing the order "
        "could close the band on its own and this test has the wrong subject"
    )
    # And that the expensive boundary really is the pfet rule, not implant.
    assert input_switch_guard.row_gap("p0") > input_switch_guard.row_gap("n0")
    assert set(input_switch_guard.IMPLANT_SPACING.values()) == {0.38}


@needs_pdk
def test_the_result_is_a_bound_on_the_digital_half():
    """What the two levers actually buy, stated as the number that decides."""
    import itertools

    import template

    heights = _standalone_heights()
    six = [row for row in sorted(heights) if row not in DROPPED]
    # Eight rows, because that is what the placer produces. Six would put the
    # bound at 70.460 and is the hypothetical, not the block.
    rows = sorted(heights)
    need = min(_cost(heights, o, ("p",)) for o in itertools.permutations(rows))
    bound = template.DIGITAL_HEIGHT - (need - _available())
    assert bound == pytest.approx(53.870, abs=0.05)
    assert bound < template.DIGITAL_HEIGHT, (
        f"the bound is {bound:.3f} um against a declared "
        f"{template.DIGITAL_HEIGHT}, so the band closes as the block is drawn "
        "-- say what changed"
    )
    # The shared ring is worth 7.900 um of it, which is the lever's size
    # stated as the number that decides rather than as a height.
    unshared = min(_cost(heights, o) for o in itertools.permutations(rows))
    assert bound - (template.DIGITAL_HEIGHT - (unshared - _available())) == pytest.approx(
        7.900, abs=0.05
    )
    # And six rows would clear the declared split, which is what would make
    # the logic collapse worth having if it were ever reachable.
    six_need = min(_cost(heights, o, ("p",)) for o in itertools.permutations(six))
    assert template.DIGITAL_HEIGHT - (six_need - _available()) == pytest.approx(70.460, abs=0.05)


#: The free region is an L, and these are its two parts. Derived rather than
#: declared: the band is what is left above the taller of the two bottom
#: blocks, the notch is what is left above the shorter one.
def _band_and_notch() -> tuple:
    import template

    width, height = template.analog_strip()
    band = (width, height - ARRAY[1] - PHASE_GEN[1])
    notch = (width - ARRAY[0], ARRAY[1] - INPUT_SWITCHES[1])
    return band, notch


def test_the_free_region_is_an_l_and_the_notch_is_real_area():
    band, notch = _band_and_notch()
    assert band == pytest.approx((334.88, 39.230), abs=0.01)
    assert notch == pytest.approx((135.710, 13.320), abs=0.01)
    assert notch[0] * notch[1] == pytest.approx(1807.7, abs=1.0)
    # And it is unreachable by a whole row, which is why it went unused.
    assert NARROWEST_DAC_ROW > notch[0]


@needs_pdk
def test_a_row_cut_in_two_fits_the_notch_and_closes_the_band():
    """The result: the L closes the floorplan with no change to the digital half."""
    import input_switch_guard

    heights = _standalone_heights()
    lengths = _row_lengths()
    band, notch = _band_and_notch()
    six = [row for row in sorted(heights) if row not in DROPPED]

    def stacked(row: str) -> int:
        one = heights[row]
        two = 2 * one + input_switch_guard.row_gap(row)
        return 2 if two <= notch[1] else (1 if one <= notch[1] else 0)

    def height_of(lengths_by_row) -> float:
        bands = []
        for row, length in lengths_by_row.items():
            bands += [row] * int(-(-length // band[0])) if length > 0 else []
        bands.sort(key=lambda r: heights[r], reverse=True)
        return sum(heights[r] for r in bands) + sum(
            max(input_switch_guard.row_gap(a), input_switch_guard.row_gap(b))
            for a, b in zip(bands, bands[1:], strict=False)
        )

    plain = {row: lengths[row] for row in six}
    assert height_of(plain) > band[1], "the band already closes without the notch"

    # p1 is the row to move: it is one branch's pfet segments, so it is both
    # the cheapest to exile and the one whose band costs an expensive pfet
    # boundary. Those are independent facts about the last row of the order.
    assert stacked("p1") == 2
    assert lengths["p1"] <= 2 * notch[0], (
        f"p1 is {lengths['p1']:.2f} um and the notch holds "
        f"{2 * notch[0]:.2f}, so it no longer leaves the band whole"
    )
    moved = dict(plain, p1=0.0)
    assert height_of(moved) <= band[1], (
        f"with p1 in the notch the band needs {height_of(moved):.3f} um "
        f"against {band[1]:.3f}, so the L no longer closes it"
    )
    # The control: a row that cannot stack twice in the notch must not close
    # it, or the test is insensitive to which row is moved.
    assert stacked("nl0") == 1
    assert height_of(dict(plain, nl0=max(0.0, plain["nl0"] - notch[0]))) > band[1]


@needs_pdk
def test_the_row_that_closes_it_is_the_cheapest_one_to_move():
    """Two signal nets and two rails, because p1 holds one branch."""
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
    were the strip's. It is not: the comparator sits at x 0 to 25.770 in the
    same band, so the clear run above it is 309.110 um. The block was 319.070
    wide and missed by 9.960 in a dimension no lever in this file touches,
    because every one of them trades rows against height.

    That was the free-rectangle error once more, from the other side: the band
    had the area and nearly the height, and not a *rectangle* of the block's
    shape. Three documents here record making exactly that mistake before
    (`docs/floorplan.md` on the array's pitch, DD-19 on the capacitor band,
    and the DAC area finding on the region beside the comparator).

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
    clear = strip_width - COMPARATOR[0]
    assert clear == pytest.approx(309.110, abs=0.01)

    import floorplan

    block = next(b for b in floorplan.BLOCKS if b.name == "dac_switches")
    assert block.drawn[0] <= clear, (
        f"the DAC is {block.drawn[0]:.3f} um wide against the band's {clear:.3f} "
        "-- the width axis has reopened"
    )
    assert clear - block.drawn[0] == pytest.approx(27.545, abs=0.01)


@needs_pdk
def test_what_is_optimistic_is_the_minimisation_and_not_the_cost_model():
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

    The figure to quote for the block remains **20.605 um** over its band,
    measured from the drawn GDS and reported independently by
    `scripts/tile-draft.py` as `OVER THE STRIP BY 20.61`.
    """
    import itertools

    import floorplan

    drawn = next(b for b in floorplan.BLOCKS if b.name == "dac_switches")
    assert drawn.drawn is not None, "the DAC has no drawn footprint to grade against"
    height = drawn.drawn[1]
    assert height == pytest.approx(59.835, abs=0.01)

    heights = _standalone_heights()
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

    over = height - _available()
    assert over == pytest.approx(20.605, abs=0.05), (
        f"the block as drawn is {over:.3f} um over its band, and this is the figure to "
        "quote rather than either model figure -- tile-draft.py reports the same 20.61 "
        "from the placed GDS"
    )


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
    floorplan has to answer to.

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
