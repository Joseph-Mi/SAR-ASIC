"""Where along its own wire each port can be landed on.

A block that collects its nets on a stack of parallel wires at minimum
spacing is legal and cannot be connected to: an inter-block router puts a
landing on a port, the smallest the minimum-area rule allows, and that is
wider than the wire, so it comes inside the spacing of the wire beside it.
Spreading the stack costs height. Moving each port along its wire, to where
the two beside it have ended -- extending the wire to get there if need be --
costs none.
"""

from __future__ import annotations

import math

import sky130

#: Smaller than anything drawable, larger than the error in adding two of them.
SLACK = sky130.LAYOUT_GRID / 100


def landing(min_area: float) -> float:
    """Side of the smallest square landing a layer's minimum area allows."""
    return math.ceil(math.sqrt(min_area) / sky130.LAYOUT_GRID) * sky130.LAYOUT_GRID


def reach(span, x: float, half: float) -> tuple[float, float]:
    """A wire's span once extended to carry a port at `x`."""
    return min(span[0], x - half), max(span[1], x + half)


def fan(spans, preferred, bounds, half: float, clear: float, blocked=None) -> dict:
    """An x for every port, clear of the wires beside its own.

    `spans` is `{net: (lo, hi)}` in stacking order, `preferred` the x each net
    with a port would take if nothing were in its way, `bounds` the range a
    port's centre may take, `half` half the wire's width and `clear` how far a
    port's centre must sit, along the wires, from the end of a neighbour.
    `blocked` is `{net: [(lo, hi)]}`, ranges of x a port's centre may not take
    for a reason on another layer.

    Only neighbours constrain each other, so the stack is a chain and this is
    solved exactly, bottom up. It minimises the metal added first, since every
    micrometre of it loads a net, and then the distance a port moves.
    """
    order = list(spans)
    unknown = set(preferred) - set(order)
    if unknown:
        raise ValueError(f"ports with no wire: {sorted(unknown)}")
    ends = [e for lo, hi in spans.values() for e in (lo - clear, hi + clear)]
    # The end of one wire is not enough once two have to step past it in turn.
    shared = [e + k * (clear + half) for e in ends for k in (-1, 0, 1)]

    def on_grid(x):
        return round(x / sky130.LAYOUT_GRID) * sky130.LAYOUT_GRID

    def options(net):
        if net not in preferred:
            return [(None, 0.0)]
        lo, hi = spans[net]
        found = []
        shut = (blocked or {}).get(net, [])
        edges = [e for span in shut for e in span]
        for x in {on_grid(c) for c in [preferred[net], *shared, *edges]}:
            if any(a + SLACK < x < b - SLACK for a, b in shut):
                continue
            if bounds[0] - SLACK <= x <= bounds[1] + SLACK:
                added = max(0.0, lo - x + half) + max(0.0, x + half - hi)
                found.append((x, added + abs(x - preferred[net]) * 1e-3))
        return sorted(found)

    def extended(net, x):
        return spans[net] if x is None else reach(spans[net], x, half)

    def apart(x, span):
        return x is None or x <= span[0] - clear + SLACK or x >= span[1] + clear - SLACK

    # For each choice on the current wire, the cheapest way to have got there.
    paths: dict = {}
    for index, net in enumerate(order):
        step = {}
        for x, cost in options(net):
            if not index:
                step[x] = (cost, [x])
                continue
            below = order[index - 1]
            reachable = [
                (spent, chosen)
                for prior, (spent, chosen) in paths.items()
                if apart(x, extended(below, prior)) and apart(prior, extended(net, x))
            ]
            if reachable:
                spent, chosen = min(reachable, key=lambda item: item[0])
                step[x] = (spent + cost, [*chosen, x])
        if not step:
            raise ValueError(f"no port position for {net} clears the wire below it")
        paths = step
    _, chosen = min(paths.values(), key=lambda item: item[0])
    return {net: x for net, x in zip(order, chosen, strict=True) if x is not None}
