"""Route the folded glue one row pair at a time.

`phase_gen_route.join_on_lanes` gives every net a lane above the whole block,
so a riser from the bottom row must find an x clear of metal3 in every row
above it. Folded into several pairs no gate gap makes that column exist. Here
each pair has its own lanes in a channel above it, so a riser only ever crosses
its own pair, and two things carry signals between and out of the pairs:

* **a spine** -- a metal3 column right of every ring, one for each net that
  appears in more than one pair, joining that net's lanes;
* **the right face** -- every terminal's lane runs on to the block's right
  edge, where it is labelled with nothing of its own layer beyond it.
"""

from __future__ import annotations

import phase_gen_place
import phase_gen_route
import rings
import sky130


def pair_of(boxes, floors) -> list[list]:
    """Split pad boxes by row pair, given each pair's lowest y from the bottom."""
    split = [[] for _ in floors]
    for box in boxes:
        middle = (box[3] + box[4]) / 2
        below = [index for index, floor in enumerate(floors) if middle >= floor]
        if not below:
            raise ValueError(f"the pad of {box[0]} at y={middle:.2f} is below every pair")
        split[below[-1]].append(box)
    return split


def crossing(split) -> list[str]:
    """The nets with pads in more than one pair."""
    found: dict[str, int] = {}
    for boxes in split:
        for net in {box[0] for box in boxes}:
            found[net] = found.get(net, 0) + 1
    return sorted(net for net, count in found.items() if count > 1)


def join_by_pair(top, boxes, rung, ports, rectangle) -> tuple[dict, dict]:
    """Join every net, and bring every port in `ports` to the right face.

    Returns net -> `(x, lane_y)` for each port, and a summary of what was drawn.
    """
    half = {"n": rings.PSUB.width / 2, "p": rings.NWELL.width / 2}
    pairs = len(rung) // 2
    floors = [rung[f"n{k}"]["centre"][0][1] - half["n"] for k in range(pairs)]
    ceilings = [rung[f"p{k}"]["centre"][1][1] + half["p"] for k in range(pairs)]
    right = max(ring["centre"][1][0] for ring in rung.values()) + max(half.values())

    split = pair_of(boxes, floors)
    ports = set(ports) - phase_gen_place.RAILS
    cross = crossing(split)
    pitch = phase_gen_place.RISER_PITCH
    spine = {net: rings.snap(right + pitch * (index + 1)) for index, net in enumerate(cross)}
    edge = rings.snap(right + pitch * (len(cross) + 1))

    lane_half = (
        max(sky130.METAL4_WIDTH_MIN, sky130.VIA3_SIDE + 2 * sky130.VIA3_METAL4_ENCLOSURE) / 2
    )
    spine_half = phase_gen_place.RISER_WIDTH / 2
    via = sky130.VIA3_SIDE / 2

    landed: dict[str, list[float]] = {}
    places, columns, lanes, heights = {}, 0, 0, []
    for index, here in enumerate(split):
        nets = {box[0] for box in here}
        reach = {net: spine[net] for net in nets & set(cross)}
        reach.update({net: edge for net in nets & ports})
        drawn = phase_gen_route.join_on_lanes(
            top,
            here,
            rectangle,
            ceiling=ceilings[index],
            ports=set(reach),
            reach=reach,
        )
        highest = max((row[0] for row in drawn.values()), default=ceilings[index])
        used = highest + lane_half - ceilings[index]
        heights.append(used)
        if index + 1 < pairs and highest + lane_half + sky130.METAL4_SPACING > floors[index + 1]:
            raise SystemExit(
                f"pair {index}'s lanes need {used:.2f} um above it and the channel "
                f"ends at {floors[index + 1] - ceilings[index]:.2f}: widen the channel"
            )
        for net, (lane_y, count, _first, _last) in drawn.items():
            columns += count
            lanes += 1
            if net in spine:
                landed.setdefault(net, []).append(lane_y)
            if net in ports:
                places.setdefault(net, (rings.snap(edge - lane_half), lane_y))

    for net, x in spine.items():
        ys = landed[net]
        low = min(ys) - spine_half
        high = max(ys) + spine_half
        rectangle(top, (x - spine_half, low), (x + spine_half, high), sky130.METAL3_GDS)
        for y in ys:
            rectangle(top, (x - via, y - via), (x + via, y + via), sky130.VIA3_GDS)
    return places, {"cross": cross, "lanes": lanes, "landings": columns, "heights": heights}
