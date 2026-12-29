"""The forced-input glue drawn as two-rail cells, routed over the devices.

The block is 148 small transistors and 31.7 um2 of channel. Drawn a gencell a
device with a routing column beside each, it was 114.355 x 80.160 um. Here the
transistors are drawn directly, the way a standard cell library draws them:

* a gate is one vertical poly stripe crossing the nfet below and the pfet
  above, contacted between them;
* neighbouring transistors share a source/drain where their nets agree, within
  a gate and between gates;
* rows alternate upright and flipped, so two rows share one tap strip and one
  n-well;
* supplies reach the tap strip on li, and every other net climbs straight up
  from its contact (licon, mcon, via1) to be routed on metal1 and metal2 over
  the devices;
* ports leave by the face their consumer is on.

The circuit is not restated: devices arrive parsed from the netlist. Widths are
kept, a wide device becoming parallel fingers, which netgen sums back.
"""

from __future__ import annotations

import dataclasses
import heapq
import itertools
import math
import random

import glue_place
import sky130

#: Two layers `tech/sky130.py` does not declare, because no other block draws
#: a transistor by hand: Magic's gencell draws theirs.
POLY_GDS = (66, 20)
NPC_GDS = (95, 20)

GATE_PITCH = 0.48
#: The routing grid. Sources, drains and gates all land on it, and two nets
#: keep two steps apart, which is 0.48 between centres.
GRID = 0.24
GRID_Y0 = 0.12
#: Added between two diffusion islands that cannot share.
BREAK = 0.72

LENGTH = 0.15
NFINGER_MAX = 1.0
PFINGER_MAX = 2.0

# One upright row, from the centre of its ground rail.
ROW_HEIGHT = 4.56
N_BOTTOM = 0.42
P_BOTTOM = 2.14
GATE_Y = 1.80
NWELL_BOTTOM = 1.90
#: Extra pitch a row costs when it cannot share its neighbour's tap strip.
UNSHARED_EXTRA = 0.72

TAP_HEIGHT = 0.29
RAIL = 0.29
PAD = 0.32
#: How far a wider finger's diffusion reaches past a column into a narrower one.
STEP = 0.09
WIRE = 0.17

FACES = ("left", "right", "bottom", "top")


@dataclasses.dataclass(frozen=True)
class Finger:
    left: str
    gate: str
    right: str
    width: float

    def flipped(self) -> Finger:
        return Finger(self.right, self.gate, self.left, self.width)


@dataclasses.dataclass(frozen=True)
class Cell:
    name: str
    n: tuple[Finger, ...]
    p: tuple[Finger, ...]

    def flipped(self) -> Cell:
        return Cell(
            self.name,
            tuple(f.flipped() for f in reversed(self.n)),
            tuple(f.flipped() for f in reversed(self.p)),
        )


def cells_of(devices) -> dict[str, Cell]:
    """One cell a gate, its two fingers-lists aligned gate for gate.

    Only the two shapes this block is made of are accepted: an inverter at any
    drive, and a NOR of single fingers.
    """
    grouped: dict[str, list] = {}
    for device in devices:
        grouped.setdefault(glue_place.column_of("X" + device.name), []).append(device)

    cells = {}
    for name, members in grouped.items():
        nfets = [d for d in members if d.kind == "n"]
        pfets = [d for d in members if d.kind == "p"]
        if len(nfets) != len(pfets):
            raise ValueError(f"{name}: {len(nfets)} nfets against {len(pfets)} pfets")
        if len(nfets) == 1:
            cells[name] = _inverter(name, nfets[0], pfets[0])
        else:
            cells[name] = _nor(name, nfets, pfets)
    return cells


def _inverter(name, nfet, pfet) -> Cell:
    d, gate, s = nfet.nets[0], nfet.nets[1], nfet.nets[2]
    if pfet.nets[0] != d or pfet.nets[1] != gate:
        raise ValueError(f"{name}: not an inverter")
    count = max(
        math.ceil(nfet.total_width / NFINGER_MAX - 1e-9),
        math.ceil(pfet.total_width / PFINGER_MAX - 1e-9),
    )

    def chain(rail, width):
        if width < sky130.W_MIN - 1e-9:
            raise ValueError(f"{name}: a finger of {width:.3f} um is below W_MIN")
        return tuple(
            Finger(rail, gate, d, width) if i % 2 == 0 else Finger(d, gate, rail, width)
            for i in range(count)
        )

    return Cell(
        name, chain(s, nfet.total_width / count), chain(pfet.nets[2], pfet.total_width / count)
    )


