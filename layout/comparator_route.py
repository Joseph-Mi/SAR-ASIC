"""Route the comparator's placed devices.

Its own module for the reason the array's routing is: placement and routing
answer different questions and fail in different ways.

**The scheme, and why it is this one.** Magic's gencell already brings each
device's drain, gate and source up to metal1 over an mcon, and wraps the
device in its own tapped well ring. Routing on metal1 would therefore have to
cross that ring to leave the device. So nothing is drawn on metal1 at all: a
via1 lands on the pad the gencell already made, and every wire is on metal2
and metal3, which no device touches. Vertical runs are metal2, horizontal
trunks metal3, via2 between -- two layers, because one layer cannot carry two
nets across each other.

**What it does not do.** It is a trunk router, not a maze router: every net
gets one horizontal track and a vertical drop to each of its terminals. That
is enough for a block of this size and it is checkable, which matters more
here -- `collisions` reports two nets asking for the same vertical lane
rather than letting them merge silently, because a silent merge is how the
array's filler stubs shorted eleven branches while passing DRC.
"""

from __future__ import annotations

import sky130
from array_bottom import rectangle, square

#: Where the metal3 tracks sit, relative to the top of the placed devices.
TRACK_CLEARANCE = 1.0

#: Centre-to-centre of the horizontal tracks. The wider of metal3's own pitch
#: and what a via2 landing on one needs.
TRACK_PITCH = max(
    sky130.METAL3_WIDTH_MIN + sky130.METAL3_SPACING,
    sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL3_ENCLOSURE + sky130.METAL3_SPACING,
)

#: A vertical metal2 run's width, and the lane it needs.
STUB_WIDTH = max(
    sky130.METAL2_WIDTH_MIN,
    sky130.VIA1_SIDE + 2 * sky130.VIA1_METAL2_ENCLOSURE,
)
LANE_PITCH = STUB_WIDTH + sky130.METAL2_SPACING

#: The netlist states a MOSFET's nodes in SPICE order. The gencell labels them
#: by name, so this is the one place the two orders are tied together, and a
#: test asserts it rather than a comment claiming it.
PORT_ORDER = ("D", "G", "S", "B")


def terminals(top, devices, placed) -> dict[str, list[tuple[float, float]]]:
    """Absolute position of every device terminal, grouped by the net it is on.

    Two halves, from two places, because neither alone is enough. The port
    *offsets* are read out of the streamed device cell, because the gencell
    decides where inside itself a port lands and predicting it is how a
    generator comes to disagree with its own output. The *instance* each
    offset belongs to comes from `placed`, Magic's own report, because GDS
    throws instance names away -- so a reference is matched to a device by its
    origin, which is the only identity the stream keeps.

    A reference whose origin matches no placement is an error rather than
    something to skip: it means the geometry and the report disagree about
    what was built.
    """
    by_origin = {(round(x, 3), round(y, 3)): name for name, (x, y) in placed.items()}
    by_name = {device.name: device for device in devices}
    nets: dict[str, list[tuple[float, float]]] = {}
    seen = set()
    for ref in top.references:
        key = (round(float(ref.origin[0]), 3), round(float(ref.origin[1]), 3))
        name = by_origin.get(key)
        if name is None:
            raise ValueError(f"an instance at {key} is in the layout and not in the report")
        seen.add(name)
        device = by_name[name]
        ports = {label.text: label.position for label in ref.ref_cell.labels}
        for port, net in zip(PORT_ORDER, device.nets, strict=True):
            if port not in ports:
                continue
            x = float(ref.origin[0] + ports[port][0])
            y = float(ref.origin[1] + ports[port][1])
            nets.setdefault(net, []).append((x, y))
    missing = set(by_name) - seen
    if missing:
        raise ValueError(f"placed but not in the layout: {sorted(missing)}")
    return nets


def collisions(nets) -> list[tuple[str, str, float]]:
    """Two different nets wanting the same vertical lane.

    Reported rather than resolved: a router that silently nudges a wire is a
    router whose output no longer matches what it was asked for, and the
    failure the array had was exactly a stub quietly sharing a column with
    somebody else's contact.
    """
    lanes: dict[float, str] = {}
    clashes = []
    for net, points in sorted(nets.items()):
        for x, _ in points:
            key = round(x / LANE_PITCH)
            owner = lanes.setdefault(key, net)
            if owner != net:
                clashes.append((owner, net, x))
    return clashes


def route(top, devices, placed) -> dict:
    """Draw the metal2/metal3 trunks and return what was drawn."""
    nets = terminals(top, devices, placed)
    if not nets:
        raise ValueError("no terminals found: the placement carries no port labels")
    (_, _), (_, top_y) = top.get_bounding_box()
    half_stub = STUB_WIDTH / 2
    half_track = max(sky130.METAL3_WIDTH_MIN, sky130.VIA2_SIDE) / 2
    drawn = {}
    for index, (net, points) in enumerate(sorted(nets.items())):
        track = top_y + TRACK_CLEARANCE + index * TRACK_PITCH
        xs = [x for x, _ in points]
        rectangle(
            top,
            (min(xs) - half_track, track - half_track),
            (max(xs) + half_track, track + half_track),
            sky130.METAL3_GDS,
        )
        for x, y in points:
            rectangle(
                top,
                (x - half_stub, min(y, track) - half_stub),
                (x + half_stub, max(y, track) + half_stub),
                sky130.METAL2_GDS,
            )
            square(top, x, y, sky130.VIA1_SIDE, sky130.VIA1_GDS)
            square(top, x, track, sky130.VIA2_SIDE, sky130.VIA2_GDS)
        drawn[net] = len(points)
    return {"nets": drawn, "tracks": len(drawn), "collisions": collisions(nets)}
