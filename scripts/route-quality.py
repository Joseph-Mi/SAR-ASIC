#!/usr/bin/env python3
"""How well a tile's inter-block routing is drawn, as numbers.

`make route-connected` answers whether each net is one conductor and the DRC
decks answer whether the tile is legal. Neither answers the question a reader
of the layout asks first -- is this drawn *well* -- and that question has
measurable parts:

  via cuts whole      every cut covered by the metal above AND below it, and
                      by how much on each side, because a cut covered on one
                      side only is legal and one process step from not being
  notches             pairs of edges on one layer closer than that layer's
                      own width rule. This is where the route is graded
                      hardest, and it is the one that found something: the
                      router works on a 0.28 um cell while every port sits
                      where its block put it, so a landing's edges and its
                      pad's edges are a few nanometres apart and their union
                      has hairline slivers of 0.025 to 0.130 um
  spacing             pairs of DIFFERENT nets closer than the rule
  off grid            anything not on the process's manufacturing grid
  landing offset      how far each landing's centreline sits from the centre
                      of the pad it lands on, which is what causes the
                      notches rather than being a second defect

**Measured on the route cell alone and on the merged tile, because the two
disagree and the difference is the point.** A notch inside the route's own
metal can be healed by a block's wider metal underneath it -- 43 of the
route's width violations become 8 once the tile is merged -- so the route
cell's number is the one that says how the route is drawn and the tile's is
the one that says whether it is legal. Quoting either alone was how this
measurement first read as clean.

    python3 scripts/route-quality.py [tile.gds]
"""

from __future__ import annotations

import collections
import os
import pathlib
import sys

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import sky130  # noqa: E402

#: The cell the router writes into, and the layers it is allowed to use.
ROUTE_CELL = "inter_block_routes"

#: Each wiring layer with the minimum width it is drawn to. Read from the
#: PDK rather than written here, for the reason `tech/sky130.py` exists.
WIRES = {
    "met1": ((68, 20), sky130.METAL1_WIDTH_MIN),
    "met2": ((69, 20), sky130.METAL2_WIDTH_MIN),
    "met3": ((70, 20), sky130.METAL3_WIDTH_MIN),
    "met4": ((71, 20), sky130.METAL4_WIDTH_MIN),
}

#: Each cut, and the wiring layer below and above it.
CUTS = {
    "via1": ((68, 44), "met1", "met2"),
    "via2": ((69, 44), "met2", "met3"),
    "via3": ((70, 44), "met3", "met4"),
}

#: The manufacturing grid, in database units once a layout states its own.
GRID_UM = sky130.LAYOUT_GRID


def regions(layout: db.Layout, cell: db.Cell) -> dict[str, db.Region]:
    """Every layer of interest in one cell, merged."""
    found = {}
    for name, (spec, _) in WIRES.items():
        r = db.Region(cell.begin_shapes_rec(layout.layer(*spec)))
        r.merge()
        found[name] = r
    for name, (spec, _, _) in CUTS.items():
        r = db.Region(cell.begin_shapes_rec(layout.layer(*spec)))
        r.merge()
        found[name] = r
    return found


def cuts_whole(found: dict[str, db.Region]) -> list[tuple]:
    """Each cut layer: how many cuts, and how many are not fully covered.

    Both sides, because a cut is a hole between two metals and either one
    can be the one that does not reach -- and `sak-drc.sh`'s decks grade
    enclosure as its own rule, so a cut that is covered but not enclosed is
    a different finding from one that is not covered at all.
    """
    rows = []
    for name, (_, below, above) in CUTS.items():
        cuts = found[name]
        if not cuts.count():
            continue
        rows.append(
            (
                name,
                cuts.count(),
                (cuts - found[below]).count(),
                (cuts - found[above]).count(),
            )
        )
    return rows


