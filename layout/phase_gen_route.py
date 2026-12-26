"""Which of the generator's nets need a lane, and which are just stubs.

The input switches route every terminal up a metal3 riser of its own to
a metal4 lane belonging to its net. **That does not fit here**, and the
measurement is the reason this module exists rather than a copy of that
one: the block is 63.05 um wide, which is 92 columns at the riser
pitch, and it has **112** non-rail terminals. One riser per terminal
overflows the block by 22%.

Two observations make it fit, both counted rather than hoped for:

* **A net inside one gate needs no riser at all.** A gate's two halves
  are driven by the same wire and sit in one column, so the net between
  them is a vertical stub. One riser per (net, gate) rather than per
  terminal takes 112 to **64**, inside 92.
* **Most nets do not go anywhere.** Over the annealed order, 15 of the
  28 nets span one gate column or none -- 54% of them -- so they reach
  their neighbour without climbing at all. Only three nets span more
  than four columns, and those are the block's real distribution.

So nets are classified rather than routed uniformly: a **local** net is
joined in place, and a **global** net gets a lane. 28 lanes would cost
17.64 um of height; 13 cost 8.19.

The threshold is a parameter and not a constant because it is a trade,
not a fact: a wider local reach means fewer lanes and longer stubs, and
where it should sit depends on geometry this module cannot see. One
column is where it starts because that is where the measurement above
was taken.
"""

from __future__ import annotations

import itertools
import math

import phase_gen_place
import rings

#: How far a net may reach and still be joined in place, in gate
#: columns. See the module docstring: a trade, not a fact.
LOCAL_REACH = 1


def seats(order) -> dict:
    """Which column each gate sits in."""
    return {gate: index for index, gate in enumerate(order)}


def spread(devices, order) -> dict:
    """How many columns each non-rail net spans."""
    where = seats(order)
    out = {}
    for net, owners in phase_gen_place.nets(devices).items():
        columns = sorted(where[gate] for gate in owners if gate in where)
        out[net] = (columns[-1] - columns[0]) if len(columns) > 1 else 0
    return out


def classify(devices, order, ports=(), reach: int = LOCAL_REACH) -> dict:
    """Split the nets into those joined in place and those given a lane.

    Terminals of the block itself are always global whatever they span,
    because they have to reach a port and a port is not a neighbour.
    A local net that is also a terminal would be joined in place and
    then have nowhere to be labelled -- a block that extracts correctly
    and cannot be instantiated.

    `ports` is handed in rather than read from `analog`, because that
    is `sim` and `tests/test_layers.py` allows this layer only `tech`,
    `reference` and `model`. The layering is not a formality here: a
    layout module that imported the benches could drift into depending
    on a bench's settings, and the netlist it draws would stop being
    the netlist they measure.

    At today's reach that rule changes nothing: the closest port spans
    two columns and the reach is one, so every port is already global
    on distance alone. It is kept because it is free and because the
    failure it prevents is silent, and its test exercises it at a wider
    reach rather than asserting an effect it does not have at this one.
    """
    ports = set(ports) - phase_gen_place.RAILS
    reaches = spread(devices, order)
    local, wide = [], []
    for net, columns in sorted(reaches.items()):
        (wide if columns > reach or net in ports else local).append(net)
    return {"local": local, "global": wide}


def riser_demand(devices) -> dict:
    """How many metal3 columns each scheme would need.

    Kept as three numbers rather than one, because the number that
    matters is which schemes fit and that is only visible against the
    others. `per_terminal` is the input switches' scheme and is the one
    that does not fit; it stays here as the control.
    """
    touching = phase_gen_place.nets(devices)
    per_terminal = 0
    for line in devices:
        if not line.strip():
            continue
        per_terminal += sum(
            1 for net in phase_gen_place.terminals_of(line) if net not in phase_gen_place.RAILS
        )
    return {
        "per_terminal": per_terminal,
        "per_net_and_gate": sum(len(owners) for owners in touching.values()),
        "per_net": len(touching),
    }


