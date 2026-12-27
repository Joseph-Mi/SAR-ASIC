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

import port_fan
import rings
import sky130
from array_bottom import rectangle as _rectangle
from array_bottom import square as _square


def rectangle(cell, lower, upper, spec) -> None:
    """Draw a rectangle on the manufacturing grid.

    Every coordinate in this module goes through here or `square`, because
    an off-grid shape is the one defect that Magic and the BEOL deck both
    call clean -- only the FEOL deck sees it, and it saw 46 of them. The
    sources were two midpoints: the channel lane between two devices, and
    a trunk extended to `m3.6`'s minimum area, both of which divide and
    land on a half grid step.
    """
    _rectangle(
        cell,
        (rings.snap(lower[0]), rings.snap(lower[1])),
        (rings.snap(upper[0]), rings.snap(upper[1])),
        spec,
    )


def square(cell, x, y, side, spec) -> None:
    """Draw a centred square on the manufacturing grid."""
    _square(cell, rings.snap(x), rings.snap(y), rings.snap(side), spec)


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

#: The ports a rail tie can land on. Not the bulk: a device's body reaches
#: its supply through the row's guard ring, so a block whose only supply net
#: is a bulk connection has nothing for `tie_supplies` to do and is not
#: broken. Named once because the caller has to ask the same question to
#: know whether an empty result is a failure or a fact about the block.
TIED_PORTS = ("D", "S")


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


#: A landing pad for a via1, square, with the via centred.
#:
#: Derived, not chosen. `via.4a` wants 0.055 um of metal1 on every edge and
#: `via.5a` wants 0.085 on two *adjacent* edges -- one horizontal and one
#: vertical, not two opposite ones. A centred via encloses equally all
#: round, so the stricter rule binds and the side is VIA1_SIDE + 2*0.085.
#: An off-centre via would fit in 0.29, which is 0.03 less and a special
#: case in every later calculation; this pays the 0.03.
LANDING = sky130.VIA1_SIDE + 2 * sky130.VIA1_METAL1_ENCLOSURE_ADJACENT

#: How far a device's drain and source vias sit from its gate via.
#:
#: Three stubs leave each device -- one per terminal -- and two metal2 lines
#: need METAL2_WIDTH_MIN + METAL2_SPACING between centres. The narrow cells
#: present drain and source only 0.22 um from the gate, which is less, so
#: the via moves outward to this and the pad is patched out to reach it.
STUB_SEPARATION = max(0.30, sky130.METAL2_WIDTH_MIN + sky130.METAL2_SPACING)


def port_pads(library, placed, cells) -> dict:
    """The metal1 rectangle behind each port, found by its own label.

    By containment rather than by position in a list: the gate has two pads,
    one at each end of the poly, and only the one holding the label is the
    one the netlist's terminal refers to. Nothing here may index into an
    order the PDK is free to change.
    """
    out = {}
    for name in placed:
        cell = library.cells[cells[name]]
        flat = cell.copy(f"ports_{name}", deep_copy=True).flatten()
        boxes = []
        for poly in flat.get_polygons(by_spec=True).get(sky130.METAL1_GDS, []):
            lo, hi = poly.min(axis=0), poly.max(axis=0)
            boxes.append((float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])))
        for label in cell.labels:
            if (label.layer, label.texttype) != PORT_LABEL_GDS:
                continue
            lx, ly = float(label.position[0]), float(label.position[1])
            holding = [b for b in boxes if b[0] <= lx <= b[2] and b[1] <= ly <= b[3]]
            if len(holding) != 1:
                raise ValueError(
                    f"{cells[name]} port {label.text} sits in"
                    f" {len(holding)} metal1 shapes, expected exactly one"
                )
            out[(name, label.text)] = holding[0]
    return out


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
    return rings.snap((edge + nearest) / 2)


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
        for port in TIED_PORTS:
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


