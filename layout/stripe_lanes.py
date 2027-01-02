"""Open met4-free vertical lanes through a routed block for the supply stripes.

The tile carries vertical metal4 stripes spanning it
(`tinytapeout.POWER_STRIPE_LAYER`), drawn by `layout/power_stripes.py` -- this
module said "the platform paints" them, which is wrong and is corrected there;
the lane is needed either way. A stripe over a block's own metal4 merges with
it into one polygon: a short that no DRC deck reports. The DAC switches'
metal4 is horizontal lanes running up to 260 um, so no corridor exists unless
the lanes are broken where a stripe will cross.

Each lane crossing a keep-out window is cut there and carried under it on a
lower layer. A straight met3 bar is tried first, then met2, then met1, each
also at a small offset from the lane's height, and a position is taken only if
every shape it draws clears the metal already there. A riser or stitch whose
via3 falls inside a window is dropped onto the same bar. This runs on the
finished routing and before the ports are labelled, so it changes where metal
runs and not which nets are joined.
"""

from __future__ import annotations

import sky130

#: Width a stripe is designed for: what 20 mA of electromigration asks of
#: met4 (`model/pdn.width_for_current`), not the 1.2 um drawing minimum.
STRIPE_WIDTH = 2.94

#: Left edge of each stripe in **tile** coordinates. Right of the array's
#: last metal4 and left of the input switches' first, so the DAC is the only
#: block these two have to be opened through.
STRIPE_X = (191.0, 195.0)

#: Every conductor a bar may use, deepest last, and the via above each.
STACK = ("met3", "met2", "met1")


def windows(left: float, stripes=STRIPE_X, width: float = STRIPE_WIDTH) -> list:
    """The metal4 keep-out in block coordinates, for a block placed by its
    lower-left corner `left` at tile x = 0.

    One window over both stripes: the gap between them is too narrow to be
    worth carrying a lane back up into.
    """
    space = sky130.METAL4_SPACING if width <= 3.0 else sky130.METAL4_WIDE_SPACING
    return [(min(stripes) - space + left, max(stripes) + width + space + left)]


# --- geometry ---------------------------------------------------------------

_LANE_HALF = 0.165
_PAD_HALF_X = 0.37
_PAD_HALF_Y = 0.165
#: Half of a riser's width, which already encloses a via2 by `via2.4a`.
_DROP_HALF_X = 0.185
#: How far either side of a window a lane's bar may land.
_REACH = 22.0


def _spec(name):
    return getattr(sky130, f"{name.replace('met', 'METAL').upper()}_GDS")


def _spacing(name):
    return {
        "met1": sky130.METAL1_SPACING,
        "met2": sky130.METAL2_SPACING,
        "met3": sky130.METAL3_SPACING,
        "met4": sky130.METAL4_SPACING,
    }[name]


_VIA = {
    "met3": (sky130.VIA3_GDS, sky130.VIA3_SIDE),
    "met2": (sky130.VIA2_GDS, sky130.VIA2_SIDE),
    "met1": (sky130.VIA1_GDS, sky130.VIA1_SIDE),
}


def _bbox(poly) -> tuple:
    return (
        float(poly[:, 0].min()),
        float(poly[:, 1].min()),
        float(poly[:, 0].max()),
        float(poly[:, 1].max()),
    )


def _near(a, b, gap: float) -> bool:
    return (
        a[0] < b[2] + gap - 1e-6
        and b[0] < a[2] + gap - 1e-6
        and a[1] < b[3] + gap - 1e-6
        and b[1] < a[3] + gap - 1e-6
    )


def _component(boxes, x: float, y: float) -> set:
    """Indices of the merged shape of `boxes` that covers `(x, y)`."""
    found = {i for i, b in enumerate(boxes) if b[0] <= x <= b[2] and b[1] <= y <= b[3]}
    frontier = list(found)
    while frontier:
        first = boxes[frontier.pop()]
        for j, other in enumerate(boxes):
            if j not in found and _near(first, other, 1e-5):
                found.add(j)
                frontier.append(j)
    return found