def _rectangle(top, lower, upper, spec):
    import gdspy

    top.add(gdspy.Rectangle(lower, upper, *spec))


def gate_windows(placed, strapped, edge_room: float, limits=None) -> dict:
    """The clear x window beside each device, measured, not assumed.

    **Why this is measured.** The first version put the landing at the
    nominal middle of the gap, `x + width + gap / 2`, and seven of the
    54 landed 0.125 um from a neighbour against a 0.140 rule. The rails
    are *inside* every cell's bounding box -- by 0.110 or 0.165 um,
    measured on all twelve -- so the nominal arithmetic should have
    cleared, and that it did not means the widths it was built from are
    not the widths the strapping actually drew. Rather than find out
    which of the two is lying, the window is read off the rails that
    exist: `strap_outside` reports each rail's span, so the obstruction
    either side of a gap is known rather than inferred.

    The rails are given as bar *centres*, so each is widened by half a
    rail to get metal.

    **`limits` is the guard ring, and leaving it out was a short.** A
    row of n devices has n gaps between them, so the last device's
    landing has the ring beyond it rather than a neighbour -- and with
    only `edge_room` to go on, that landing was placed in free space
    the ring was already standing in. A gate landing is metal1 and so
    is the ring, so the two merged into one polygon: **every gate net
    and both guard rings became a single net**, 98 bodies on one node.
    All five decks reported zero, because a short is not a DRC error.
    Only the extraction's net count could see it.
    """
    import device_strap

    half = device_strap.RAIL_WIDTH / 2
    edges = {}
    for name, rails in strapped.items():
        if not rails:
            continue
        los = [rail["x"][0] for rail in rails.values()]
        his = [rail["x"][1] for rail in rails.values()]
        edges[name] = (min(los) - half, max(his) + half)

    windows = {}
    for row in {placed[name][0] for name in placed}:
        here = sorted(
            (name for name in placed if placed[name][0] == row and name in edges),
            key=lambda name: edges[name][0],
        )
        for index, name in enumerate(here):
            if index + 1 < len(here):
                right = edges[here[index + 1]][0]
            elif limits and row in limits:
                # The guard ring, not empty space. See the docstring:
                # this is where the vdd/vss short came from.
                right = limits[row]
            else:
                right = edges[name][1] + edge_room
            windows[name] = (edges[name][1], right)
    return windows


def gate_landing_x(name, windows, half, spacing) -> float:
    """The middle of a device's window, refused if a landing will not fit.

    Refused rather than clamped: a landing pushed into its neighbour is
    a spacing error at best and a short at worst, and a short is not a
    DRC error -- the decks merge the two shapes and call it clean. So
    the failure has to arrive here, where it can still be read, and not
    at an extraction three steps later.
    """
    low, high = windows[name]
    room = high - low
    needed = 2 * (spacing + half)
    if room < needed - 1e-9:
        raise SystemExit(
            f"{name} has {room:.3f} um beside it and a gate landing needs "
            f"{needed:.3f}: the gate gap is too narrow for the metal that is "
            "actually drawn, not for the metal it was sized against"
        )
    # **Snapped, and judged after snapping.** The midpoint of a window
    # whose ends are not both grid multiples is not one either, and
    # Magic snaps what it is given: the first landing bounded by the
    # guard ring came out on a half-grid x and left a 5 nm notch
    # against on-grid metal -- one error, in a block that had just
    # stopped reporting a short. Half a grid step is not a rounding
    # detail here, it is the whole of the error.
    middle = rings.snap((low + high) / 2)
    if middle - half - spacing < low - 1e-9 or middle + half + spacing > high + 1e-9:
        raise SystemExit(
            f"{name}'s landing snaps to {middle:.4f}, which does not clear "
            f"its window {low:.4f}..{high:.4f}: the grid, not the gap"
        )
    return middle


