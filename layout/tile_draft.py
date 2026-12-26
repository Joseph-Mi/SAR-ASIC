"""Assemble every drawn block into one tile, and measure what that costs.

**Why this exists, and why it had to come before the DAC's reshape.** Every
floorplan figure in this project so far is arithmetic on bounding boxes --
the 39.230 um band, the L's notch, the 36.950 um reshape target. Nothing had
ever been placed. The recurring error this repository records five separate
times is "a free area is not a free rectangle", and a band derived from three
bounding boxes is exactly that kind of reasoning. So the first thing to build
is the instrument that measures the assembly rather than infers it.

What it found immediately is the reason to have it: the six drawn blocks sum
to **100.9%** of the analog strip's area at the declared split. Area is a
lower bound that no packing can beat, so no side-by-side arrangement exists
and the half does not close at `template.DIGITAL_HEIGHT`.

**The way out is the third dimension, and it is measured rather than hoped
for.** The capacitor array is a solid rectangle of MiM plates on met3 and
above with *no device layers at all underneath* -- 0.00% nwell, 0.00% diff,
0.00% poly, its only FEOL being the guard ring's tap and psdm. The DAC's
switches are 47% nwell. The two want almost disjoint layers, and every metal
layer's combined occupancy stays far under 100%, met3 worst at 40.6%. So the
DAC's 9,580 um2 of nwell fits beneath the array's 18,650 um2 of FEOL-free
silicon with room over.

That is a *necessary* condition and not a sufficient one -- the same logic as
the area bound, read the other way -- which is why this module reports
per-layer collisions between placed blocks rather than declaring the scheme
sound. A layer whose shapes overlap is a short or a rule violation; a layer
whose totals fit but whose shapes collide is a placement problem. Only the
assembly can tell them apart.
"""

from __future__ import annotations

#: Device layers, by (layer, datatype). A collision on one of these between
#: two blocks is a real defect; a collision on a metal layer may be a short or
#: may be two shapes of the same net, which only extraction can say.
FEOL = {
    (64, 20): "nwell",
    (65, 20): "diff",
    (65, 44): "tap",
    (66, 20): "poly",
    (93, 44): "nsdm",
    (94, 20): "psdm",
}

#: Routing layers, bottom up.
BEOL = {
    (67, 20): "li1",
    (68, 20): "met1",
    (69, 20): "met2",
    (70, 20): "met3",
    (71, 20): "met4",
}

#: The MiM plate, which is the array's and nothing else's.
PLATES = {(89, 44): "mimcap", (85, 44): "mimcap2"}

LAYERS = {**FEOL, **BEOL, **PLATES}


def footprint(path) -> tuple[tuple[float, float], tuple[float, float]]:
    """One block's bounding box, read from the written GDS.

    The GDS and not the generator's reported extent, for the reason
    `floorplan.BLOCKS` gives: a generator prints its placement's extent,
    which leaves out the outermost ring allowance on all four sides, and the
    two differ by 42% of what the phase generator reports.
    """
    import gdspy

    cell = gdspy.GdsLibrary(infile=str(path)).top_level()[0]
    return cell.get_bounding_box()


def _area(polygon) -> float:
    """A polygon's area by the shoelace formula."""
    x, y = polygon[:, 0], polygon[:, 1]
    n = len(x)
    return 0.5 * abs(sum(x[i] * y[(i + 1) % n] - x[(i + 1) % n] * y[i] for i in range(n)))


def occupancy(path) -> dict[str, tuple[float, float]]:
    """How much of a block's own footprint each layer covers.

    Returned as `{layer: (um2, percent)}`. The percent is of the bounding
    box, so it answers "if another block sat here, what would it find
    already taken" -- which is the stacking question and not a density
    figure to compare between blocks. `tests/test_dac_switch_area.py`
    records at length that no block's density transfers to another's.
    """
    import gdspy

    cell = gdspy.GdsLibrary(infile=str(path)).top_level()[0]
    (x0, y0), (x1, y1) = cell.get_bounding_box()
    foot = (x1 - x0) * (y1 - y0)
    out: dict[str, tuple[float, float]] = {}
    for spec, shapes in cell.get_polygons(by_spec=True).items():
        if spec not in LAYERS:
            continue
        total = sum(_area(s) for s in shapes)
        out[LAYERS[spec]] = (total, 100.0 * total / foot)
    return out


def boxes_overlap(a, b) -> tuple[float, float] | None:
    """The overlap of two bounding boxes as `(width, height)`, or None.

    Bounding-box overlap is not by itself a defect -- it is the whole point
    of putting the DAC's devices under the array's plates -- so this reports
    rather than refuses, and the per-layer check is what judges it.
    """
    (ax0, ay0), (ax1, ay1) = a
    (bx0, by0), (bx1, by1) = b
    w = min(ax1, bx1) - max(ax0, bx0)
    h = min(ay1, by1) - max(ay0, by0)
    return (w, h) if w > 0 and h > 0 else None