def _covers(boxes, x: float, y: float) -> bool:
    """Whether one metal3 shape already encloses a via2 at `(x, y)`."""
    half = sky130.VIA2_SIDE / 2 + sky130.VIA2_METAL3_ENCLOSURE_ADJACENT
    return any(
        b[0] <= x - half + 1e-6
        and b[2] >= x + half - 1e-6
        and b[1] <= y - half + 1e-6
        and b[3] >= y + half - 1e-6
        for b in boxes
    )


def _clear(box, boxes, gap: float, skip=()) -> bool:
    return not any(_near(box, other, gap) for i, other in enumerate(boxes) if i not in skip)


def _lanes(cell) -> list:
    """The cell's own metal4 rectangles merged per lane: `(y0, y1, x0, x1)`."""
    rows: dict[tuple, list] = {}
    for polygons in cell.polygons:
        for points, layer, datatype in zip(
            polygons.polygons, polygons.layers, polygons.datatypes, strict=True
        ):
            if (layer, datatype) == sky130.METAL4_GDS:
                x0, y0, x1, y1 = _bbox(points)
                rows.setdefault((round(y0, 4), round(y1, 4)), []).append((x0, x1))
    out = []
    for (y0, y1), spans in rows.items():
        spans.sort()
        low, high = spans[0]
        for x0, x1 in spans[1:]:
            if x0 <= high + 1e-6:
                high = max(high, x1)
            else:
                out.append((y0, y1, low, high))
                low, high = x0, x1
        out.append((y0, y1, low, high))
    return sorted(out)


def _via3s(cell) -> list:
    out = []
    for polygons in cell.polygons:
        for points, layer, datatype in zip(
            polygons.polygons, polygons.layers, polygons.datatypes, strict=True
        ):
            if (layer, datatype) == sky130.VIA3_GDS:
                x0, y0, x1, y1 = _bbox(points)
                out.append(((x0 + x1) / 2, (y0 + y1) / 2))
    return out


class _Metal:
    """Every drawn shape per conductor, references flattened."""

    def __init__(self, cell):
        by_spec = cell.get_polygons(by_spec=True)
        self.boxes = {
            name: [_bbox(p) for p in by_spec.get(_spec(name), [])] for name in (*STACK, "met4")
        }

    def near(self, x0, y0, x1, y1) -> _Metal:
        """The same conductors, restricted to the shapes touching one region."""
        out = object.__new__(_Metal)
        region = (x0, y0, x1, y1)
        out.boxes = {
            name: [b for b in boxes if _near(b, region, 0.0)] for name, boxes in self.boxes.items()
        }
        return out