def reach_gates(
    top,
    placed,
    centres,
    sizes,
    library,
    strapped,
    gap,
    rectangle=_rectangle,
    limits=None,
):
    """Bring every device's gate out to its own landing on metal3.

    Metal1 from the strap's end into the gap, then the stack: via1 to
    metal2, via2 to metal3. Metal3 because that is the layer the nets
    are carried on and metal2 is already the strap rails' -- a gate
    brought only to metal2 would have to cross a rail to go anywhere.

    Every landing is symmetric rather than centred on the rule's
    figure: Magic codes via2's enclosure `directional` and means
    something stricter than the wording, and only `side + 2 * adjacent`
    passed on the input switches.
    """
    import device_strap
    import sky130

    v1, v2 = sky130.VIA1_SIDE / 2, sky130.VIA2_SIDE / 2
    half2_for_window = (sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL2_ENCLOSURE_ADJACENT) / 2
    windows = gate_windows(placed, strapped, gap, limits)
    reached = {}
    for name, (_row, _x, _width, _height, cell_name) in sorted(placed.items()):
        cell = library.cells[cell_name]
        offset = device_strap.gate_strap_offset(cell)
        origin_x, origin_y = centres[name]
        y = origin_y + offset
        strap = max(
            (
                poly
                for poly in cell.get_polygons(by_spec=True)[sky130.METAL1_GDS]
                if poly[:, 1].min() > max(bar[2] for bar in device_strap.diffusion_bars(cell))
            ),
            key=lambda poly: poly[:, 0].max() - poly[:, 0].min(),
        )
        end = origin_x + strap[:, 0].max()
        landing_x = gate_landing_x(name, windows, half2_for_window, sky130.METAL2_SPACING)
        half1 = (sky130.VIA1_SIDE + 2 * sky130.VIA1_METAL1_ENCLOSURE_ADJACENT) / 2
        half2 = (sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL2_ENCLOSURE_ADJACENT) / 2
        half3 = (sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL3_ENCLOSURE_ADJACENT) / 2
        thin = sky130.METAL1_WIDTH_MIN / 2
        rectangle(top, (end, y - thin), (landing_x + half1, y + thin), sky130.METAL1_GDS)
        rectangle(
            top,
            (landing_x - half1, y - half1),
            (landing_x + half1, y + half1),
            sky130.METAL1_GDS,
        )
        rectangle(top, (landing_x - v1, y - v1), (landing_x + v1, y + v1), sky130.VIA1_GDS)
        rectangle(
            top,
            (landing_x - half2, y - half2),
            (landing_x + half2, y + half2),
            sky130.METAL2_GDS,
        )
        rectangle(top, (landing_x - v2, y - v2), (landing_x + v2, y + v2), sky130.VIA2_GDS)
        # `m3.6` is a minimum **area**, not a width: the 0.37 square pad
        # is 0.137 um2 against 0.240, so all 54 landings failed it and
        # nothing else in the block did. Grown in y rather than squared
        # off, because y is where the routing goes and the gap's width
        # is spoken for -- and snapped **up** to the grid, since an area
        # divided by a width lands between grid points.
        tall = max(
            half3,
            math.ceil(sky130.METAL3_MIN_AREA / (2 * half3) / sky130.LAYOUT_GRID)
            * sky130.LAYOUT_GRID
            / 2,
        )
        rectangle(
            top,
            (landing_x - half3, y - tall),
            (landing_x + half3, y + tall),
            sky130.METAL3_GDS,
        )
        reached[name] = (landing_x, y)
    return reached


def supply_rails(devices, placed) -> dict:
    """Which of each device's two rails carry vdd or vss.

    Keyed `(device, "drain" | "source")`, which is the name
    `strap_outside` gives its rails -- and the names agree because that
    function splits bars by parity and the gencell lays the netlist's
    first terminal on the even ones. **That is an assumption LVS can
    refuse**, and it is the right place for it to be refused: swapping
    the two would tie a signal to a supply, which changes the net graph
    and so cannot hide behind netgen's permutation of a symmetric
    device.
    """
    import phase_gen_place

    carried = {}
    for line in devices:
        if not line.strip():
            continue
        name = phase_gen_place.device_name(line)
        if name not in placed:
            continue
        drain, _gate, source = phase_gen_place.terminals_of(line)
        for which, net in (("drain", drain), ("source", source)):
            if net in phase_gen_place.RAILS:
                carried[(name, which)] = net
    return carried


