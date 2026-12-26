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


def maximal_free_rectangles(strip, placed, keepout: float = 0.0) -> list:
    """Every maximal empty rectangle of `strip` not covered by `placed`.

    **A free area is not a free rectangle.** This project has made that
    error five times by its own count -- the array's pitch, the comparator's
    capacitor band, the region beside the DAC, and twice more -- and each
    time the shape of the error was the same: an area was totalled, found
    sufficient, and turned out to be bands or slivers nothing fits in. So
    the honest quantity is the rectangle list, and this is the one place
    that computes it.

    `strip` is `(width, height)` with its origin at (0, 0); `placed` is
    `{name: ((x0, y0), (x1, y1))}`. `keepout` grows every placed block on
    all sides before the subtraction, which is how to ask the question with
    inter-block clearance charged.

    A rectangle is *maximal* when it cannot be grown on any side without
    hitting a block or the strip's edge. Candidate edges are the strip's and
    the blocks', because a maximal empty rectangle's sides each rest on one
    of those -- so enumerating pairs of candidates and keeping the empty,
    maximal ones is exact rather than a heuristic.
    """
    width, height = strip
    grown = []
    for (x0, y0), (x1, y1) in placed.values():
        grown.append((x0 - keepout, y0 - keepout, x1 + keepout, y1 + keepout))

    xs = sorted({0.0, width} | {v for b in grown for v in (b[0], b[2]) if 0.0 < v < width})
    ys = sorted({0.0, height} | {v for b in grown for v in (b[1], b[3]) if 0.0 < v < height})

    def empty(x0, y0, x1, y1) -> bool:
        for bx0, by0, bx1, by1 in grown:
            if bx0 < x1 - 1e-9 and x0 < bx1 - 1e-9 and by0 < y1 - 1e-9 and y0 < by1 - 1e-9:
                return False
        return True

    found = []
    for i, x0 in enumerate(xs):
        for x1 in xs[i + 1 :]:
            for j, y0 in enumerate(ys):
                for y1 in ys[j + 1 :]:
                    if empty(x0, y0, x1, y1):
                        found.append((x0, y0, x1, y1))
    # Keep only those contained in no other.
    maximal = []
    for a in found:
        if not any(
            b is not a
            and b[0] <= a[0] + 1e-9
            and b[1] <= a[1] + 1e-9
            and b[2] >= a[2] - 1e-9
            and b[3] >= a[3] - 1e-9
            and (b[2] - b[0]) * (b[3] - b[1]) > (a[2] - a[0]) * (a[3] - a[1]) + 1e-9
            for b in found
        ):
            maximal.append(a)
    return sorted(set(maximal), key=lambda r: -(r[2] - r[0]) * (r[3] - r[1]))


def usable_area(rectangles, remaining) -> float:
    """Free area that could host at least one of `remaining`, without
    double-counting overlapping rectangles.

    The distinction this exists to draw: the strip's *total* free area says
    the analog half closes at 98.5%, and the usable figure says it is short
    by about a thousand square micrometres, because a sliver 23.78 um wide
    is free silicon that no remaining block fits in. Totalling the first and
    calling it headroom is how a floorplan is declared to close and then
    does not.

    Maximal rectangles overlap by construction, so the area is taken over
    their union on a grid of their own edges rather than by summing them.
    `remaining` is `{name: (w, h)}`; a rectangle counts if some block fits
    it in either orientation.
    """
    live = [
        r
        for r in rectangles
        if any(
            (w <= r[2] - r[0] + 1e-9 and h <= r[3] - r[1] + 1e-9)
            or (h <= r[2] - r[0] + 1e-9 and w <= r[3] - r[1] + 1e-9)
            for w, h in remaining.values()
        )
    ]
    if not live:
        return 0.0
    xs = sorted({v for r in live for v in (r[0], r[2])})
    ys = sorted({v for r in live for v in (r[1], r[3])})
    total = 0.0
    for x0, x1 in zip(xs, xs[1:], strict=False):
        for y0, y1 in zip(ys, ys[1:], strict=False):
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            if any(r[0] <= mx <= r[2] and r[1] <= my <= r[3] for r in live):
                total += (x1 - x0) * (y1 - y0)
    return total
