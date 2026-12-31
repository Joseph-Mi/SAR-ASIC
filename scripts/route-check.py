"""Is each crossing net routable on metal4 over the assembled tile?

`make route-space` showed met4 is 1.9 to 10.7% occupied over every block, so
there is room; room is not a path. This asks the next question directly, by
searching for one: build a grid over the tile, mark every met4 shape plus its
keep-away as blocked, unmark each net's own met4 as its terminals, and run a
breadth-first search between them.

What this is: an existence proof on one layer. A failure here means the net
cannot be drawn on met4 alone and needs a layer change or a block edit, which
is worth knowing before anyone draws anything. A success is **not** a route --
it ignores vias, antenna rules, the DD-13 ban on signal routing over the
array, matched routing for the comparator pair, and every other layer.

The grid step is deliberately coarser than the wire: a path on a 1 um grid
implies a 1 um channel exists, which is what is being asked. A finer grid
would find paths too narrow to use.
"""

import pathlib
import sys
from collections import deque

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import crossing_nets  # noqa: E402
import floorplan  # noqa: E402
import sky130  # noqa: E402
import template  # noqa: E402

STEP = 1.0
W, H = 334.88, 225.76
KEEP = sky130.METAL4_SPACING


def main():
    layout = db.Layout()
    layout.read(str(ROOT / "build/tile/sar_tile_draft.gds"))
    dbu = layout.dbu
    top = layout.top_cell()
    m4 = db.Region(top.begin_shapes_rec(layout.layer(*sky130.METAL4_GDS)))
    blocked_region = m4.sized(int(KEEP / dbu))

    nx, ny = int(W / STEP), int(H / STEP)
    print(f"grid {nx} x {ny} at {STEP} um, met4 plus {KEEP} um keep-away as obstacle")

    # Rasterise once: a cell is blocked if any obstacle touches it.
    blocked = bytearray(nx * ny)
    for poly in blocked_region.merged().each():
        bb = poly.bbox().to_dtype(dbu)
        for gy in range(max(0, int(bb.bottom / STEP)), min(ny, int(bb.top / STEP) + 1)):
            for gx in range(max(0, int(bb.left / STEP)), min(nx, int(bb.right / STEP) + 1)):
                blocked[gy * nx + gx] = 1
    free = nx * ny - sum(blocked)
    print(f"  {free:,} of {nx * ny:,} cells free ({100 * free / (nx * ny):.1f}%)\n")

    def reachable(starts, goals):
        seen = bytearray(nx * ny)
        q = deque()
        for gx, gy in starts:
            if 0 <= gx < nx and 0 <= gy < ny and not seen[gy * nx + gx]:
                seen[gy * nx + gx] = 1
                q.append((gx, gy))
        goalset = set(goals)
        while q:
            gx, gy = q.popleft()
            if (gx, gy) in goalset:
                return True
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ax, ay = gx + dx, gy + dy
                if 0 <= ax < nx and 0 <= ay < ny and not seen[ay * nx + ax]:
                    if not blocked[ay * nx + ax]:
                        seen[ay * nx + ax] = 1
                        q.append((ax, ay))
        return False

    return nx, ny, blocked, reachable


#: Read from the ledger, never copied -- the lesson `route-connected.py`
#: already records, learned here a second time. This was a literal, and by
#: the time anyone looked it was wrong for three of its six blocks
#: (`phase_gen`, `strongarm`, `top_switch` had all moved) and was missing
#: the glue entirely. A routability proof against a floorplan that no longer
#: exists reports on a tile nobody is building.
PLACE = {
    floorplan.gds_stem(block): floorplan.PLACEMENT[block.name][:2] for block in floorplan.drawn()
}
#: The hardened macro is a placed block too, and leaving it out is what made
#: every analog-to-digital net read as "fewer than two drawn terminals" --
#: the same verdict a block that has not been drawn yet gets, so sixteen
#: crossings sat unmeasured behind a message about missing geometry.
PLACE[crossing_nets.MACRO] = (0.0, template.analog_strip()[1])
PLACE[crossing_nets.PADS] = (0.0, 0.0)


