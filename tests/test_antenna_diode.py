"""The antenna islands: that they exist, that they are diodes, and that the
file on disk is the block they are in.

The last of those is not a formality. The islands were first added to the
drawing AFTER it was written out, so `make glue-layout` printed twelve
islands and a taller block while the GDS held neither -- and a DRC run and an
LVS run then came back clean on geometry that was not there. Both read as
evidence for the repair and were evidence about the block without it.
"""

import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
GDS = ROOT / "build" / "layout" / "glue.gds"

sys.path.insert(0, str(ROOT / "layout"))
sys.path.insert(0, str(ROOT / "tech"))


def shapes(layer):
    db = pytest.importorskip("klayout.db")
    if not GDS.exists():
        pytest.skip("build/layout/glue.gds absent; make glue-layout")
    layout = db.Layout()
    layout.read(str(GDS))
    region = db.Region(layout.top_cell().begin_shapes_rec(layout.layer(*layer)))
    region.merge()
    return layout, region


def nets():
    script = ROOT / "scripts" / "glue-layout.py"
    out = subprocess.run(
        [
            sys.executable,
            "-c",
            f"import runpy,sys; m=runpy.run_path({str(script)!r}); print(len(m['diode_nets']()))",
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env={"PYTHONPATH": "tech:reference:model:sim:layout", "PATH": "/usr/bin:/bin"},
    )
    if out.returncode:
        pytest.skip(f"diode_nets unavailable: {out.stderr.strip()[-200:]}")
    return int(out.stdout.strip())


def test_the_written_file_carries_an_island_for_every_protected_net():
    """The GDS, not the generator's own report of what it drew."""
    import antenna_diode
    import sky130

    want = nets()
    layout, diff = shapes(sky130.DIFF_GDS)
    top = layout.top_cell().dbbox().top
    band = [p for p in diff.each() if p.bbox().top * layout.dbu > top - antenna_diode.ROW_GAP * 3]
    assert len(band) == want, (
        f"{len(band)} island(s) in the band against {want} protected nets -- "
        "a count printed by the generator is not a count in the file"
    )


def test_every_island_is_clear_of_n_well():
    """In an n-well an n+ island is an ohmic contact, not a junction.

    It would protect nothing while still being diffusion on the net, which the
    checker may credit -- a repair that passes its own gate and leaves the
    gates it was drawn for exposed.
    """
    import antenna_diode

    if not GDS.exists():
        pytest.skip("build/layout/glue.gds absent; make glue-layout")
    layout, _ = shapes((64, 20))
    top = layout.top_cell().dbbox().top
    assert antenna_diode.no_nwell_over(GDS, top - antenna_diode.ROW_GAP * 3)


def test_the_island_is_large_enough_to_be_contacted():
    """Its side is a contact plus the enclosure the process asks, not a guess.

    An island whose contact lands outside its own diffusion is not connected,
    and that reads exactly like 'a junction earns no relief' -- which is how
    three of this project's controls have failed.
    """
    import antenna_diode
    import sky130

    assert antenna_diode.SIDE == pytest.approx(sky130.LICON_SIDE + 2 * sky130.LICON_TAP_ENCLOSURE)
    assert antenna_diode.SIDE >= sky130.TAP_WIDTH_MIN


def test_two_rows_clear_the_diffusion_spacing_rule_with_margin():
    """Neighbouring islands in different rows are offset in BOTH axes.

    Their x edges come within 0.07 um, so the separation is diagonal and the
    row gap is what has to carry it. Asserted with margin rather than at the
    rule: a clearance equal to a rule is not a margin against it.
    """
    import math

    import antenna_diode
    import sky130

    gap_x = 0.48 - antenna_diode.SIDE
    gap_y = antenna_diode.ROW_GAP - antenna_diode.SIDE
    assert math.hypot(gap_x, gap_y) > sky130.DIFFTAP_SPACING * 1.1


def test_the_ledger_height_is_the_drawn_block_and_not_the_arithmetic():
    """`protect` returns its reach above the PORTS, which is not the growth.

    The block's ports sit below its own top edge, so adding one to the other
    overstated the footprint by 0.160 um. The ledger is measured.
    """
    import floorplan

    if not GDS.exists():
        pytest.skip("build/layout/glue.gds absent; make glue-layout")
    db = pytest.importorskip("klayout.db")
    layout = db.Layout()
    layout.read(str(GDS))
    box = layout.top_cell().dbbox()
    declared = next(b for b in floorplan.BLOCKS if b.name == "glue")
    assert declared.drawn == pytest.approx((box.width(), box.height()), abs=0.001)