def access(top, arranged, centres, nets, pads, supplies) -> dict:
    """Patch each signal terminal's pad out to a landing, and drop a via1.

    Three shapes a device, and each one's position is forced rather than
    picked:

    * **Drain and source** move *outward* to `STUB_SEPARATION`, because the
      narrow cells present them 0.22 um from the gate and two metal2 lines
      need 0.28. The patch is a landing square centred on the new via, and
      it overlaps the original pad, so nothing has to be drawn to join them.
    * **The gate grows upward only.** A landing centred on the gate's own
      label reaches down to 0.115 um from the source pad, against `m1.2`'s
      0.14. Grown from the pad's lower edge instead, the gap stays at the
      0.16 the cell already had.

    Returns the via positions, which is what the stubs are routed from.
    """
    half = LANDING / 2
    vias = {}
    for name in arranged:
        cx, cy = centres[name]
        for port in ("D", "G", "S"):
            key = (name, port)
            if key in supplies or nets[name].get(port) is None:
                continue
            x0, y0, x1, y1 = pads[key]
            if port == "G":
                # Upward from the pad's own lower edge; see the docstring.
                vx = cx + (x0 + x1) / 2
                vy = cy + y0 + half
            else:
                offset = abs((x0 + x1) / 2)
                side = 1.0 if (x0 + x1) / 2 >= 0 else -1.0
                vx = cx + side * max(offset, STUB_SEPARATION)
                vy = cy + (y0 + y1) / 2
            rectangle(
                top,
                (vx - half, vy - half),
                (vx + half, vy + half),
                sky130.METAL1_GDS,
            )
            square(top, vx, vy, sky130.VIA1_SIDE, sky130.VIA1_GDS)
            # The metal2 side of the via needs its own enclosure, and m2.5
            # is the same 0.085 as metal1's, so the same square serves.
            rectangle(
                top,
                (vx - half, vy - half),
                (vx + half, vy + half),
                sky130.METAL2_GDS,
            )
            vias[key] = (vx, vy)
    if not vias:
        raise ValueError("no signal terminals were given an access via")
    return vias


def pad_undersized(top, arranged, centres, library, cells, patched) -> int:
    """Grow every metal1 shape the cells leave under `m1.6`.

    The gencell contacts each gate at both ends of the poly and makes both
    pads 0.29 by 0.23 um, which is 0.0667 um2 against a 0.083 minimum. So
    a placed device violates the rule twice however it is wired, and the
    far pad has to be grown even though no net will ever reach it -- the
    rule is about the shape, not the connection.

    Grown away from the device's own centre, which is the only direction
    with room: toward it lies the drain/source pad, 0.16 um away, and
    `m1.2` wants 0.14 of that left alone.
    """
    grown = 0
    for name in arranged:
        cx, cy = centres[name]
        flat = library.cells[cells[name]].copy(f"small_{name}", deep_copy=True).flatten()
        for poly in flat.get_polygons(by_spec=True).get(sky130.METAL1_GDS, []):
            lo, hi = poly.min(axis=0), poly.max(axis=0)
            x0, y0, x1, y1 = (float(v) for v in (lo[0], lo[1], hi[0], hi[1]))
            if (x1 - x0) * (y1 - y0) >= sky130.METAL1_MIN_AREA:
                continue
            if (name, (x0, y0, x1, y1)) in patched:
                continue
            # Away from the centre, and far enough that the grown shape
            # clears the minimum on its own rather than by merging.
            need = sky130.METAL1_MIN_AREA / (x1 - x0)
            reach = max(need, LANDING) - (y1 - y0)
            if (y0 + y1) / 2 >= 0:
                box = (cx + x0, cy + y1, cx + x1, cy + y1 + reach)
            else:
                box = (cx + x0, cy + y0 - reach, cx + x1, cy + y0)
            rectangle(top, box[:2], box[2:], sky130.METAL1_GDS)
            grown += 1
    return grown


#: A trunk's width, which is not metal3's minimum.
#:
#: `m3.1` allows 0.30 um, but a via2 centred in a line needs
#: VIA2_SIDE + 2*VIA2_METAL3_ENCLOSURE_ADJACENT = 0.37 to satisfy
#: `via2.5`. So a minimum-width metal3 line cannot carry a via2 at all,
#: and the trunk is sized by the via rather than by the wire.
TRUNK_WIDTH = sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL3_ENCLOSURE_ADJACENT
TRUNK_PITCH = TRUNK_WIDTH + sky130.METAL3_SPACING

#: The metal2 pad a via2 lands in. From `via2.4a` and not `via2.4`: the
#: directional rule wants 0.085 where the all-round one wants 0.04, and a
#: centred via encloses equally, so the strict one binds. Sized on 0.04
#: this was 0.28 and failed in every one of 45 places.
VIA2_LANDING = sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL2_ENCLOSURE_ADJACENT

