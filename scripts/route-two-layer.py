"""Route on metal3 and metal4 together, with via3 between them.

`make route-draw` showed one layer carries six of sixteen nets. The missing
ingredient is not space -- it is that a single layer makes every route compete
for the same corridor in both directions at once. Two layers with a preferred
direction each fixes that: met4 runs vertically, met3 horizontally, and a turn
costs a via.

The search is the same breadth-first flood over a grid that is now three
dimensional -- (x, y, layer) -- with a move between layers allowed where both
layers are clear, which is what a via needs. Cost is uniform, so the flood
finds the fewest *steps* rather than the fewest vias; a via is charged as
several steps so the search prefers staying on a layer, which is what makes
the preferred directions mean anything.

Still not a signoff route: no antenna rule, no matched routing for the
comparator's pair, no width above the minimum, no check that a via fits the
enclosure rules. DRC decides that, and it is run on the output.
"""

import heapq
import pathlib
import sys

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import crossing_nets  # noqa: E402
import sky130  # noqa: E402

STEP = 1.0
GRID = sky130.LAYOUT_GRID


def snap(um):
    """To the manufacturing grid. 422 of the first run's 702 violations were
    offgrid, because nothing did this: a port at an arbitrary coordinate plus
    half a wire width lands between grid points, and only the FEOL deck sees
    it (M7's lesson, which cost 46 shapes from two midpoint divisions)."""
    return round(um / GRID) * GRID


W, H = 334.88, 225.76
WIRE = 1.0
VIA_COST = 8  # steps; high enough that a turn is taken only when it pays

PLACE = {
    "cap_array": (0.0, 0.0),
    "input_switches": (199.385, 0.0),
    "phase_gen": (199.550, 63.155),
    "strongarm": (302.880, 63.155),
    "top_switch": (329.030, 63.155),
    "dac_switches": (0.0, 94.020),
}
ARRAY_BOX = (0.0, 0.0, 199.17, 93.64)
SETTLED = (
    *(f"b{i}" for i in range(10)),
    "bd",
    "top",
    "vcm",
    "phi_top",
    "phi_bot",
    "phi_bot_n",
)

#: layer index 0 = met3, horizontal; 1 = met4, vertical.
LAYERS = (
    (sky130.METAL3_GDS, sky130.METAL3_SPACING, (1, 0)),
    (sky130.METAL4_GDS, sky130.METAL4_SPACING, (0, 1)),
)


def dbox(dbu, x0, y0, x1, y1):
    """A snapped box in database units."""
    return db.Box(
        int(round(snap(x0) / dbu)),
        int(round(snap(y0) / dbu)),
        int(round(snap(x1) / dbu)),
        int(round(snap(y1) / dbu)),
    )


def rasterise(layout, nx, ny):
    dbu = layout.dbu
    tops = [c for c in layout.top_cells()]
    assert len(tops) == 1, [c.name for c in tops]
    # The MiM plates keep unrelated metal further off than metal's own
    # spacing: `capm.2b_a` is 1.2 from the bottom plate and `capm.11` is 1.34
    # from the plate, the latter corroborated twice and so the one to trust.
    # Neither was in the obstacle map, which cost 55 `capm.2b_a` violations.
    capm = db.Region(tops[0].begin_shapes_rec(layout.layer(*sky130.MIM_GDS_PLATE)))
    capm_keep = capm.sized(int(sky130.MIM_METAL_SPACING / dbu)).merged()
    out = []
    for spec, keep, _ in LAYERS:
        region = db.Region(tops[0].begin_shapes_rec(layout.layer(*spec)))
        grown = (region.sized(int(keep / dbu)) + capm_keep).merged()
        blocked = bytearray(nx * ny)
        for poly in grown.merged().each():
            bb = poly.bbox().to_dtype(dbu)
            for gy in range(max(0, int(bb.bottom / STEP)), min(ny, int(bb.top / STEP) + 1)):
                for gx in range(max(0, int(bb.left / STEP)), min(nx, int(bb.right / STEP) + 1)):
                    blocked[gy * nx + gx] = 1
        out.append(blocked)
    return out