def tie_supplies(top, placed, strapped, drawn, carried, rectangle=_rectangle):
    """Drop every supply rail onto its row's guard ring.

    The ring's conductor is metal1 and a rail is metal2, so each tie is
    a metal2 stub from the rail to the ring's centreline and a via1
    there. The stub runs **away** from the devices -- up from a rail
    above them, down from one below -- so it crosses none of the other
    rail, the gate landings, or the far row.

    The ring is a frame, so its centreline is where its metal is
    thickest in both directions and a via1 on it is enclosed whichever
    edge the stub arrives at.
    """
    import device_strap
    import rings
    import sky130

    half = device_strap.RAIL_WIDTH / 2
    v1 = sky130.VIA1_SIDE / 2
    pad = (sky130.VIA1_SIDE + 2 * sky130.VIA1_METAL1_ENCLOSURE_ADJACENT) / 2
    tied = {}
    for (name, which), net in sorted(carried.items()):
        rail = strapped.get(name, {}).get(which)
        if rail is None:
            continue
        row = placed[name][0]
        (_x0, y0), (_x1, y1) = drawn[row]["centre"]
        rail_y = rail["y"]
        edge = y1 if rail_y > (y0 + y1) / 2 else y0
        x = rings.snap((rail["x"][0] + rail["x"][1]) / 2)
        low, high = (rail_y, edge) if edge > rail_y else (edge, rail_y)
        rectangle(top, (x - half, low), (x + half, high), sky130.METAL2_GDS)
        # The stub *ends* at the ring, so a via1 centred there hangs
        # half off its own metal -- `m2.4_a`, "via in periphery must be
        # enclosed by met2", on all 50 ties and on nothing else. The
        # same defect as a port pin drawn off the end of its wire,
        # which the input switches paid for once. A pad, so the via is
        # enclosed on all four sides whichever edge the stub arrives
        # at, rather than a longer stub, which would push metal2 past
        # the ring toward the other row.
        above = (sky130.VIA1_SIDE + 2 * sky130.VIA1_METAL2_ENCLOSURE) / 2
        rectangle(top, (x - above, edge - above), (x + above, edge + above), sky130.METAL2_GDS)
        rectangle(top, (x - v1, edge - v1), (x + v1, edge + v1), sky130.VIA1_GDS)
        rectangle(top, (x - pad, edge - pad), (x + pad, edge + pad), sky130.METAL1_GDS)
        tied[(name, which)] = (net, x, edge)
    return tied


def signal_rails(devices, placed) -> dict:
    """Which of each device's rails carry a net rather than a supply.

    The complement of `supply_rails`, and worth having separately
    because a device can have both -- four of this block's fingers have
    a signal on each side -- so neither list is the other's negation
    per device.
    """
    import phase_gen_place

    carried = {}
    for line in devices:
        if not line.strip():
            continue
        name = phase_gen_place.device_name(line)
        if name not in placed:
            continue
        drain, _gate, source = phase_gen_place.terminals_of(line)
        for which, net in (("drain", drain), ("source", source)):
            if net not in phase_gen_place.RAILS:
                carried[(name, which)] = net
    return carried


def min_area_half_height(half_width: float, area: float) -> float:
    """Half the height a pad needs to clear a minimum-**area** rule.

    Snapped up to the grid, because an area divided by a width lands
    between grid points, and rounded *down* a pad fails the rule it was
    grown for by a hair -- which is how 54 landings failed `m3.6` while
    looking right.
    """
    import math

    import sky130

    grown = math.ceil(area / (2 * half_width) / sky130.LAYOUT_GRID) * sky130.LAYOUT_GRID / 2
    return max(half_width, grown)


