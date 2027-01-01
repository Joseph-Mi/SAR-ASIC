"""Every route via sits on the centreline of the wire it terminates.

The router searches on a `STEP` = 0.28 um grid and a block's port sits
wherever that block's own pitches put it -- measured over this tile, 197 of
200 port axes are off-track by up to half a step. `route-two-layer` answers
that by drawing the terminal straight run at the port's exact axis, so the
landing is one constant-width wire concentric with what it lands on.

That moves METAL. The defect this file exists to catch is the cut being
left behind: a via drawn at `ax * STEP` while its wire has moved to the
port hangs off the side of its own conductor by the whole shift. It breaks
no rule -- the pad is 0.490 um against a 0.300 um wire, so the cut stays
enclosed and every deck passes -- which is exactly why it wants a test.

**What the probe measures is the WIRE's centre, beyond the pad.** A pad is
symmetric about its cut by construction, so a probe that reads the pad
reports zero however far the wire has moved. It samples 0.425 um out, past
the 0.245 um pad half, and rejects any cross-section wider than a wire:
a probe that catches a T-branch, a neighbour or a second pad reports their
span and not a centreline. The first version of it had neither guard and
reported 70 disagreements with the worst at 505 nm -- impossible, since
half a track is 140 -- which is what the guards removed.
"""

import os
import pathlib
import re

import pytest

import sky130

ROOT = pathlib.Path(__file__).resolve().parent.parent
TILE = ROOT / "build" / "tile" / "sar_tile_routed.gds"
CELL = "inter_block_routes"

#: Off-centre by less than this is drawing noise; by more, on the evidence
#: below, it is a conductor and its via disagreeing about where they are.
FLOOR_UM = 0.005

#: The grading threshold. Sized against the measurement and not chosen: the
#: tile before the run was straightened carried 15 offsets in this band,
#: reaching 70 nm, and carries 2 reaching 32.5 nm with the via riding the
#: run. So 50 nm fails the old geometry and passes this one with margin.
BUDGET_UM = 0.050


def _router_step():
    """The router's own track pitch, read rather than restated.

    Half of it bounds how far straightening a run can displace anything, so
    the exemption below follows the grid if the grid ever changes.
    """
    text = (ROOT / "scripts" / "route-two-layer.py").read_text()
    # The router takes its pitch from the environment with a literal
    # default, so the gate reads that default and honours the same
    # override -- a grid the router was run on and the gate was not is two
    # different experiments.
    match = re.search(r'ROUTE_STEP"\s*,\s*"([0-9.]+)"', text)
    assert match, "route-two-layer.py no longer declares a ROUTE_STEP default"
    return float(os.environ.get("ROUTE_STEP", match.group(1)))


#: Above half a track, an offset cannot be the straightening's doing -- that
#: is the most it can move a cell. What is up there is an older and separate
#: class: 16 cuts from 182 to 322 nm, present before any of this work and
#: byte-identical after it. They are NOT graded here, and the control below
#: is what stops the exemption from quietly swallowing everything.
#:
#: **Drawn at 200 nm first, which was fitted rather than reasoned** -- it
#: was where the offsets this probe happened to print left a gap, and it put
#: a pre-existing 182.5 nm cut on the graded side. A boundary taken from the
#: grid cannot be tuned to make a run pass.
EXEMPT_UM = 0.5 * _router_step() + 0.005

METALS = {
    68: ("met1", sky130.METAL1_GDS),
    69: ("met2", sky130.METAL2_GDS),
    70: ("met3", sky130.METAL3_GDS),
    71: ("met4", sky130.METAL4_GDS),
}
CUTS = {
    sky130.VIA1_GDS: (68, 69),
    sky130.VIA2_GDS: (69, 70),
    sky130.VIA3_GDS: (70, 71),
}


def _offsets():
    """Every cut's distance from the centreline of the wire beyond its pad."""
    db = pytest.importorskip("klayout.db")
    if not TILE.exists():
        pytest.skip(f"{TILE.name} is not built; run `make route-two-layer`")
    layout = db.Layout()
    layout.read(str(TILE))
    cell = layout.cell(CELL)
    assert cell is not None, f"{TILE.name} carries no {CELL}"
    metal = {
        k: db.Region(cell.shapes(layout.layer(*gds))).merged() for k, (_, gds) in METALS.items()
    }

    found = []
    for spec, pair in CUTS.items():
        for shape in cell.shapes(layout.layer(*spec)).each():
            box = shape.box
            if box is None:
                continue
            cx, cy = box.center().x / 1000.0, box.center().y / 1000.0
            for side in pair:
                for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    px, py = cx + dx * 0.425, cy + dy * 0.425
                    slab = db.Box(
                        int((px - abs(dy) * 0.33 - abs(dx) * 0.025) * 1000),
                        int((py - abs(dx) * 0.33 - abs(dy) * 0.025) * 1000),
                        int((px + abs(dy) * 0.33 + abs(dx) * 0.025) * 1000),
                        int((py + abs(dx) * 0.33 + abs(dy) * 0.025) * 1000),
                    )
                    hit = metal[side] & db.Region(slab)
                    if hit.is_empty():
                        continue
                    bb = hit.bbox()
                    across = (bb.right - bb.left if dy else bb.top - bb.bottom) / 1000.0
                    if across > 0.45:
                        continue
                    if dy:
                        centre, want = (bb.left + bb.right) / 2000.0, cx
                    else:
                        centre, want = (bb.bottom + bb.top) / 2000.0, cy
                    gap = abs(centre - want)
                    if gap > FLOOR_UM:
                        found.append((gap, METALS[side][0], cx, cy))
    return sorted(found, reverse=True)


def test_no_via_sits_off_the_centreline_of_its_own_wire():
    """A cut the straightening left behind, which no deck can report."""
    graded = [f for f in _offsets() if f[0] <= EXEMPT_UM]
    over = [f for f in graded if f[0] > BUDGET_UM]
    assert not over, "\n".join(
        f"  {g * 1000:6.1f} nm  {m} cut at ({x:.3f}, {y:.3f})" for g, m, x, y in over
    )


def test_the_probe_still_sees_the_class_this_file_does_not_grade():
    """The control, and the reason the exemption above is not a blank cheque.

    A probe that stops working -- a renamed cell, a changed layer map, a
    guard that rejects everything -- reports no offsets at all, which is
    indistinguishable from a perfectly centred tile. The older class is a
    population the instrument must keep seeing for its silence elsewhere to
    mean anything.
    """
    older = [f for f in _offsets() if f[0] > EXEMPT_UM]
    assert len(older) >= 8, (
        f"the probe found {len(older)} of the known older class; it saw 16 "
        "when this was written, so it is measuring something else now"
    )
