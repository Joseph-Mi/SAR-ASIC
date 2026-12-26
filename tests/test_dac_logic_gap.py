"""What the DAC's logic gate gap buys, and what it costs in rows.

`phase_gen_place.GATE_GAP` reserves 3.200 um at **every** gate boundary so a
metal3 riser can leave. Measured on the DAC's logic that is 180 boundaries and
**576.00 um** -- 61% of all the empty space in those rows, against 290.60 um of
actual transistor. The reservation is the block's dominant use of width and
nothing held it to the demand.

What makes it worth a test rather than a note is that the logic sits one gate
boundary from fitting in **one** row-pair instead of two. At 3.200 the widest
row is 305.44 um and the order wraps twice; at 2.600 it is 311.80 and wraps
once, and the gap still holds three riser columns. Two guard-ringed rows is
18.530 um of block height, which is the difference between the DAC overflowing
the array's y-complement and fitting inside it.

The wrap arithmetic here is re-derived rather than called, because
`dac_switch_place.wrap` takes its gap from the module constant and cannot be
asked about another value. So the re-derivation is **checked against the real
function at the default gap** -- that control is what makes the other rows
evidence rather than arithmetic about itself, and it is the failure
`test_every_candidate_fits_interleaved_by_rows` is remembered for.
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

#: The value `phase_gen_place.GATE_GAP` has, and the value this file was
#: written to argue for. Kept apart because the second is this block's and the
#: first is shared with a block that is drawn and extracted.
#:
#: **The lever has been spent, and not by narrowing the gap.** The saving this
#: file exists to describe -- one logic row-pair instead of two, 18.530 um of
#: block height -- arrived from `column_of` instead: each NOR's two halves now
#: share a column, where `gate_of`'s `name[1:-1]` made `Xgn0n0` and `Xgn0p0`
#: two separate gates with one row empty in each. So the column count roughly
#: halved and the wrap came down at the gap it already had.
#:
#: What that leaves is headroom rather than a saving to take: the wrap
#: threshold moved from 3.800 to between 3.800 and 4.400, so today's 3.200 has
#: a whole gap step of margin where it used to sit one boundary from
#: overflowing. `WAS_ONE_PAIR` is kept as what the lever was worth before
#: something else delivered it.
TODAY = 3.200
WAS_ONE_PAIR = 2.600


def _parts():
    import json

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
    sizes = {
        key: tuple(value)
        for key, value in json.loads(
            (ROOT / "build" / "gapstudy" / "sizes.json").read_text()
        ).items()
    }
    return found, sizes


def _wraps_at(gap: float) -> tuple[int, float]:
    """Row-pairs the logic wraps into at `gap`, and the widest row, from the
    **real placer** rather than a re-derivation of it.

    This was hand-derived, because `dac_switch_place.wrap` takes its gap from
    the module constant and could not be asked about another value. The
    workaround needed a control -- that the derivation agreed with `wrap` at
    the default -- and when `measured_widths` gained the key that decides
    which devices share a column, the control earned its keep: with the key
    the placer actually uses, the derivation returns **1** row-pair where
    `wrap` returns 2.

    Rather than tune it back into agreement, it is gone. Patching the
    constant and calling the real function answers the same question with
    nothing left to drift, which is what `test_dac_floorplan.py` had been
    doing for the same constant all along.
    """
    import dac_switch_place
    import phase_gen_place

    found, sizes = _parts()
    original = phase_gen_place.GATE_GAP
    try:
        phase_gen_place.GATE_GAP = gap
        placed, baseline = dac_switch_place.place(found, sizes)
    finally:
        phase_gen_place.GATE_GAP = original

    rows = [row for row in baseline if row.startswith(("nl", "pl"))]
    widest = max(
        (max((x + w for x, _y, w, _h in placed.get(row, [])), default=0.0) for row in rows),
        default=0.0,
    )
    return len(rows) // 2, widest


@needs_pdk
def test_the_narrower_gap_is_no_longer_worth_anything():
    """What the 0.600 um was for, and why nothing needs it now.

    This file's claim was that the logic sat one gate boundary from fitting
    in one row-pair rather than two, and that 3.200 -> 2.600 was what bought
    it. Both halves were true when measured. The saving has since arrived by
    another route -- each NOR's halves sharing a column -- so the gap buys
    nothing, and the right thing to assert is that the two values now agree
    rather than to relax the figure until they do.

    Kept rather than deleted because the gap is shared with the phase
    generator, which is drawn and extracted: if anything widens it, the
    headroom this records is what says how much there is to give.
    """
    today_rows, today_widest = _wraps_at(TODAY)
    narrow_rows, _narrow_widest = _wraps_at(WAS_ONE_PAIR)

    assert today_rows == narrow_rows == 2, (
        f"the gap changes the wrap again: {today_rows} pairs at {TODAY} against "
        f"{narrow_rows} at {WAS_ONE_PAIR}. If the narrower value buys a row-pair "
        "once more, this file's lever is live and the reason it was spent has "
        "been undone"
    )

    import dac_switch_place

    assert today_widest <= dac_switch_place.LOGIC_ROW_WIDTH

    # The headroom, which is what replaced the saving. Both bounds matter: the
    # lower says today's value is not on a knife edge, the upper that the
    # instrument can still see the lever at all.
    assert _wraps_at(3.800)[0] == 2
    assert _wraps_at(4.400)[0] == 3, (
        "a wider gap no longer costs a row-pair anywhere in the sweep, so this "
        "test cannot tell headroom from an instrument that has stopped reading "
        "the gap"
    )


@needs_pdk
def test_the_narrower_gap_still_holds_more_than_one_riser_column():
    """A gap that collapses the rows and cannot route is not a saving."""
    import input_switch_route
    import sky130

    def columns(gap: float) -> int:
        usable = gap - 2 * input_switch_route.RISER_REACH - sky130.METAL3_SPACING
        return int(usable / input_switch_route.RISER_PITCH) + 1

    assert columns(WAS_ONE_PAIR) >= 3, (
        f"a {WAS_ONE_PAIR} um gap holds {columns(WAS_ONE_PAIR)} riser columns, which is "
        "fewer than the three the measured demand of 2.65 per gap needs"
    )
    # The control: a gap that is genuinely too narrow must report so.
    assert columns(0.800) < 2


@needs_pdk
def test_the_reservation_is_most_of_the_logics_width():
    """The figure the record quotes, measured rather than restated."""
    import dac_switch_place

    found, sizes = _parts()
    placed, _ = dac_switch_place.place(found, sizes)
    logic = {name: value for name, value in placed.items() if "l" in value[0]}
    device = sum(sizes[name][0] for name in logic)
    air = 0.0
    for row in {value[0] for value in logic.values()}:
        here = [(placed[n][1], placed[n][1] + sizes[n][0]) for n in logic if placed[n][0] == row]
        air += (max(b for _, b in here) - min(a for a, _ in here)) - sum(b - a for a, b in here)
    boundaries = len(logic) - len({value[0] for value in logic.values()})
    reserved = TODAY * boundaries
    assert device == pytest.approx(290.60, abs=0.5)
    assert reserved / air > 0.5, (
        f"the gate gap reserves {reserved:.1f} um of the {air:.1f} um of air in "
        "the logic rows; the record says it is the dominant term and it is not"
    )