def search(blocked, nx, ny, starts, goals, banned):
    """Cheapest (x, y, layer) path, charging VIA_COST for a layer change."""
    dist = {}
    heap = []
    for cell in starts:
        for layer in (0, 1):
            key = (cell[0], cell[1], layer)
            if not blocked[layer][cell[1] * nx + cell[0]]:
                dist[key] = 0
                heapq.heappush(heap, (0, key, None))
    prev = {}
    goalset = {(g[0], g[1]) for g in goals}
    while heap:
        d, key, parent = heapq.heappop(heap)
        if key in prev:
            continue
        prev[key] = parent
        gx, gy, layer = key
        if (gx, gy) in goalset:
            out = []
            while key is not None:
                out.append(key)
                key = prev[key]
            return out[::-1]
        dx, dy = LAYERS[layer][2]
        moves = [
            ((gx + dx, gy + dy, layer), 1),
            ((gx - dx, gy - dy, layer), 1),
            # the non-preferred direction is allowed but charged
            ((gx + dy, gy + dx, layer), 3),
            ((gx - dy, gy - dx, layer), 3),
            ((gx, gy, 1 - layer), VIA_COST),
        ]
        for nxt, cost in moves:
            ax, ay, al = nxt
            if not (0 <= ax < nx and 0 <= ay < ny) or nxt in prev:
                continue
            if blocked[al][ay * nx + ax] or (ax, ay) in banned:
                continue
            if al != layer and blocked[1 - al][ay * nx + ax]:
                continue  # a via needs both layers clear
            if dist.get(nxt, 1 << 30) > d + cost:
                dist[nxt] = d + cost
                heapq.heappush(heap, (d + cost, nxt, key))
    return None