#: The column grid, and three rules set it:
#:
#: * two stubs of different nets, 0.14 wide: 0.14 + 0.14 = 0.28 apart;
#: * a stub passing another net's via2 landing: half of each plus the
#:   spacing, 0.07 + 0.185 + 0.14 = 0.395;
#: * two via2 of the *same* net on one trunk, which `STUB_PITCH`'s own
#:   check skips because the net matches, but `via2.2` does not skip:
#:   0.20 + 0.20 = 0.40.
#:
#: The last is why columns sit on a grid of this rather than anywhere
#: within it -- on a quarter-pitch search two same-net columns landed
#: 0.1 um apart and the vias on them were 0.195 um from each other.
STUB_PITCH = max(
    sky130.METAL2_WIDTH_MIN + sky130.METAL2_SPACING,
    sky130.METAL2_WIDTH_MIN / 2 + VIA2_LANDING / 2 + sky130.METAL2_SPACING,
    sky130.VIA2_SIDE + sky130.VIA2_SPACING,
    # Two landings of the *same* net on one trunk. Spacing does not stop
    # applying because the net matches -- two shapes either merge or keep
    # apart, and at 0.40 um of pitch these sat 0.03 um from each other.
    VIA2_LANDING + sky130.METAL2_SPACING,
)

#: How far a stub's centre must stay outside another net's metal2 shape --
#: an access pad or a jog. Half the stub plus the spacing, since the
#: obstacle's own extent is given as a rectangle rather than a point. The
#: assigner knew about stub columns and not about these, and a stub passed
#: 0.015 um from a pad.
KEEPOUT = sky130.METAL2_WIDTH_MIN / 2 + sky130.METAL2_SPACING

#: The same, for a jog rather than a stub. A jog's end is a half landing
#: already, so inflating it by `KEEPOUT` -- which carries a half wire width
#: of its own -- counts 0.07 um twice and refuses a legal 0.17 um gap. That
#: arithmetic slip is what made the assigner report no free column at all
#: for `lchp.S` when the grid slot beside it was clear.
JOG_KEEPOUT = LANDING / 2 + sky130.METAL2_SPACING

#: A hundredth of the manufacturing grid: smaller than anything that can be
#: drawn, larger than the error in a product of a pitch and an integer.
GRID_SLACK = sky130.LAYOUT_GRID / 100

#: The shortest trunk `m3.6` will accept at `TRUNK_WIDTH`.
TRUNK_MIN_LENGTH = rings.snap(sky130.METAL3_MIN_AREA / TRUNK_WIDTH + rings.sky130.LAYOUT_GRID)

#: The square an inter-block router lands on a metal3 port.
PORT_LANDING = port_fan.landing(sky130.METAL3_MIN_AREA)


def trunk_step(*ports: bool) -> float:
    """Centre spacing of two neighbouring trunks, given which carry a port.

    A trunk at `TRUNK_PITCH` is legal and cannot be landed on: the landing on
    a port overhangs its trunk and comes inside `METAL3_SPACING` of the next
    one. A port needs room for its own landing, and two need room for both.
    """
    reach = sum(PORT_LANDING / 2 if port else TRUNK_WIDTH / 2 for port in ports)
    return max(TRUNK_PITCH, rings.snap(reach + sky130.METAL3_SPACING))


def fan_channel_ports(top, drawn, ports, channel) -> dict:
    """Move each port in the channel along its trunk to where it can be landed.

    The channel's trunks are a stack at `TRUNK_PITCH`, and spreading them
    would move stubs the column assignment was solved for. So a port trunk is
    extended sideways past its neighbours, and nothing else moves.

    Returns `{port: x}` for `label_block_ports`.
    """
    half = TRUNK_WIDTH / 2
    stack = sorted(
        (net for net in drawn if channel[0] <= drawn[net][1] <= channel[1]),
        key=lambda net: drawn[net][1],
    )
    spans = {net: (drawn[net][0] - half, drawn[net][2] + half) for net in stack}
    (x0, _), (x1, _) = top.get_bounding_box()
    at = port_fan.fan(
        spans,
        {net: (drawn[net][0] + drawn[net][2]) / 2 for net in stack if net in ports},
        (x0 + PORT_LANDING / 2, x1 - PORT_LANDING / 2),
        half,
        PORT_LANDING / 2 + sky130.METAL3_SPACING,
    )
    for net, x in at.items():
        y = drawn[net][1]
        lo, hi = spans[net]
        for a, b in ((x - half, lo), (hi, x + half)):
            if b - a > sky130.LAYOUT_GRID / 2:
                rectangle(top, (a, y - half), (b, y + half), sky130.METAL3_GDS)
    return at


