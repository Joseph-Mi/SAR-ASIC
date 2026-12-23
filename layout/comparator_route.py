"""Wiring for the comparator: the supply rails first.

The predecessor tried one vertical met2 stub per terminal in a single
channel and could not work, which the geometry says before any simulation:
a device presents D and S 0.44 um apart at the same height, and met2 needs
0.46 um of pitch, so two stubs never fit between them. It reported 138 lane
conflicts and would have shorted nets.

What the measured terminals ask for instead:

* **D and S sit at y = 0**, symmetric about the device centre, and so do
  every other device's in the same row. Anything joining them along a row is
  therefore a horizontal run at one height, which is met1's job.
* **G sits above**, at a height that follows the device's `w` and so differs
  from cell to cell. Only the gate needs to leave vertically.

So met1 carries within-row work and the rails, met2 carries anything that
has to cross a row, and the gate is the only terminal that climbs. This
module does the rails and the ring ties; the signal nets follow.
"""

from __future__ import annotations

import sky130
from array_bottom import rectangle, square

#: Label layer the gencell writes its port names on. Not `LI_PIN_GDS`: the
#: devices carry theirs on 67/5, which is where `doports 1` puts them.
PORT_LABEL_GDS = (67, 5)

#: A pin's own shape, which has to enclose the contact that lands on it.
PIN_WIDTH = sky130.MCON_SIDE + 2 * sky130.METAL1_MCON_ENCLOSURE

#: The tie strip's width, which is the bare minimum on purpose. It carries
#: no contact -- both ends are metal1 already -- so nothing widens it, and
#: the channel it runs down is narrow: 0.58 um of clear metal between two
#: neighbours' pads allows 0.30 once `m1.2` is taken off each side, and a
#: strip sized for a contact it does not have came to 0.33 and failed by
#: 0.015 in twenty-one places.
TIE_WIDTH = sky130.METAL1_WIDTH_MIN

#: Which terminal of each device the row's supply hangs on, by net name.
SUPPLY = {"n": "vss", "p": "vdd"}

#: How far the row's last device's channel sits past its own edge, when
#: there is no neighbour to share a gap with.
EDGE_CHANNEL = 0.3

#: The order a sky130 FET subcircuit states its terminals in.
PORT_ORDER = ("D", "G", "S", "B")


def terminals(library, top: str, placed, cells) -> dict:
    """Absolute position of every device terminal.

    Read from the device cells' own labels and the placement, because the
    offsets are not uniform: the gate's height follows `w`, so it runs from
    0.775 um on a short device to 1.32 on a tall one, and D-to-S spans 0.44
    to 2.29. Nothing here may assume a pitch.
    """
    found = {}
    for name, (cx, cy) in placed.items():
        cell = library.cells[cells[name]]
        for label in cell.labels:
            if tuple((label.layer, label.texttype)) != PORT_LABEL_GDS:
                continue
            found[(name, label.text)] = (
                cx + float(label.position[0]),
                cy + float(label.position[1]),
            )
    if not found:
        raise ValueError("no port labels found on the device cells")
    return found


def pad_extents(library, placed, cells) -> dict:
    """How far a device's source/drain pad reaches, measured per cell.

    The tie has to step sideways somewhere inside that pad and clear of the
    gate pads above and below it, and those heights differ by cell -- the
    pad runs to 1.0 um on a tall device and less on a short one. Measured
    off the cell's own metal1 rather than assumed.
    """
    out = {}
    for name in placed:
        cell = library.cells[cells[name]]
        flat = cell.copy(f"pads_{name}", deep_copy=True).flatten()
        reach = 0.0
        for poly in flat.get_polygons(by_spec=True).get(sky130.METAL1_GDS, []):
            lo, hi = poly.min(axis=0), poly.max(axis=0)
            # The tall strips are the source and drain; the gate's pads are
            # wide and short, so height is what tells them apart.
            if hi[1] - lo[1] > hi[0] - lo[0]:
                reach = max(reach, float(hi[1]))
        if reach <= 0.0:
            raise ValueError(f"no source/drain pad found in {cells[name]}")
        out[name] = {"inner": reach}
    return out


