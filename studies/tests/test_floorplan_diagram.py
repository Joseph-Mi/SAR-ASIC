"""The floorplan figure, held to drawing and to reading its sources.

A figure script fails silently -- nobody runs it between the day it is
written and the day someone wants the picture. These render it, and then
check the thing that matters more: that every quantity on it is read from
whatever measured it, rather than typed in beside it.

That second half is the point. A diagram is the easiest place in a project
to state a number nothing can contradict, and this repository has the scars:
`docs/floorplan.md` carried an array height wrong by twenty-three micrometres
and a digital split wrong by sixty, both of which read as facts.
"""

from __future__ import annotations

import pathlib

import pytest

import floorplan
import floorplan_diagram
import template

MIN_BYTES = 10_000


@pytest.fixture(autouse=True)
def drawing():
    pytest.importorskip("matplotlib")


@pytest.mark.parametrize("figure", floorplan_diagram.FIGURES, ids=lambda f: f.__name__)
def test_every_figure_draws(figure, tmp_path):
    drawn = figure(tmp_path)
    assert drawn.is_file()
    assert drawn.stat().st_size > MIN_BYTES, f"{drawn.name} came out suspiciously small"


def test_no_figure_is_defined_and_then_never_drawn():
    defined = {
        value
        for name, value in vars(floorplan_diagram).items()
        if callable(value) and name.endswith("_figure")
    }
    assert defined == set(floorplan_diagram.FIGURES)


def test_the_digital_baseline_parses_to_every_module_the_rtl_has():
    """A parse that silently drops rows is the failure mode here.

    The first version of `area_report.py` matched three modules of eight,
    because a parameterised module's yosys name carries both backslashes and
    single quotes. It wrote a baseline that looked complete -- a header, a
    rule, a total -- and was missing the two largest blocks after the
    register file.
    """
    modules = dict((name, area) for name, area, _ in floorplan_diagram.digital_modules())
    rtl = {path.stem for path in (pathlib.Path(__file__).parents[2] / "hdl/rtl").glob("*.v")}
    assert rtl, "no RTL found to check the baseline against"
    # Two files in hdl/rtl are not part of this hierarchy and must not be
    # expected in a baseline of it. `tt_um_josephmi_sar_adc` is the tile top,
    # which *instantiates* sar_top and is therefore above it; `sar_analog` is
    # the analog half's black box -- a port list with nothing behind it, so
    # it maps to no cells at all. Naming them here, with the reason, rather
    # than filtering by a pattern that would also hide a module that went
    # genuinely missing.
    outside = {"tt_um_josephmi_sar_adc", "sar_analog"}
    missing = rtl - outside - modules.keys()
    assert not missing, f"the baseline names no area for {sorted(missing)}"
    assert not (modules.keys() & outside), (
        "the baseline reports area for a module outside the sar_top hierarchy"
    )
    assert all(area > 0 for area in modules.values())


def test_the_placed_area_is_larger_than_the_synthesis_estimate():
    """Because placement adds area, and the ratio is the thing not to guess.

    It was guessed at 1.4x once, in the argument that set the digital split
    to 130 um. Bounded rather than pinned, because the figure only needs the
    direction and a tight assertion here would fail on a resynthesis that
    changed nothing anyone cares about.
    """
    placed, utilisation = floorplan_diagram.digital_placed()
    synth = sum(area for _, area, _ in floorplan_diagram.digital_modules())
    assert placed > synth, "placed cells came out smaller than the synthesis estimate"
    assert 1.2 < placed / synth < 3.5
    assert 0.0 < utilisation < 1.0


def test_the_figure_reads_the_die_from_the_vendored_template():
    """Not from a constant of its own, which is what would go stale."""
    width, height = template.die_area()
    assert (width, height) == pytest.approx((334.88, 225.76))
    assert template.analog_strip()[1] == pytest.approx(height - template.DIGITAL_HEIGHT)


def test_the_dac_estimate_the_figure_draws_is_the_declared_one():
    """And the declared one is checked against the netlist elsewhere, so the
    figure is not the only reader of a number it also displays."""
    assert floorplan_diagram.dac_estimates() == floorplan.DAC_ESTIMATE_UM2


