"""The input switches' drawing study, held to its own claims.

The committed table is read, never regenerated: its circuit half is six
ngspice decks and about five minutes, and `make switch-study` is what
produces it. What is checked here is that the table says what the module's
reasoning says, and that the reasoning can fail -- the arithmetic axes are
recomputed outright, because they cost nothing.
"""

from __future__ import annotations

import os
import re

import pytest

import switch_study

#: Locally defined, like every other file here: `pytest.mark.needs_pdk` is
#: an inert custom mark in a project that declares no markers, so it skips
#: nothing and the tests fail instead on a runner without the process.
needs_pdk = pytest.mark.skipif(
    not os.environ.get("PDK_ROOT"),
    reason="the sky130 parameters are read out of the PDK",
)
pytestmark = needs_pdk

BASELINE = switch_study.BASELINE


@pytest.fixture(scope="module")
def table() -> str:
    if not BASELINE.exists():
        pytest.skip(f"{BASELINE} has not been generated; run `make switch-study`")
    return BASELINE.read_text()


@pytest.fixture(scope="module")
def widths():
    return [w for _, _, w in switch_study.flavours(switch_study.block_devices())]


def test_charge_injection_cannot_choose_a_finger_width(widths):
    """Axis 3, and the reason it is written down at all.

    Dividing a channel into fingers does not change `W*L`, so charge
    injection is the same at every width. An axis that cannot discriminate
    is reported as such rather than weighed: DD-16 records three wrong unit
    sizes in a row, each from promoting a flat axis to decisive.
    """
    area = switch_study.gate_area(widths)
    assert area == pytest.approx(230.4), f"the block's gate area is {area}, not 230.4"
    # The control for this test: the function must have no finger argument
    # to give, so the claim is structural and not a coincidence of numbers.
    assert "finger" not in switch_study.gate_area.__code__.co_varnames, (
        "gate_area takes a finger argument, so the flatness above is a measurement "
        "and this test should assert it across widths rather than assert the shape"
    )


def test_folding_at_all_is_what_the_junction_buys(widths):
    """Axis 1: 1.9x for folding, 1.08x for the width. Both asserted.

    The first is the "twice the junction a drawn device would have" finding
    measured on this block; the second is why this axis does not choose.
    """
    netlisted = switch_study.netlisted_junction(switch_study.block_devices())
    assert netlisted == pytest.approx(890.9, abs=0.1)
    drawn = {fw: switch_study.drawn_junction(widths, fw) for fw in (1.0, 2.0, 5.0, 10.0)}
    assert netlisted / drawn[1.0] == pytest.approx(1.97, abs=0.02), (
        f"folding saves {netlisted / drawn[1.0]:.3f}x, not the ~1.97 recorded"
    )
    assert switch_study.spans(drawn) < 1.1, (
        f"the junction now spans {switch_study.spans(drawn):.3f}x across finger "
        "widths, so it has become able to choose one and the study's reasoning "
        "needs redoing rather than its numbers updating"
    )


def test_the_junction_favours_narrow_fingers(widths):
    """Weakly, and in the same direction as on-resistance -- which is the
    only reason the two axes do not have to be traded off."""
    drawn = {fw: switch_study.drawn_junction(widths, fw) for fw in (1.0, 2.0, 5.0, 10.0)}
    assert drawn[1.0] < drawn[2.0] < drawn[5.0] < drawn[10.0], (
        f"more fingers no longer shares more diffusion: {drawn}"
    )


def _column(table: str, head: str, kind: str) -> dict[float, float]:
    """The `worst` column of one flavour's axis-2 block."""
    found = {}
    section = table.split(head)[1] if head in table else ""
    for line in section.splitlines():
        m = re.match(
            rf"^\s+{kind}fet\s+([\d.]+)" + r"\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)"
            r"\s+([-\d.]+)\s+([-\d.]+)\s*$",
            line,
        )
        if m:
            found[float(m.group(1))] = float(m.group(5))
    return found