def main():
    layout = db.Layout()
    layout.read(str(ROOT / "build/tile/sar_tile_draft.gds"))
    dbu = layout.dbu
    nx, ny = int(W / STEP), int(H / STEP)
    blocked = rasterise(layout, nx, ny)
    for i, (_, _, _) in enumerate(LAYERS):
        free = nx * ny - sum(blocked[i])
        print(f"  {'met3' if i == 0 else 'met4'}: {100 * free / (nx * ny):.1f}% free")

    x0, y0, x1, y1 = ARRAY_BOX
    array = {
        (gx, gy)
        for gx in range(int(x0 / STEP), int(x1 / STEP) + 1)
        for gy in range(int(y0 / STEP), int(y1 / STEP) + 1)
    }

    by_net = {}
    for block in PLACE:
        p = ROOT / "build/layout" / f"{block}.gds"
        if p.exists():
            for port in crossing_nets.ports(block, p):
                by_net.setdefault(port.net, []).append(port)

    routes = layout.create_cell("inter_block_routes")
    lay = [layout.layer(*LAYERS[0][0]), layout.layer(*LAYERS[1][0])]
    via = layout.layer(*sky130.VIA3_GDS)
    #: A port's own layer is not always one this router runs on. Fourteen of
    #: the array's bottom plates come out on met2 and two of the
    #: comparator's on met3, so a met3/met4 landing pad over a met2 pad is
    #: two layers of nothing -- which is what the +12 on the merged
    #: conductor count was saying.
    up = {
        "met2": [(sky130.VIA2_GDS, sky130.METAL3_GDS)],
        "met3": [],
        "met4": [],
    }

    def terminals(port):
        """The port's own cells, freed so the route can land ON the pad.

        Returning the nearest *free* cell instead was the first version, and
        it connected nothing: a port sits under its own metal, which is an
        obstacle, so every route started in the gap beside the pad. The tell
        was that the merged conductor count went *up* by 39 -- wire that
        bridges two polygons reduces the count, wire that floats adds to it.

        So the patch is the port's own footprint, unblocked on both layers,
        which is sound because that metal belongs to this net.
        """
        ox, oy = PLACE[port.block]
        gx, gy = int((port.x + ox) / STEP), int((port.y + oy) / STEP)
        cells = []
        for dx in range(-1, 2):
            for dy in range(-1, 2):
                ax, ay = gx + dx, gy + dy
                if 0 <= ax < nx and 0 <= ay < ny:
                    blocked[0][ay * nx + ax] = 0
                    blocked[1][ay * nx + ax] = 0
                    cells.append((ax, ay))
        return cells

    drawn = failed = vias = 0
    total = 0.0
    print(f"\n{'net':10s} {'len':>7s} {'vias':>5s}  verdict")
    for name in SETTLED:
        ports = [p for p in by_net.get(name, []) if p.block in PLACE]
        if len(ports) < 2:
            continue
        banned = set() if any(p.block == "cap_array" for p in ports) else array
        anchor = terminals(ports[0])
        ok, why, length, nv = True, "", 0.0, 0
        paths = []
        for other in ports[1:]:
            goal = terminals(other)
            if not anchor or not goal:
                ok, why = False, "no free metal near a port"
                break
            path = search(blocked, nx, ny, anchor, goal, banned)
            if path is None:
                ok, why = False, f"no path to {other.block}"
                break
            paths.append(path)
            anchor = anchor + [(c[0], c[1]) for c in path]
        if not ok:
            failed += 1
            print(f"{name:10s} {'':7s} {'':5s}  FAILED: {why}")
            continue
        for port in ports:
            ox, oy = PLACE[port.block]
            px, py = port.x + ox, port.y + oy

            def box(half, px=px, py=py):
                return dbox(dbu, px - half, py - half, px + half, py + half)

            for al in (0, 1):
                routes.shapes(lay[al]).insert(box(WIRE / 2))
            if port.layer not in up:
                raise SystemExit(
                    f"{name} leaves {port.block} on {port.layer}, which this "
                    "router has no way up from -- it runs on met3 and met4"
                )
            for via_spec, metal_spec in up[port.layer]:
                routes.shapes(layout.layer(*via_spec)).insert(box(sky130.VIA2_SIDE / 2))
                routes.shapes(lay[0]).insert(
                    box(max(sky130.VIA2_SIDE / 2 + sky130.VIA2_METAL3_ENCLOSURE, WIRE / 2))
                )
                routes.shapes(layout.layer(*metal_spec)).insert(box(WIRE / 2))
        for path in paths:
            for i in range(len(path) - 1):
                ax, ay, al = path[i]
                bx, by, bl = path[i + 1]
                if al != bl:
                    nv += 1
                    # Two defects lived in the four lines this replaces.
                    # `int()` TRUNCATES, and 81.1 / 0.001 is 81099.99999 in
                    # binary, so the edge landed on 81.099 and 197 shapes
                    # read offgrid -- the snapping helper existed and this
                    # call was not using it. And a via is not a bare square:
                    # it wants metal on both layers enclosing it by the rule,
                    # which is the other 128.
                    cx, cy = ax * STEP, ay * STEP
                    h = sky130.VIA3_SIDE / 2
                    routes.shapes(via).insert(dbox(dbu, cx - h, cy - h, cx + h, cy + h))
                    for metal, enc in (
                        (lay[0], sky130.VIA3_METAL3_ENCLOSURE_CORNER),
                        (lay[1], sky130.VIA3_METAL4_ENCLOSURE),
                    ):
                        e = max(h + enc, WIRE / 2)
                        routes.shapes(metal).insert(dbox(dbu, cx - e, cy - e, cx + e, cy + e))
                    continue
                px0, px1 = sorted((ax * STEP, bx * STEP))
                py0, py1 = sorted((ay * STEP, by * STEP))
                routes.shapes(lay[al]).insert(
                    dbox(dbu, px0 - WIRE / 2, py0 - WIRE / 2, px1 + WIRE / 2, py1 + WIRE / 2)
                )
                length += STEP
                # Mark the whole segment plus a cell of keep-away, not just
                # its endpoint. Marking the endpoint alone let two routes
                # pass within the spacing rule and cost 56 m3.2/m4.2
                # violations: a wire is a line, and only its last point was
                # ever an obstacle to the next net.
                for cx in range(min(ax, bx) - 1, max(ax, bx) + 2):
                    for cy in range(min(ay, by) - 1, max(ay, by) + 2):
                        if 0 <= cx < nx and 0 <= cy < ny:
                            blocked[al][cy * nx + cx] = 1
        drawn += 1
        vias += nv
        total += length
        print(f"{name:10s} {length:6.0f}u {nv:5d}  drawn")
    print(f"\n  {drawn} nets drawn, {failed} failed, {total:.0f} um, {vias} vias")
    tops = [c for c in layout.top_cells() if c.cell_index() != routes.cell_index()]
    tops[0].insert(db.CellInstArray(routes.cell_index(), db.Trans()))
    out = ROOT / "build/tile/sar_tile_routed.gds"
    layout.write(str(out))
    print(f"  wrote {out}")


if __name__ == "__main__":
    main()