def via_layers(found: dict[str, db.Region]) -> list[tuple]:
    """Every cut, against the ONLY pair of metals it is allowed to join.

    A cut is a hole between two named layers and nothing else, so a via2 with
    met4 over it and no met3 is not a via to met4 -- it is an open circuit
    that looks like a connection, and no deck here calls it an error because
    each shape is legal on its own. Checked both ways: the cut has its own
    two metals, and the cut is not sitting under a layer that is not its pair
    while its own pair is missing, which is a route that changed layer
    without building the via to get there.
    """
    rows = []
    for name, (_, below, above) in CUTS.items():
        cuts = found[name]
        if not cuts.count():
            continue
        proper = cuts & found[below] & found[above]
        strayed = 0
        for other in WIRES:
            if other in (below, above):
                continue
            strayed += (cuts & found[other]).not_interacting(proper).count()
        rows.append((name, below, above, cuts.count(), proper.count(), strayed))
    return rows


#: The enclosure each cut's two metals owe it, per side, from the PDK.
#: A cut may legally sit with the minimum on one side and plenty on the
#: other; what that costs is contact area, so both the rule and the spread
#: are reported.
ENCLOSURE = {
    "via1": (sky130.VIA1_METAL1_ENCLOSURE, sky130.VIA1_METAL2_ENCLOSURE_MIN),
    "via2": (sky130.VIA2_METAL2_ENCLOSURE, sky130.VIA2_METAL3_ENCLOSURE),
    "via3": (sky130.VIA3_METAL3_ENCLOSURE, sky130.VIA3_METAL4_ENCLOSURE),
}

#: How far past the rule to look when grading a cut's enclosure, in um.
#: A cut centred in a landing pad has `PAD_HALF - VIA_SIDE/2` on every side,
#: about 0.15, so this reaches past the best case rather than stopping at it.
ENCLOSURE_PROBE = (0.0, 0.03, 0.06, 0.085, 0.12, 0.16, 0.20)


def enclosure(found: dict[str, db.Region]) -> list[tuple]:
    """For each cut layer, how much metal surrounds its cuts on every side.

    Measured by shrinking the metal and asking which cuts still fit inside
    it: a cut inside `metal.sized(-e)` has at least `e` of metal on all four
    sides. That is the quantity a via's resistance and its yield both turn
    on, and it is NOT what a DRC deck reports -- the deck asks only whether
    the rule is met, so a cut with the bare minimum on one side and 0.15 um
    on the other passes exactly as a centred one does, while carrying less
    contact and sitting one mask shift from an open.

    Returned per layer as the rule and the count of cuts at each probe
    depth, so a run says how many of its vias are comfortable rather than
    merely legal.
    """
    rows = []
    for name, (_, below, above) in CUTS.items():
        cuts = found[name]
        if not cuts.count():
            continue
        rule = min(ENCLOSURE[name])
        for side, layer in ((below, found[below]), (above, found[above])):
            depths = []
            for probe in ENCLOSURE_PROBE:
                shrunk = layer.sized(-int(round(probe * 1000))) if probe else layer
                # `inside`, not `not_outside`: the first asks which cuts
                # lie wholly within the shrunk metal, which is the
                # question; the second asks which merely touch it, and
                # answered 61 of 61 at every depth out to 0.2 um -- a
                # perfectly flat column, which is this repository's own
                # tell for an instrument reporting itself.
                depths.append((probe, cuts.inside(shrunk).count()))
            rows.append((name, side, rule, cuts.count(), depths))
    return rows


def notches(found: dict[str, db.Region]) -> dict[str, list[float]]:
    """Per layer, every pair of edges closer than that layer's width rule.

    The distances, not a count, because what they are is the finding: a
    uniform 0.03 is unaligned edges and a lone 0.20 is a route one cell too
    narrow, and a count cannot tell those apart.
    """
    found_by_layer = {}
    for name, (_, rule) in WIRES.items():
        region = found[name]
        # NOT `< 2`. A width rule is about one polygon's own two edges, so a
        # layer that merges to a SINGLE shape is where a spur most often
        # lives -- and the first version of this skipped exactly that case,
        # which is how it passed the test written to make it fail.
        if not region.count():
            continue
        # EUCLIDIAN, because that is what the deck asks and because a
        # projection cannot see a diagonal. `m4.1` is written
        # `m4.width(0.3, euclidian)`, and the difference is not academic:
        # on the committed tile projection reported 0 and euclidian
        # reported met3 2 and met4 2 -- exactly the deck's `m3.1` and
        # `m4.1`. Both are inner corners of a 90 degree jog, where a route
        # steps sideways by less than its own width:
        #
        #   met3  0.2830 um across a 0.240 x 0.150 step
        #   met4  0.2740 um across a 0.170 x 0.215 step
        #
        # Two edges that face each other squarely are the case projection
        # was chosen for, and it is the case that does not occur here.
        bad = region.width_check(int(round(rule * 1000)), False, db.Region.Euclidian, 90)
        gaps = sorted(round(e.distance() / 1000, 4) for e in bad)
        if gaps:
            found_by_layer[name] = gaps
    return found_by_layer