def control(nx, ny, blocked, reachable):
    """Can this search report a failure?

    Nineteen reachable out of nineteen is also what a search returns when it
    is not searching -- a flood that escapes its obstacles reaches everything.
    So a wall is built across the full height of the tile and two cells either
    side of it are asked for a path. The search must refuse.

    Needed because three of this instrument's first four answers were its own:
    it called three ports "walled in" that have clear met4 within 1 um, the
    port's own metal being an obstacle to a search that started on it.
    """
    walled = bytearray(blocked)
    x = nx // 2
    for gy in range(ny):
        walled[gy * nx + x] = 1

    def reachable_walled(starts, goals):
        seen = bytearray(nx * ny)
        q = deque()
        for gx, gy in starts:
            seen[gy * nx + gx] = 1
            q.append((gx, gy))
        goalset = set(goals)
        while q:
            gx, gy = q.popleft()
            if (gx, gy) in goalset:
                return True
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ax, ay = gx + dx, gy + dy
                if 0 <= ax < nx and 0 <= ay < ny and not seen[ay * nx + ax]:
                    if not walled[ay * nx + ax]:
                        seen[ay * nx + ax] = 1
                        q.append((ax, ay))
        return False

    # Probe from cells that are actually free. The first attempt took
    # (x-2, ny//2) and (x+2, ny//2) on faith, and both were blocked, so the
    # control failed by reporting no path on the *same* side of the wall --
    # which is the control working: it refused to certify a search whose
    # endpoints could not reach anything.
    def nearest_free(x0, y0):
        for radius in range(0, 40):
            for dy in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    ax, ay = x0 + dx, y0 + dy
                    if 0 <= ax < nx and 0 <= ay < ny and not walled[ay * nx + ax]:
                        return [(ax, ay)]
        raise SystemExit("the control found no free cell to probe from")

    left = nearest_free(x - 6, ny // 2)
    right = nearest_free(x + 6, ny // 2)
    far_left = nearest_free(x - 20, ny // 2)
    across = reachable_walled(left, right)
    same = reachable_walled(left, far_left)
    print(f"control: with a wall at x={x}, across = {across}, same side = {same}")
    if across or not same:
        raise SystemExit(
            "  the control failed: this search cannot distinguish a blocked "
            "path from an open one, so its verdicts below mean nothing"
        )
    print("  it refuses the wall and allows the detour, so a failure is reportable\n")


def report():
    nx, ny, blocked, reachable = main()
    control(nx, ny, blocked, reachable)
    by_net = {}
    for block in PLACE:
        if block == crossing_nets.MACRO:
            # Its pins are declared, so they are read rather than extracted.
            for port in crossing_nets.macro_ports(template.macro_gds(ROOT)):
                by_net.setdefault(port.net, []).append(port)
            continue
        if block == crossing_nets.PADS:
            # The analog pads, likewise declared rather than drawn. The
            # grader has to know them for the same reason the router does:
            # a net it cannot give two endpoints is counted as skipped, and
            # a skipped net reads nothing like an open one in this report.
            for port in crossing_nets.pad_ports():
                by_net.setdefault(port.net, []).append(port)
            continue
        path = ROOT / "build/layout" / f"{block}.gds"
        if not path.exists():
            print(f"  {block}.gds is not built; its nets will read as one-ended")
            continue
        for port in crossing_nets.ports(block, path):
            by_net.setdefault(port.net, []).append(port)

    ok = bad = skipped = 0
    print(f"{'net':12s} {'kind':8s} {'blocks':>7s}  verdict")
    for net in crossing_nets.crossing_nets().values():
        here = [p for p in by_net.get(net.name, []) if p.block in PLACE]
        if len(here) < 2:
            skipped += 1
            continue
        # Each port's tile-coordinate cell, as a small patch so a blocked
        # centre does not read as an unreachable terminal.
        groups = []
        for port in here:
            ox, oy = PLACE[port.block]
            gx, gy = int((port.x + ox) / STEP), int((port.y + oy) / STEP)
            # Expand outward until free cells are found rather than
            # assuming the port's own neighbourhood is clear. A fixed patch
            # reported three ports "walled in" that have clear met4 within
            # 1 um -- the port sits under its own metal, which is an
            # obstacle to this search, so the terminal is the first free
            # cell beyond it and not the cell the label is on.
            patch = []
            for radius in range(1, 13):
                patch = [
                    (gx + dx, gy + dy)
                    for dx in range(-radius, radius + 1)
                    for dy in range(-radius, radius + 1)
                    if 0 <= gx + dx < nx
                    and 0 <= gy + dy < ny
                    and not blocked[(gy + dy) * nx + gx + dx]
                ]
                if patch:
                    break
            groups.append((port.block, patch))
        if any(not patch for _, patch in groups):
            dead = [b for b, patch in groups if not patch]
            print(
                f"{net.name:12s} {net.kind:8s} {len(here):7d}  "
                f"no free met4 within 12 um of its port in: {', '.join(dead)}"
            )
            bad += 1
            continue
        pairs_ok = all(reachable(groups[0][1], groups[i][1]) for i in range(1, len(groups)))
        if pairs_ok:
            ok += 1
            print(f"{net.name:12s} {net.kind:8s} {len(here):7d}  reachable")
        else:
            bad += 1
            unreached = [
                groups[i][0]
                for i in range(1, len(groups))
                if not reachable(groups[0][1], groups[i][1])
            ]
            print(
                f"{net.name:12s} {net.kind:8s} {len(here):7d}  "
                f"NO met4 path to {', '.join(unreached)}"
            )
    print(
        f"\n  {ok} reachable, {bad} not, {skipped} with fewer than two drawn "
        f"terminals in the analog strip"
    )
    print("  an existence proof on one layer: no vias, no antenna, no DD-13, no matched routing")


if __name__ == "__main__":
    report()
