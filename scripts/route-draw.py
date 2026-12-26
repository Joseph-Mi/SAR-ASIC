"""Draw inter-block routes on metal4, as geometry rather than a feasibility claim.

`make route-check` proved a path exists for every crossing net. This emits
one: the same grid and obstacles, but the search keeps its predecessors so the
path can be read back, and each path becomes met4 wire in a routing cell that
is added to the tile.

Scope, deliberately narrow for a first pass:
  * metal4 only, so no vias and no layer changes;
  * one net at a time, each finished route becoming an obstacle for the next,
    which is the ordinary rip-up-free greedy order and will fail on some net
    eventually -- when it does, the failure is the interesting output;
  * the nets whose terminals are settled. `dac_b`, `phi_conv`, `vref`, `vin`
    and the force lines are left alone because `sim/analog.py` is being
    changed to build the forced-input mode out of transistors, and routing to
    a port that is about to be renamed is work thrown away.

DD-13 forbids routing signals over the array, and this does not yet know
that. Routes are reported with whether they cross the array so the ban can be
checked rather than assumed.
"""

import pathlib
import sys
from collections import deque

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import crossing_nets  # noqa: E402
import sky130  # noqa: E402

STEP = 1.0
W, H = 334.88, 225.76
KEEP = sky130.METAL4_SPACING
WIRE = 1.0

PLACE = {
    "cap_array": (0.0, 0.0),
    "input_switches": (199.385, 0.0),
    "phase_gen": (199.550, 63.155),
    "strongarm": (302.880, 63.155),
    "top_switch": (329.030, 63.155),
    "dac_switches": (0.0, 94.020),
}

#: Nets whose terminals are not about to move. See the module docstring.
SETTLED = (
    # The bottom-plate bus first, because it is the contended one: eleven
    # nets each needing the array, the input switches and the DAC, and the
    # greedy order is what decides who gets the channel. Routed last, ten of
    # the eleven failed behind `b0`, which took a 246 um path and kept it.
    *(f"b{i}" for i in range(10)),
    "bd",
    "top",
    "vcm",
    "phi_top",
    "phi_bot",
    "phi_bot_n",
)

ARRAY_BOX = (0.0, 0.0, 199.17, 93.64)


class Grid:
    def __init__(self, blocked, nx, ny):
        self.blocked, self.nx, self.ny = blocked, nx, ny

    def path(self, starts, goals):
        """Shortest grid path, or None. Keeps predecessors so it can be read."""
        prev = {}
        seen = bytearray(self.nx * self.ny)
        q = deque()
        for cell in starts:
            seen[cell[1] * self.nx + cell[0]] = 1
            q.append(cell)
            prev[cell] = None
        goalset = set(goals)
        while q:
            cur = q.popleft()
            if cur in goalset:
                out = []
                while cur is not None:
                    out.append(cur)
                    cur = prev[cur]
                return out[::-1]
            gx, gy = cur
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nxt = (gx + dx, gy + dy)
                if 0 <= nxt[0] < self.nx and 0 <= nxt[1] < self.ny:
                    i = nxt[1] * self.nx + nxt[0]
                    if not seen[i] and not self.blocked[i]:
                        seen[i] = 1
                        prev[nxt] = cur
                        q.append(nxt)
        return None

    def occupy(self, path):
        for gx, gy in path:
            self.blocked[gy * self.nx + gx] = 1


def array_cells(nx, ny):
    """The array's own footprint, as grid cells.

    DD-13 forbids routing signals over the array, and the first run of this
    router drove `top` 194 cells across it and `b0` 238. The ban is not about
    space -- met4 is 10.7% occupied there -- it is about coupling onto a
    floating node, which no linearity gate would see.

    Nets that *terminate* in the array are exempt: the top plate has to leave
    somehow, and so do the bottom plates. The ban is on everything else
    crossing it.
    """
    x0, y0, x1, y1 = ARRAY_BOX
    return {
        (gx, gy)
        for gx in range(max(0, int(x0 / STEP)), min(nx, int(x1 / STEP) + 1))
        for gy in range(max(0, int(y0 / STEP)), min(ny, int(y1 / STEP) + 1))
    }


def build():
    layout = db.Layout()
    layout.read(str(ROOT / "build/tile/sar_tile_draft.gds"))
    dbu = layout.dbu
    m4 = db.Region(layout.top_cell().begin_shapes_rec(layout.layer(*sky130.METAL4_GDS)))
    grown = m4.sized(int(KEEP / dbu))
    nx, ny = int(W / STEP), int(H / STEP)
    blocked = bytearray(nx * ny)
    for poly in grown.merged().each():
        bb = poly.bbox().to_dtype(dbu)
        for gy in range(max(0, int(bb.bottom / STEP)), min(ny, int(bb.top / STEP) + 1)):
            for gx in range(max(0, int(bb.left / STEP)), min(nx, int(bb.right / STEP) + 1)):
                blocked[gy * nx + gx] = 1
    return layout, Grid(blocked, nx, ny)