def label_block_ports(top, drawn, ports, at=None) -> int:
    """Put each block port on its own trunk, as a pin and a label.

    A port needs a shape on the *pin* purpose and text on the *label*
    purpose; a label on the drawing purpose is an annotation and extracts
    nothing, which is how the first attempt at the supplies produced a
    subcircuit with no ports at all.

    The supplies are not here -- they are labelled on their metal1 rails,
    where they are, rather than on a trunk they do not have.

    `gdspy` is imported in the body and not at the top of the module, as
    `label_ports` already does it. The digital CI job builds its tools on a
    bare runner and has no `gdspy`, so a module-level import makes every
    test that reaches this module fail to *collect* rather than skip --
    which is what happened, and is why `tests/test_layers.py` now asserts
    the whole layer imports without it.
    """
    half = TRUNK_WIDTH / 2
    written = 0
    for port in ports:
        if port not in drawn:
            continue
        # Centred inside the trunk as it was *drawn*, not at the leftmost
        # via. Those differ whenever a stub jogged, and the pin then hung
        # past the end of the metal: the KLayout pin deck is the only one
        # of the five that says so, and it did.
        import gdspy

        x0, trunk_y, x1 = drawn[port]
        x = (at or {}).get(port, (x0 + x1) / 2)
        rectangle(
            top,
            (x - half, trunk_y - half),
            (x + half, trunk_y + half),
            sky130.METAL3_PIN_GDS,
        )
        top.add(
            gdspy.Label(
                port,
                (rings.snap(x), rings.snap(trunk_y)),
                layer=sky130.METAL3_LABEL_GDS[0],
                texttype=sky130.METAL3_LABEL_GDS[1],
            )
        )
        written += 1
    if written != len(ports):
        raise ValueError(f"{len(ports)} ports asked for, {written} trunks carried one")
    return written


def trunk_plan(vias, nets, arranged, bounds, channel, ports=()) -> dict:
    """Give each signal net a metal3 trunk, ordered so stubs travel least.

    A net with terminals in **both** rows gets its trunk in the channel
    between them, and a net confined to one row gets its trunk outside that
    row. This shortens the stubs, and that is all it does.

    It is worth recording what it does *not* do, because the first version
    of this claimed it and the claim is false. Putting a crossing net's
    trunk in the channel does not make a cross-row conflict impossible: an
    n-row stub to trunk `A` spans `[n_row, A]` and a p-row stub to trunk
    `B` spans `[B, p_row]`, and those overlap whenever `B < A`. The
    argument only holds for two stubs reaching the *same* trunk; with
    distinct trunks the band between them is shared, and `tail.G` and
    `prxn.D` shared 0.67 um of it. Columns are what separate stubs --
    see `assign_columns` -- and this function only decides heights.
    """
    members = {}
    for (name, port), position in vias.items():
        members.setdefault(nets[name][port], []).append((name, port, position))

    def row_span(entries):
        rows = {arranged[name][0] for name, _, _ in entries}
        return 0 if rows == {"n"} else (2 if rows == {"p"} else 1)

    low, high = bounds
    groups = {0: [], 1: [], 2: []}
    for net in sorted(members):
        groups[row_span(members[net])].append(net)

    def steps(group):
        pairs = zip(group, group[1:], strict=False)
        return [trunk_step(a in ports, b in ports) for a, b in pairs]

    plan = {}
    # Crossing nets fill the channel from its lower edge upward. Any y
    # strictly between the rows gives the guarantee, so the order within
    # the channel is free and taken alphabetically for reproducibility.
    cursor = channel[0] + TRUNK_WIDTH / 2
    for net in groups[1]:
        if cursor + TRUNK_WIDTH / 2 > channel[1]:
            raise ValueError(
                f"the channel holds {len(groups[1])} crossing trunks only if it"
                f" is {len(groups[1]) * TRUNK_PITCH:.2f} um;"
                f" it is {channel[1] - channel[0]:.2f}"
            )
        plan[net] = (cursor, members[net])
        cursor += TRUNK_PITCH
    # Row-local nets sit outside their own row, so their stubs travel away
    # from the channel and never share a height with a crossing stub.
    below = low - TRUNK_WIDTH / 2
    for net, step in zip(groups[0], [0.0, *steps(groups[0])], strict=False):
        below -= step
        plan[net] = (below, members[net])
    # The topmost trunk is the block's upper edge, so it stays where a plain
    # `TRUNK_PITCH` stack would put it and any wider step is taken downward,
    # over the row's own devices, rather than out of the footprint.
    above = high + TRUNK_WIDTH / 2 + TRUNK_PITCH * (len(groups[2]) - 1)
    for net, step in zip(groups[2][::-1], [0.0, *steps(groups[2])[::-1]], strict=False):
        above -= step
        plan[net] = (above, members[net])
    return plan


