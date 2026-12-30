#!/usr/bin/env python3
"""Draw the layout around a coordinate, so a defect can be looked at.

A DRC deck gives a rule name and a point. Neither says what the geometry is
doing there, and three of this project's layout defects were diagnosed wrongly
from the rule name alone before anyone drew the region. So this crops the tile
around a point, draws every layer with the cell each shape came from, and marks
the violating edges.

    python3 scripts/route-xray.py <x> <y> [half-width um] [tile.gds]
    python3 scripts/route-xray.py --worst [n]      the n worst width defects
    python3 scripts/route-xray.py --markers <db.xml> [tile.gds]

The third mode is the one to use on a deck's verdict, and the first two are not
enough on their own: a coordinate crops the right neighbourhood and draws NO
marker, so the picture shows what is near the defect and leaves the defect to be
inferred -- which is how a diagnosis gets made from a rule name after all. The
marker database carries the two edges the deck measured between, so drawing
those is drawing the violation itself rather than its address.
"""

from __future__ import annotations

import os
import pathlib
import sys

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout", "figures")]

import house  # noqa: E402

# The backend and the drawing defaults are the house style's to choose, and
# this is a figure like any other. `house.use()` must run before pyplot is
# imported, which is why it sits between the two import blocks.
house.use()

import matplotlib.patches as mpatches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

TILE = pathlib.Path(os.environ.get("TILE", ROOT / "build" / "tile" / "sar_tile_routed.gds"))
OUT = ROOT / "build" / "xray"

#: Drawn back to front, so a cut sits on top of the metal it pierces. The
#: colours are `house.STACK`'s, not this script's: an x-ray and a route
#: picture that disagree about which line is met3 are two pictures of what
#: reads as two different sites.
LAYERS = [
    (name, spec, house.STACK[name])
    for name, spec in (
        ("met1", (68, 20)),
        ("via1", (68, 44)),
        ("met2", (69, 20)),
        ("via2", (69, 44)),
        ("met3", (70, 20)),
        ("via3", (70, 44)),
        ("met4", (71, 20)),
    )
]


def _flat(layout, spec):
    """Every shape of one layer in the whole tile, with the cell it came from."""
    idx = layout.layer(*spec)
    out = []
    top = layout.top_cells()[0]
    for shape in top.shapes(idx).each():
        out.append((shape.polygon or db.Polygon(shape.box), top.name))
    for inst in top.each_inst():
        for shape in inst.cell.begin_shapes_rec(idx).each():
            poly = shape.shape().polygon or db.Polygon(shape.shape().box)
            whole = db.ICplxTrans(inst.trans) * shape.trans()
            out.append((poly.transformed(whole), inst.cell.name))
    return out


def draw(layout, x, y, half, tag, edges=()) -> pathlib.Path:
    OUT.mkdir(parents=True, exist_ok=True)
    window = db.Box(
        int((x - half) * 1000),
        int((y - half) * 1000),
        int((x + half) * 1000),
        int((y + half) * 1000),
    )
    fig, ax = house.canvas(size=(8.0, 8.0))
    seen = {}
    for name, spec, colour in LAYERS:
        region = db.Region()
        for poly, cell in _flat(layout, spec):
            if poly.bbox().overlaps(window):
                region.insert(poly)
                seen.setdefault(name, set()).add(cell)
        for poly in (region & db.Region(window)).each():
            pts = [(p.x / 1000, p.y / 1000) for p in poly.each_point_hull()]
            ax.add_patch(
                mpatches.Polygon(
                    pts, closed=True, facecolor=colour, edgecolor=colour, alpha=0.45, linewidth=0.8
                )
            )
    for e in edges:
        ax.plot([e[0], e[2]], [e[1], e[3]], color=house.MARK, linewidth=3.0, zorder=10)
        ax.plot([e[0], e[2]], [e[1], e[3]], color=house.MARK_CORE, linewidth=1.2, zorder=11)
        ax.plot([e[0], e[2]], [e[1], e[3]], "o", color=house.MARK, markersize=2.6, zorder=12)
    if len(edges) == 2:
        # The span the deck measured, drawn as the dashed line between the two
        # edges' nearest points, so the number in the title has a picture.
        (ax1, ay1, ax2, ay2), (bx1, by1, bx2, by2) = edges[0], edges[1]
        best = min(
            (
                ((px - qx) ** 2 + (py - qy) ** 2, px, py, qx, qy)
                for px, py in ((ax1, ay1), (ax2, ay2), ((ax1 + ax2) / 2, (ay1 + ay2) / 2))
                for qx, qy in ((bx1, by1), (bx2, by2), ((bx1 + bx2) / 2, (by1 + by2) / 2))
            )
        )
        ax.plot(
            [best[1], best[3]],
            [best[2], best[4]],
            "--",
            color=house.MARK,
            linewidth=1.0,
            zorder=13,
        )
    ax.set_xlim(x - half, x + half)
    ax.set_ylim(y - half, y + half)
    ax.set_aspect("equal")
    ax.set_xlabel("x (um)")
    ax.set_ylabel("y (um)")
    title = ", ".join(f"{n}: {'+'.join(sorted(c))}" for n, c in sorted(seen.items()))
    ax.set_title(f"{tag}  at ({x:.3f}, {y:.3f}) +-{half} um")
    house.note(ax, title[:110])
    ax.legend(
        handles=[mpatches.Patch(color=c, label=n, alpha=0.6) for n, _, c in LAYERS if n in seen],
        loc="upper right",
        fontsize=7,
        framealpha=0.3,
    )
    path = house.save(fig, OUT / f"{tag}.png")
    plt.close(fig)
    return path


