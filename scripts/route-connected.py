"""Does each routed net end up as ONE conductor containing all its ports?

The merged-polygon count could not answer this. It went +39 when the routes
floated entirely, +12 once they landed, and stayed +12 when via stacks were
added -- because it is a total over 15,964 existing shapes, where a route that
joins three polygons into one subtracts two and a route that adds an isolated
stub adds one, and the two cancel invisibly. A sum of signed effects is not a
measurement of either.

So this asks per net: take the conductor containing the first port, and check
every other port of that net lies in it.
"""

import pathlib
import sys

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import crossing_nets  # noqa: E402
import sky130  # noqa: E402

PLACE = {
    "cap_array": (0.0, 0.0),
    "input_switches": (199.385, 0.0),
    "phase_gen": (199.550, 63.155),
    "strongarm": (302.880, 63.155),
    "top_switch": (329.030, 63.155),
    "dac_switches": (0.0, 94.020),
}
SETTLED = [f"b{i}" for i in range(10)] + ["bd", "top", "vcm", "phi_top", "phi_bot", "phi_bot_n"]


def conductors(path):
    """Metal2 up, joined through via2 and via3. Returns a list of Regions."""
    layout = db.Layout()
    layout.read(str(path))
    top = [c for c in layout.top_cells()][0]

    def reg(spec):
        return db.Region(top.begin_shapes_rec(layout.layer(*spec))).merged()

    m2, m3, m4 = reg(sky130.METAL2_GDS), reg(sky130.METAL3_GDS), reg(sky130.METAL4_GDS)
    v2, v3 = reg(sky130.VIA2_GDS), reg(sky130.VIA3_GDS)
    # Union everything, then let klayout merge: a via overlapping both metals
    # joins them into one polygon, which is the connectivity being asked for.
    joined = (m2 + m3 + m4 + v2 + v3).merged()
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
            holder = joined.interacting(probe)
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