def _columns_clash(other, run, column) -> bool:
    """Whether two stubs may not share these columns, in three cases.

    * **Different nets, any distance under the pitch** -- including zero,
      which is a short rather than a spacing error. An earlier version
      exempted exact equality while trying to exempt merged shapes, and
      put `bias` and `clk` in one column.
    * **Same net, different columns, under the pitch** -- two polygons
      with a gap, joined on metal3 and not here, so `met2.2` applies.
    * **Same net, same column** -- one shape. Allowed.
    """
    # The tolerance is not cosmetic. Columns are integer multiples of
    # `STUB_PITCH`, so two adjacent ones differ by exactly a pitch in
    # arithmetic and by 0.5099999999999998 in floating point -- which
    # compares as closer than the pitch and refused a legal column, and
    # then the search refused every other one too and reported that the
    # block could not be routed.
    distance = abs(other["column"] - column)
    if other["net"] != run["net"]:
        return distance < STUB_PITCH - GRID_SLACK
    return GRID_SLACK < distance < STUB_PITCH - GRID_SLACK


def assign_columns(plan, vias=None, nets=None) -> dict:
    """Give every stub a column of its own where it needs one.

    Two metal2 stubs may come closer than `STUB_PITCH` only if they share
    a column exactly, in which case they are one shape. Carrying the same
    *net* is not enough and that was the bug: a net's stubs are joined on
    metal3 by its trunk, not on metal2, so two of them 0.125 um apart are
    two polygons and `met2.2` counts the gap. Spacing is between shapes,
    never between nets.

    Where a stub cannot keep its via's own column it moves to a free one
    on a `STUB_PITCH` grid and reaches it with a horizontal jog at its own
    via's height.

    Greedy, nearest-free-column, longest-span first. Longest first because
    a stub that crosses the whole block constrains more neighbours than one
    that travels a micrometre, so it should get its preferred column while
    the choice is still free.
    """
    runs = []
    for net, (trunk_y, members) in plan.items():
        for name, port, (vx, vy) in members:
            runs.append(
                {
                    "net": net,
                    "terminal": f"{name}.{port}",
                    "via": (vx, vy),
                    "low": min(vy, trunk_y),
                    "high": max(vy, trunk_y),
                }
            )
    runs.sort(key=lambda r: (-(r["high"] - r["low"]), r["terminal"]))

    # Every access pad is a metal2 obstacle in its own right: 0.32 um wide
    # and 0.32 tall, sitting at its via. A stub of another net must clear
    # it, and nothing told the assigner so until a stub came within
    # 0.015 um of one.
    obstacles = []
    if vias and nets:
        for (name, port), (vx, vy) in vias.items():
            obstacles.append(
                {
                    "owner": f"{name}.{port}",
                    "x0": vx - LANDING / 2,
                    "x1": vx + LANDING / 2,
                    "low": vy - LANDING / 2,
                    "high": vy + LANDING / 2,
                }
            )

    taken = []
    for run in runs:
        best = None
        for step in range(0, 400):
            for direction in (0,) if step == 0 else (-1, 1):
                # On the grid, so two distinct columns are always at least
                # a full pitch apart -- including two of the same net,
                # which the conflict check deliberately ignores and
                # `via2.2` does not.
                home = round(run["via"][0] / STUB_PITCH)
                column = (home + direction * step) * STUB_PITCH
                if any(
                    _columns_clash(other, run, column)
                    and min(other["high"], run["high"]) - max(other["low"], run["low"]) > 0
                    for other in taken
                ):
                    continue
                # The vertical run, as a point.
                if any(
                    pad["owner"] != run["terminal"]
                    and pad["x0"] - KEEPOUT + GRID_SLACK < column < pad["x1"] + KEEPOUT - GRID_SLACK
                    and min(pad["high"], run["high"]) - max(pad["low"], run["low"]) > 0
                    for pad in obstacles
                ):
                    continue
                # And the jog, as a span. Checking only the column was the
                # defect: a jog is metal2 at the pad's own height, and every
                # other device's access landing sits at that height too, so
                # a jog that reaches one merges the two nets. Overlapping
                # metal is legal, so DRC called it clean and only the
                # extraction's net count saw it -- three nets short of
                # fourteen.
                vx, vy = run["via"]
                jog_lo = min(vx, column) - JOG_KEEPOUT
                jog_hi = max(vx, column) + JOG_KEEPOUT
                if any(
                    pad["owner"] != run["terminal"]
                    and jog_lo < pad["x1"] - GRID_SLACK
                    and pad["x0"] + GRID_SLACK < jog_hi
                    and min(pad["high"], vy + LANDING / 2) - max(pad["low"], vy - LANDING / 2) > 0
                    for pad in obstacles
                ):
                    continue
                best = column
                break
            if best is not None:
                break
        if best is None:
            # Name what blocked it, at the column it would have preferred.
            # A router that cannot place a wire is useful only if it says
            # which shape it could not get past.
            vx, vy = run["via"]
            blocking = [
                pad["owner"]
                for pad in obstacles
                if pad["owner"] != run["terminal"]
                and pad["x0"] - KEEPOUT < vx < pad["x1"] + KEEPOUT
                and min(pad["high"], run["high"]) - max(pad["low"], run["low"]) > 0
            ]
            near = [
                (
                    round(other["column"], 3),
                    other["terminal"],
                    other["net"],
                    round(
                        min(other["high"], run["high"]) - max(other["low"], run["low"]),
                        3,
                    ),
                )
                for other in taken
                if abs(other["column"] - vx) < 3 * STUB_PITCH
            ]
            raise ValueError(
                f"no free column for {run['terminal']} (net {run['net']}) "
                f"near x={vx:.3f}, y {run['low']:.2f}..{run['high']:.2f}: "
                f"blocked by {sorted(set(blocking)) or 'stubs'}; "
                f"nearby taken {sorted(near)}"
            )
        run["column"] = best
        taken.append(run)
        # The jog this run will need is metal2 as well, and spans from the
        # via to the column at the via's own height. Registered so later
        # runs route around it -- without this the obstacle model knew
        # only where a pad was and not where its jog went.
        vx, vy = run["via"]
        obstacles.append(
            {
                "owner": run["terminal"],
                "x0": min(vx, best) - LANDING / 2,
                "x1": max(vx, best) + LANDING / 2,
                "low": vy - LANDING / 2,
                "high": vy + LANDING / 2,
            }
        )
        # And the landing where it meets its trunk, which is wider than the
        # stub and sits at a height other nets' stubs pass through. The
        # trunk is whichever end of the span is not the via.
        trunk_y = run["low"] if abs(run["high"] - vy) < 1e-9 else run["high"]
        obstacles.append(
            {
                "owner": run["terminal"],
                "x0": best - VIA2_LANDING / 2,
                "x1": best + VIA2_LANDING / 2,
                "low": trunk_y - VIA2_LANDING / 2,
                "high": trunk_y + VIA2_LANDING / 2,
            }
        )
    return {r["terminal"]: r for r in taken}