def rail_y(arranged, centres, sizes, kind, flavour) -> float:
    """Where a row's rail runs: on its ring's inner frame.

    The ring is already a closed metal1 loop at the right potential, so the
    rail is not a new shape to place beside it -- it is that loop, and the
    only question is which of its four bars the row's terminals drop onto.
    """
    import comparator_guard

    _, y0, _, y1 = comparator_guard.row_extent(arranged, centres, sizes, kind)
    inner = comparator_guard.CLEARANCE + flavour.width / 2
    return y0 - inner if kind == "n" else y1 + inner


def channel_centre(arranged, centres, sizes, name, kind, side) -> float:
    """The middle of the clear gap on one side of a device.

    From the neighbour's actual edge and not from the placement's nominal
    gap: the devices are not all the same width, so a lane placed at a fixed
    offset lands inside whichever neighbour happens to be wide. It did --
    0.015 um from a drain pad, against a 0.14 um rule.
    """
    cx, _ = centres[name]
    edge = cx + side * sizes[name][0] / 2
    beyond = [
        centres[other][0] - side * sizes[other][0] / 2
        for other, (row, _) in arranged.items()
        if row == kind and other != name and side * (centres[other][0] - cx) > 0
    ]
    if not beyond:
        return edge + side * EDGE_CHANNEL
    nearest = min(beyond, key=lambda v: abs(v - edge))
    return (edge + nearest) / 2


def tie_supplies(top, arranged, centres, sizes, found, nets, rails, pads) -> dict:
    """Drop each device's supply terminal onto its row's rail.

    Not straight down the terminal's own column, which is the obvious route
    and shorts the device: the gencell contacts each gate at *both* ends, so
    a bottom gate pad sits across the middle of the cell's lower edge, and a
    strip from source to rail crosses it. Metal1 cannot dodge it either --
    clearing it by `m1.2` leaves 0.05 um of width where the minimum is 0.14.

    Nor up to metal2, which is the textbook answer and does not fit as
    drawn: `via.4a` wants 0.055 um of metal1 around a via1 and the gencell
    sizes its pads for an mcon, so a source pad is 0.23 um wide where a via
    would need 0.26. Widening it toward the gate violates `m1.2` again.

    What is actually free is the channel between two devices: metal1 runs
    out at the source pad's edge and does not resume until the neighbour's
    drain pad, which at this pitch is 0.58 um away. So the tie steps
    sideways *within* the pad's own height -- where the only metal1 is that
    pad and the drain's, and the drain is on the far side -- and drops in
    the clear channel. An L, and all of it on one layer.
    """
    drawn = {}
    half = TIE_WIDTH / 2
    for name, (kind, _) in arranged.items():
        supply = SUPPLY[kind]
        for port in ("D", "S"):
            if nets[name].get(port) != supply:
                continue
            x, y = found[(name, port)]
            cx, _ = centres[name]
            pad = pads[name]
            # Outward, away from the device's own centre: the drain leaves
            # left and the source right, so neither crosses the other.
            side = 1.0 if x >= cx else -1.0
            lane = channel_centre(arranged, centres, sizes, name, kind, side)
            # Inside the pad, clear of the gate pads at either end.
            step = y + (pad["inner"] - half) * (-1.0 if kind == "n" else 1.0)
            rectangle(
                top,
                (min(x, lane) - half, step - half),
                (max(x, lane) + half, step + half),
                sky130.METAL1_GDS,
            )
            low, high = sorted((step, rails[kind]))
            rectangle(
                top,
                (lane - half, low),
                (lane + half, high),
                sky130.METAL1_GDS,
            )
            drawn[(name, port)] = supply
    if not drawn:
        raise ValueError("no supply terminals were tied to a rail")
    return drawn


def label_ports(top, rails, anchors) -> None:
    """Name the rails, so the extraction has `vdd` and `vss` to report.

    A shape on the pin purpose and the text on the label purpose, which is
    what the array does and what the extraction actually reads. A label on
    the drawing purpose is an annotation: the first version put one there
    and the extracted top still declared no ports at all, which is the state
    LVS cannot begin from.
    """
    import gdspy

    for kind, net in SUPPLY.items():
        x = anchors[kind]
        square(top, x, rails[kind], PIN_WIDTH, sky130.METAL1_PIN_GDS)
        top.add(
            gdspy.Label(
                net,
                (x, rails[kind]),
                layer=sky130.METAL1_LABEL_GDS[0],
                texttype=sky130.METAL1_LABEL_GDS[1],
            )
        )
