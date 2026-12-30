"""Read a DRC deck's own markers out of a KLayout report database.

A rule name and a coordinate are not a diagnosis, and neither is the bounding
box of a marker: the quantity the deck measured is the distance between the
TWO EDGES it reports, and the marker's bbox diagonal -- which this project's
violation table quoted for a week -- is a locator and nothing else. The two
differ by a lot. One m2.2 marker has a bbox diagonal of 0.7409 um and reports
a gap of 0.0650; read as the violating distance, the first says the defect is
five times the rule when it is under half of it.

Two further things the report says that nothing here was reading.

The SEPARATOR between the two edges is the kind of defect: KLayout writes "/"
for a spacing pair, two edges on two different polygons, and "|" for a width
pair, two edges of one polygon facing inward. A diagonal pinch at a jog and a
pad stopping short of a port look alike in a table of coordinates and are
different defects with different repairs.

And a marker is in the coordinate frame of the CELL the hierarchical run
attributed it to, which is not always the top cell. Two of this tile's cells
sit away from the origin -- `glue` at (282.275, 135.070) and `cap_array` at
(-0.520, -0.400) -- so a marker read without `placement_of` points somewhere
else entirely. One of them pointed 290 um away, at clean layout, and the
picture taken there was used to argue about a defect it did not contain.
"""

from __future__ import annotations

import math
import pathlib
import re
import sys
import xml.etree.ElementTree as ET

#: KLayout writes the separator differently for the two kinds of edge pair,
#: and the difference IS the diagnosis: "/" is a SPACING pair, two edges on two
#: different polygons; "|" is a WIDTH pair, two edges of ONE polygon facing
#: inward. The project's violation table has been classifying these by hand
#: from coordinates; the deck says which it is in one character.
PAIR = re.compile(
    r"edge-pair:\s*\(([-\d.]+),([-\d.]+);([-\d.]+),([-\d.]+)\)([/|])"
    r"\(([-\d.]+),([-\d.]+);([-\d.]+),([-\d.]+)\)"
)
POLY = re.compile(r"polygon:\s*\(([-\d.;,]+)\)")
KIND = {"/": "spacing", "|": "width"}


def _seg_distance(a, b):
    """Shortest distance between two segments -- the euclidian the deck asks."""
    (ax1, ay1, ax2, ay2), (bx1, by1, bx2, by2) = a, b

    def point_seg(px, py, x1, y1, x2, y2):
        dx, dy = x2 - x1, y2 - y1
        den = dx * dx + dy * dy
        t = 0.0 if den == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / den))
        return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))

    return min(
        point_seg(ax1, ay1, bx1, by1, bx2, by2),
        point_seg(ax2, ay2, bx1, by1, bx2, by2),
        point_seg(bx1, by1, ax1, ay1, ax2, ay2),
        point_seg(bx2, by2, ax1, ay1, ax2, ay2),
    )


def read(path, placement=None):
    """Every marker: rule, its two edges, the distance between them, centre.

    `placement` maps a cell name to its (dx, dy) in the tile. It is NOT
    optional decoration: a hierarchical run reports each marker in the
    coordinate frame of the cell the defect was attributed to, and this tile
    has two such cells placed away from the origin -- `glue` at
    (282.275, 135.070) and `cap_array` at (-0.520, -0.400). Read without it,
    a glue marker points 290 um away from the defect, and a picture taken
    there shows a clean piece of layout and proves nothing. Pass it.
    """
    out = []
    for item in ET.parse(path).getroot().findall(".//item"):
        rule = (item.findtext("category") or "").strip().strip("'")
        cell = (item.findtext("cell") or "").strip()
        dx, dy = (placement or {}).get(cell, (0.0, 0.0))
        for value in item.findall("./values/value"):
            text = (value.text or "").strip()
            m = PAIR.search(text)
            if m:
                g = m.groups()
                n = [float(v) for v in g[0:4] + g[5:9]]
                n = [v + (dx if i % 2 == 0 else dy) for i, v in enumerate(n)]
                a, b = tuple(n[0:4]), tuple(n[4:8])
                xs, ys = n[0:8:2], n[1:8:2]
                out.append(
                    {
                        "rule": rule,
                        "cell": cell,
                        "kind": KIND[g[4]],
                        "edges": [a, b],
                        "gap": _seg_distance(a, b),
                        "x": sum(xs) / 4,
                        "y": sum(ys) / 4,
                        "span": math.hypot(max(xs) - min(xs), max(ys) - min(ys)),
                    }
                )
                continue
            m = POLY.search(text)
            if not m:
                sys.exit(f"UNPARSED marker value: {text[:120]}")
            pts = [
                tuple(float(v) + d for v, d in zip(p.split(","), (dx, dy), strict=True))
                for p in m.group(1).split(";")
            ]
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            out.append(
                {
                    "rule": rule,
                    "cell": cell,
                    "kind": "polygon",
                    "edges": [
                        (
                            pts[i][0],
                            pts[i][1],
                            pts[(i + 1) % len(pts)][0],
                            pts[(i + 1) % len(pts)][1],
                        )
                        for i in range(len(pts))
                    ],
                    "gap": float("nan"),
                    "x": sum(xs) / len(xs),
                    "y": sum(ys) / len(ys),
                    "span": math.hypot(max(xs) - min(xs), max(ys) - min(ys)),
                }
            )
    return out


def placement_of(gds):
    """Each top-level instance's offset, for translating cell-local markers."""
    import klayout.db as db

    layout = db.Layout()
    layout.read(str(gds))
    top = layout.top_cells()[0]
    out = {top.name: (0.0, 0.0)}
    for inst in top.each_inst():
        out[inst.cell.name] = (inst.trans.disp.x / 1000, inst.trans.disp.y / 1000)
    return out


if __name__ == "__main__":
    place = placement_of(sys.argv[2]) if len(sys.argv) > 2 else None
    if place is None:
        print("  WARNING: no tile given, cell-local markers will be misplaced")
    rows = read(pathlib.Path(sys.argv[1]), place)
    print(f"  {len(rows)} markers in {sys.argv[1]}")
    print(f"  {'rule':<12}{'cell':<19}{'kind':<9}{'gap um':>9}{'diag':>8}  {'x':>9}{'y':>9}")
    for r in sorted(rows, key=lambda r: (r["rule"], r["x"], r["y"])):
        print(
            f"  {r['rule']:<12}{r['cell']:<19}{r['kind']:<9}{r['gap']:>9.4f}"
            f"{r['span']:>8.4f}  {r['x']:>9.3f}{r['y']:>9.3f}"
        )
    print(
        "  by kind: "
        + ", ".join(
            f"{k}={sum(1 for r in rows if r['kind'] == k)}" for k in ("spacing", "width", "polygon")
        )
    )
