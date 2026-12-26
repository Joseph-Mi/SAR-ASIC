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

#: The value `phase_gen_place.GATE_GAP` has, and the value at which the DAC's
#: logic wraps into one row-pair. Kept apart because the second is this
#: block's and the first is shared with a block that is drawn and extracted.
TODAY = 3.200
ONE_PAIR = 2.600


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
    """Rows the gate order wraps into at `gap`, and the widest one."""
    import dac_switch_place
    import phase_gen_place

    found, sizes = _parts()
    body = dac_switch_place.logic_lines(found)
    widths = phase_gen_place.measured_widths(body, sizes, gap=gap)
    order = dac_switch_place.slice_order(widths)
    rows, used, widest = 1, 0.0, 0.0
    for gate in order:
        if used + widths[gate] > dac_switch_place.LOGIC_ROW_WIDTH:
            widest, rows, used = max(widest, used), rows + 1, 0.0
        used += widths[gate]
    return rows, max(widest, used)


@needs_pdk
def test_the_hand_wrap_agrees_with_the_real_one_at_the_gap_it_uses():
    """The control. Without it the rows below are arithmetic about itself."""
    import dac_switch_place
    import phase_gen_place

    assert phase_gen_place.GATE_GAP == pytest.approx(TODAY, abs=1e-9)
    found, sizes = _parts()
    body = dac_switch_place.logic_lines(found)
    order = dac_switch_place.slice_order(phase_gen_place.measured_widths(body, sizes))
    real = len(dac_switch_place.wrap(body, order, sizes))
    assert _wraps_at(TODAY)[0] == real, (
        f"the re-derivation gives {_wraps_at(TODAY)[0]} rows where "
        f"dac_switch_place.wrap gives {real}, so it is not modelling wrap"
    )


@needs_pdk
def test_the_logic_is_one_boundary_from_fitting_in_a_single_row_pair():
    today_rows, today_widest = _wraps_at(TODAY)
    pair_rows, pair_widest = _wraps_at(ONE_PAIR)
    assert today_rows == 2, f"the logic wraps into {today_rows} pairs at {TODAY}"
    assert pair_rows == 1, (
        f"the logic still wraps into {pair_rows} pairs at {ONE_PAIR} um, so the "
        "0.600 um this decision rests on no longer collapses the block"
    )
    # And it is close, which is the point: a knife edge, not a comfortable win.
    import dac_switch_place

    assert today_widest <= dac_switch_place.LOGIC_ROW_WIDTH
    assert pair_widest <= dac_switch_place.LOGIC_ROW_WIDTH


@needs_pdk
def test_the_narrower_gap_still_holds_more_than_one_riser_column():
    """A gap that collapses the rows and cannot route is not a saving."""
    import input_switch_route
    import sky130

    def columns(gap: float) -> int:
        usable = gap - 2 * input_switch_route.RISER_REACH - sky130.METAL3_SPACING
        return int(usable / input_switch_route.RISER_PITCH) + 1

    assert columns(ONE_PAIR) >= 3, (
        f"a {ONE_PAIR} um gap holds {columns(ONE_PAIR)} riser columns, which is "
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