def _bridge(metal, layer, y, offset, sides, drops, limit=_REACH - 2.0):
    """A bar on `layer` at `y + offset` joining one landing a side and every drop.

    `sides` is `[(edge, direction)]` for each side of the window that keeps
    metal4; `drops` are the x of risers inside it. Returns `(landings, shapes)`
    with `shapes` as `(conductor, box)`, or None if anything is crowded.
    """
    depth = STACK.index(layer)
    levels = STACK[: depth + 1]
    own = {}
    for x in drops:
        own[x] = _component(metal.boxes["met3"], x, y)

    def stack(x, skip_met3):
        shapes = []
        for name in levels:
            # A riser dropped onto the bar is its own metal3 pad, and its pads
            # below stay riser-narrow: a wide one reaches the next column.
            half = _PAD_HALF_X if skip_met3 is None else _DROP_HALF_X
            box = (x - half, y - _PAD_HALF_Y, x + half, y + _PAD_HALF_Y)
            if name == "met3" and skip_met3 is not None:
                if layer == "met3" or _covers(metal.boxes["met3"], x, y):
                    continue
            skip = skip_met3 if name == "met3" and skip_met3 is not None else ()
            if not _clear(box, metal.boxes[name], _spacing(name), skip):
                return None
            shapes.append((name, box))
        if offset:
            stub = (
                x - _LANE_HALF,
                min(y, y + offset) - _LANE_HALF,
                x + _LANE_HALF,
                max(y, y + offset) + _LANE_HALF,
            )
            skip = skip_met3 if layer == "met3" and skip_met3 is not None else ()
            if not _clear(stub, metal.boxes[layer], _spacing(layer), skip):
                return None
            shapes.append((layer, stub))
        return shapes

    shapes = []
    for x in drops:
        got = stack(x, own[x])
        if got is None:
            return None
        shapes += got
    landings = []
    for edge, direction, held in sides:
        step = 0
        while True:
            x = round((edge + direction * (0.165 + 0.005 * step)) / 0.005) * 0.005
            step += 1
            if abs(x - edge) > limit:
                return None
            # A via3 already there is reused, and one too close would merge.
            if any(1e-6 < abs(x - other) < 0.42 for other in held):
                continue
            existing = any(abs(x - other) <= 1e-6 for other in held)
            skip = _component(metal.boxes["met3"], x, y) if existing else None
            got = stack(x, skip)
            if got is not None:
                break
        # The metal4 reaching the landing must not crowd another lane.
        reach = (
            min(x - _LANE_HALF, edge),
            y - _LANE_HALF,
            max(x + _LANE_HALF, edge),
            y + _LANE_HALF,
        )
        mine = _component(metal.boxes["met4"], edge + direction * 0.01, y)
        if not _clear(reach, metal.boxes["met4"], _spacing("met4"), mine):
            return None
        shapes += got
        landings.append((x, existing))

    xs = [x for x, _ in landings] + list(drops)
    if len(xs) > 1:
        bar = (min(xs) - _LANE_HALF, y + offset - _LANE_HALF, max(xs) + _LANE_HALF, 0.0)
        bar = (bar[0], bar[1], bar[2], y + offset + _LANE_HALF)
        skip = set().union(*own.values()) if layer == "met3" and own else set()
        if layer == "met3":
            for x, existing in landings:
                if existing:
                    skip |= _component(metal.boxes["met3"], x, y)
        if not _clear(bar, metal.boxes[layer], _spacing(layer), skip):
            return None
        shapes.append((layer, bar))
    return landings, shapes


def _offsets() -> list:
    """Heights to try, nearest first.

    A bar and the pads of its own landings must overlap or stand a full
    spacing apart: between the two is a notch narrower than `met2.2` or
    `met3.2` inside one net.
    """
    apart = 2 * _PAD_HALF_Y + sky130.METAL3_SPACING
    out = [0.0]
    for k in range(1, 61):
        step = k * 0.05
        if step <= 2 * _PAD_HALF_Y or step >= apart:
            out += [step, -step]
    return out