def stub_conflicts(columns) -> list:
    """Stubs of different nets sharing a height in neighbouring columns.

    Run after `assign_columns`, against what it decided rather than against
    what each stub would have preferred. It should always come back empty;
    it exists because the assignment is greedy, and a greedy assignment
    that runs out of room must say so rather than overlap two nets. The
    predecessor had no such check and shorted 138 pairs.
    """
    runs = list(columns.values())
    clashes = []
    for i in range(len(runs)):
        for j in range(i + 1, len(runs)):
            a, b = runs[i], runs[j]
            # The same predicate the assigner used, and not a second
            # spelling of it. Written again here it disagreed immediately:
            # it lacked the grid slack, so it called twelve legal columns
            # conflicts. A check and the thing it checks are one
            # definition or they are two results.
            if not _columns_clash(a, b, b["column"]):
                continue
            overlap = min(a["high"], b["high"]) - max(a["low"], b["low"])
            if overlap <= 0:
                continue
            clashes.append(
                {
                    "nets": (a["net"], b["net"]),
                    "terminals": (a["terminal"], b["terminal"]),
                    "x": (round(a["column"], 3), round(b["column"], 3)),
                    "gap": round(abs(a["column"] - b["column"]), 4),
                    "y_overlap": round(overlap, 4),
                }
            )
    return clashes