def test_on_resistance_is_the_axis_that_decides(table):
    """Axis 2, read off the committed table: the pfet spans far more than
    either other axis, and it is the pfet that carries the top of the
    range."""
    pfet = _column(table, "AXIS 2", "p")
    assert len(pfet) == len(switch_study.WIDTHS), (
        f"the table has {len(pfet)} pfet rows against {len(switch_study.WIDTHS)} widths"
    )
    span = max(pfet.values()) / min(pfet.values())
    assert span > 2.0, (
        f"the pfet's R*W spans only {span:.2f}x, so on-resistance no longer decides "
        "this and the study has no deciding axis left"
    )
    assert min(pfet, key=pfet.get) == min(switch_study.WIDTHS), (
        "the narrowest finger is no longer the best on-resistance, which reverses the decision"
    )


def test_the_control_is_flat_where_the_governing_rows_are_not(table):
    """What makes the slope above a property of the bias and not of the
    instrument.

    Strongly on, R*W is nearly flat and lands on the magnitude the top
    switch's sizing run reports. Weakly on, it spans several times that. If
    the control ever slopes as much as the governing rows, the instrument is
    reading width where it should read bias, and every number here is its
    own artifact.
    """
    rows = {}
    section = table.split("CONTROL")[1]
    for line in section.splitlines():
        m = re.match(r"^\s+([np])fet\s+(.*?)\s+([\d.]+)x\s*$", line)
        if m:
            rows[m.group(1)] = (
                [float(v) for v in m.group(2).split()],
                float(m.group(3)),
            )
    assert set(rows) == {"n", "p"}, f"the control has rows {sorted(rows)}"
    governing = {k: _column(table, "AXIS 2", k) for k in ("n", "p")}
    for kind in ("n", "p"):
        values, span = rows[kind]
        assert len(values) == len(switch_study.WIDTHS)
        worst = max(governing[kind].values()) / min(governing[kind].values())
        assert span < worst, (
            f"the {kind}fet control spans {span:.2f}x against the governing rows' "
            f"{worst:.2f}x -- the control is no longer flatter, so the width "
            "dependence is the instrument and not the bias"
        )
    assert rows["n"][1] < 2.0, (
        f"the nfet control spans {rows['n'][1]:.2f}x; strongly on, R*W is supposed "
        "to be nearly flat, and the top switch's run reads 1372/1304/1308 ohm.um"
    )


def test_the_table_states_the_conditions_it_was_taken_at(table):
    """A committed artifact states its settings, not the name of the rule
    that chose them -- the lesson `threshold_baseline.txt` taught by
    omitting its clock for months."""
    for needed in ("governing", "control", "corners", "probe across the switch"):
        assert needed in table, f"the table never states its {needed}"
    for corner, vdd, temp in switch_study.CORNERS:
        assert f"{corner} {vdd:g} V {temp:g} C" in table, (
            f"the corner {corner}/{vdd}/{temp} is measured but not recorded"
        )


def test_the_block_sets_no_finger_override(table):
    """The conclusion, asserted where a reader meets it.

    `comparator_layout.drawn_fingers` folds `m` into fingers by default,
    which is 512 fingers of 1 um -- the unit width, and what the benches
    netlist. So the drawn on-resistance is the one every measurement in this
    repository was taken at. If a `FINGERS` override ever appears for this
    block, the acceptance was re-based without anyone saying so.
    """
    import pathlib

    script = pathlib.Path(switch_study.__file__).parent.parent / "scripts"
    override = script / "input-switch-layout.py"
    if not override.exists():
        pytest.skip("the input switch layout generator does not exist yet")
    assert "FINGERS" not in override.read_text(), (
        "the input switches now override the drawn finger count. The study says the "
        "unit width wins on on-resistance by 3.84x and on junction weakly, and that "
        "drawing at the unit keeps R identical to the benches -- so an override is a "
        "change to the corner acceptance and wants saying out loud"
    )
