"""The input switch block, where its circuit and its drawing meet.

`layout/tests/test_input_switch_place.py` checks the fold and the packing
against a block it builds itself, because `layout/` may import tech,
reference and model and not `sim`. `sim/` may not import `layout` either,
so neither of those two places can hold a test that reads the real netlist
*and* folds it. This one is in no layer at all, which is the only honest
home for the question "is the fixture the circuit?".

Without it the layout tests would be arithmetic about a block nobody had
checked was this chip's.
"""

from __future__ import annotations

import os
import pathlib
import shutil

import pytest

#: A real skipif and not `pytest.mark.needs_pdk`, which is what this file
#: said first. `pyproject.toml` declares no markers at all, so that spelling
#: is an inert custom mark: it never skips, and on a runner with no PDK
#: these tests raised `KeyError: 'PDK_ROOT'` instead. Every other file in
#: the repository defines `needs_pdk` locally as a skipif, which is the
#: pattern, and the warning pytest prints about an unknown mark was saying
#: so in every run before this.
needs_pdk = pytest.mark.skipif(
    # `PDK_ROOT` has to *exist*, not merely be set. The repository's own
    # way of checking a guard is to run with `PDK_ROOT=/nonexistent`,
    # which is a truthy string -- so a guard that only asks whether the
    # variable is present cannot be checked by the one probe that is
    # meant to check it, and these tests failed that probe rather than
    # skipping.
    not (
        os.environ.get("PDK_ROOT")
        and pathlib.Path(os.environ["PDK_ROOT"]).exists()
        and shutil.which("magic")
    ),
    reason="Magic and the sky130 tech file are needed to measure a drawn device",
)

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def modules():
    import sys

    for layer in ("tech", "reference", "model", "sim", "layout"):
        path = str(ROOT / layer)
        if path not in sys.path:
            sys.path.insert(0, path)
    analog = pytest.importorskip("analog")
    devices = pytest.importorskip("devices")
    comparator_layout = pytest.importorskip("comparator_layout")
    place = pytest.importorskip("input_switch_place")
    # Loaded by path rather than by name: it is a test module, and putting
    # one on the import linter's list of our packages would be registering
    # a fixture as a library.
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_input_switch_fixture",
        ROOT / "layout" / "tests" / "test_input_switch_place.py",
    )
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)

    return analog, devices, comparator_layout, place, fixture


@pytest.fixture(scope="module")
def real(modules):
    analog, devices, comparator_layout, _, _ = modules
    scheme = analog.NonOverlap(devices=devices.Sky130("tt"))
    text = "\n".join(analog.input_switch_devices(scheme=scheme))
    return comparator_layout.devices_from(text)


def test_the_synthetic_block_is_the_real_one(modules, real):
    """What keeps the layout tests' fixture from drifting off the circuit.

    Compared field by field and not merely by count: a fixture with the
    right number of devices and the wrong widths would pass a count and
    would be measuring a different block.
    """
    _, _, _, _, fixture = modules

    def shape(group):
        return sorted((d.name, d.kind, d.w, d.m, d.nf, d.length, tuple(d.nets)) for d in group)

    assert shape(fixture.block()) == shape(real), (
        "the layout tests' fixture no longer matches the netlist the benches "
        "build, so everything they assert is about a block this chip does not have"
    )


def test_the_fold_keeps_the_measured_device(modules, real):
    """`switch_study` chose the finger width on on-resistance, by 3.84x.

    A segment changes `m` and nothing else, so the drawn device is still
    the one the benches netlist and the corner acceptance was taken on.
    """
    _, _, _, place, _ = modules
    folded = place.fold(real)
    assert {d.finger_width for d in folded} == {d.finger_width for d in real}
    assert len(folded) > len(real), "nothing was folded, so this proves nothing"


def test_the_fold_costs_a_percent_of_junction(modules, real):
    """The one axis folding is not free on, measured on the real netlist."""
    _, _, _, place, _ = modules
    before, after = place.segment_junction(real, place.fold(real))
    assert before > 0 and after > before
    assert after / before < 1.05, f"the fold costs {after / before:.3f}x in junction"


@needs_pdk
def test_the_real_cells_pack_inside_the_strip(modules, real):
    """The fit, against Magic's geometry rather than an assumed pitch.

    Under `build/` and not `tmp_path`: in the container the pytest temp root
    carries a newline in its name (the account is "1000\\ndesigner"), so
    Magic is handed a path it cannot write and the failure reads as a
    missing probe.gds rather than as the quoting problem it is.
    """
    import template

    _, _, comparator_layout, place, _ = modules
    work = ROOT / "build" / "insw-test"
    work.mkdir(parents=True, exist_ok=True)
    folded = place.fold(real)
    sizes = comparator_layout.extents(folded, work)
    placed, baseline = place.pack(folded, sizes)
    width, height = place.extent(placed, baseline, sizes)
    strip_w, strip_h = template.analog_strip()
    assert width <= strip_w, f"{width:.2f} um wide against {strip_w:.2f}"
    assert height <= strip_h, f"{height:.2f} um tall against {strip_h:.2f}"


@needs_pdk
def test_folding_narrows_the_block_on_the_real_geometry(modules, real):
    """What the fold buys, since it is known not to be the fit.

    Unfolded the rows still wrap inside the strip -- the widest cell is
    246 um against 334.88 -- so the claim is the block's width and the
    worst cell's shape, not whether it fits.

    **And the quantity is the row cap, not a halving.** This asserted
    `narrow < wide / 2` for as long as `ROW_WIDTH` was 120, where the
    packed width came out 105.73 against a half-width of 123.2 -- so it
    passed on a margin that belonged to the cap rather than to the fold.
    At 130 the same geometry packs to 129.38 and the assertion fails while
    the fold works exactly as before. What folding does is bring the block
    under whatever cap it is given; how far under is the cap's doing.
    """
    _, _, comparator_layout, place, _ = modules
    work = ROOT / "build" / "insw-test"
    work.mkdir(parents=True, exist_ok=True)

    def packed(group):
        sizes = comparator_layout.extents(group, work)
        placed, baseline = place.pack(group, sizes)
        width, _ = place.extent(placed, baseline, sizes)
        return width, max(sizes[d.name][0] / sizes[d.name][1] for d in group)

    wide, loose = packed(real)
    narrow, tight = packed(place.fold(real))
    assert narrow <= place.ROW_WIDTH < wide, (
        f"{wide:.1f} um became {narrow:.1f}, against a row cap of "
        f"{place.ROW_WIDTH:.1f} -- the fold's job is to bring the block under "
        "the cap, and the cap is what decides the width"
    )
    assert tight < loose / 5, f"worst cell {tight:.1f}:1 against {loose:.1f}:1"