def reach_rails(top, placed, strapped, carried, rectangle=_rectangle):
    """Bring every signal rail up to metal3, where the nets are carried.

    A via2 and a pad on the rail itself, at the middle of its span: the
    rail is already a conductor the whole way along, so there is no
    reason to reach for an end, and the middle is furthest from the
    gate landings that sit in the gaps either side.

    The pad is grown in y for `m3.6`, which is an area rule. Growing it
    in y rather than x is what keeps it clear of those gate landings,
    since metal3 above and below a rail is empty and metal3 beside it
    is not.
    """
    import sky130

    v2 = sky130.VIA2_SIDE / 2
    half2 = (sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL2_ENCLOSURE_ADJACENT) / 2
    half3 = (sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL3_ENCLOSURE_ADJACENT) / 2
    tall = min_area_half_height(half3, sky130.METAL3_MIN_AREA)
    reached = {}
    for (name, which), net in sorted(carried.items()):
        rail = strapped.get(name, {}).get(which)
        if rail is None:
            continue
        x = (rail["x"][0] + rail["x"][1]) / 2
        y = rail["y"]
        rectangle(top, (x - half2, y - half2), (x + half2, y + half2), sky130.METAL2_GDS)
        rectangle(top, (x - v2, y - v2), (x + v2, y + v2), sky130.VIA2_GDS)
        rectangle(top, (x - half3, y - tall), (x + half3, y + tall), sky130.METAL3_GDS)
        reached[(name, which)] = (net, x, y)
    return reached


def pad_boxes(gated, risen, devices) -> list:
    """Every metal3 pad in the block, as `(net, x0, x1, y0, y1)`.

    The gate pads come back from `reach_gates` keyed by device and
    carry no net, because at that point the net is not what they are
    for; it is read back out of the netlist here rather than threaded
    through, so the two cannot disagree about which gate belongs to
    which wire.
    """
    import phase_gen_place
    import sky130

    half = (sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL3_ENCLOSURE_ADJACENT) / 2
    tall = min_area_half_height(half, sky130.METAL3_MIN_AREA)
    gate_net = {}
    for line in devices:
        if line.strip():
            gate_net[phase_gen_place.device_name(line)] = phase_gen_place.terminals_of(line)[1]

    boxes = []
    for name, (x, y) in sorted(gated.items()):
        net = gate_net.get(name)
        if net and net not in phase_gen_place.RAILS:
            boxes.append((net, x - half, x + half, y - tall, y + tall))
    for (_name, _which), (net, x, y) in sorted(risen.items()):
        boxes.append((net, x - half, x + half, y - tall, y + tall))
    return boxes


def _clear(box, obstacles, spacing, net) -> bool:
    """Whether a box can be drawn without breaking a spacing rule.

    **Sharing a net is not a licence to be close.** The first version
    of this skipped every obstacle of the same net, on the reasoning
    that joining them is the point -- and that is true only when they
    genuinely *overlap*, because then the two become one polygon and
    there is no gap to measure. A shape that comes within a hair of its
    own net and stops leaves a sliver, and DRC does not care whose net
    it is: it reports the gap. Nine survived the first fix this way,
    from 0.010 to 0.205 um, all of them a riser passing beside another
    pad of the net it belongs to.

    So same-net shapes must either overlap or clear the full spacing,
    and only the overlap case is exempt.
    """
    x0, x1, y0, y1 = box
    for other, ox0, ox1, oy0, oy1 in obstacles:
        crowded = (
            x0 - spacing < ox1 and ox0 < x1 + spacing and y0 - spacing < oy1 and oy0 < y1 + spacing
        )
        if not crowded:
            continue
        if other != net:
            return False
        if not (x0 < ox1 and ox0 < x1 and y0 < oy1 and oy0 < y1):
            return False
    return True