def _open_one(cell, window, rectangle) -> dict:
    a, b = window
    lanes = _lanes(cell)
    vias = _via3s(cell)
    metal = _Metal(cell)
    inside_reach = sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL4_ENCLOSURE

    crossing = [row for row in lanes if row[2] < b - 1e-6 and row[3] > a + 1e-6]
    drop_vias, kept, counts = [], [], {name: 0 for name in STACK}
    plans = []
    for y0, y1, x0, x1 in crossing:
        y = round((y0 + y1) / 2, 4)
        mine = sorted(x for x, vy in vias if abs(vy - y) < 1e-3 and x0 - 1e-6 <= x <= x1 + 1e-6)
        drops = [x for x in mine if a - inside_reach < x < b + inside_reach]
        left = [x for x in mine if x <= a - inside_reach]
        right = [x for x in mine if x >= b + inside_reach]
        plans.append((y0, y1, x0, x1, y, mine, drops, left, right))

    # Bottom lane first, and every bridge joins the obstacles the next must clear.
    for y0, y1, x0, x1, y, _mine, drops, left, right in plans:
        sides = []
        if left:
            sides.append((a, -1, left))
        if right:
            sides.append((b, 1, right))
        found = None
        if len(sides) + len(drops) > 1:
            local = metal.near(a - _REACH, y - 4.0, b + _REACH, y + 4.0)
            for offset in _offsets():
                for layer in STACK:
                    got = _bridge(local, layer, y, offset, sides, drops)
                    if got:
                        found = (layer, got)
                        break
                if found:
                    break
            if not found:
                raise SystemExit(
                    f"no way under the stripe window {a:.3f}..{b:.3f} for the metal4 "
                    f"lane at y {y:.3f} (x {x0:.2f}..{x1:.2f}, risers inside at "
                    f"{[round(v, 2) for v in drops]})"
                )
        drop_vias += [(x, y) for x in drops]
        pieces = []
        if found:
            layer, (landings, shapes) = found
            counts[layer] += 1
            for (_edge, direction, held), (x, existing) in zip(sides, landings, strict=True):
                ends = held + [x]
                lo, hi = min(ends) - _LANE_HALF, max(ends) + _LANE_HALF
                short = sky130.METAL4_MIN_AREA / (y1 - y0) + 0.01 - (hi - lo)
                if short > 0:
                    lo, hi = (lo - short, hi) if direction < 0 else (lo, hi + short)
                    lo = round(lo / 0.005) * 0.005
                    hi = round(hi / 0.005) * 0.005
                pieces.append((lo, hi))
                if not existing:
                    rectangle(cell, *_via_box(x, y, sky130.VIA3_SIDE), sky130.VIA3_GDS)
            for name, box in shapes:
                rectangle(cell, (box[0], box[1]), (box[2], box[3]), _spec(name))
                metal.boxes[name].append(box)
            # A via under every level below the one above it, at each point.
            depth = STACK.index(layer)
            points = [x for x, _ in landings] + drops
            for name in STACK[1 : depth + 1]:
                spec, side = _VIA[name]
                for x in points:
                    rectangle(cell, *_via_box(x, y, side), spec)
        else:
            # One side only and nothing to carry: the lane just stops short.
            for held in (left, right):
                if held:
                    pieces.append((min(held) - _LANE_HALF, max(held) + _LANE_HALF))
        kept.append((y0, y1, x0, x1, pieces))

    def is_cut(points, layer, datatype):
        px0, py0, px1, py1 = _bbox(points)
        if (layer, datatype) == sky130.METAL4_GDS:
            return any(
                abs(py0 - r[0]) < 1e-3 and px0 >= r[2] - 1e-3 and px1 <= r[3] + 1e-3 for r in kept
            )
        if (layer, datatype) == sky130.VIA3_GDS:
            cx, cy = (px0 + px1) / 2, (py0 + py1) / 2
            return any(abs(cx - x) < 1e-3 and abs(cy - y) < 1e-3 for x, y in drop_vias)
        return False

    cell.remove_polygons(is_cut)
    for y0, y1, _x0, _x1, pieces in kept:
        for lo, hi in pieces:
            rectangle(cell, (lo, y0), (hi, y1), sky130.METAL4_GDS)
    counts["lanes"] = len(crossing)
    return counts


def _via_box(x: float, y: float, side: float):
    half = side / 2
    snap = lambda v: round(v / 0.005) * 0.005  # noqa: E731
    return (snap(x - half), snap(y - half)), (snap(x - half) + side, snap(y - half) + side)


def open_lanes(cell, stripes, rectangle) -> list:
    """Cut every keep-out in `stripes` through `cell`. One tally per window."""
    return [_open_one(cell, window, rectangle) for window in stripes]


def relabel(cell, places: dict, lanes_before: list, stripes) -> dict:
    """Move any port off metal4 that is no longer there.

    `places` is `dac_switch_route.port_places`' result; a met4 label inside a
    window goes to the nearest metal4 left on the same lane.
    """
    now = _lanes(cell)
    out = dict(places)
    for net, (x, y, pin, label) in places.items():
        if pin != sky130.METAL4_PIN_GDS:
            continue
        half = sky130.METAL4_WIDTH_MIN / 2
        on = [r for r in now if r[0] - 1e-3 <= y <= r[1] + 1e-3]
        if any(r[2] + half <= x <= r[3] - half for r in on):
            continue
        (old,) = [r for r in lanes_before if r[0] - 1e-3 <= y <= r[1] + 1e-3 and r[2] <= x <= r[3]]
        pieces = [r for r in on if r[2] >= old[2] - 1.0 and r[3] <= old[3] + 1.0]
        if not pieces:
            raise SystemExit(f"{net}'s lane keeps no metal4 to label outside {stripes}")
        best = min(pieces, key=lambda r: abs((r[2] + r[3]) / 2 - x))
        out[net] = (round((best[2] + best[3]) / 2 / 0.005) * 0.005, y, pin, label)
    return out


def lanes(cell) -> list:
    """The cell's merged metal4 lanes, for `relabel` to compare against."""
    return _lanes(cell)