def test_the_boundary_wire_count_comes_from_the_frozen_interface():
    """Sixteen wires, and the figure must not be where that is written down."""
    from interface import PORTS

    down, up = floorplan_diagram.boundary_signals()
    assert up == 2, "the comparator returns cmp_out and cmp_out_n (DD-04)"
    assert down == sum(
        p.width for p in PORTS if p.direction == "in" and p.name not in ("vin", "vref", "vcm")
    )
    assert down == 14


def test_the_shelf_pack_refuses_a_block_wider_than_its_region():
    """A silent overflow would draw a block outside the strip, which reads as
    a finding rather than as a bug in the picture."""
    with pytest.raises(ValueError, match="wide"):
        floorplan_diagram.shelf_pack([("wide", 500.0, 10.0)], 334.88)


def test_the_packed_blocks_are_the_ledger_and_fit_the_strip():
    """The shelf packer draws the figure; it does not decide whether we fit.

    This asserted `shelf_pack(...) <= height` and failed at 176.37 um of a
    155.76 strip -- while the tile is drawn, placed and DRC clean at that very
    split. Nothing had regressed. Replaying the packer over every commit that
    touched the ledger puts the break at the one that gave the DAC switches a
    footprint: a block 281.6 um wide and 59.8 tall cannot share a shelf with
    the array, so it costs two shelves, and no later narrowing recovered it.

    Shelf packing is a heuristic; corner-point placement is exact for
    rectangles. So the packer failing says nothing about the strip. What this
    was reaching for -- do the drawn blocks fit? -- is asserted below against
    the committed arrangement, which is the stronger claim: a layout that
    exists rather than one a heuristic can find.
    """
    width, _ = template.analog_strip()
    boxes = [(b.name, b.drawn[0], b.drawn[1]) for b in floorplan.drawn()]
    packed, used = floorplan_diagram.shelf_pack(boxes, width)
    assert {name for name, *_ in packed} == {b.name for b in floorplan.drawn()}
    assert used > 0
    assert sum(w * h for _, _, _, w, h in packed) == pytest.approx(floorplan.drawn_area())


def test_the_committed_arrangement_fits_the_strip_and_does_not_overlap():
    """The witness: a placement that exists, against the ledger's footprints.

    Fails if a block grows past where it is placed, if two are moved onto
    each other, or if the digital half takes height the strip cannot spare --
    none of which a packer run on footprints alone can see.
    """
    width, height = template.analog_strip()
    placed = floorplan.placed()
    assert {p[0] for p in placed} == {b.name for b in floorplan.drawn()}

    # A tolerance, because a block placed FLUSH with an edge fails an exact
    # comparison on arithmetic alone: the glue sat at 140.520 with a height
    # of 20.240, and in binary that sum is 160.76000000000002 against a strip
    # of 160.76. It is centred in its gap now and no block is flush, so
    # nothing in the ledger needs this today -- which is exactly when a
    # tolerance gets deleted and the next flush block fails on arithmetic.
    # Half a database unit is 0.0025 um, so 1e-9 is four million times finer
    # than anything that can be drawn and cannot hide a real overhang.
    grid = 1e-9
    for name, x0, y0, x1, y1 in placed:
        assert x0 >= -grid and y0 >= -grid, f"{name} starts outside the strip"
        assert x1 <= width + grid, f"{name} reaches {x1:.3f} past the {width:.2f} strip"
        assert y1 <= height + grid, f"{name} reaches {y1:.3f} past the {height:.2f} strip"

    for i, (an, ax0, ay0, ax1, ay1) in enumerate(placed):
        for bn, bx0, by0, bx1, by1 in placed[i + 1 :]:
            apart = ax1 <= bx0 or bx1 <= ax0 or ay1 <= by0 or by1 <= ay0
            assert apart, f"{an} and {bn} overlap"


def test_the_witness_would_notice_a_block_that_outgrew_its_place():
    """Control: the check above is only worth having if it can fail.

    A placement test that passes whatever the footprints are is the shape
    this file just removed, so the guard is asserted rather than assumed.
    """
    width, height = template.analog_strip()
    placed = floorplan.placed()
    assert any(x1 + 200.0 > width for *_, x1, _ in placed), (
        "a block 200 um wider than drawn still fits, so the width check "
        "cannot fail and does not test anything"
    )
    assert any(y1 + 200.0 > height for *_, y1 in placed)