def join_on_lanes(top, boxes, rectangle=_rectangle, ceiling=None):
    """Join every net: metal3 straight up from each pad to a metal4 lane.

    **Three schemes failed before this one, and each failure named the
    next.** A metal3 trunk could not be placed at all -- the only
    metal3 free of pads is the gaps, 0.80 um holding a 0.37 um landing.
    A metal4 comb got 27 nets of 28. Metal3 risers with metal4 arms got
    further and then said exactly what was wrong: *102 columns were
    clear on metal3 and every one was blocked on metal4*. The arms were
    the problem, and they were the problem because all 112 of them lie
    inside the two row bands, where they cross each other.

    So metal4 leaves the rows entirely. Each net gets one horizontal
    **lane** above the block, at its own y, and lanes at distinct y
    cannot conflict however long they are -- the whole congestion
    problem is traded for 28 lanes of height, which is 17.6 um on a
    block that has 95.76 um of strip.

    What is left on metal3 is a vertical riser per pad, and it starts
    **at the pad, on the same layer**, so no via and no jog: a pad is
    metal3 and so is its riser. The only via3 in the block is where a
    riser meets its lane.

    A riser that cannot go straight up is given the nearest clear
    column and a horizontal hop at the pad's own height. That hop is
    the one piece of metal3 that runs *across* a row band, so it is
    checked against every pad, and the gap is wide enough to hold it
    because `RISER_COLUMNS` reserved the channel.
    """
    import sky130

    riser_w = max(sky130.METAL3_WIDTH_MIN, sky130.VIA3_SIDE + 2 * sky130.VIA3_METAL3_ENCLOSURE)
    lane_w = max(sky130.METAL4_WIDTH_MIN, sky130.VIA3_SIDE + 2 * sky130.VIA3_METAL4_ENCLOSURE)
    r_half, l_half = riser_w / 2, lane_w / 2
    m3_space, m4_space = sky130.METAL3_SPACING, sky130.METAL4_SPACING
    v3 = sky130.VIA3_SIDE / 2
    #: How far a riser must reach past the via3 at its top. Widening the
    #: riser to 0.38 gives 0.09 to left and right and leaves the **top**
    #: at 0.065, and `via3.5` wants 0.09 on two *adjacent* edges -- so
    #: all 112 vias still failed on a riser that was wide enough and not
    #: tall enough. Two edges means one of each direction.
    cap = v3 + sky130.VIA3_METAL3_ENCLOSURE_CORNER
    pitch = phase_gen_place.RISER_PITCH

    by_net = {}
    for net, x0, x1, y0, y1 in boxes:
        by_net.setdefault(net, []).append((x0, x1, y0, y1))

    # Above **everything**, not above the pads.
    #
    # This was the pads' own highest edge, 16.57 um, and the guard ring
    # reaches 17.49 -- so the first two lanes were drawn inside the
    # ring's own band. Metal4 over metal1 is not a short and no deck
    # said a word, but the extraction did: the two rings came back as
    # **one net**, 98 bodies where there should be 57 and 41. A supply
    # short, produced by routing, invisible to all five decks, and the
    # only instrument that could see it was a net count.
    ceiling = max(box[4] for box in boxes) if ceiling is None else ceiling
    low_x = min(box[1] for box in boxes)
    high_x = max(box[2] for box in boxes)
    columns = [
        round(low_x - pitch + step * pitch, 4) for step in range(int((high_x - low_x) / pitch) + 3)
    ]

    on_metal3 = list(boxes)
    taken = set()
    drawn = {}
    #: Nets are laid out in a stable order so the lane a net gets does
    #: not depend on dictionary iteration, and the widest span takes the
    #: lowest lane, where its risers are shortest.
    # A track each, not a track of its own. Two nets whose spans clear
    # METAL4_SPACING cannot conflict however long they are, so this is
    # interval-graph colouring -- and on an interval graph the max
    # clique IS the chromatic number, which left-edge packing attains.
    # So this is a floor no router beats, not a heuristic that happens
    # to do well. Measured on this block, the two computed
    # independently and agreeing: 28 nets, widest overlap 5, and
    # inflating every span by METAL4_SPACING does not change it,
    # because the clear gaps are far wider than 0.30 um.
    #
    # The first version gave every net its own lane and said so in the
    # docstring above: it traded the congestion problem for 17.01 um
    # of towers. That trade was right to make and wrong to keep. The
    # congestion it bought off is between shapes *on one track*, and
    # two spans that do not overlap do not congest -- so 23 of the 28
    # lanes were height bought for nothing.
    reach = {net: (min(p[0] for p in pts), max(p[1] for p in pts)) for net, pts in by_net.items()}
    track_of: dict[str, int] = {}
    track_right: list[float] = []
    for name in sorted(by_net, key=lambda key: (reach[key][0], key)):
        left, right = reach[name]
        for track, occupied in enumerate(track_right):
            if left >= occupied + m4_space:
                track_right[track] = right
                track_of[name] = track
                break
        else:
            track_of[name] = len(track_right)
            track_right.append(right)

    ordered = sorted(by_net, key=lambda name: (-_span_of(by_net[name]), name))
    for net in ordered:
        points = by_net[net]
        lane_y = ceiling + m4_space + l_half + track_of[net] * (lane_w + m4_space)
        reached = []
        for x0, x1, y0, y1 in sorted(points):
            px, py = (x0 + x1) / 2, (y0 + y1) / 2
            found = None
            for x in sorted(columns, key=lambda value: abs(value - px)):
                if x in taken:
                    continue
                riser = (x - r_half, x + r_half, py - r_half, lane_y + cap)
                if not _clear(riser, on_metal3, m3_space, net):
                    continue
                # The hop is as tall as the **pad**, not as tall as a
                # wire. A thin hop joins the pad to the riser and
                # leaves the pad's upper part standing beside the
                # riser with a sliver between them -- same net, so
                # `_clear` permits it, and DRC does not care about
                # nets: two shapes of one net must either merge or
                # clear the full spacing, and 30 of these landed in
                # between, from 0.010 to 0.280 um. Filling to the
                # pad's height makes pad, hop and riser one polygon.
                hop = (
                    min(x - r_half, x0),
                    max(x + r_half, x1),
                    y0,
                    y1,
                )
                if _clear(hop, on_metal3, m3_space, net):
                    found = (x, riser, hop)
                    break
            if found is None:
                raise SystemExit(
                    f"{net} found no metal3 column for its pad at "
                    f"({px:.2f}, {py:.2f}) reaching lane y {lane_y:.2f}"
                )
            x, riser, hop = found
            taken.add(x)
            for shape in (riser, hop):
                rectangle(top, (shape[0], shape[2]), (shape[1], shape[3]), sky130.METAL3_GDS)
                on_metal3.append((net, *shape))
            rectangle(top, (x - v3, lane_y - v3), (x + v3, lane_y + v3), sky130.VIA3_GDS)
            reached.append(x)
        if len(reached) > 1:
            rectangle(
                top,
                (min(reached) - l_half, lane_y - l_half),
                (max(reached) + l_half, lane_y + l_half),
                sky130.METAL4_GDS,
            )
        # The first column too, because a port has to be labelled
        # *inside* its own metal: a pin hanging off the end of the
        # shape it names is a defect only the pin deck sees, and this
        # project has shipped one.
        drawn[net] = (lane_y, len(reached), min(reached), max(reached))

    # Drawn, then verified, because the span that was packed is the
    # pads' and the span that got drawn is the risers': a riser takes
    # the nearest CLEAR column, which can sit outside its own pads. So
    # two nets sharing a track can still finish closer than the process
    # allows, and the packing above cannot know it. Refuse rather than
    # draw it -- the rule `connect` already follows, learned when a
    # metal4 jog shorted three nets onto one and all five DRC decks
    # called it clean.
    for first, second in itertools.combinations(sorted(drawn), 2):
        if track_of[first] != track_of[second]:
            continue
        low, high = sorted((drawn[first], drawn[second]), key=lambda row: row[2])
        gap = (high[2] - l_half) - (low[3] + l_half)
        if gap < m4_space - 1e-9:
            raise SystemExit(
                f"{first} and {second} share track {track_of[first]} and their "
                f"risers leave {gap:.4f} um of metal4 between them, under "
                f"METAL4_SPACING {m4_space:.4f}: the packing used pad spans and "
                f"the risers reached wider"
            )

    return drawn