def _nor(name, nfets, pfets) -> Cell:
    """PMOS in series from the supply, NMOS alternating about the output."""
    chain, at = [], "vdd"
    left = list(pfets)
    while left:
        device = next(d for d in left if at in (d.nets[0], d.nets[2]))
        left.remove(device)
        other = device.nets[0] if device.nets[2] == at else device.nets[2]
        chain.append(Finger(at, device.nets[1], other, device.total_width))
        at = other
    n = []
    previous = "vss"
    for finger in chain:
        device = next(d for d in nfets if d.nets[1] == finger.gate)
        ends = {device.nets[0], device.nets[2]}
        other = next(iter(ends - {previous}))
        n.append(Finger(previous, finger.gate, other, device.total_width))
        previous = other
    if any(f.width > PFINGER_MAX + 1e-9 for f in chain) or any(
        f.width > NFINGER_MAX + 1e-9 for f in n
    ):
        raise ValueError(f"{name}: a NOR finger too wide to draw unfolded")
    return Cell(name, tuple(n), tuple(chain))


def width_of(cell: Cell, share: bool) -> float:
    fingers = len(cell.p)
    if share:
        return fingers * GATE_PITCH
    return fingers * GATE_PITCH + (fingers - 1) * BREAK


def orient(row: list[Cell], share: bool) -> list[tuple[Cell, bool]]:
    """Flip cells to share the most ends. Returns (cell, shares_with_previous)."""
    if not share:
        return [(cell, False) for cell in row]
    best = {0: (0, [(row[0], False)]), 1: (0, [(row[0].flipped(), False)])}
    for cell in row[1:]:
        step = {}
        for state, option in enumerate((cell, cell.flipped())):
            choices = []
            for count, chain in best.values():
                last = chain[-1][0]
                joins = (
                    last.n[-1].right == option.n[0].left and last.p[-1].right == option.p[0].left
                )
                choices.append((count + joins, chain + [(option, joins)]))
            step[state] = max(choices, key=lambda c: c[0])
        best = step
    return max(best.values(), key=lambda c: c[0])[1]


def snap(value: float) -> float:
    return round(value / sky130.LAYOUT_GRID) * sky130.LAYOUT_GRID


class Drawing:
    def __init__(self, top: str):
        import gdspy

        self.library = gdspy.GdsLibrary()
        self.cell = gdspy.Cell(top, exclude_from_current=True)
        self.library.add(self.cell)

    def rect(self, x0, y0, x1, y1, layer):
        import gdspy

        self.cell.add(
            gdspy.Rectangle(
                (snap(min(x0, x1)), snap(min(y0, y1))),
                (snap(max(x0, x1)), snap(max(y0, y1))),
                *layer,
            )
        )

    def square(self, x, y, side, layer):
        self.rect(x - side / 2, y - side / 2, x + side / 2, y + side / 2, layer)


@dataclasses.dataclass
class Placement:
    #: net -> list of access groups, each a list of grid nodes one mcon may sit on.
    pins: dict
    rails: list  # (y, net)
    width: float
    height: float
    shared_ends: int
    diffusion_area: float


def node_x(i: int) -> float:
    return i * GRID


def node_y(j: int) -> float:
    return GRID_Y0 + j * GRID