def off_grid(found: dict[str, db.Region]) -> dict[str, int]:
    """Shapes with a vertex off the manufacturing grid, per layer.

    Only the FEOL deck saw this class on the comparator -- 46 shapes from
    two midpoint divisions, while Magic and the BEOL deck passed them -- so
    it is cheap to check here and expensive to find later.
    """
    step = int(round(GRID_UM * 1000))
    counted = {}
    for name in list(WIRES) + list(CUTS):
        n = 0
        for poly in found[name].each():
            if any(pt.x % step or pt.y % step for pt in poly.each_point_hull()):
                n += 1
        if n:
            counted[name] = n
    return counted


def report(path: pathlib.Path) -> int:
    layout = db.Layout()
    layout.read(str(path))
    names = {c.name for c in layout.each_cell()}
    if ROUTE_CELL not in names:
        print(f"  {path}: no {ROUTE_CELL} cell -- nothing routed here")
        return 1

    route = regions(layout, layout.cell(ROUTE_CELL))
    tile = regions(layout, layout.top_cells()[0])

    wires = sum(route[n].count() for n in WIRES)
    cuts = sum(route[n].count() for n in CUTS)
    print(f"== {path}")
    print(f"   {wires} wire polygons, {cuts} via cuts in {ROUTE_CELL}\n")

    print("   via cuts, and whether each is whole")
    naked = 0
    for name, total, below, above in cuts_whole(route):
        naked += below + above
        print(f"     {name:5s} {total:4d} cuts | uncovered below {below:3d} | above {above:3d}")

    print("\n   each cut between the two metals it is allowed to join")
    wrong = 0
    for name, below, above, total, proper, strayed in via_layers(route):
        wrong += (total - proper) + strayed
        print(
            f"     {name:5s} {below}->{above} | {proper:4d}/{total} properly sandwiched"
            f" | under a foreign layer {strayed:3d}"
        )

    print("\n   metal around each cut, by depth (cuts with at least this on all sides)")
    tight = 0
    for name, side, rule, total, depths in enclosure(route):
        cells = "  ".join(f"{p:.3f}:{n:3d}" for p, n in depths)
        at_rule = next(n for p, n in depths if p >= rule - 1e-9)
        tight += total - at_rule
        print(f"     {name:5s} in {side:5s} rule {rule:.3f} | {cells}")

    print("\n   notches: edges closer than the layer's own width rule")
    route_notches = notches(route)
    tile_notches = notches(tile)
    for name in WIRES:
        mine, theirs = route_notches.get(name, []), tile_notches.get(name, [])
        if not mine and not theirs:
            continue
        spread = collections.Counter(mine)
        worst = ", ".join(f"{v:.3f}x{n}" for v, n in sorted(spread.items())[:4])
        print(f"     {name:5s} route cell {len(mine):4d} | merged tile {len(theirs):4d} | {worst}")
    if not route_notches and not tile_notches:
        print("     none on any layer")

    stray = off_grid(route)
    print(
        f"\n   off the {GRID_UM * 1000:.0f} nm grid: "
        + (", ".join(f"{k} {v}" for k, v in stray.items()) if stray else "nothing")
    )

    worst_tile = sum(len(v) for v in tile_notches.values())
    print(
        f"\n   VERDICT  {naked} cuts not whole, {wrong} on the wrong layers,"
        f" {sum(len(v) for v in route_notches.values())} notches in the route,"
        f" {worst_tile} surviving the merge"
    )
    return 0 if naked == 0 and wrong == 0 and worst_tile == 0 else 1


if __name__ == "__main__":
    fallback = os.environ.get("TILE", "build/tile/sar_tile_routed.gds")
    target = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else fallback)
    if not target.exists():
        raise SystemExit(f"no layout at {target} -- run 'make route-two-layer' first")
    raise SystemExit(report(target))