def worst(layout, count):
    """The narrowest width defects on the route's own metal, drawn."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "route_quality", ROOT / "scripts" / "route-quality.py"
    )
    quality = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(quality)

    route = layout.cell(quality.ROUTE_CELL)
    found = []
    for name, (lspec, rule) in quality.WIRES.items():
        region = db.Region(route.begin_shapes_rec(layout.layer(*lspec)))
        region.merge()
        for e in region.width_check(int(round(rule * 1000)), False, db.Region.Projection, 90):
            cx = (e.first.p1.x + e.second.p1.x) / 2000
            cy = (e.first.p1.y + e.second.p1.y) / 2000
            found.append((e.distance() / 1000, name, cx, cy, e))
    found.sort()
    made = []
    for i, (dist, name, cx, cy, e) in enumerate(found[:count]):
        edges = [
            (a.p1.x / 1000, a.p1.y / 1000, a.p2.x / 1000, a.p2.y / 1000)
            for a in (e.first, e.second)
        ]
        made.append(draw(layout, cx, cy, 2.5, f"{name}-{dist:.3f}um-{i}", edges))
        print(f"  {dist:.3f} um on {name} at ({cx:.3f}, {cy:.3f}) -> {made[-1].name}")
    print(f"  {len(found)} width defects in total; drew {len(made)}")
    return made


def markers(layout, xml, tile, half=1.2):
    """Every marker in a deck's report, each drawn with the edges it reported.

    The placement map is not optional. A hierarchical DRC run reports a marker
    in the frame of the cell it blamed, and two of this tile's cells are not at
    the origin -- so two of the twenty-two markers were, before this, drawn
    hundreds of micrometres from the defect, on clean layout.
    """
    from drc_markers import placement_of, read

    rows = read(pathlib.Path(xml), placement_of(tile))
    made = []
    for i, r in enumerate(sorted(rows, key=lambda q: (q["rule"], q["x"], q["y"]))):
        gap = "" if r["gap"] != r["gap"] else f"-{r['gap']:.4f}um"
        tag = f"drc-{r['rule'].replace('.', '_')}{gap}-{i:02d}-{r['cell'][:9]}"
        made.append(draw(layout, r["x"], r["y"], half, tag, r["edges"]))
        print(
            f"  {r['rule']:<10} {r['kind']:<8} gap={r['gap']:.4f} "
            f"at ({r['x']:.3f}, {r['y']:.3f}) -> {made[-1].name}"
        )
    print(f"  drew {len(made)} markers from {xml}")
    return made


if __name__ == "__main__":
    args = sys.argv[1:]
    tile = TILE
    layout = db.Layout()
    if args and args[0] == "--markers":
        if len(args) > 2:
            tile = pathlib.Path(args[2])
        layout.read(str(tile))
        markers(layout, args[1], tile)
    elif args and args[0] == "--worst":
        n = int(args[1]) if len(args) > 1 else 6
        layout.read(str(tile))
        worst(layout, n)
    else:
        x, y = float(args[0]), float(args[1])
        half = float(args[2]) if len(args) > 2 else 2.5
        if len(args) > 3:
            tile = pathlib.Path(args[3])
        layout.read(str(tile))
        print(f"  wrote {draw(layout, x, y, half, f'at-{x:.0f}-{y:.0f}')}")
