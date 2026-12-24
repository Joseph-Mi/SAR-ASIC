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

import math

import phase_gen_place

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
    reach rather than asserting an effect it does not currently have.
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


def gate_windows(placed, strapped, edge_room: float) -> dict:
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
            right = (
                edges[here[index + 1]][0] if index + 1 < len(here) else edges[name][1] + edge_room
            )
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
    return (low + high) / 2


def reach_gates(top, placed, centres, sizes, library, strapped, gap, rectangle=_rectangle):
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
    windows = gate_windows(placed, strapped, gap)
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