def terminals(grid, port):
    ox, oy = PLACE[port.block]
    gx, gy = int((port.x + ox) / STEP), int((port.y + oy) / STEP)
    for radius in range(1, 13):
        cells = [
            (gx + dx, gy + dy)
            for dx in range(-radius, radius + 1)
            for dy in range(-radius, radius + 1)
            if 0 <= gx + dx < grid.nx
            and 0 <= gy + dy < grid.ny
            and not grid.blocked[(gy + dy) * grid.nx + gx + dx]
        ]
        if cells:
            return cells
    return []


def over_array(path):
    x0, y0, x1, y1 = ARRAY_BOX
    return sum(1 for gx, gy in path if x0 <= gx * STEP <= x1 and y0 <= gy * STEP <= y1)


def main():
    layout, grid = build()
    by_net = {}
    for block in PLACE:
        p = ROOT / "build/layout" / f"{block}.gds"
        if p.exists():
            for port in crossing_nets.ports(block, p):
                by_net.setdefault(port.net, []).append(port)

    banned = array_cells(grid.nx, grid.ny)
    routes = layout.create_cell("inter_block_routes")
    m4_layer = layout.layer(*sky130.METAL4_GDS)
    dbu = layout.dbu
    drawn = failed = 0
    total_um = 0.0
    print(f"{'net':10s} {'segs':>5s} {'length':>9s}  over the array")
    for name in SETTLED:
        ports = [p for p in by_net.get(name, []) if p.block in PLACE]
        if len(ports) < 2:
            continue
        # DD-13: a net that does not touch the array may not cross it.
        touches_array = any(p.block == "cap_array" for p in ports)
        keep = set() if touches_array else banned
        saved = [(c, grid.blocked[c[1] * grid.nx + c[0]]) for c in keep]
        for c in keep:
            grid.blocked[c[1] * grid.nx + c[0]] = 1

        anchor = terminals(grid, ports[0])
        ok, why = True, ""
        for other in ports[1:]:
            goal = terminals(grid, other)
            if not anchor:
                ok, why = False, f"no free met4 near its port in {ports[0].block}"
                break
            if not goal:
                ok, why = False, f"no free met4 near its port in {other.block}"
                break
            path = grid.path(anchor, goal)
            if path is None:
                ok, why = (
                    False,
                    (
                        f"no met4 path to {other.block}"
                        + (" with the array barred (DD-13)" if keep else "")
                    ),
                )
                break
            grid.occupy(path)
            for i in range(len(path) - 1):
                (ax, ay), (bx, by) = path[i], path[i + 1]
                x0, x1 = sorted((ax * STEP, bx * STEP))
                y0, y1 = sorted((ay * STEP, by * STEP))
                routes.shapes(m4_layer).insert(
                    db.Box(
                        int((x0 - WIRE / 2) / dbu),
                        int((y0 - WIRE / 2) / dbu),
                        int((x1 + WIRE / 2) / dbu),
                        int((y1 + WIRE / 2) / dbu),
                    )
                )
            total_um += (len(path) - 1) * STEP
            crossing = over_array(path)
            print(
                f"{name:10s} {len(path):5d} {(len(path) - 1) * STEP:8.1f}u  "
                f"{crossing if crossing else 'no':>4}"
            )
            anchor = anchor + path
        for c, was in saved:
            grid.blocked[c[1] * grid.nx + c[0]] = was
        drawn += ok
        if not ok:
            failed += 1
            print(f"{name:10s} {'':5s} {'':9s}  FAILED: {why}")
    print(f"\n  {drawn} nets drawn, {failed} failed, {total_um:.0f} um of metal4")
    tops = [c for c in layout.top_cells() if c.cell_index() != routes.cell_index()]
    if len(tops) != 1:
        raise SystemExit(
            f"the tile has {len(tops)} top cells, so there is no one cell to "
            "add the routes to: the draft assembler is expected to leave "
            f"exactly one -- {[c.name for c in tops]}"
        )
    tops[0].insert(db.CellInstArray(routes.cell_index(), db.Trans()))
    out = ROOT / "build/tile/sar_tile_routed.gds"
    layout.write(str(out))
    print(f"  wrote {out}")


if __name__ == "__main__":
    main()
