"""Does each routed net end up as ONE conductor containing all its ports?

The merged-polygon count could not answer this. It went +39 when the routes
floated entirely, +12 once they landed, and stayed +12 when via stacks were
added -- because it is a total over 15,964 existing shapes, where a route that
joins three polygons into one subtracts two and a route that adds an isolated
stub adds one, and the two cancel invisibly. A sum of signed effects is not a
measurement of either.

So this asks per net: take the conductor containing the first port, and check
every other port of that net lies in it.

**Two defects made every figure this produced an upper bound**, and both are
fixed here. It unioned met2, met3, met4, via2 and via3 into ONE flat Region
and merged it, so two wires crossing on different layers with no via between
them became a single polygon and read as connected -- the conductor is built
layer by layer now, joined only where a cut overlaps both metals. And it
carried its own copy of the placement, which was stale for the phase
generator, the comparator and the top switch, so their ports were probed at
coordinates no block occupied; it reads `floorplan.PLACEMENT` now.
"""

import pathlib
import sys

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import crossing_nets  # noqa: E402
import floorplan  # noqa: E402
import sky130  # noqa: E402

#: Read from the ledger, never copied. A second copy of a placement is a
#: second thing to forget to update, and this one was stale for three of the
#: six blocks.
_GDS_NAME = {"comparator": "strongarm"}
PLACE = {_GDS_NAME.get(name, name): (x, y) for name, (x, y, _) in floorplan.PLACEMENT.items()}
#: Every net the router draws, from the one definition of that. This was a
#: third copy and it listed **16**, so `vref`, `vdd` and `vss` were drawn by
#: the router and graded by nothing -- a net that is drawn and not graded is
#: a net nobody checked, which is the same shape as the array's linearity
#: gate: a suite of sound checks that leaves the actual question out.
SETTLED = list(crossing_nets.routed())


def conductors(path):
    """Metal2 up, joined ONLY where a via overlaps both of its metals.

    The flat union this replaced merged every layer at once, so a met3 wire
    crossing a met4 wire with no via between them was one polygon and counted
    as a connection. Here each metal is merged on its own, then a cut unions
    the two pieces it actually touches, which is the question being asked.
    """
    layout = db.Layout()
    layout.read(str(path))
    top = [c for c in layout.top_cells()][0]

    def reg(spec):
        return db.Region(top.begin_shapes_rec(layout.layer(*spec))).merged()

    # met1 and via1 are in this list because the router now draws on them.
    # They were absent while it ran on two layers, which was harmless then and
    # is not now: a grader blind to a layer reports every net routed on it as
    # BROKEN, so the failure would have read as a routing failure and sent the
    # next day after a path that already existed. The same shape as every
    # other instrument defect on this branch -- a quantity the tool cannot see
    # reported as a property of the circuit.
    metals = [
        reg(sky130.METAL1_GDS),
        reg(sky130.METAL2_GDS),
        reg(sky130.METAL3_GDS),
        reg(sky130.METAL4_GDS),
    ]
    # via3 that lands on a MiM plate is NOT a met3-to-met4 cut.
    #
    # It is the capacitor's own top-plate contact, and in the array 1173 of
    # 1322 via3 shapes are of that kind. Counted as cuts they weld every
    # plate in the array into a single conductor, so **b0..b9, bd and `top`
    # all extract as one net** before a single route is drawn -- which means
    # this grader could call a bit net whole because some route happened to
    # touch any other array net, and a short between two bits was
    # indistinguishable from correct wiring.
    #
    # The subtraction is `interacting`, not an area difference: a cut that
    # touches a plate at all is a plate contact.
    plate = reg(sky130.MIM_GDS_PLATE)
    via3 = reg(sky130.VIA3_GDS)
    cuts = [reg(sky130.VIA1_GDS), reg(sky130.VIA2_GDS), via3 - via3.interacting(plate)]

    # every merged polygon of every metal is a piece; vias union the pieces
    pieces = []
    at = []
    for li, metal in enumerate(metals):
        for poly in metal.each():
            at.append(li)
            pieces.append(poly)

    parent = list(range(len(pieces)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        a, b = find(i), find(j)
        if a != b:
            parent[b] = a

    for ci, cut in enumerate(cuts):
        lo, hi = ci, ci + 1
        for via in cut.each():
            vr = db.Region(via)
            touches = [
                i
                for i, poly in enumerate(pieces)
                if at[i] in (lo, hi) and not db.Region(poly).interacting(vr).is_empty()
            ]
            for other in touches[1:]:
                union(touches[0], other)

    groups = {}
    for i in range(len(pieces)):
        groups.setdefault(find(i), db.Region()).insert(pieces[i])
    joined = list(groups.values())
    return layout, joined


def main():
    out = {}
    for tag, name in (("draft", "sar_tile_draft"), ("routed", "sar_tile_routed")):
        path = ROOT / "build/tile" / f"{name}.gds"
        if not path.exists():
            print(f"{tag}: {path} is not built")
            continue
        layout, joined = conductors(path)
        dbu = layout.dbu

        by_net = {}
        for block in PLACE:
            p = ROOT / "build/layout" / f"{block}.gds"
            if p.exists():
                for port in crossing_nets.ports(block, p):
                    if port.net in SETTLED:
                        by_net.setdefault(port.net, []).append(port)

        whole = broken = 0
        detail = []
        for net in SETTLED:
            ports = [p for p in by_net.get(net, []) if p.block in PLACE]
            if len(ports) < 2:
                continue
            pts = []
            for port in ports:
                ox, oy = PLACE[port.block]
                pts.append((port.x + ox, port.y + oy, port.block))
            # the polygon holding the first port
            x, y, _ = pts[0]
            probe = db.Region(
                db.Box(
                    int((x - 0.2) / dbu),
                    int((y - 0.2) / dbu),
                    int((x + 0.2) / dbu),
                    int((y + 0.2) / dbu),
                )
            )
            holder = next(
                (c for c in joined if not c.interacting(probe).is_empty()),
                db.Region(),
            )
            if holder.is_empty():
                broken += 1
                detail.append(f"    {net}: no conductor at its {pts[0][2]} port")
                continue
            missing = []
            for x, y, block in pts[1:]:
                q = db.Region(
                    db.Box(
                        int((x - 0.2) / dbu),
                        int((y - 0.2) / dbu),
                        int((x + 0.2) / dbu),
                        int((y + 0.2) / dbu),
                    )
                )
                if holder.interacting(q).is_empty():
                    missing.append(block)
            if missing:
                broken += 1
                detail.append(f"    {net}: {pts[0][2]} not joined to {', '.join(missing)}")
            else:
                whole += 1
        out[tag] = (whole, broken)
        print(f"{tag:7s} {whole:2d} nets whole, {broken:2d} broken")
        for line in detail[:8]:
            print(line)
        if len(detail) > 8:
            print(f"    ... and {len(detail) - 8} more")

    if "draft" in out and "routed" in out:
        print(
            f"\n  control: the unrouted draft has {out['draft'][0]} whole, so a "
            f"whole net in the routed tile is the router's doing"
        )
        if out["draft"][0] >= out["routed"][0]:
            raise SystemExit(
                "  routing joined nothing: this check cannot tell a route "
                "from no route, so its verdict means nothing"
            )


if __name__ == "__main__":
    main()