def place(draw: Drawing, rows: list[list[Cell]], mirror: bool, share: bool, x0: float) -> Placement:
    pins: dict[str, list] = {}
    rails: dict[float, str] = {}
    wells: list[tuple[float, float]] = []
    shared_ends = 0
    diffusion = 0.0
    right = x0
    pitch = ROW_HEIGHT if mirror else ROW_HEIGHT + UNSHARED_EXTRA
    for index, row in enumerate(rows):
        flipped = mirror and index % 2 == 1
        base = index * pitch

        def y(v, flipped=flipped, base=base):
            return base + (ROW_HEIGHT - v if flipped else v)

        rails[round(y(0.0), 3)] = "vss"
        rails[round(y(ROW_HEIGHT), 3)] = "vdd"
        wells.append(tuple(sorted((y(NWELL_BOTTOM), y(ROW_HEIGHT + 0.33)))))

        at = x0
        islands = {"n": [], "p": []}
        for number, (cell, joins) in enumerate(orient(row, share)):
            shared_ends += joins
            if number and not joins:
                at += BREAK
            for i, (fn, fp) in enumerate(zip(cell.n, cell.p, strict=True)):
                if i and not share:
                    at += BREAK
                begins = (i == 0 and not joins) or (i > 0 and not share)
                for kind, finger in (("n", fn), ("p", fp)):
                    if begins or not islands[kind]:
                        islands[kind].append([(at, finger.left, finger.width)])
                    else:
                        x, net, width = islands[kind][-1][-1]
                        if net != finger.left:
                            raise ValueError(f"{cell.name}: shared {net} against {finger.left}")
                        islands[kind][-1][-1] = (x, net, width)
                    islands[kind][-1].append((at + GATE_PITCH, finger.right, finger.width))
                at += GATE_PITCH
            # one poly stripe a column, both flavours
            start = at - len(cell.p) * GATE_PITCH - (0 if share else (len(cell.p) - 1) * BREAK)
            step = GATE_PITCH if share else GATE_PITCH + BREAK
            gates: dict[str, list[float]] = {}
            for i, (_fn, fp) in enumerate(zip(cell.n, cell.p, strict=True)):
                gx = start + i * step + GATE_PITCH / 2
                gates.setdefault(fp.gate, []).append(gx)
                draw.rect(
                    gx - LENGTH / 2,
                    y(N_BOTTOM - 0.13),
                    gx + LENGTH / 2,
                    y(P_BOTTOM + fp.width + 0.13),
                    POLY_GDS,
                )
                draw.rect(gx - 0.135, y(GATE_Y - 0.165), gx + 0.135, y(GATE_Y + 0.165), POLY_GDS)
                draw.square(gx, y(GATE_Y), sky130.LICON_SIDE, sky130.LICON_GDS)
            for net, xs in gates.items():
                if len(xs) > 1 and share:
                    draw.rect(
                        xs[0] - 0.135,
                        y(GATE_Y - 0.165),
                        xs[-1] + 0.135,
                        y(GATE_Y + 0.165),
                        POLY_GDS,
                    )
                    groups = [xs]
                else:
                    groups = [[gx] for gx in xs]
                for group in groups:
                    draw.rect(
                        group[0] - 0.085,
                        y(GATE_Y - 0.17),
                        group[-1] + 0.085,
                        y(GATE_Y + 0.17),
                        sky130.LI_GDS,
                    )
                    pins.setdefault(net, []).append(
                        [(round(gx / GRID), round((y(GATE_Y) - GRID_Y0) / GRID)) for gx in group]
                    )
        right = max(right, at)

        for kind, bottom in (("n", N_BOTTOM), ("p", P_BOTTOM)):
            for island in islands[kind]:
                # one rectangle a finger, so unequal widths step on the sd column
                spans = list(itertools.pairwise(island))
                for k, ((xa, _na, _wa), (xb, _nb, wb)) in enumerate(spans):
                    lo = xa - (0.145 if k == 0 else 0.0)
                    hi = xb + (0.145 if k == len(spans) - 1 else 0.0)
                    # a wider finger beside a narrower one still needs its own
                    # source/drain past the gate (poly.7)
                    if k and spans[k - 1][1][2] < wb:
                        lo = xa - STEP
                    if k + 1 < len(spans) and spans[k + 1][1][2] < wb:
                        hi = xb + STEP
                    draw.rect(lo, y(bottom), hi, y(bottom + wb), sky130.DIFF_GDS)
                    diffusion += (hi - lo) * wb
                for k, (x, net, width) in enumerate(island):
                    # contacts stay where both neighbours have diffusion
                    if 0 < k < len(island) - 1:
                        width = min(width, island[k + 1][2])
                    if share and "_m" in net:
                        continue  # a series node: shared diffusion, no contact
                    top = bottom + width
                    count = max(1, int((width - 2 * 0.08 - sky130.LICON_SIDE) // 0.34) + 1)
                    for k in range(count):
                        draw.square(
                            x, y(bottom + 0.165 + 0.34 * k), sky130.LICON_SIDE, sky130.LICON_GDS
                        )
                    if net == "vss":
                        draw.rect(x - 0.085, y(0.0), x + 0.085, y(top), sky130.LI_GDS)
                    elif net == "vdd":
                        draw.rect(x - 0.085, y(bottom), x + 0.085, y(ROW_HEIGHT), sky130.LI_GDS)
                    else:
                        draw.rect(x - 0.085, y(bottom), x + 0.085, y(top), sky130.LI_GDS)
                        a, b = sorted((y(bottom + 0.085), y(top - 0.085)))
                        j0 = math.ceil((a - GRID_Y0) / GRID - 1e-6)
                        j1 = math.floor((b - GRID_Y0) / GRID + 1e-6)
                        pins.setdefault(net, []).append(
                            [(round(x / GRID), j) for j in range(j0, j1 + 1)]
                        )
    height = (len(rows) - 1) * pitch + ROW_HEIGHT
    return Placement(pins, sorted(rails.items()), right, height, shared_ends, diffusion)


def frame(draw: Drawing, placed: Placement, rows: int, mirror: bool, left: float, right: float):
    """Tap strips, rails, wells and implants, across the whole width."""
    pitch = ROW_HEIGHT if mirror else ROW_HEIGHT + UNSHARED_EXTRA
    x0, x1 = left, right
    for y, _net in placed.rails:
        nwell_side = _net == "vdd"
        draw.rect(x0, y - TAP_HEIGHT / 2, x1, y + TAP_HEIGHT / 2, sky130.TAP_GDS)
        implant = sky130.NSDM_GDS if nwell_side else sky130.PSDM_GDS
        draw.rect(x0 - 0.125, y - 0.27, x1 + 0.125, y + 0.27, implant)
        draw.rect(x0, y - 0.085, x1, y + 0.085, sky130.LI_GDS)
        draw.rect(x0, y - RAIL / 2, x1, y + RAIL / 2, sky130.METAL1_GDS)
        x = x0 + 0.24
        while x <= x1 - 0.24:
            draw.square(x, y, sky130.LICON_SIDE, sky130.LICON_GDS)
            draw.square(x, y, sky130.MCON_SIDE, sky130.MCON_GDS)
            x += 0.48
    wells = []
    for index in range(rows):
        flipped = mirror and index % 2 == 1
        base = index * pitch

        def y(v, flipped=flipped, base=base):
            return base + (ROW_HEIGHT - v if flipped else v)

        def band(a, b, layer, y=y):
            draw.rect(x0 - 0.125, y(a), x1 + 0.125, y(b), layer)

        band(0.27, 1.60, sky130.NSDM_GDS)
        band(2.00, ROW_HEIGHT - 0.27, sky130.PSDM_GDS)
        band(GATE_Y - 0.185, GATE_Y + 0.185, NPC_GDS)
        wells.append(sorted((y(NWELL_BOTTOM), y(ROW_HEIGHT + 0.33))))
    for a, b in wells:
        draw.rect(x0 - 0.33, a, x1 + 0.33, b, sky130.NWELL_GDS)


# --- routing ------------------------------------------------------------------


class Router:
    """Negotiated-congestion maze routing on metal1 (layer 0) and metal2 (1).

    Two nets may not come within one grid step of each other on a layer, which
    at 0.32 um pads is 0.16 um of clear metal.
    """

    VIA_COST = 3.0

    def __init__(self, imin, imax, jmin, jmax):
        self.imin, self.imax, self.jmin, self.jmax = imin, imax, jmin, jmax
        self.blocked: dict = {}  # node -> the one net allowed there, or None
        self.use: dict = {}  # node -> {net: count} of halos covering it
        self.history: dict = {}

    def block(self, node, but=None):
        if node in self.blocked and self.blocked[node] != but:
            but = None
        self.blocked[node] = but

    def halo(self, node):
        z, i, j = node
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                yield (z, i + di, j + dj)

    def mark(self, net, nodes, sign):
        for node in nodes:
            for near in self.halo(node):
                held = self.use.setdefault(near, {})
                held[net] = held.get(net, 0) + sign
                if not held[net]:
                    del held[net]

    def others(self, net, node):
        held = self.use.get(node)
        if not held:
            return 0
        return len(held) - (net in held)

    def cost(self, net, node, pressure):
        return (1.0 + self.history.get(node, 0.0)) * (1.0 + pressure * self.others(net, node))

    def ok(self, net, node):
        z, i, j = node
        if not (self.imin <= i <= self.imax and self.jmin <= j <= self.jmax):
            return False
        return node not in self.blocked or self.blocked[node] == net

    def search(self, net, sources, goal, pressure, cuts=frozenset()):
        best = {n: 0.0 for n in sources}
        parent = {}
        queue = [(0.0, n) for n in sources]
        heapq.heapify(queue)
        while queue:
            dist, node = heapq.heappop(queue)
            if dist > best[node]:
                continue
            if goal(node):
                path = [node]
                while node in parent:
                    node = parent[node]
                    path.append(node)
                return path[::-1]
            z, i, j = node
            # metal1 prefers to run across, metal2 up
            steps = [
                ((z, i + 1, j), 1.0 if z == 0 else 1.6),
                ((z, i - 1, j), 1.0 if z == 0 else 1.6),
                ((z, i, j + 1), 1.6 if z == 0 else 1.0),
                ((z, i, j - 1), 1.6 if z == 0 else 1.0),
                ((1 - z, i, j), self.VIA_COST),
            ]
            for nxt, weight in steps:
                if not self.ok(net, nxt):
                    continue
                if nxt[0] != z and (i, j) not in cuts and crowded((i, j), cuts):
                    continue
                total = dist + weight * self.cost(net, nxt, pressure)
                if total < best.get(nxt, 1e18):
                    best[nxt] = total
                    parent[nxt] = node
                    heapq.heappush(queue, (total, nxt))
        return None

    def net(self, net, groups, face, pressure, band=None):
        """A tree joining every access group, and the face if it is a port.

        Returns (paths, chosen access nodes, exit node).
        """
        groups = [[(0, i, j) for i, j in g if self.ok(net, (0, i, j))] for g in groups]
        if any(not g for g in groups):
            raise SystemExit(f"{net}: a pin with no access node")
        anchor = (
            sum(g[0][1] for g in groups) / len(groups),
            sum(g[0][2] for g in groups) / len(groups),
        )
        todo = sorted(groups, key=lambda g: abs(g[0][1] - anchor[0]) + abs(g[0][2] - anchor[1]))
        paths, access = [], []
        tree: set = set()
        first = todo.pop(0)
        sources = set(first)
        pending = True
        while todo:
            targets = {n: k for k, g in enumerate(todo) for n in g}
            mine = cut_layers(paths, access)[1]
            path = self.search(net, sources, targets.__contains__, pressure, mine)
            if path is None:
                raise SystemExit(f"{net}: no path")
            group = todo.pop(targets[path[-1]])
            del group
            if pending:
                access.append(path[0])
                pending = False
            access.append(path[-1])
            paths.append(path)
            tree |= set(path)
            sources = tree
        if pending and not todo:
            access.append(None)
        exit_node = None
        if face:
            goal = {
                "left": lambda n: n[0] == 0 and n[1] == self.imin,
                "right": lambda n: n[0] == 0 and n[1] == self.imax,
                "bottom": lambda n: n[0] == 1 and n[2] == self.jmin,
                "top": lambda n: n[0] == 1 and n[2] == self.jmax,
            }[face]
            where = ""
            if band is not None:
                low, high = band
                axis = 2 if face in ("left", "right") else 1
                on_face = goal

                def goal(node, on_face=on_face, axis=axis, low=low, high=high):
                    """On the face, and inside this net's own stretch of it."""
                    return on_face(node) and low <= node[axis] <= high

                where = f", between {low} and {high} along it"
            mine = cut_layers(paths, access)[1]
            path = self.search(net, tree or set(first), goal, pressure, mine)
            if path is None:
                raise SystemExit(f"{net}: no path to the {face} face{where}")
            if pending:
                access = [path[0]]
            paths.append(path)
            exit_node = path[-1]
        elif pending:
            access = [first[0]]
        return paths, [a for a in access if a], exit_node


def crowded(at, cuts) -> bool:
    """Is there another cut *of the same layer* within one grid step?

    Both populations this is asked about are square and the grid is 0.24, so
    a neighbour is 0.24 away orthogonally and 0.3394 diagonally, and the
    nearest approach of two axis-aligned squares offset diagonally is their
    corners. Against sky130's own figures every neighbour in the eight is a
    spacing violation, which is why the test is the eight and not the four:

        mcon  0.17 wide, 0.19 apart -> orthogonal gap 0.07, diagonal 0.0990
        via1  0.15 wide, 0.17 apart -> orthogonal gap 0.09, diagonal 0.1273

    What it must NOT be asked is whether an mcon is near a via1. See
    `cut_layers`.
    """
    i, j = at
    return any((a, b) != at and abs(a - i) <= 1 and abs(b - j) <= 1 for a, b in cuts)


def cut_layers(paths, access) -> tuple[set, set]:
    """Where a net has an mcon, and where it has a via1 -- kept apart.

    An access node is contacted with `MCON_GDS` and a z transition with
    `VIA1_GDS`: two layers. sky130 states a spacing between two mcons and a
    spacing between two via1s and **none between an mcon and a via1** -- the
    only geometry they share is the metal1 pad both draw, and that is one
    polygon of one net, which is what a pad is for.

    Measuring them as one population is what this returned until it was
    measured. It refused a via beside the very pin that via is reaching, and
    a pin is where the cell put the device's contact, so no routing choice
    could satisfy the refusal: **18 of 18 (rows, seed) trials failed to
    converge**, every residual fault was an mcon against a via1, and the
    populations that do carry a rule -- via1 against via1, mcon against mcon
    -- were empty at every iteration of every trial. A rule applied across
    the boundary of the thing it governs, which is this project's most
    repeated error shape, and here it did not merely mis-measure: it made the
    block undrawable.
    """
    pins = {(a[1], a[2]) for a in access if a and a[0] == 0}
    vias = set()
    for path in paths:
        vias |= {(a[1], a[2]) for a, b in itertools.pairwise(path) if a[0] != b[0]}
    return pins, vias


def own_faults(paths, access) -> list:
    """Nodes where a net breaks a rule against itself.

    Two cuts of one layer within a step of each other, or two nodes touching
    only at a corner, whose metal meets in a sliver.
    """
    faults = []
    for cuts in cut_layers(paths, access):
        faults += [(z, i, j) for i, j in cuts if crowded((i, j), cuts) for z in (0, 1)]
    nodes = {n for path in paths for n in path} | set(access)
    for z, i, j in nodes:
        for di, dj in ((1, 1), (1, -1)):
            if (z, i + di, j + dj) in nodes and not {(z, i + di, j), (z, i, j + dj)} & nodes:
                faults += [(z, i, j), (z, i + di, j + dj)]
    return faults


def ordered_bands(names, low: int, high: int) -> dict:
    """One disjoint band of the free axis per name, in the order given.

    What this buys is a port *order*, and the reason it is spelled as a
    property of each net's goal rather than as a sequence the nets are
    routed in is that `route` reroutes in a shuffled order and rips up
    whatever it has: a rule that reads "leave to the right of the last one"
    would hold or not hold depending on the shuffle, while a band is
    honoured by every iteration and by every rip-up.

    A band is at least two steps wide because two nets one step apart is a
    conflict -- the router claims a 3x3 halo around every node it uses -- so
    bands of one would make the negotiation decide the order after all, at
    the boundaries.

    Both edges come off the same floor for that reason. Taking the high edge
    from `ceil` reads as the obvious way to use the whole face and makes each
    band's last step the next band's first, so two neighbours could sit on
    one node and the order between them would be whatever the negotiation
    settled -- the one thing a band exists to take away from it. It drew a
    face that happened to come out in order, which is why the control for it
    is arithmetic and not a routed block.
    """
    span = high - low + 1
    if span < 2 * len(names):
        raise SystemExit(
            f"{len(names)} ordered ports want {2 * len(names)} steps of face and "
            f"the face has {span}: widen the block or drop the order"
        )
    share = span / len(names)
    return {
        name: (low + math.floor(k * share), low + math.floor((k + 1) * share) - 1)
        for k, name in enumerate(names)
    }


def route(
    router: Router,
    pins: dict,
    faces: dict,
    bands: dict | None = None,
    iterations: int = 200,
    seed: int = 1,
):
    rng = random.Random(seed)
    names = sorted(
        (n for n in set(pins) if len(pins[n]) > 1 or n in faces),
        key=lambda n: (len(pins[n]), n),
    )
    found: dict = {}
    pressure = 0.5
    for _ in range(iterations):
        for net in names:
            if net in found:
                router.mark(net, {n for p in found[net][0] for n in p} | set(found[net][1]), -1)
            found[net] = router.net(
                net, pins[net], faces.get(net), pressure, (bands or {}).get(net)
            )
            router.mark(net, {n for p in found[net][0] for n in p} | set(found[net][1]), 1)
        conflicts = []
        for net in names:
            for node in {n for p in found[net][0] for n in p} | set(found[net][1]):
                if router.others(net, node):
                    conflicts.append(node)
        for net in names:
            conflicts.extend(own_faults(*found[net][:2]))
        if not conflicts:
            return found
        for node in conflicts:
            router.history[node] = router.history.get(node, 0.0) + 1.0
        pressure *= 1.3
        pressure = min(pressure, 1e3)
        rng.shuffle(names)
    census: dict = {}
    for net in names:
        nodes = {n for p in found[net][0] for n in p} | set(found[net][1])
        count = sum(1 for node in nodes if router.others(net, node))
        if count:
            census[net] = count
    raise SystemExit(
        f"routing did not converge: {len(conflicts)} conflicting nodes, "
        f"{sorted(census.items(), key=lambda kv: -kv[1])}"
    )


# --- the block ----------------------------------------------------------------


@dataclasses.dataclass
class Built:
    drawing: Drawing
    width: float
    height: float
    shared_ends: int
    diffusion_area: float
    ports: dict


def build(
    devices,
    terminals,
    faces: dict,
    rows: int,
    top: str = "glue",
    mirror: bool = True,
    share: bool = True,
    margin: int = 4,
    seed: int = 1,
    port_order: dict | None = None,
    iterations: int = 200,
    snake: bool = True,
    channel: int = 0,
) -> Built:
    import gdspy

    cells = cells_of(devices)
    order = glue_place.slice_order(sorted(cells))
    widths = {name: width_of(cells[name], share) for name in order}
    runs = glue_place.split_order(order, widths, rows, BREAK)
    stacked = [
        [cells[name] for name in (run if not snake or k % 2 == 0 else run[::-1])]
        for k, run in enumerate(runs)
    ]

    draw = Drawing(top)
    # columns left of the cells hold the ground strap, right of them the supply
    x0 = snap(margin * GRID)
    placed = place(draw, stacked, mirror, share, x0)
    imax = round((placed.width) / GRID) + margin
    right = node_x(imax)
    jmin = -4
    jmax = math.ceil((placed.height - GRID_Y0) / GRID) + 3 + channel
    frame(draw, placed, rows, mirror, 0.0, right)

    router = Router(0, imax, jmin, jmax)
    straps = {"vss": 1, "vdd": imax - 1}
    for y, net in placed.rails:
        for j in range(jmin, jmax + 1):
            gap = abs(node_y(j) - y)
            if gap < RAIL / 2 + sky130.METAL1_SPACING + PAD / 2:
                for i in range(0, imax + 1):
                    router.block((0, i, j))
            if gap < PAD:
                i = straps[net]
                for di in (-1, 0, 1):
                    router.block((1, i + di, j))
    for i in straps.values():
        for j in range(jmin, jmax + 1):
            for di in (-1, 0, 1):
                router.block((1, i + di, j))
    # a mcon may not sit beside another net's li contact
    for net, groups in placed.pins.items():
        for group in groups:
            for i, j in group:
                for di in (-1, 0, 1):
                    router.block((0, i + di, j), but=net)

    # The straps own the three leftmost and three rightmost columns on
    # metal2, so an ordered face is divided over what is left of it.
    bands: dict = {}
    for face, names in (port_order or {}).items():
        if face in ("top", "bottom"):
            bands.update(ordered_bands(names, min(straps.values()) + 2, max(straps.values()) - 2))
        else:
            bands.update(ordered_bands(names, jmin, jmax))

    found = route(router, placed.pins, faces, bands, iterations=iterations, seed=seed)

    metal = (sky130.METAL1_GDS, sky130.METAL2_GDS)
    pin_layers = (
        (sky130.METAL1_PIN_GDS, sky130.METAL1_LABEL_GDS),
        (sky130.METAL2_PIN_GDS, sky130.METAL2_LABEL_GDS),
    )
    ports = {}
    for net, (paths, access, exit_node) in found.items():
        vias = set()
        for _z, i, j in access:
            draw.square(node_x(i), node_y(j), sky130.MCON_SIDE, sky130.MCON_GDS)
            draw.square(node_x(i), node_y(j), PAD, sky130.METAL1_GDS)
        for path in paths:
            for a, b in itertools.pairwise(path):
                if a[0] != b[0]:
                    vias.add((a[1], a[2]))
                    continue
                xa, ya, xb, yb = node_x(a[1]), node_y(a[2]), node_x(b[1]), node_y(b[2])
                draw.rect(
                    min(xa, xb) - WIRE / 2,
                    min(ya, yb) - WIRE / 2,
                    max(xa, xb) + WIRE / 2,
                    max(ya, yb) + WIRE / 2,
                    metal[a[0]],
                )
        nodes = {n for path in paths for n in path} | set(access)
        for z, i, j in nodes:
            for other in ((z, i + 1, j), (z, i, j + 1)):
                if other in nodes:
                    draw.rect(
                        node_x(i) - WIRE / 2,
                        node_y(j) - WIRE / 2,
                        node_x(other[1]) + WIRE / 2,
                        node_y(other[2]) + WIRE / 2,
                        metal[z],
                    )
        for i, j in vias:
            x, y = node_x(i), node_y(j)
            draw.square(x, y, sky130.VIA1_SIDE, sky130.VIA1_GDS)
            draw.square(x, y, PAD, sky130.METAL1_GDS)
            draw.square(x, y, PAD, sky130.METAL2_GDS)
        if exit_node:
            z, i, j = exit_node
            x, y = node_x(i), node_y(j)
            draw.square(x, y, PAD, metal[z])
            pin, label = pin_layers[z]
            draw.square(x, y, WIRE, pin)
            draw.cell.add(
                gdspy.Label(net, (snap(x), snap(y)), "o", layer=label[0], texttype=label[1])
            )
            ports[net] = (faces[net], x, y)

    low, high = min(y for y, _ in placed.rails), max(y for y, _ in placed.rails)
    for net, i in straps.items():
        x = node_x(i)
        mine = [y for y, n in placed.rails if n == net]
        draw.rect(x - PAD / 2, low - PAD / 2, x + PAD / 2, high + PAD / 2, sky130.METAL2_GDS)
        for y in mine:
            draw.square(x, y, sky130.VIA1_SIDE, sky130.VIA1_GDS)
            draw.square(x, y, PAD, sky130.METAL1_GDS)
        pin, label = pin_layers[0]
        lx = node_x(imax // 2)
        draw.rect(lx - 0.1, mine[0] - 0.1, lx + 0.1, mine[0] + 0.1, pin)
        draw.cell.add(
            gdspy.Label(net, (snap(lx), snap(mine[0])), "o", layer=label[0], texttype=label[1])
        )
        ports[net] = ("rail", lx, mine[0])

    missing = set(terminals) - set(ports)
    if missing:
        raise SystemExit(f"terminals with no port: {sorted(missing)}")
    _order_labels(draw, terminals)
    _close_notches(draw)
    (lx, ly), (ux, uy) = draw.cell.get_bounding_box()
    return Built(draw, ux - lx, uy - ly, placed.shared_ends, placed.diffusion_area, ports)


def _order_labels(draw: Drawing, terminals) -> None:
    """Magic numbers ports in the order it meets the labels."""
    found = {label.text: label for label in draw.cell.labels}
    draw.cell.labels = [found[t] for t in terminals]


def _close_notches(draw: Drawing) -> None:
    """Fill same-polygon gaps under the spacing rule that pads and wires leave.

    Different nets are at least a spacing apart, so closing by half of it
    cannot join two of them; LVS is what holds that.
    """
    import gdspy

    for layer, space in (
        (sky130.METAL1_GDS, sky130.METAL1_SPACING),
        (sky130.METAL2_GDS, sky130.METAL2_SPACING),
        (sky130.LI_GDS, sky130.LI_SPACING),
        (sky130.PSDM_GDS, sky130.PSDM_SPACING),
        (sky130.NSDM_GDS, sky130.NSDM_SPACING),
        (sky130.NWELL_GDS, 0.3),
        (POLY_GDS, 0.14),
        (NPC_GDS, 0.14),
        (sky130.DIFF_GDS, 0.14),
    ):
        polys = [
            p
            for s in draw.cell.polygons
            for p, lay, dt in zip(s.polygons, s.layers, s.datatypes, strict=True)
            if (lay, dt) == layer
        ]
        half = space / 2 - sky130.LAYOUT_GRID
        grown = gdspy.offset(
            polys, half, join="miter", tolerance=10, join_first=True, precision=1e-4
        )
        closed = gdspy.offset(
            grown, -half, join="miter", tolerance=10, join_first=True, precision=1e-4
        )
        draw.cell.remove_polygons(lambda pts, lay, dt, layer=layer: (lay, dt) == layer)
        for points in closed.polygons:
            draw.cell.add(
                gdspy.Polygon(
                    [(snap(a), snap(b)) for a, b in points], layer=layer[0], datatype=layer[1]
                )
            )
