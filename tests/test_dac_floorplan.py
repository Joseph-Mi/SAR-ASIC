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

**Two levers help a great deal and still do not close it.** Splitting the
block into separately ringed rows recovers area and not height. Packing the
logic into one row-pair instead of two (`test_dac_logic_gap`) removes `nl1`
and `pl1`, 18.530 um of row. Together they take the requirement from 63.260
to 42.720 um -- against 39.230 available, **over by 3.490**.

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

**So the result is a bound on the digital half, not a pass.** Six rows need
42.720 um, so `DIGITAL_HEIGHT` must be **<= 66.510** -- against 59.551 for
the block as drawn today, which is what the two levers buy. The figures use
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

    import input_switch_guard

    heights = _standalone_heights()
    assert set(DROPPED) <= set(heights)
    available = _available()
    assert available == pytest.approx(39.230, abs=0.01)

    def cost(order):
        rows = sum(heights[row] for row in order)
        gaps = sum(
            max(input_switch_guard.row_gap(a), input_switch_guard.row_gap(b))
            for a, b in zip(order, order[1:], strict=False)
        )
        return rows + gaps

    eight = min(cost(o) for o in itertools.permutations(sorted(heights)))
    six_rows = [row for row in sorted(heights) if row not in DROPPED]
    six = min(cost(o) for o in itertools.permutations(six_rows))

    assert eight == pytest.approx(63.260, abs=0.05)
    assert six == pytest.approx(42.720, abs=0.05)
    assert eight > available and six > available, (
        f"six rows now come to {six:.3f} um against {available:.3f} available, "
        "so the band closes and this finding should be withdrawn"
    )
    # The lever is large and is not enough, which is the whole result.
    assert eight - six > 18.0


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

    import input_switch_guard
    import template

    heights = _standalone_heights()
    six = [row for row in sorted(heights) if row not in DROPPED]
    need = min(
        sum(heights[r] for r in o)
        + sum(
            max(input_switch_guard.row_gap(a), input_switch_guard.row_gap(b))
            for a, b in zip(o, o[1:], strict=False)
        )
        for o in itertools.permutations(six)
    )
    bound = template.DIGITAL_HEIGHT - (need - _available())
    assert bound == pytest.approx(66.510, abs=0.05)
    assert bound < template.DIGITAL_HEIGHT, (
        "the bound now reaches the declared digital height, so the floorplan "
        "closes as declared and this file should say so"
    )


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