def route_trunks(top, plan, columns) -> tuple[dict, dict]:
    """Draw the metal2 stubs, the via2s and the metal3 trunks.

    Returns the counts drawn, and for each net the trunk it got as
    `(left, y, right)` measured inside the metal -- which is what a port
    pin has to sit within.
    """
    half2 = sky130.METAL2_WIDTH_MIN / 2
    land2 = VIA2_LANDING / 2
    half3 = TRUNK_WIDTH / 2
    drawn = {"stubs": 0, "trunks": 0, "jogs": 0}
    extents = {}
    for _net, (trunk_y, members) in plan.items():
        reached = []
        for name, port, (vx, vy) in members:
            run = columns[f"{name}.{port}"]
            column = run["column"]
            if abs(column - vx) > 1e-9:
                # Sideways at the via's own height, where its landing pad
                # already is, so the jog meets nothing the stub did not
                # already own.
                # As tall as the landing, not as the wire. A 0.14 um jog
                # joins the pad to the stub electrically but leaves a slot
                # between the pad's edge and the stub's above it -- 0.005 um
                # in one case -- and `met2.2` counts a notch as spacing.
                rectangle(
                    top,
                    (min(vx, column) - half2, vy - LANDING / 2),
                    (max(vx, column) + half2, vy + LANDING / 2),
                    sky130.METAL2_GDS,
                )
                drawn["jogs"] += 1
            low, high = sorted((vy, trunk_y))
            rectangle(
                top,
                (column - half2, low),
                (column + half2, high),
                sky130.METAL2_GDS,
            )
            rectangle(
                top,
                (column - land2, trunk_y - land2),
                (column + land2, trunk_y + land2),
                sky130.METAL2_GDS,
            )
            square(top, column, trunk_y, sky130.VIA2_SIDE, sky130.VIA2_GDS)
            reached.append(column)
            drawn["stubs"] += 1
        # A net whose terminals all land in one column would otherwise
        # draw a trunk 0.37 um square, which is 0.137 um2 against
        # `m3.6`'s 0.240. Extended rightward to the minimum length.
        left, right = min(reached) - half3, max(reached) + half3
        if right - left < TRUNK_MIN_LENGTH:
            right = left + TRUNK_MIN_LENGTH
        rectangle(
            top,
            (left, trunk_y - half3),
            (right, trunk_y + half3),
            sky130.METAL3_GDS,
        )
        extents[_net] = (left + half3, trunk_y, right - half3)
        drawn["trunks"] += 1
    return drawn, extents


def label_ports(top, rails, anchors, order) -> None:
    """Name the rails, so the extraction has `vdd` and `vss` to report.

    A shape on the pin purpose and the text on the label purpose, which is
    what the array does and what the extraction actually reads. A label on
    the drawing purpose is an annotation: the first version put one there
    and the extracted top still declared no ports at all, which is the state
    LVS cannot begin from.

    `order` is the sequence those names are written in, and it is not a
    presentation choice. Magic emits a subcircuit's ports in the order it
    met their labels, and a SPICE instance wires **by position**: the deck
    instantiates `X strongarm vdd 0 vref ...`, so an extraction that
    declares `vss vdd ...` ties the supplies on backwards. Writing them from
    `SUPPLY`'s own dict order did exactly that. The caller passes the
    interface's order because `layout/` may not import the layer that
    declares it, which is the whole reason there is an argument here rather
    than a constant.

    This is the third time the port *order* has bitten this project -- the
    symbol's pin records, `interface.PORTS`, and now the extraction -- and
    each time the set was right and nothing failed loudly.
    """
    import gdspy

    reverse = {net: kind for kind, net in SUPPLY.items()}
    if set(order) != set(reverse):
        raise ValueError(f"{sorted(order)} are not the rails {sorted(reverse)}")
    for net in order:
        kind = reverse[net]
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