def _span_of(points) -> float:
    """How far a net reaches, used only to order the greedy search.

    Takes pad boxes, `(x0, x1, y0, y1)`.
    """
    return (max(box[1] for box in points) - min(box[0] for box in points)) + (
        max(box[3] for box in points) - min(box[2] for box in points)
    )


#: Conductors, and the via that links each pair, bottom up.
_STACK = [
    ("TAP_GDS", "LI_GDS", "LICON_GDS"),
    ("LI_GDS", "METAL1_GDS", "MCON_GDS"),
    ("METAL1_GDS", "METAL2_GDS", "VIA1_GDS"),
    ("METAL2_GDS", "METAL3_GDS", "VIA2_GDS"),
    ("METAL3_GDS", "METAL4_GDS", "VIA3_GDS"),
]


def _overlaps(a, b) -> bool:
    return a[0] <= b[1] and b[0] <= a[1] and a[2] <= b[3] and b[2] <= a[3]


def shorts(cell, boxes, anchors=()) -> list:
    """Which named nets the drawn geometry has joined together.

    **This is the gate the decks cannot be.** A short merges two shapes
    into one polygon, so every DRC deck reports it clean -- five of
    them did, on a block whose two guard rings had become one net. The
    only thing that saw it was a count of nets, and a count says that
    something is shorted without saying what.

    So: union every shape that touches another on its own layer, link
    the layers through their vias, then ask which of the router's own
    net names share a component. Returns a list of sets, one per group
    of nets that are electrically one, empty when the block is sound.

    It runs on the geometry as drawn rather than on an extraction,
    which makes it fast enough to gate a build and keeps it honest
    about what the generator actually emitted.

    **`anchors` is not optional in practice, and leaving it out made
    the first version of this blind to the short it was written for.**
    `boxes` holds the signal pads, so a check against those alone knows
    nothing about `vdd` and `vss`: the two guard rings had become one
    net and this reported "none". A net is only watched here if
    something names it, so the supplies are handed in as
    `(net, layer, box)` the way the pads are.
    """
    import sky130

    layers = sorted({name for pair in _STACK for name in pair[:2]})
    shapes = {}
    for name in layers:
        spec = getattr(sky130, name)
        shapes[name] = [
            (poly[:, 0].min(), poly[:, 0].max(), poly[:, 1].min(), poly[:, 1].max())
            for poly in cell.get_polygons(by_spec=True).get(spec, [])
        ]

    parent = {}

    def root(key):
        parent.setdefault(key, key)
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def join(one, two):
        a, b = root(one), root(two)
        if a != b:
            parent[a] = b

    for name, boxes_here in shapes.items():
        for index, box in enumerate(boxes_here):
            for other in range(index + 1, len(boxes_here)):
                if _overlaps(box, boxes_here[other]):
                    join((name, index), (name, other))

    for lower, upper, via in _STACK:
        spec = getattr(sky130, via)
        for poly in cell.get_polygons(by_spec=True).get(spec, []):
            cut = (
                poly[:, 0].min(),
                poly[:, 0].max(),
                poly[:, 1].min(),
                poly[:, 1].max(),
            )
            below = [i for i, b in enumerate(shapes[lower]) if _overlaps(cut, b)]
            above = [i for i, b in enumerate(shapes[upper]) if _overlaps(cut, b)]
            for i in below:
                for j in above:
                    join((lower, i), (upper, j))

    named = [(net, "METAL3_GDS", (x0, x1, y0, y1)) for net, x0, x1, y0, y1 in boxes]
    named.extend(anchors)
    where = {}
    for net, layer, pad in named:
        for index, box in enumerate(shapes[layer]):
            if _overlaps(pad, box):
                where.setdefault(root((layer, index)), set()).add(net)
                break
    return [nets for nets in where.values() if len(nets) > 1]
