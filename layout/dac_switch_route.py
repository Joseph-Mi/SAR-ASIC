"""Wiring for the DAC switches: a ladder and its logic, on one layer budget.

The block arrives as 227 placed cells in twelve guard-ringed row bands --
four of ladder and eight pairs of logic -- and has to leave as the 117 nets
`dac_switches.sch` declares, of which 25 are ports.

**What makes this block different from the three routed before it is that it
has two source nets on one kind of row.** The input switches tie every source
in the block to `vs`; here an nfet switch sources to `vss` and a pfet switch
sources to `vref`, and `vref` is *not* `vdd`, which is what the pfet rows'
n-well ring carries as their bulk. So a p row holds two nets that a single
stray metal2 polygon would merge, and the merge would be a short that no DRC
deck reports -- the defect the comparator's trunks taught this project twice.
`separation()` is the arithmetic that keeps them apart and
`phase_gen_route.shorts` is what proves it.

The seam is the other difference. Twenty-one gate nets join a switch to the
driver that drives it, measured from the netlist rather than assumed:

    gate_n0..gate_n9, gate_nd   the eleven nfet switches
    gate_p0..gate_p9            the ten pfet switches

`input_switch_route.tie_gates` draws one metal1 bar per row and cannot carry
them -- that router is right for a block whose row is one gate net, and this
ladder has twenty-one over twenty-one devices. They are routed the way the
phase generator's gates are, a riser per net in the gap beside its own device,
which is what `dac_switch_place.gate_escape` reserves the room for.

What transfers unchanged, and is reused rather than copied:

  * `input_switch_route.branch_of` already names this block's drain nets. A
    segment `dn7_0` and a segment `dp7_0` both answer `b7`, which is right
    for the same reason it was right there -- the pair shares a bottom plate.
  * `assign_columns`, `bus_heights`, `route_drains`, `tie_bulk`, `add_ports`
    are all written against `(placed, strapped, columns, lanes)` and know
    nothing about which block they are in.
"""

from __future__ import annotations

import collections
import itertools

import input_switch_route as wire
import rings
import sky130
from array_bottom import rectangle as _rectangle

#: Which net each flavour of ladder switch sources to. The nfets pull their
#: branch to ground and the pfets push it to the reference, which is the
#: whole circuit: `analog.dac_switch_devices` wires them that way and this is
#: read back from the netlist by `source_nets`, never asserted over it.
SOURCE_NETS = {"n": "vss", "p": "vref"}

#: Which net each flavour's guard ring carries as the body tie. The same
#: table the input switches use, and it matters more here: on a p row the
#: bulk is `vdd` and the source is `vref`, two different nets, where that
#: block had one.
BULK_NETS = dict(wire.BULK_NETS)


def is_ladder_row(key: str) -> bool:
    """Is this row key one of the ladder's, rather than the logic's?

    `dac_switch_place.place` names a logic row `f"{row}l{index}"` and leaves
    the ladder's as `input_switch_place.pack` made them, `n0`/`p0`. So the
    `l` is the discriminator, and it is checked rather than assumed: a logic
    row reaching the ladder's router would be handed to `rail_span`, which
    refuses a row whose devices disagree about their rail height -- the
    logic's do, since its columns are many widths, so the failure would be
    loud. This predicate exists so it never gets that far.
    """
    return "l" not in key


def ladder_placed(placed) -> dict:
    """Just the ladder's devices, keyed as `placed` keys them."""
    return {name: v for name, v in placed.items() if is_ladder_row(v[0])}


def source_nets(devices) -> dict:
    """Each ladder device's source net, read from the netlist.

    Taken from the device's third terminal, so the table above is a comment
    on the circuit rather than a second copy of it: if a switch is ever wired
    to a different rail the router follows the netlist and `SOURCE_NETS`
    becomes wrong in a way `test_the_router_follows_the_netlists_rails` says
    so about.
    """
    return {d.name: d.nets[2] for d in devices}


def separation() -> float:
    """How far a metal2 spine must stay from any other metal2 it crosses.

    Two spines run down this block -- `vss` for the nfet rows and `vref` for
    the pfet ones -- and they are the same layer as every rail they pass. One
    bar width plus one spacing is what keeps a spine clear of a neighbouring
    spine; `SPINE_CLEARANCE` is the same figure against the devices.
    """
    return wire.BAR_WIDTH + sky130.METAL2_SPACING


def tie_ladder_sources(top, placed, strapped, nets, left: float, rectangle=_rectangle) -> dict:
    """Join each ladder row's source rail to its own net's spine.

    `input_switch_route.tie_sources` does this for a block with one source
    net, in one pass, with one spine. Here there are two, so the same
    geometry runs once per net and the spines are stacked outward from the
    block's left edge -- `vss` nearest, then `vref` a `separation()` further
    out, so neither spine crosses the other and neither crosses a rail of
    the other's net.

    Returns `{net: {"spine_x": x, "rows": {row: (x0, x1, y)}}}`.
    """
    rows = {k: v for k, v in wire.rows_of(placed).items() if is_ladder_row(k)}
    by_net: dict[str, list] = {}
    for row, names in rows.items():
        found = {nets[name] for name in names if name in nets}
        if len(found) != 1:
            raise ValueError(
                f"row {row} sources to {sorted(found)}: a row must be one source "
                "net or a single bar cannot join it"
            )
        by_net.setdefault(found.pop(), []).append((row, names))

    half = wire.BAR_WIDTH / 2
    out = {}
    for index, net in enumerate(sorted(by_net)):
        spine_x = left - wire.SPINE_CLEARANCE - index * separation()
        bars = {}
        for row, names in sorted(by_net[net]):
            lo, hi, y = wire.rail_span(strapped, names, "source")
            rectangle(top, (spine_x - half, y - half), (hi, y + half), sky130.METAL2_GDS)
            bars[row] = (spine_x, hi, y)
        ys = [y for _, _, y in bars.values()]
        rectangle(
            top,
            (spine_x - half, min(ys) - half),
            (spine_x + half, max(ys) + half),
            sky130.METAL2_GDS,
        )
        out[net] = {"spine_x": spine_x, "rows": bars}
    return out


#: The ring's own metal1, which is what a via onto it has to be enclosed by
#: and how wide a spine joining it has any reason to be. `min` because the
#: figure has to hold for whichever flavour is being tied, and the two
#: flavours are the same expression -- `rings` says why they are one shape.
RING_STRAP = min(rings.PSUB.strap_width, rings.NWELL.strap_width)


def _frame_bars(centre, half: float) -> list:
    """The four metal1 rectangles `rings.frame` draws, as `(x0, y0, x1, y1)`.

    Written out here rather than read back off the cell because what the
    checks below need is which net each bar belongs to, and a polygon in a
    GDS carries no net. It is the same four rectangles in the same order;
    `test_the_frame_bars_are_the_ring_that_was_drawn` holds them to it.
    """
    (x0, y0), (x1, y1) = centre
    return [
        (x0 - half, y0 - half, x1 + half, y0 + half),
        (x0 - half, y1 - half, x1 + half, y1 + half),
        (x0 - half, y0 - half, x0 + half, y1 + half),
        (x1 - half, y0 - half, x1 + half, y1 + half),
    ]


def _gap(first, second) -> float:
    """How far apart two rectangles are; negative where they overlap."""
    return max(
        max(second[0] - first[2], first[0] - second[2]),
        max(second[1] - first[3], first[1] - second[3]),
    )


def tie_sources_to_rings(top, rung, spines, rectangle=_rectangle) -> dict:
    """Via each source spine onto the ring that already carries its net.

    On the nfet rows the source net and the body net are one net --
    `SOURCE_NETS["n"]` and `BULK_NETS["n"]` are both `vss`, because the
    switches pull their branch down to the rail the substrate is tied to --
    and the drawing left that one net in two pieces: the spine
    `tie_ladder_sources` runs down the left of the block, and the substrate
    with every ring on it. Two nodes for one net is an **open**, and only
    the extraction can say so. No deck checks that a net is whole, and the
    input switches never had the defect because there the sources are `vs`,
    a net of their own, so the separation was correct.

    It costs a via and nothing else, because the crossing is already drawn.
    `tie_ladder_sources` runs each row's bar from the spine to the far end
    of the rail, so on the way in the bar passes over the ring's left frame
    at the source rail's own height -- metal2 over metal1, and both are
    already wide enough to enclose a via1 where they cross, so neither
    needs widening and there is no landing to draw. Asserted rather than
    described, because what makes it true is two constants in two other
    modules.

    **The pfet rows are skipped, and reading `BULK_NETS` here is the whole
    reason this function takes the rings at all.** A p row's source is
    `vref` and its ring is `vdd`, a few micrometres apart on the same
    flavour of implant, and a via between them shorts the reference to the
    supply -- the one net pair in this block whose separation only an
    extraction can confirm. So the condition is that the two nets are
    *equal*, never that a spine and a ring are near each other.

    Returns `{(net, row): (x, y)}`.
    """
    need = sky130.VIA1_SIDE + 2 * sky130.VIA1_METAL1_ENCLOSURE_ADJACENT
    if RING_STRAP < need - 1e-9:
        raise ValueError(
            f"the ring's metal1 is {RING_STRAP:.3f} um wide against the {need:.3f} "
            "a via1 on it wants enclosed: the frame would need a landing, which "
            "this draws none of"
        )
    if wire.BAR_WIDTH < need - 1e-9:
        raise ValueError(
            f"the spine's bar is {wire.BAR_WIDTH:.3f} um wide against the "
            f"{need:.3f} a via1 on it wants enclosed"
        )
    half = sky130.VIA1_SIDE / 2
    drawn = {}
    for net, spine in sorted(spines.items()):
        for row, (_spine_x, _reach, y) in sorted(spine["rows"].items()):
            if BULK_NETS[row[0]] != net:
                continue
            (x0, y0), (_x1, y1) = rung[row]["centre"]
            if not y0 < y < y1:
                raise ValueError(
                    f"row {row}'s source rail sits at y {y:.3f}, outside the "
                    f"{y0:.3f}..{y1:.3f} its ring spans: the bar never crosses the "
                    "left frame, so a via1 there would land on no metal1 at all"
                )
            rectangle(top, (x0 - half, y - half), (x0 + half, y + half), sky130.VIA1_GDS)
            drawn[(net, row)] = (x0, y)
    if not drawn:
        raise ValueError(
            "no source spine shares a net with the ring of any row it feeds, so "
            "every spine is still a piece of its own"
        )
    return drawn


def ring_spine_x(rung) -> float:
    """Where a supply spine may run: left of every ring's own metal1.

    One figure for the whole block rather than one per row, because the
    spine is a straight line past all of them, so the nearest ring is what
    it has to clear. It lands inside the width the source spines already
    cost -- `tie_ladder_sources` puts the first of those a `SPINE_CLEARANCE`
    further out again -- so a spine here is free of block width.
    """
    nearest = min(v["centre"][0][0] for v in rung.values())
    return rings.snap(nearest - RING_STRAP - sky130.METAL1_SPACING)


def tie_rings_to_spine(top, rung, net: str, spine_x: float, rectangle=_rectangle) -> dict:
    """Join every ring that carries `net` to one metal1 spine outside the rows.

    Nothing in this block joined a guard ring of one row to a ring of
    another. The ladder's two n-wells are one node because `tie_bulk` takes
    each of them up to the same metal4 lane; the logic's rows get no such
    riser, because a ring at the top of the block and a lane in the ladder's
    channels are separated by every logic band, and crossing those on metal3
    is the saturation `join_in_channels` exists to avoid -- 15.1% of the
    block's width clears the logic's 388 pads, in 95 slivers. So the join
    goes outside the rows, where the source spines already are.

    **It is drawn on metal1, which is the layer the rings are, and that is
    what makes it need no via.** A metal2 spine would have to be stacked
    outboard of the two source spines -- one more `separation()`, 0.510 um
    of block width -- and would still reach each ring through a metal1 bar
    and a via1, because a metal2 bar from out there crosses both source
    spines and a crossing on one layer is a short. On metal1 the bars merge
    with the ring frames as one polygon, the spine sits inside the width the
    source spines already cost, and there is no via anywhere in the path.
    What the layer does not buy is stiffness: at the ring's own 0.330 um it
    is exactly as narrow as the ring, which is the narrowest member of this
    distribution whichever layer the spine is on, so metal2 would have
    bought a figure the rings do not have. The tile's supply stripes are a
    different quantity and are M9's.

    Returns `{row: (x, y)}`, the point on each ring its bar reaches.
    """
    half = RING_STRAP / 2
    mine = sorted(row for row in rung if BULK_NETS[row[0]] == net)
    if len(mine) < 2:
        raise ValueError(
            f"{net} is the ring net of {len(mine)} row(s), so a spine joining them "
            "is a stub rather than a join"
        )
    drawn, shapes = {}, []
    for row in mine:
        (x0, y0), (_x1, y1) = rung[row]["centre"]
        y = rings.snap((y0 + y1) / 2)
        shapes.append((spine_x - half, y - half, x0 + half, y + half))
        drawn[row] = (x0, y)
    ys = [y for _x, y in drawn.values()]
    shapes.append((spine_x - half, min(ys) - half, spine_x + half, max(ys) + half))

    # Every shape drawn here, against every ring frame carrying a different
    # net. The bars reach *into* the rows' x range to merge with their own
    # frames, so they pass the x where a foreign ring's left frame stands,
    # and only the y they do it at keeps them apart -- which is a property
    # of the row order and not of this function. A merge would be a short
    # between the two supplies and no deck would report it, so it is checked
    # here rather than left to the extraction to find.
    for row, ring in sorted(rung.items()):
        if BULK_NETS[row[0]] == net:
            continue
        for bar in _frame_bars(ring["centre"], half):
            for shape in shapes:
                gap = _gap(shape, bar)
                if gap < sky130.METAL1_SPACING - 1e-9:
                    raise SystemExit(
                        f"the {net} spine leaves {gap:.4f} um to row {row}'s ring, "
                        f"which carries {BULK_NETS[row[0]]}: under METAL1_SPACING "
                        f"{sky130.METAL1_SPACING:.3f}, and any closer it merges into "
                        "a short between two supplies that no deck reports"
                    )
    for shape in shapes:
        rectangle(top, (shape[0], shape[1]), (shape[2], shape[3]), sky130.METAL1_GDS)
    return drawn


def port_places(terminals, lanes, groups, joined, spines) -> dict:
    """Where each of the block's declared terminals is labelled.

    `groups` are the `{net: [riser column]}` mappings the ladder's routers
    return -- `route_drains`' eleven branches and `tie_bulk`'s two rails --
    `joined` is `join_in_channels`' `{(net, channel): (lane_y, landings,
    x_low, x_high)}`, and `spines` is `tie_ladder_sources`' output, which is
    where the one terminal with no metal4 anywhere gets labelled. The shape
    of the answer is `add_ports`' and the order is not: `add_ports` walks the
    netlist, so what this owes it is a place for every terminal and no place
    that is not one.

    **A point has to be inside its own shape and not at the end of it**, and
    that is arithmetic here rather than a hope about the pin deck -- which is
    the only one of the five that sees a pin hanging off its metal, and is
    the lesson M7 paid for. Three cases, each checked against the pin's own
    square rather than against the eye: a riser column sits half a lane width
    inside the lane `grown_span` draws around it, a joined net's lane is
    taken at the midpoint of the span that was actually drawn, and a spine is
    one bar wide along its whole length.

    A net with lanes in two channels is labelled in the **lowest** of them,
    chosen rather than taken from whichever the mapping happens to yield: the
    pin is one point and which lane carries it may not depend on iteration
    order.
    """
    pin = wire.PIN_SIDE
    if wire.BUS_WIDTH < pin - 1e-9:
        raise ValueError(
            f"a metal4 lane is {wire.BUS_WIDTH:.3f} um wide against the pin's "
            f"{pin:.3f}: every label on a lane would stand proud of it"
        )
    if wire.BAR_WIDTH < pin - 1e-9:
        raise ValueError(f"a spine is {wire.BAR_WIDTH:.3f} um wide against the pin's {pin:.3f}")
    met2 = (sky130.METAL2_PIN_GDS, sky130.METAL2_LABEL_GDS)
    met4 = (sky130.METAL4_PIN_GDS, sky130.METAL4_LABEL_GDS)
    wanted = set(terminals)
    places: dict[str, tuple] = {}
    for group in groups:
        for net, xs in sorted(group.items()):
            if net in wanted:
                places[net] = (min(xs), lanes[net], *met4)
    for net in sorted({key[0] for key in joined} & wanted):
        channel = min(key[1] for key in joined if key[0] == net)
        lane_y, _landings, x_low, x_high = joined[(net, channel)]
        if x_high - x_low < pin - 1e-9:
            raise ValueError(
                f"{net}'s lane in channel {channel} is {x_high - x_low:.3f} um long "
                f"against the pin's {pin:.3f}, so no point on it is inside it"
            )
        places[net] = ((x_low + x_high) / 2, lane_y, *met4)
    for net, spine in sorted(spines.items()):
        if net in wanted and net not in places:
            places[net] = (spine["spine_x"], spine["rows"][min(spine["rows"])][2], *met2)
    missing = [net for net in terminals if net not in places]
    if missing:
        raise ValueError(
            f"{len(missing)} of the {len(terminals)} declared terminals have no "
            f"metal to be labelled on: {missing}"
        )
    return places


def branches_of(placed, sizes, nets) -> dict:
    """Each ladder row's branches, in x order, as `(net, left, right)`.

    A branch is a run of adjacent segments carrying one gate net -- which is
    what the fold produces, since `input_switch_place.branch_order` sorts by
    branch and then by segment. Grouping them is what makes the escape
    countable: `k` branches in a row have `k - 1` gaps between them, so with
    the ring's own channel at the left edge there are exactly `k` places a
    riser can go, and no two branches compete for one.
    """
    out: dict[str, list] = {}
    for row, names in wire.rows_of(placed).items():
        if not is_ladder_row(row):
            continue
        groups: list[list] = []
        for name in sorted(names, key=lambda n: placed[n][1]):
            x, width = placed[name][1], sizes[name][0]
            if groups and groups[-1][0] == nets[name]:
                groups[-1][2] = x + width
            else:
                groups.append([nets[name], x, x + width])
        out[row] = [tuple(g) for g in groups]
    return out


def escape_margin() -> float:
    """How far a gate riser's centre must stay from its escape gap's edges.

    **Metal1 and metal2, and deliberately not metal3.** What sits at a cell's
    edge decides this: the gencell's diffusion bars are metal1 and
    `device_strap.strap_outside` lays its rails on metal2, and both run the
    cell's full width, so a landing placed too near the gap's edge lands
    beside them. Measured, the via1 landing is 0.290 um and the via2 landing
    0.370 um, so with their own spacings the margin is 0.325.

    Metal3 is a different case and charging it here would be wrong twice
    over. A neighbouring device carries no metal3 at its edge at all -- its
    drain riser sits *inside* its drain rail, inset from the cell -- so there
    is nothing at the gap's edge to clear. And `assign_columns` already holds
    every metal3 riser in the block, gates and drains together, to one pitch
    on one grid, which is the only place that constraint can be resolved:
    the conflicts are global, since every riser climbs the full height.
    Charging metal3's 0.490 um here as well would leave a 0.000 um window --
    a point -- and refuse an assignment that has room.

    The first version omitted this margin entirely and drew four `met1.2`
    items, because a riser allowed to sit 0.190 um from the gap's edge puts
    its 0.145 um landing within 0.045 um of the next branch's bar.
    """
    return max(
        sky130.via1_landing() / 2 + sky130.METAL1_SPACING,
        (sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL2_ENCLOSURE_ADJACENT) / 2 + sky130.METAL2_SPACING,
    )


def ladder_gate_spans(placed, sizes, nets, ringed) -> dict:
    """Where each branch's gate riser may sit: the gap on its left.

    **One gap holds one riser and that is measured, not assumed.** A gap is
    `dac_switch_place.gate_escape()` = 0.980 um and a second riser in it would
    need 1.640, so the assignment has to be one branch to one gap. Taking the
    gap on the right makes it a bijection: `k` branches have `k - 1` gaps
    between them and `input_switch_guard.add_rings` reserves its channel past
    the row's right edge -- `gate_x = x1 + channel / 2` -- so the last branch
    takes the channel and every other takes the gap before its successor.
    Counting it the other way round was the first version and it fails on
    branch 0, which has no gap to its left at all.

    The window is the gap less one `escape_margin()` each side, which clears
    the neighbouring cells' metal1 bars and metal2 rails. Metal3 is not
    charged here and `escape_margin` says why.

    **The last branch gets the freedom its channel was reserved for, and
    for three runs it got a point instead.** `GATE_CHANNEL` is a via2
    landing plus a `METAL2_SPACING` each side plus `GATE_FREEDOM` -- the
    freedom is a *term* in the width `input_switch_guard.add_rings` was
    asked to keep clear -- and `input_switch_route.gate_spans`, the same
    arithmetic for the block that constant was written for, hands out
    `gate_x` plus or minus half of it. This handed out `gate_x` exactly, so
    four of the twenty-one risers had no alternative column at all while
    2.040 um of room stood reserved beside them. They are the four that had
    to cross the logic and could not: the block does not route with a point
    here and does with the window, which is the measurement that says the
    freedom is not decoration.
    """
    spans = {}
    half_channel = wire.GATE_FREEDOM / 2
    for row, groups in branches_of(placed, sizes, nets).items():
        channel = ringed[row]["gate_x"]
        for index, (net, _left, right) in enumerate(groups):
            last = index == len(groups) - 1
            if last:
                lo, hi = channel - half_channel, channel + half_channel
            else:
                lo, hi = right, groups[index + 1][1]
                margin = escape_margin()
                if hi - lo < 2 * margin:
                    raise ValueError(
                        f"{net} in row {row} has a {hi - lo:.3f} um gap on its "
                        f"right and needs {2 * margin:.3f} um to land a riser "
                        "clear of both neighbours: the escape was not reserved "
                        "for this branch"
                    )
                lo, hi = lo + margin, hi - margin
            spans[("gate", row, net)] = (lo, hi, net)
    return spans


def riser_top(channel) -> float:
    """How high a metal3 riser must reach to serve any track of `channel`.

    A lane may be given any track the channel holds -- `assign_lanes` is
    free to choose, and it chooses by riser length -- so a riser that is
    to be met by a lane in this channel has to reach the *highest* track
    it could be given, plus the enclosure a via3 wants on the metal3 under
    it. Anything shorter is a riser that is clean until the lane lands
    above its end, which `join_in_channels` would then refuse.
    """
    heights = track_heights(channel, channel_capacity(channel))
    return heights[-1] + sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL3_ENCLOSURE_CORNER


def gate_reach(columns, boxes, rails, lowest: int, bottom: float) -> dict:
    """How high each ladder gate riser's own column lets it climb.

    **The seam's twenty-one risers are the only metal3 in this block that
    has to cross the logic, and how far each can cross is a property of the
    column it was given rather than of the scheme.** A riser climbing to
    channel `c` passes every logic pad below `riser_top(rails[c])`, so the
    answer is the largest `c` whose bar clears them -- measured with
    `phase_gen_route._clear`, the same check the logic's own risers are
    seated by, so the two halves agree about what "clear" means.

    `lowest` is the first channel a logic pad can reach, the seam channel
    between the two halves: below it a lane is of no use to the logic and
    the net would be left disconnected, so that is the floor and a column
    that cannot even reach it is refused by name.

    Measured on this block: eighteen of the twenty-one clear every pad in
    the block and three -- `gate_n3`, `gate_p3`, `gate_p7` -- stop one
    channel short, which is what `stitch_windows` then has to carry.
    """
    import phase_gen_route as sheet

    half = wire.RISER_REACH
    out = {}
    for net in sorted(columns):
        x = columns[net]
        best = None
        for channel in range(len(rails) - 1, lowest - 1, -1):
            bar = (x - half, x + half, bottom, riser_top(rails[channel]))
            if sheet._clear(bar, boxes, sky130.METAL3_SPACING, net):
                best = channel
                break
        if best is None:
            raise SystemExit(
                f"{net}'s ladder gate riser at x {x:.3f} cannot climb clear of the "
                f"logic's pads as far as channel {lowest}, the lowest one a logic "
                "pad can reach, so the seam has nowhere to meet"
            )
        out[net] = best
    return out


def seam_targets(boxes, nets, bands) -> dict:
    """The lowest channel each seam net's logic pads can be seated in.

    A pad in band `b` reaches the gap below it and the gap above it and no
    further (`seat_options`), so the lowest lane a net can be given is one
    below its lowest pad's band -- and that is how far up the ladder's riser
    has to climb if the seam is to cost a via and nothing else.

    It is a *floor* and not the answer: a riser that gets higher is better,
    because then more of the net's lanes are on it, and `gate_reach` is what
    says how high the column it was actually given goes. This is what the
    column search is charged against, so that a riser is not seated against
    pads it was never going to pass.
    """
    out: dict[str, int] = {}
    for box in boxes:
        if box[0] not in nets:
            continue
        want = band_of((box[3] + box[4]) / 2, bands) - 1
        out[box[0]] = min(out.get(box[0], want), want)
    return out


def gate_columns(spans, bars, pads, drawn, rails, targets) -> dict:
    """Seat the seam's risers, each charged only the metal its climb passes.

    **`input_switch_route.assign_columns` cannot do this, for the two
    reasons `assign_riser_columns` already gives about the logic's own
    pads.** It knows nothing about *height*, which is right for a block
    where every riser climbs above everything and wrong here: a gate riser
    stopping in channel 3 passes one band of logic pads and one going to
    channel 6 passes four, so charging every riser for every pad is what
    left five of the twenty-one with no column at all. And its candidates
    advance half a pitch at a time, which over a 1.36 um window is five
    offers against the 273 the manufacturing grid holds -- `gate_p6` has a
    clear column and that walk did not find it.

    So the ledger is the rectangle and the grid is the process', exactly as
    for the logic's risers: a candidate is taken if the bar from its row's
    gate strap up to `riser_top` of its target clears every pad that reaches
    below that top, every shape the ladder has already drawn, and every
    riser seated before it. Outward from the middle of its window, so a
    window gives up its edges last -- the edges are where a neighbouring
    branch's landing has the least room.

    **And it is a search and not a walk, because nine of the twenty-one
    windows overlap another.** The two rows of each flavour hold the
    branches in the same order, so a branch's nfet escape gap and its pfet
    one sit within a micrometre of each other and the two risers climb past
    each other the whole way -- different nets, so they want
    `METAL3_SPACING` and cannot merge. Seated one at a time from the middle
    of each window outward, `gate_n6` took 77.765 and `gate_p6`, whose
    window is 77.855..79.215, had its remaining 78.435 upward taken by
    `bit_n1` and `cnv_n`: 76 columns clear of every pad and not one clear of
    its neighbour as well. So the risers are enumerated against the static
    metal first -- the pads and the rails with no column to spare -- and
    then fitted to each other by backtracking, fewest candidates first,
    which is the same "least freedom first" rule `assign_columns` states,
    measured against the obstacles rather than guessed from the window's
    width.
    """
    import phase_gen_route as sheet

    # `RISER_REACH` and not half the riser's width, which is 0.005 um
    # narrower: the via3 landing that `join_in_channels` puts on this riser
    # where the seam meets it is the wider shape, and that constant exists
    # because this exact five-thousandth was reported by the deck once
    # already. Charged here and drawn to match in `reach_ladder_gates`, so
    # the shape the search cleared is the shape that appears.
    half = wire.RISER_REACH
    step = sky130.LAYOUT_GRID
    options = {}
    for key, (lo, hi, net) in spans.items():
        top = riser_top(rails[targets[net]])
        bottom = bars[key[1]] - half
        charged = list(drawn) + [box for box in pads if box[3] < top + sky130.METAL3_SPACING]
        options[key] = [
            (x, (net, x - half, x + half, bottom, top))
            for x in _grid_outward(lo, hi, step)
            if sheet._clear((x - half, x + half, bottom, top), charged, sky130.METAL3_SPACING, net)
        ]
        if not options[key]:
            raise SystemExit(
                f"{net}'s gate riser found no metal3 column in {lo:.3f}..{hi:.3f} "
                f"to climb from y {bottom:.3f} to {top:.3f}, which is channel "
                f"{targets[net]}, the lowest its own logic pads can reach: "
                f"{len(charged)} shapes are in the way"
            )
    order = sorted(options, key=lambda k: (len(options[k]), k))
    standing: list = []
    out: dict = {}

    def seat(depth: int) -> bool:
        if depth == len(order):
            return True
        key = order[depth]
        for x, bar in options[key]:
            if not sheet._clear(bar[1:], standing, sky130.METAL3_SPACING, bar[0]):
                continue
            standing.append(bar)
            out[key] = x
            if seat(depth + 1):
                return True
            standing.pop()
            del out[key]
        return False

    if not seat(0):
        raise SystemExit(
            "the seam's risers cannot be fitted to each other: "
            + ", ".join(f"{key[2]} has {len(options[key])}" for key in order[:6])
            + " clear columns, and no choice among them leaves every riser one"
        )
    return out


def _grid_outward(lo: float, hi: float, step: float):
    """Columns on the manufacturing grid inside `lo..hi`, middle outward."""
    middle = (lo + hi) / 2
    count = int((hi - lo) / 2 / step)
    for offset in range(count + 1):
        reach = offset * step
        for x in sorted({middle - reach, middle + reach}):
            snapped = round(round(x / step) * step, 4)
            if lo - 1e-9 <= snapped <= hi + 1e-9:
                yield snapped


def gate_bar_heights(placed, centres, sizes, library) -> dict:
    """The y each ladder row presents its gate straps at: `{row: y}`.

    Needed twice -- once to draw the bar and once to say where the riser
    standing on it starts, which `gate_columns` has to know before anything
    is drawn -- so it is one function rather than the same four lines in
    both. A row whose devices disagree about either their cell's strap
    offset or their own height is refused rather than averaged: no single
    bar could join such a row, and the averaged answer would draw one
    anyway.
    """
    import device_strap

    out = {}
    for row, names in wire.rows_of(placed).items():
        if not is_ladder_row(row):
            continue
        offsets = {device_strap.gate_strap_offset(library.cells[sizes[n][2]]) for n in names}
        if len(offsets) != 1:
            raise ValueError(f"row {row} presents its gates at {sorted(offsets)}")
        heights = {round(centres[n][1], 6) for n in names}
        if len(heights) != 1:
            raise ValueError(f"row {row} is not at one height, so no bar can join it")
        out[row] = centres[names[0]][1] + offsets.pop()
    return out


def reach_ladder_gates(
    top, placed, centres, sizes, library, nets, columns, tops, rectangle=_rectangle
):
    """Take every ladder branch's gate up to the channel the seam meets it in.

    `input_switch_route.tie_gates` draws one metal1 bar the length of a row,
    which is right when the row is one gate net and is a twenty-one-way short
    here. The bar is per *branch* instead: from the branch's own left edge
    across its segments to the riser in the gap on its right, stopping before
    the next branch begins. It merges with each segment's gate strap on the
    way, which is what ties a folded branch's gates together -- the same
    mechanism, at the right granularity.

    Everything above metal1 is `tie_gates`' stack unchanged, because the
    layers and their enclosures do not depend on how far the bar ran.

    **Where it stops is `tops[net]`, and that is the whole seam.** The
    riser used to climb to a lane of its own above the block, which put
    all four of the logic's bands and their 388 metal3 pads between it and
    its lane -- five of the twenty-one then had no clear column anywhere,
    measured. It stops in a channel now: `gate_reach` says which one each
    column can get to, `riser_top` how high that channel's tracks reach,
    and the logic's own lane there lands the via3 on it. So the ladder
    draws no via3 and no metal4 for a gate net at all, and the stub it
    used to draw above the block -- one shape per net, connected to the
    rest of its net only through the logic's lane anyway -- is gone with
    the crossing.
    """
    half1 = sky130.via1_landing() / 2
    v1, v2 = sky130.VIA1_SIDE / 2, sky130.VIA2_SIDE / 2
    # The seam's riser is drawn `RISER_REACH` wide and not half a riser's
    # width, because the landing the logic lands on it is that much wider
    # and a landing wider than its own riser is a five-thousandth sliver on
    # each side -- 96 `met3.2` items, and the one shape in the block whose
    # clearance was charged at one width and drawn at another.
    half_r = wire.RISER_REACH
    bar = sky130.METAL1_WIDTH_MIN / 2
    bars = gate_bar_heights(placed, centres, sizes, library)
    drawn: dict[str, list] = {}
    for row, groups in branches_of(placed, sizes, nets).items():
        y = bars[row]
        for net, left, _right in groups:
            x = columns[("gate", row, net)]
            rectangle(top, (left, y - bar), (x + half1, y + bar), sky130.METAL1_GDS)
            wire.landing(
                top,
                x,
                y,
                sky130.VIA1_SIDE,
                sky130.VIA1_METAL1_ENCLOSURE_ADJACENT,
                sky130.VIA1_METAL1_ENCLOSURE,
                sky130.METAL1_GDS,
                rectangle,
            )
            rectangle(top, (x - v1, y - v1), (x + v1, y + v1), sky130.VIA1_GDS)
            wire.landing(
                top,
                x,
                y,
                sky130.VIA2_SIDE,
                sky130.VIA2_METAL2_ENCLOSURE_ADJACENT,
                sky130.VIA2_METAL2_ENCLOSURE,
                sky130.METAL2_GDS,
                rectangle,
            )
            rectangle(top, (x - v2, y - v2), (x + v2, y + v2), sky130.VIA2_GDS)
            # The riser stops in the channel the seam meets it in, and it
            # carries no via3 and no metal4 of its own: the logic's lane
            # lands the via on it, which is the whole of `gate_anchors`'
            # argument, and a stub above the block as well would be a
            # second shape on the same net doing nothing.
            rectangle(
                top,
                (x - half_r, y - half_r),
                (x + half_r, tops[net] + half_r),
                sky130.METAL3_GDS,
            )
            drawn.setdefault(net, []).append((x, y, tops[net]))
    return {net: sorted(risers) for net, risers in drawn.items()}


def logic_placed(placed) -> dict:
    """Just the logic's devices, keyed as `placed` keys them."""
    return {name: v for name, v in placed.items() if not is_ladder_row(v[0])}


def as_columns(placed, sizes) -> dict:
    """`placed` in the five-tuple shape `phase_gen_route.reach_gates` unpacks.

    `dac_switch_place.place` returns `(row, x)` because that is what
    `comparator_layout.tcl` wants, and `phase_gen_place.pack_columns` returns
    `(row, x, width, height, cell)` because its own router reads the cell name
    off it. The two shapes are the same information: `sizes[name]` already
    carries the width, the height and the cell.

    Adapted here rather than by widening `reach_gates`, which would be the
    tidier change and is not worth its risk: that function draws the phase
    generator, which is DRC clean on five decks, LVS clean and extracted with
    a committed parasitics table. A shape this module can produce in four
    lines is cheaper than re-verifying that block.
    """
    return {
        name: (row, x, sizes[name][0], sizes[name][1], sizes[name][2])
        for name, (row, x) in placed.items()
    }


def ring_limits(ringed, rows) -> dict:
    """Where each row's guard ring begins, for `gate_windows`' `limits`.

    Leaving this out is the short `gate_windows` records: the last device in
    a row has the ring beyond it rather than a neighbour, and a landing placed
    in free space the ring is standing in merges with it -- metal1 on metal1 --
    putting every gate net and both rings on one node. All five decks reported
    zero. Only the extraction's net count could see it.
    """
    return {
        row: ringed[row]["centre"][1][0] - rings.PSUB.strap_width / 2 - sky130.METAL1_SPACING
        for row in rows
        if row in ringed
    }


# --- the logic's nets, joined in the channels between the rows -------------
#
# `phase_gen_route.join_on_lanes` puts every lane above the block and runs a
# metal3 riser from each pad all the way up. On two rows and 112 pads that
# works; on four rows and 388 it cannot, and the way it fails is countable
# rather than a matter of degree. The riser grid is one column every
# `RISER_PITCH` = 0.680 um, 465 of them over this block's 314.35 um, and each
# pad blocks the columns within 0.645 um of it on metal3 -- so a riser that
# has to cross all four row bands must find a column no pad in any of them
# stands near. It found none: `cnv_n`'s pad at (32.28, 37.15) had nowhere to
# go at lane y 86.33.
#
# The channels are the room the block already has. Between consecutive row
# bands sit seven gaps totalling 32.570 um, and **nothing in them is on
# metal4 at all** -- the guard rings are tap, li and metal1, the strap rails
# metal2 -- so a lane there costs no height and crosses nothing it can short
# against. What it buys is riser length: a lane in the gap beside a net's own
# row means that net's risers never leave their band.


def row_bands(placed, centres, sizes) -> list:
    """Each row's device band in y, bottom up, as `(row, y0, y1)`.

    Measured from the centres Magic **reported**, not from the baseline the
    placement asked for, which is the same reason `input_switch_guard`'s
    rings are built that way: `move to` does not put a cell's centre on the
    coordinate it is handed, and a channel computed from the request is a
    channel that is not where the metal is.
    """
    rows: dict[str, list] = {}
    for name, (row, _x) in placed.items():
        rows.setdefault(row, []).append(name)
    bands = []
    for row, names in rows.items():
        low = min(centres[n][1] - sizes[n][1] / 2 for n in names)
        high = max(centres[n][1] + sizes[n][1] / 2 for n in names)
        bands.append((row, low, high))
    return sorted(bands, key=lambda b: b[1])


def channels(bands, ceiling=None) -> list:
    """The gap above each band, as `(y0, y1)`.

    `n` bands give `n - 1` gaps between them, and channel `c` is the gap
    above band `c`. With `ceiling` there is one more: the gap above the
    **top** band, up to that height.

    **That last one is free and leaving it out is what made this scheme look
    infeasible.** The top logic row's devices end at y 61.13 and the
    ladder's lowest metal4 bus sits at 69.93, so eight and a half
    micrometres of metal4 above the block's top band are already inside its
    bounding box and already paid for -- thirteen more lanes at no height
    whatever, reachable by the top band's own pads without crossing
    anything. Without it the best assignment any search could find was one
    track over capacity; with it the demand is 6/8/8/8/7 against
    8/8/8/8/13.
    """
    out = [(bands[i][2], bands[i + 1][1]) for i in range(len(bands) - 1)]
    if ceiling is not None and ceiling > bands[-1][2]:
        out.append((bands[-1][2], ceiling))
    return out


#: How many metal4 tracks the gap above the top band is given.
#:
#: **It is the one channel whose size is a choice, and it is block height.**
#: Every other channel is a gap the placement already left between two rows;
#: this one is open sky, so its height is drawn rather than found, and the
#: block's bounding box ends where it ends. Thirteen because that is what
#: `plan_lanes` was measured to need: twelve leaves channel 7 a track short
#: of the band-7 pads it has to take, and the assignment then has nowhere
#: to move them to, since a band-7 pad's only other gap is channel 6.
CEILING_TRACKS = 13


def ceiling_for(bands, tracks: int = CEILING_TRACKS) -> float:
    """How high the gap above the top band must reach to hold `tracks`.

    The inverse of `channel_capacity`, and written as the inverse rather
    than guessed at: a stack of `tracks` lanes is one bus width plus
    `tracks - 1` pitches, so that is exactly the room to leave and a
    micrometre more would be a micrometre of block.
    """
    return bands[-1][2] + wire.BUS_WIDTH + (tracks - 1) * wire.BUS_PITCH


def channel_capacity(channel) -> int:
    """How many metal4 lanes one channel holds.

    The whole gap is usable because nothing else in the block is on metal4
    below the ladder's own buses: the rings are tap/li/metal1 and the strap
    rails metal2, so a lane's only neighbours on its own layer are the other
    lanes in the same channel. Hence pitch, not clearance to anything.
    """
    room = channel[1] - channel[0]
    if room < wire.BUS_WIDTH:
        return 0
    return int((room - wire.BUS_WIDTH) / wire.BUS_PITCH) + 1


def track_heights(channel, count: int) -> list:
    """The y of each of a channel's `count` metal4 tracks, bottom first.

    The stack is centred in the gap, so the two guard rings that bound the
    channel are as far from the outermost lanes as the pitch allows. Which
    lane goes on which of these is not a drawing preference and is settled
    by `place_tracks`.

    **And the first one is snapped, because centring a stack in an arbitrary
    gap does not land on the grid.** Three of this block's seven channels are
    an odd number of grid steps tall, so their midpoint sits half a step off
    it -- channel 6's is 52.6825 um -- and every lane and every via3 in them
    was drawn between grid points. Magic rounds the two edges of a shape
    independently, so a 0.330 um bus became 0.325 and a 0.730 um stub lost
    its `met4.4a` area, a via3's metal4 cover lost `via3.4` on one side and
    its metal3 cover lost `via3.5`: 612 errors across three rules, all of
    them one grid step wide and none of them a routing mistake. The pitch
    itself is 126 steps, so snapping the first track puts every track on the
    grid, and the stack moves by at most half a step inside a gap that is
    bounded by metal1. It is the error `rings.snap` exists for, met again on
    another layer -- which is why it is that function's own doing here rather
    than an arithmetic of this one.
    """
    span = (count - 1) * wire.BUS_PITCH
    first = rings.snap((channel[0] + channel[1]) / 2 - span / 2)
    return [first + index * wire.BUS_PITCH for index in range(count)]


def ladder_lanes(rails, feeds, limit: int, spans=None) -> dict:
    """One metal4 lane per ladder net, inside the ladder's own channels.

    **This is what `input_switch_route.bus_heights` cannot be on this
    block, and the reason is the logic.** That function stacks a lane per
    net above the whole block, which is right where there is nothing above
    the rows: every riser passes under every lane but its own, on another
    layer, so a crossing costs nothing. Here the rows above are a logic
    sheet carrying 388 metal3 pads, and a riser from the bottom row to a
    lane above the block must find one column that clears all of them --
    measured, 15.1% of the block's width does, in 95 intervals the widest
    2.195 um, against a riser window of 1.36 um at best. Fourteen of the
    sixty-eight had no column anywhere.

    Forty-seven of those sixty-eight never needed to leave the ladder. A
    branch's segments and a ring's tap sit in bands 0 to 3, and the three
    gaps between those bands hold `6 + 6 + 8 = 20` metal4 tracks that
    nothing else in the block is on -- the guard rings are tap, li and
    metal1, and the strap rails metal2. So the branch and bulk lanes go
    there, and their risers cross only the ladder's own bands, where the
    sole other metal3 is the ladder's own risers and
    `input_switch_route.assign_columns` has already held every one of them
    a pitch from every other.

    **A track per net rather than a packing**, which is the one place this
    is deliberately less clever than `pack_channels`. The thirteen nets'
    spans barely overlap -- a binary ladder's branches are contiguous runs
    in x, so `tracks_for` over all thirteen is 3 -- and sharing a track
    would be nearly free. It is not taken because a lane is drawn to the
    *risers'* columns and the packing would be done on the *rails'* spans,
    which is the discrepancy `join_in_channels` has to check for after the
    fact. Thirteen nets into twenty tracks needs no cleverness, so none is
    spent.

    `feeds` is `{net: [y, ...]}`, the heights the net's risers leave from;
    the channel is the one nearest their mean that still has room, and
    `place_tracks` then settles which track inside it, which is what
    decides how far each riser climbs. Returns `{net: lane_y}`.
    """
    room = [channel_capacity(rails[c]) for c in range(limit)]
    # **A track per net while there is room for one**, and a packing only
    # when there is not. Keeping the simple scheme where it works is what
    # this function's own docstring argued for -- "thirteen nets into twenty
    # tracks needs no cleverness, so none is spent" -- and it is also the
    # difference between a block that is byte-identical to the committed one
    # and a block that merely measures the same: packing at four ladder rows
    # moves the met4 lanes from y 1.54 to 4.69 and grows met3 by 2.3 um2,
    # which would retire a PEX baseline for nothing.
    if sum(room) >= len(feeds):
        groups = {net: [net] for net in feeds}
    elif spans is None:
        raise SystemExit(
            f"the ladder's {limit} channels hold {sum(room)} metal4 tracks and "
            f"{len(feeds)} nets want one: {', '.join(sorted(feeds))}. Pass "
            "`spans` to share a track between nets whose lanes do not overlap"
        )
    else:
        groups = _share_tracks(feeds, spans, rails, room, limit)

    middle = {
        key: sum(y for net in nets for y in feeds[net]) / sum(len(feeds[net]) for net in nets)
        for key, nets in groups.items()
    }
    mine: dict[int, list] = {}
    for key in sorted(groups, key=lambda k: (middle[k], str(k))):
        order = sorted(
            range(limit),
            key=lambda c: (abs((rails[c][0] + rails[c][1]) / 2 - middle[key]), c),
        )
        for channel in order:
            if len(mine.get(channel, ())) < room[channel]:
                mine.setdefault(channel, []).append(key)
                break
        else:  # pragma: no cover - the capacity check above forbids it
            raise SystemExit(f"{key} found no ladder channel with a free track")
    lanes = {}
    for channel, keys in mine.items():
        heights = track_heights(rails[channel], room[channel])
        index_of = place_tracks(
            {key: [y for net in groups[key] for y in feeds[net]] for key in keys},
            heights,
        )
        for key in keys:
            for net in groups[key]:
                lanes[net] = heights[index_of[key]]
    return lanes


def _share_tracks(feeds, spans, rails, room, limit) -> dict:
    """Group nets that can share one metal4 track, by their lanes' x spans.

    **The packing `ladder_lanes` deliberately did not do**, and its own
    reason for not doing it was that "thirteen nets into twenty tracks needs
    no cleverness, so none is spent". That premise expires the moment the
    ladder has two rows instead of four: one channel, six tracks, thirteen
    nets. The spans themselves never needed twenty -- a binary ladder's
    branches are contiguous runs in x, so `tracks_for` over all thirteen is
    three.

    Two nets may share a track when their spans are `METAL4_SPACING` apart,
    which is what `tracks_for` counts and what left-edge packing attains. The
    span used is the **pads'**, not the risers', which is the discrepancy
    this function cannot resolve on its own and does not try to:
    `join_in_channels` re-derives the drawn geometry and refuses a lane pair
    that finishes closer than the process allows. So this plans on the pads
    and the drawn check is what grades it -- the same division of labour the
    logic's lanes already run on.

    Groups are keyed by a tuple of their nets so the key is stable and says
    what is in it.
    """
    needed = tracks_for([spans[net] for net in feeds if net in spans])
    if needed > sum(room):
        raise SystemExit(
            f"the ladder's {limit} channels hold {sum(room)} metal4 tracks and the "
            f"{len(feeds)} nets' lanes need {needed} even packed: "
            f"{', '.join(sorted(feeds))}"
        )
    # Left-edge packing, which attains the chromatic number on an interval
    # graph -- so a group is a set of lanes provably able to share a track.
    order = sorted(feeds, key=lambda n: (spans.get(n, (0.0, 0.0))[0], n))
    tracks: list[list] = []
    for net in order:
        span = spans.get(net)
        for track in tracks:
            if span is None:
                continue
            last = spans[track[-1]]
            if span[0] >= last[1] + sky130.METAL4_SPACING:
                track.append(net)
                break
        else:
            tracks.append([net])
    return {tuple(track): track for track in tracks}


def place_tracks(colours, heights) -> dict:
    """Which track each colour of one channel gets: `{colour: index}`.

    **The colouring says how many lanes may share a channel; it does not say
    which height each takes, and the height is what a riser's length is.**
    A lane fed from the row below wants the bottom of the gap and one fed
    from the row above wants the top, and getting that backwards is how a
    pad near the far edge of a tall band ends up with a nine-micrometre
    riser through its own row -- which is what refused `gn_pre8` at
    (142.05, 45.57) when the tracks were handed out from the middle
    outward.

    So the mapping is chosen to minimise the metal3 actually drawn: the sum
    over every pad of the distance from its lane to it. `colours` is
    `{colour: [pad y]}` and `reach` the candidate heights. A channel holds
    at most eight tracks, so every injection of colours into them is
    enumerated -- 40,320 at the worst, which is cheaper than arguing that a
    heuristic is right.
    """
    keys = sorted(colours)
    best, chosen = None, None
    for pick in itertools.permutations(range(len(heights)), len(keys)):
        total = 0.0
        for colour, index in zip(keys, pick, strict=True):
            total += sum(abs(heights[index] - y) for y in colours[colour])
        if best is None or total < best:
            best, chosen = total, pick
    if chosen is None:
        raise ValueError(f"{len(keys)} colours cannot be placed on {len(heights)} tracks")
    return dict(zip(keys, chosen, strict=True))


def band_of(y: float, bands) -> int:
    """Which band a pad at height `y` sits in.

    Refused rather than defaulted: a pad the bands do not contain would be
    assigned to channel 0 and drawn with a riser the length of the block,
    which is the failure this whole scheme exists to avoid.
    """
    for index, (_row, low, high) in enumerate(bands):
        if low - 1e-6 <= y <= high + 1e-6:
            return index
    raise ValueError(f"a pad at y {y:.3f} sits in none of the {len(bands)} row bands")


def bands_crossed(band: int, channel: int) -> int:
    """How many whole row bands a riser from `band` to `channel` crosses.

    A riser leaves its pad, climbs out of its own band and into the gap it is
    going to; the bands it crosses *whole* are the ones in between, and
    crossing one whole is what puts it among pads it has to dodge. Upward to
    channel `c >= b` that is `c - b`; downward to `c <= b - 1` it is
    `b - 1 - c`, because channel `c` is the gap *above* band `c`.
    """
    return channel - band if channel >= band else band - 1 - channel


#: How many channels past the fewest a net may be given.
#:
#: **One, and it is the difference between fitting and not.** The fewest
#: channels covering a net's bands is one or two here, and taking only those
#: puts every net whose bands are adjacent in the single gap between them --
#: which, once the seam's twenty-one long lanes are counted, asks channel 4
#: for 15 metal4 tracks of the 8 it holds. Allowed one more, a net in bands
#: 4 and 5 may take channels 3 and 5 instead of channel 4, and the greedy
#: spreads the load: measured, 7/8/7/7 tracks over channels 3 to 6, 29 of
#: the block's 52. Two makes no difference to the result, so this is the
#: smallest slack that works rather than the largest that is harmless.
#: How far a stitch may be searched either side of its nominal column, and
#: therefore how far the two lanes it joins are drawn past their own pads.
#: Two micrometres is three riser pitches of search, and the lane length it
#: buys is charged into the packing, so the number is not free and is not
#: large.
STITCH_FREEDOM = 2.0


def seat_options(touched, count: int) -> list:
    """Every way a net's pads may be seated, as `((band, channel), ...)`.

    **The pad, not the net, is what has to reach a lane**, and a pad in band
    `b` has a gap on each side of its own band -- `b - 1` below and `b`
    above -- either of which it reaches without crossing a whole band. So a
    net never needs a long riser; a net spread over distant bands needs a
    lane in more than one channel and something joining them.

    That trade is why this exists. One lane per net costs risers that cross
    bands: measured on this block, the best single channel per net still
    left 26 risers crossing one band and 3 crossing two, and the column
    search could seat none of the three even given 8.160 um of freedom --
    `bit_n6`'s pad at (6.98, 58.02) had to climb 27 um past two bands of
    pads and the ladder's own risers. Seating each pad in a gap beside its
    own band takes every one of the 388 risers to **zero** bands crossed.

    Only the two adjacent gaps, and not the empty ladder channels below,
    which a band-4 pad could reach without passing a single logic pad. They
    are left out because a riser through a ladder band is still a riser
    through the ladder's own metal3, and the invariant
    `join_in_channels` asserts -- no riser crosses a whole band -- is worth
    more than the twenty tracks they would add. Measured, they are not
    needed: the assignment closes without them.
    """
    pools = [[c for c in (band - 1, band) if 0 <= c < count] for band in sorted(touched)]
    if any(not pool for pool in pools):
        raise ValueError(
            f"a net in bands {sorted(touched)} has no gap beside one of them; "
            f"the block has {count} channels"
        )
    out = {
        tuple(sorted(zip(sorted(touched), combo, strict=True)))
        for combo in itertools.product(*pools)
    }
    return sorted(out, key=lambda seats: (len({c for _b, c in seats}), seats))


def lane_reach(boxes, indices, where, seats, anchor=None) -> dict:
    """What x each of a net's lanes must cover: `{channel: (x0, x1)}`.

    A lane carries its own pads' risers, and one thing besides. An anchored
    net's every lane reaches the column its ladder riser stands in, because
    that riser is a free vertical wire through every channel and a lane that
    reaches it is joined to the net while one that does not is not. An
    unanchored net with two lanes needs a metal3 stitch, so both are drawn
    `STITCH_FREEDOM` past a nominal column that the bar will be searched
    around -- fixing that column *before* the packing is what stops the
    packing being done on spans that then change.
    """
    table = dict(seats)
    used = sorted({c for _b, c in seats})
    out = {}
    for channel in used:
        pads = [i for i in indices if table[where[i]] == channel]
        out[channel] = [
            min(boxes[i][1] for i in pads),
            max(boxes[i][2] for i in pads),
        ]
        if anchor is not None:
            out[channel] = [min(out[channel][0], anchor), max(out[channel][1], anchor)]
    if anchor is None and len(used) > 1:
        for low, high in zip(used, used[1:], strict=False):
            a, b = out[low], out[high]
            left, right = max(a[0], b[0]), min(a[1], b[1])
            if left > right:
                left, right = min(a[1], b[1]), max(a[0], b[0])
            middle = (left + right) / 2
            for channel in (low, high):
                out[channel][0] = min(out[channel][0], middle - STITCH_FREEDOM)
                out[channel][1] = max(out[channel][1], middle + STITCH_FREEDOM)
    return {channel: tuple(span) for channel, span in out.items()}


def tracks_for(spans) -> int:
    """How many metal4 tracks a set of lane spans needs.

    The largest number of them crossing any one x, with `METAL4_SPACING`
    charged at each right-hand end -- which on an interval graph **is** the
    chromatic number, so it is a floor and not an estimate, and left-edge
    packing attains it.
    """
    events = []
    for low, high in spans:
        events.append((low, 1))
        events.append((high + sky130.METAL4_SPACING, -1))
    live = most = 0
    # Ends before starts at one x, because an end event is written at
    # `high + METAL4_SPACING` and means "clear from here on" -- the same
    # `>=` that `pack_channels` seats a lane with. Sorted the other way the
    # two disagree about a pair exactly the spacing apart, and the plan then
    # asks for a track the packing does not need.
    for _x, step in sorted(events, key=lambda e: (e[0], e[1])):
        live += step
        most = max(most, live)
    return most


#: How many single-net moves the plan may take before it gives up.
#:
#: Measured rather than guessed: from the fewest-lane start this block
#: reaches capacity in 417 moves, so the bound is a little over twice that
#: and a block that needs more is a block whose channels are the wrong
#: shape rather than one that wants more patience.
PLAN_ROUNDS = 1000


def plan_lanes(boxes, bands, anchors=None, ceiling=None):
    """Which channel every pad climbs to: `(assigned, spans)`.

    **The channel a net takes cannot be chosen one net at a time, and the
    reason is the seam.** The twenty-one gate nets have their ladder switch
    and their logic driver at unrelated x -- 2,160 um of lane between them,
    reaching up to 235 um -- and thirteen of them sit in bands 4 and 5,
    whose only shared gap is channel 4. Their spans all cross x = 45, so a
    net-at-a-time greedy puts thirteen lanes in a channel that holds eight.
    Four orderings were tried and every one of them overfilled a channel.

    So the plan starts from the fewest lanes each net can have and then
    **moves one net at a time to whichever seating relieves the worst
    channel most**, never revisiting a state, until no channel is over
    capacity. It is a search and it is deterministic: no random number, the
    candidate moves enumerated in sorted order, ties broken by name. From
    this block's start -- 15 lanes wanted in channel 4 and 10 in channel 6
    -- it reaches 6/8/8/8/7 against 8/8/8/8/13 in 417 moves and 121 lanes.
    Starting instead from every pad in the gap *above* its band reaches
    capacity in 29 moves and 183 lanes, which is 62 more stitches and
    lanes for nothing, so the fewest-lane start is the one taken.

    Refuses rather than drawing something that will not fit, and the refusal
    names each channel's load against its capacity, because the conflict is
    global -- the net that cannot be placed is rarely the one at fault.
    """
    anchors = dict(anchors or {})
    rails = channels(bands, ceiling)
    room = [channel_capacity(rail) for rail in rails]
    where = [band_of((box[3] + box[4]) / 2, bands) for box in boxes]
    mine: dict[str, list] = {}
    for index, box in enumerate(boxes):
        mine.setdefault(box[0], []).append(index)
    names = sorted(mine)

    options = {net: seat_options({where[i] for i in mine[net]}, len(rails)) for net in names}
    # An anchored net has to put at least one lane where its ladder riser
    # can be met, or the ladder half of it is drawn and connected to
    # nothing -- which is a break no deck and no spacing check would
    # report, since every shape of it is clean. The seatings that leave
    # every lane above the riser are dropped here rather than refused
    # later, because a refusal after the plan has no alternative to offer.
    for net, (_x, _low, _high, covered) in anchors.items():
        if net not in options:
            raise SystemExit(
                f"{net} is anchored in the ladder and has no pad in the logic, so "
                "there is nothing for the seam to join it to"
            )
        kept = [seats for seats in options[net] if min(c for _b, c in seats) <= covered]
        if not kept:
            raise SystemExit(
                f"{net}'s ladder riser reaches channel {covered} and every way of "
                f"seating its {len(mine[net])} logic pads puts all of them higher, "
                "so the seam cannot be joined at all"
            )
        options[net] = kept
    reach = {
        (net, seats): lane_reach(boxes, mine[net], where, seats, anchors.get(net, (None,))[0])
        for net in names
        for seats in options[net]
    }

    held = [collections.Counter() for _ in rails]

    def hold(net, seats, sign):
        for channel, span in reach[(net, seats)].items():
            held[channel][span] += sign
            if not held[channel][span]:
                del held[channel][span]

    def load():
        return [
            tracks_for([span for span, n in held[c].items() for _ in range(n)])
            for c in range(len(rails))
        ]

    def grade(numbers):
        return (
            sum(max(0, numbers[c] - room[c]) for c in range(len(rails))),
            sorted((numbers[c] - room[c] for c in range(len(rails))), reverse=True),
            sum(numbers),
        )

    state = {net: options[net][0] for net in names}
    for net in names:
        hold(net, state[net], +1)
    numbers = load()
    visited = {tuple(state[net] for net in names)}
    for _round in range(PLAN_ROUNDS):
        if not grade(numbers)[0]:
            break
        pick = None
        for net in names:
            if len(options[net]) < 2:
                continue
            keep = state[net]
            hold(net, keep, -1)
            for alternative in options[net]:
                if alternative == keep:
                    continue
                hold(net, alternative, +1)
                trial = load()
                hold(net, alternative, -1)
                state[net] = alternative
                signature = tuple(state[other] for other in names)
                state[net] = keep
                if signature in visited:
                    continue
                candidate = (grade(trial), net, alternative, trial, signature)
                if pick is None or candidate[:2] < pick[:2]:
                    pick = candidate
            hold(net, keep, +1)
        if pick is None or pick[0] > grade(numbers):
            break
        hold(pick[1], state[pick[1]], -1)
        state[pick[1]] = pick[2]
        hold(pick[1], pick[2], +1)
        numbers, _ = pick[3], visited.add(pick[4])
    if grade(numbers)[0]:
        raise SystemExit(
            "the channels cannot hold this block's metal4: "
            + ", ".join(
                f"channel {c} wants {numbers[c]} of {room[c]}"
                for c in range(len(rails))
                if numbers[c]
            )
            + f" -- over by {grade(numbers)[0]} tracks after {PLAN_ROUNDS} moves"
        )

    assigned, spans = {}, {}
    for net in names:
        table = dict(state[net])
        for index in mine[net]:
            assigned[index] = table[where[index]]
        for channel, span in reach[(net, state[net])].items():
            spans[(net, channel)] = span
    return assigned, spans


def pack_channels(spans, bands, ceiling=None) -> dict:
    """Which track of its channel each lane takes: `{(net, channel): track}`.

    Left-edge packing, which on an interval graph attains the chromatic
    number `tracks_for` reports -- so this is a floor no router beats and
    not a heuristic that happens to do well. Spans are kept
    `METAL4_SPACING` apart end to end, so two lanes on one track are never
    merely adjacent.

    Refuses if a channel needs more tracks than it holds, which `plan_lanes`
    is supposed to have prevented: the two compute the same quantity by
    different routes, and a disagreement between them is a defect in one of
    them rather than a layout to draw.
    """
    rails = channels(bands, ceiling)
    out = {}
    for channel, rail in enumerate(rails):
        mine = {key: span for key, span in spans.items() if key[1] == channel}
        if not mine:
            continue
        right: list[float] = []
        for key in sorted(mine, key=lambda k: (mine[k][0], str(k))):
            low, high = mine[key]
            for track, taken in enumerate(right):
                if low >= taken + sky130.METAL4_SPACING:
                    right[track] = high
                    out[key] = track
                    break
            else:
                out[key] = len(right)
                right.append(high)
        room = channel_capacity(rail)
        if len(right) > room:
            raise SystemExit(
                f"channel {channel} (y {rail[0]:.3f}..{rail[1]:.3f}) packs its "
                f"{len(mine)} lanes into {len(right)} tracks and holds {room}; "
                f"`tracks_for` says {tracks_for(list(mine.values()))}, so the plan "
                "and the packing disagree"
            )
    return out


def stitch_windows(boxes, assigned, spans, anchors=None) -> dict:
    """Where each net's lanes may be joined: `{(net, low, high): (x0, x1)}`.

    One bar per consecutive pair of a net's channels, and the window is the
    x the two lanes have in common -- which `plan_lanes`' hull rule
    guarantees is the whole of it, so the bar may sit anywhere along the
    net's own reach.

    An anchored net needs one only where its riser stops short. The ladder
    riser is metal3 through every channel up to the one `gate_reach` gave
    it, so two lanes at or below that are already on one wire and a bar
    between them would be a second path for no gain. A lane *above* it is on
    nothing, and the step up to it is the one bar that net needs -- which is
    why the pair is judged by the higher of the two channels and not by
    whether the net is anchored at all. Measured on this block: eighteen of
    the twenty-one gate nets reach every channel their pads are seated in
    and pay nothing; three stop one short.
    """
    del boxes
    anchors = anchors or {}
    del assigned
    out = {}
    for net in sorted({key[0] for key in spans}):
        covered = anchors[net][3] if net in anchors else -1
        used = sorted(channel for owner, channel in spans if owner == net)
        for low, high in zip(used, used[1:], strict=False):
            if high <= covered:
                continue
            a, b = spans[(net, low)], spans[(net, high)]
            window = (max(a[0], b[0]), min(a[1], b[1]))
            if window[0] > window[1]:
                raise SystemExit(
                    f"{net}'s lanes in channels {low} and {high} share no x "
                    f"({a} against {b}), so no bar can join them"
                )
            out[(net, low, high)] = window
    return out


def assign_stitch_columns(windows, bands, pads, foreign=(), ceiling=None) -> dict:
    """A metal3 column for each stitch, clear over both channels entire.

    **Judged against the whole span between the two channels' far edges, not
    against the lanes' own heights, and that is what breaks a circularity
    rather than a rule.** A stitch runs from one lane to another, so its
    length depends on which track each lane got; clearing the conservative
    span -- the bottom of the lower channel to the top of the upper one --
    makes the column good for any track either lane can be given.

    Stitches are seated before any riser for the reason `assign_columns`
    seats its tightest spans first: a bar crossing two bands has far fewer
    clear columns than a riser that crosses none, and a riser that takes one
    of them has an alternative where the bar does not.
    """
    import phase_gen_route as sheet

    rails = channels(bands, ceiling)
    half = wire.RISER_WIDTH / 2
    cap = sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL3_ENCLOSURE_CORNER
    step = sky130.LAYOUT_GRID
    obstacles = list(pads) + list(foreign)
    placed = {}
    for key in sorted(windows, key=lambda k: (k[1] - k[2], k)):
        net, low, high = key
        x0, x1 = windows[key]
        y0, y1 = rails[low][0] - cap, rails[high][1] + cap
        middle = (x0 + x1) / 2
        count = int((x1 - x0) / 2 / step)
        found = None
        for offset in range(count + 1):
            for x in sorted(
                {
                    round(round((middle - offset * step) / step) * step, 4),
                    round(round((middle + offset * step) / step) * step, 4),
                }
            ):
                if not x0 - 1e-9 <= x <= x1 + 1e-9:
                    continue
                bar = (x - half, x + half, y0, y1)
                if sheet._clear(bar, obstacles, sky130.METAL3_SPACING, net):
                    found = (x, bar)
                    break
            if found:
                break
        if found is None:
            raise SystemExit(
                f"{net} found no metal3 column in {x0:.2f}..{x1:.2f} to stitch its "
                f"lane in channel {low} to the one in channel {high}, over y "
                f"{y0:.2f}..{y1:.2f}: {len(obstacles)} shapes are in the way"
            )
        placed[key] = found[0]
        obstacles.append((net, *found[1]))
    return placed


def assign_lanes(boxes, bands, assigned, tracks, ceiling=None) -> dict:
    """Give every `(net, channel)` a height: `{(net, channel): y}`.

    `plan_lanes` has already said which track of its channel each lane
    takes -- that is the packing -- and this says which *height* each track
    is, which is where riser length is spent. The two are separable because
    a track is a slot in a channel and a height is which slot: no pair of
    lanes that could share a track stops being able to.
    """
    rails = channels(bands, ceiling)
    feed: dict[tuple, list] = {}
    for index, channel in assigned.items():
        feed.setdefault((boxes[index][0], channel), []).append(
            (boxes[index][3] + boxes[index][4]) / 2
        )
    lanes = {}
    for channel, rail in enumerate(rails):
        mine = {key: track for key, track in tracks.items() if key[1] == channel}
        if not mine:
            continue
        heights = track_heights(rail, channel_capacity(rail))
        pads: dict[int, list] = {}
        for key, track in mine.items():
            pads.setdefault(track, []).extend(feed.get(key, []))
        index_of = place_tracks(pads, heights)
        for key, track in mine.items():
            lanes[key] = heights[index_of[track]]
    return lanes


def _riser(x, pad, target: float, half: float, cap: float) -> tuple:
    """The metal3 bar from a pad's centre to its lane, either direction.

    A lane in a channel can sit below its own pads as well as above them --
    the gap beside a row serves the rows on both sides of it -- so the bar
    is written from the pad outward rather than always upward. It starts at
    the pad's *centre*, which is what makes pad and riser one polygon when
    the column is the pad's own.
    """
    _x0, _x1, y0, y1 = pad
    middle = (y0 + y1) / 2
    if target >= middle:
        return (x - half, x + half, middle - half, target + cap)
    return (x - half, x + half, target - cap, middle + half)


def gate_anchors(gated, reach) -> dict:
    """Where each ladder gate net may be met: `{net: (x, y0, y1, channel)}`.

    **The twenty-one gate nets are the seam, and they are the one place both
    halves of this block put metal on the same wire.** The ladder reaches
    each switch gate up a metal3 riser to a metal4 bus above the block; the
    logic's final driver stage has the same net on its drain, sixty
    micrometres higher up. Something has to join them, and the cheapest
    thing is nothing at all: that riser already crosses every one of the
    logic's channels on its way out, so a via3 where a channel lane meets it
    costs one via and one landing, and no metal3 whatever.

    The alternative was measured and is worse in both directions. Giving the
    logic's gate pads a riser of their own up to the ladder's bus is the
    scheme this module replaced -- 46 more risers crossing every band above
    them -- and bringing the ladder's gates down to a channel instead would
    put the long risers back on the other half. What this costs is that each
    lane must reach the anchor's column in x, which is a term in
    `assign_lanes`' colouring and nothing more.

    **The fourth number is how far up the riser gets, and it is not always
    the top of the block.** The first version of this seam climbed past
    every band, so any channel the logic chose was met and the channel did
    not have to be recorded. Five of the twenty-one have no column that
    clears all 388 pads, so a riser stops in whichever channel its own
    column reaches (`gate_reach`) and a lane above that one is *not* joined
    by it -- `stitch_windows` draws a bar for the step instead. Carrying the
    channel is what lets the two cases be told apart: a lane at or below it
    costs a via, and one above it costs a bar.

    Refuses a net with more than one riser rather than choosing among them:
    `reach_ladder_gates` draws one per branch, so two would mean the ladder
    had been folded in a way this does not understand.
    """
    out = {}
    for net, risers in gated.items():
        if len(risers) != 1:
            raise ValueError(
                f"{net} has {len(risers)} ladder risers and the seam is written "
                "for one; which of them the logic should meet is not decided here"
            )
        x, low, high = risers[0]
        out[net] = (x, min(low, high), max(low, high), reach[net])
    return out


def foreign_metal3(top, boxes, anchors=None) -> list:
    """Every metal3 already drawn that is not one of `boxes`' own pads.

    **This is the obstacle `join_on_lanes` never had and this block cannot
    do without.** The ladder is routed first and its risers climb from the
    bottom row to buses above the block, straight through all four of the
    logic's bands. A logic riser dropped on one of those columns puts a
    via3 on the ladder's metal3 and joins a branch net to a logic net -- a
    short that no DRC deck reports, because the two shapes do not even
    touch: the via3 is what connects them.

    Read from the cell rather than threaded through from the ladder's
    routers, so the obstacle is what was drawn and not what was intended.
    Carried with no net, so every candidate must clear them outright --
    except the anchors, which carry the net they belong to. A shape of the
    net a riser is trying to reach is not an obstacle to it, and labelling
    the seam risers is what lets a lane land a via3 on one; left unlabelled
    they would refuse their own net's landing, which is how this was found.

    **Every pad must be recognised, and that is checked rather than hoped
    for.** A pad the match misses becomes an obstacle carrying no net, and
    the net it belongs to is then forbidden to overlap its own metal -- so
    the failure would arrive as a column search that cannot seat a riser,
    naming a pad that is in nobody's way. Counted here instead, where it
    says what it is.
    """
    pads = {(round(b[1], 4), round(b[2], 4), round(b[3], 4), round(b[4], 4)) for b in boxes}
    anchors = dict(anchors or {})
    half = wire.RISER_REACH + sky130.LAYOUT_GRID
    found: dict[str, int] = {net: 0 for net in anchors}
    seen, out = set(), []
    for poly in top.get_polygons(by_spec=True).get(sky130.METAL3_GDS, []):
        box = (
            round(float(poly[:, 0].min()), 4),
            round(float(poly[:, 0].max()), 4),
            round(float(poly[:, 1].min()), 4),
            round(float(poly[:, 1].max()), 4),
        )
        if box in pads:
            seen.add(box)
            continue
        owner = None
        for net, (x, low, high, _channel) in anchors.items():
            if (
                x - half <= box[0]
                and box[1] <= x + half
                and low - half <= box[2]
                and box[3] <= high + half
            ):
                owner = net
                found[net] += 1
                break
        out.append((owner, *box))
    bare = sorted(net for net, count in found.items() if not count)
    if bare:
        raise SystemExit(
            f"{len(bare)} anchored nets have no metal3 at the column they were "
            f"reported at, so the seam has nothing to land on: {bare[:4]}"
        )
    if seen != pads:
        raise SystemExit(
            f"{len(pads - seen)} of {len(pads)} logic pads were not found among the "
            "cell's own metal3, so they would be carried as obstacles belonging to "
            f"no net: the first is {sorted(pads - seen)[0]}"
        )
    return out


#: How far a riser may be moved from its own pad before the assignment is
#: refused. Three riser pitches, the same freedom `input_switch_route` gives
#: a gate in its channel, and for the same reason: past that the hop beside
#: the pad is long enough to be a route rather than a jog, and a route wants
#: a router that knows where it is going. Measured, the furthest any of the
#: 388 actually moves is well inside it.
COLUMN_REACH = 8 * wire.RISER_PITCH


def assign_riser_columns(boxes, assigned, lanes, obstacles, reach: float = COLUMN_REACH) -> dict:
    """One metal3 column per pad, refused rather than overlapped.

    **`input_switch_route.assign_columns` does not fit, and its own
    docstring says why**: "every riser climbs to a lane above the block, so
    any two share the whole height above the higher one and cannot share an
    x unless they are the same net". That premise is false here. A riser to
    a channel lane is a few micrometres long, so two risers of different
    nets in one column can be twenty micrometres apart in y and neither can
    reach the other. Keeping that rule would make the column the scarce
    resource all over again -- 388 risers against the 465 columns a 0.680 um
    pitch gives this block, 83% of them spoken for before a single pad
    blocks any -- which is the saturation this scheme exists to undo.

    So the ledger is the *rectangle*, not the x. A candidate is taken only
    if it clears every pad, every stitch, every riser already claimed and
    every foreign shape by `METAL3_SPACING`, or overlaps one of its own net
    -- which is `phase_gen_route._clear`, the check that already knows a
    same-net sliver is an error too. What makes this an assigner rather
    than a drawing-time accident is that it resolves all 388 together,
    returns the map, and raises on the first pad it cannot seat; what makes
    the refusal checkable is `shorts_between`, which re-derives the verdict
    from the returned map.

    **And the candidates are on the manufacturing grid, not on a riser
    pitch, because the pitch is what fails.** Nothing in the process asks a
    riser to sit on a uniform grid -- `met3.2` asks for 0.30 um from its
    neighbours, which `_clear` measures exactly -- and on this block the
    0.680 um grid `join_on_lanes` uses is the binding constraint rather
    than the rule. Measured with that grid and a single lane per net, four
    different orderings (longest riser first, least freedom first, left to
    right, freedom then x) all failed, after seating 108 to 353 of 388,
    while against the pads alone every one of the 388 had a clear pitch
    column: what the grid cannot do is let them coexist.
    """
    import phase_gen_route as sheet

    half = wire.RISER_WIDTH / 2
    cap = sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL3_ENCLOSURE_CORNER
    step = sky130.LAYOUT_GRID
    steps = int(reach / step)

    def candidates(middle: float):
        base = round(round(middle / step) * step, 4)
        yield base
        for count in range(1, steps + 1):
            yield round(base - count * step, 4)
            yield round(base + count * step, 4)

    standing = list(obstacles)
    placed = {}
    # Longest riser first: the room is what it has to cross, so a pad whose
    # lane is a whole band's height away passes the most metal and has the
    # fewest columns clearing all of it, while a pad whose lane is in the
    # gap beside it has nearly any. A long riser finding its column taken by
    # a short one is how the assignment fails on the pad that never had an
    # alternative -- the ordering `assign_columns` states as load-bearing,
    # with the freedom measured by the climb rather than by the rail.
    order = sorted(
        range(len(boxes)),
        key=lambda i: (
            -abs(lanes[(boxes[i][0], assigned[i])] - (boxes[i][3] + boxes[i][4]) / 2),
            boxes[i][1],
        ),
    )
    for index in order:
        net, x0, x1, y0, y1 = boxes[index]
        target = lanes[(net, assigned[index])]
        middle = (x0 + x1) / 2
        for x in candidates(middle):
            bar = _riser(x, (x0, x1, y0, y1), target, half, cap)
            if not sheet._clear(bar, standing, sky130.METAL3_SPACING, net):
                continue
            hop = (min(x - half, x0), max(x + half, x1), y0, y1)
            if not sheet._clear(hop, standing, sky130.METAL3_SPACING, net):
                continue
            placed[index] = x
            standing.append((net, *bar))
            standing.append((net, *hop))
            break
        else:
            raise SystemExit(
                f"{net} found no metal3 column within {reach:.3f} um of its pad at "
                f"({middle:.2f}, {(y0 + y1) / 2:.2f}), reaching its lane at y "
                f"{target:.2f} in channel {assigned[index]}: "
                f"{len(standing)} shapes are in the way"
            )
    return placed


def shorts_between(bars) -> list:
    """Pairs of metal3 of different nets neither apart nor clear.

    Re-derived from the drawn rectangles rather than accumulated while
    placing them, so it is a second opinion on `assign_riser_columns` and
    `assign_stitch_columns` and not a restatement of either. Two shapes of
    different nets must be a full `METAL3_SPACING` apart; anything closer is
    a short if they touch and a spacing error if they do not, and only one
    of those two is something a DRC deck reports.
    """
    gap = sky130.METAL3_SPACING
    found = []
    for i in range(len(bars)):
        net_a, a = bars[i][0], bars[i][1:]
        for j in range(i + 1, len(bars)):
            net_b, b = bars[j][0], bars[j][1:]
            if net_a == net_b:
                continue
            if a[0] - gap < b[1] and b[0] < a[1] + gap and a[2] - gap < b[3] and b[2] < a[3] + gap:
                found.append((net_a, net_b, a, b))
    return found


def planned_lanes(boxes, bands, anchors=None, ceiling=None) -> dict:
    """Where every lane will sit, without drawing anything.

    `join_in_channels` works this out on its way to drawing, but the
    ladder's gate risers have to be drawn *first* -- the logic's lane lands
    its via3 on one -- and a riser that does not know which track it will be
    met at has to reach the highest its channel holds. That is what
    `riser_top` returns and it is why this block carried 14 to 29 um of
    metal3 above the last via on every one of the twenty-one seam risers:
    dead metal that no DRC deck forbids, that LVS cannot see because it sits
    on an already-connected net, and that `shorts_between` ignores because
    it is not a different-net pair. It was found by looking at the layout.

    What makes this answerable in advance is that the *channel* is not in
    question: `gate_reach` fixes it from the riser's own column, and the
    anchor's extent is only ever checked against the chosen track, never
    used to choose it. So the three steps that decide the track --
    `plan_lanes`, `pack_channels`, `assign_lanes` -- take no drawn geometry
    at all, and running them early gives the same answer as running them
    late, which `test_the_plan_does_not_depend_on_what_is_drawn` asserts by
    comparing the two.

    Only `assign_stitch_columns` reads the cell, and it is deliberately not
    run here: a shorter riser is a smaller obstacle, so planning against the
    tall one and drawing the short one can only remove conflicts. That is
    sound rather than a shortcut, but it is the kind of thing a reader
    should not have to reconstruct.
    """
    assigned, spans = plan_lanes(boxes, bands, dict(anchors or {}), ceiling)
    return assign_lanes(boxes, bands, assigned, pack_channels(spans, bands, ceiling), ceiling)


def met_riser_tops(lanes, anchors) -> dict:
    """How high each seam riser actually has to go: `{net: y}`.

    The top of the highest lane the riser is the one to meet, plus the
    corner enclosure a via3 wants on the metal3 beneath it. A lane in a
    channel past the riser's own is **not** its to meet -- `stitch_windows`
    draws a bar for that step -- so it is excluded here exactly as
    `join_in_channels` excludes it when it checks the via3 lands on metal.

    Keeping the enclosure term is the point: trimming to the bare track
    centre would leave a via3 hanging off the end of its own metal3, which
    is the defect only the pincheck deck sees and which this repository has
    recorded once already.
    """
    cap = sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL3_ENCLOSURE_CORNER
    tops: dict[str, float] = {}
    for (net, channel), target in lanes.items():
        if net not in anchors or channel > anchors[net][3]:
            continue
        tops[net] = max(tops.get(net, target), target)
    return {net: y + cap for net, y in tops.items()}


def join_in_channels(
    top, boxes, bands, foreign=(), anchors=None, ceiling=None, rectangle=_rectangle
) -> dict:
    """Join the logic's nets on metal4 lanes inside the block's own channels.

    The replacement for `phase_gen_route.join_on_lanes` on this block, and
    the module's own note above says what made it necessary. The geometry
    is that function's unchanged -- the riser width, the via3 cap that is a
    *corner* enclosure rather than a plain one, and the hop filled to the
    pad's full height so pad, hop and riser are one polygon instead of
    three with slivers between them. What changes is where the lane is, and
    therefore how far a riser has to climb: `seat_options` has the
    measurement, and `plan_lanes` says why the channel cannot be chosen one
    net at a time.

    `anchors` names the nets the ladder has already put metal3 through the
    channels for -- the twenty-one gate nets of the seam -- as
    `{net: (x, y0, y1)}`; `gate_anchors` says what that buys and what the
    alternative cost.

    Returns `{(net, channel): (lane_y, landings, x_low, x_high)}`, one entry
    per lane rather than per net, because a net spread over distant bands
    gets a lane in each of two channels and a stitch between them.
    """
    anchors = dict(anchors or {})
    assigned, spans = plan_lanes(boxes, bands, anchors, ceiling)
    tracks = pack_channels(spans, bands, ceiling)
    windows = stitch_windows(boxes, assigned, spans, anchors)
    stitches = assign_stitch_columns(windows, bands, boxes, foreign, ceiling)
    lanes = assign_lanes(boxes, bands, assigned, tracks, ceiling)

    half = wire.RISER_WIDTH / 2
    cap = sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL3_ENCLOSURE_CORNER
    v3 = sky130.VIA3_SIDE / 2
    l_half = wire.BUS_WIDTH / 2
    rails = channels(bands, ceiling)

    # Every lane the ladder riser is supposed to meet must sit inside that
    # riser's span, or the via3 would land on nothing. Checked rather than
    # assumed: `assign_lanes` is free to put a lane on any track its channel
    # holds, and only the riser's own extent says whether it reaches. A lane
    # in a channel *past* the riser's is not its to meet -- `stitch_windows`
    # has drawn a bar up to it -- so it is skipped here and asserted below.
    seams = {}
    for key, target in sorted(lanes.items()):
        net = key[0]
        if net not in anchors:
            continue
        x, low, high, covered = anchors[net]
        if key[1] > covered:
            continue
        if not low + cap <= target <= high - cap:
            raise SystemExit(
                f"{net}'s lane in channel {key[1]} is at y {target:.3f}, outside the "
                f"{low:.3f}..{high:.3f} its ladder riser spans: a via3 there would "
                "land on no metal3 at all"
            )
        seams[key] = x

    drawn_bars = []
    for (net, low, high), x in sorted(stitches.items()):
        y0 = lanes[(net, low)] - cap
        y1 = lanes[(net, high)] + cap
        drawn_bars.append((net, x - half, x + half, y0, y1))
    columns = assign_riser_columns(boxes, assigned, lanes, list(boxes) + list(foreign) + drawn_bars)

    # The seam's via3 is drawn from `seams` above, on the riser the ladder
    # already put through that channel. The landing is `wire.landing`'s
    # symmetric pad, which is what `via3.5`'s two adjacent edges want -- so
    # this adds a via and a widening and no wire.

    bars = list(drawn_bars)
    for index, x in sorted(columns.items()):
        net, x0, x1, y0, y1 = boxes[index]
        bars.append((net, *_riser(x, (x0, x1, y0, y1), lanes[(net, assigned[index])], half, cap)))
    # Recorded on the function, so the count is something the build can
    # print rather than a gate that is only visible when it fires. A short
    # is not a DRC error and no deck will ever say this number, so the one
    # place it can be read is here.
    # **Foreign shapes keep the net `foreign_metal3` gave them.** They used
    # to be relabelled `None` here, and that made this verdict disagree with
    # the picker it exists to second-guess: `assign_riser_columns` is handed
    # the same list and `sheet._clear` lets a riser overlap its OWN net, so
    # a lane landing its via3 on its anchor -- which is how the seam
    # connects at all -- came back as "gate_p9 against None", two different
    # nets overlapping. A short that is a short by relabelling and not by
    # geometry. Only the anchors carry a net, so for every other foreign
    # shape this changes nothing, and a same-net pair cannot be a short by
    # definition, so nothing real is let through: the mutation that bridges
    # two different nets still fails.
    checked = bars + list(foreign)
    gap_for_message = sky130.METAL3_SPACING
    bad = shorts_between(checked)
    join_in_channels.checked = (len(checked), len(bad))
    if bad:
        # Enough to act on. The first version named the two nets and their
        # left edges, which says a conflict exists and nothing about where
        # to put either shape instead -- and `None` for a foreign shape says
        # less still, since "foreign" covers the ring spines, the logic's
        # pads and the ladder's own bars. Both full extents, the overlap in
        # each axis, and whether they touch: a short and a spacing error
        # want different fixes, and only one of them is a DRC error.
        lines = []
        for net_a, net_b, a, b in bad[:5]:
            over_x = min(a[1], b[1]) - max(a[0], b[0])
            over_y = min(a[3], b[3]) - max(a[2], b[2])
            lines.append(
                f"  {net_a or '<foreign>'} ({a[0]:.3f}..{a[1]:.3f}, "
                f"{a[2]:.3f}..{a[3]:.3f}) against {net_b or '<foreign>'} "
                f"({b[0]:.3f}..{b[1]:.3f}, {b[2]:.3f}..{b[3]:.3f}): "
                f"{'overlapping' if over_x > 0 and over_y > 0 else 'clear by'} "
                f"x {over_x:+.3f} y {over_y:+.3f} against {gap_for_message:.3f}"
            )
        more = "" if len(bad) <= 5 else f"\n  ... and {len(bad) - 5} more"
        raise SystemExit(
            f"{len(bad)} metal3 pairs of different nets are neither apart nor "
            f"clear:\n" + "\n".join(lines) + more
        )

    reached: dict[tuple, list] = {}
    for _net, x0, x1, y0, y1 in drawn_bars:
        rectangle(top, (x0, y0), (x1, y1), sky130.METAL3_GDS)
    for (net, low, high), x in sorted(stitches.items()):
        reached.setdefault((net, low), []).append(x)
        reached.setdefault((net, high), []).append(x)
    for key, x in sorted(seams.items()):
        wire.landing(
            top,
            x,
            lanes[key],
            sky130.VIA3_SIDE,
            sky130.VIA3_METAL3_ENCLOSURE_CORNER,
            sky130.VIA3_METAL3_ENCLOSURE,
            sky130.METAL3_GDS,
            rectangle,
        )
        reached.setdefault(key, []).append(x)
    for index, x in sorted(columns.items()):
        net, x0, x1, y0, y1 = boxes[index]
        bar = _riser(x, (x0, x1, y0, y1), lanes[(net, assigned[index])], half, cap)
        rectangle(top, (bar[0], bar[2]), (bar[1], bar[3]), sky130.METAL3_GDS)
        rectangle(top, (min(x - half, x0), y0), (max(x + half, x1), y1), sky130.METAL3_GDS)
        reached.setdefault((net, assigned[index]), []).append(x)

    # **The via3 are drawn per lane and not per shape, because two shapes of
    # one net on one lane can be one shape.** A stitch and a riser of the
    # same net landed 0.365 um apart in channel 3, which `_clear` allows and
    # should -- closer than a riser is wide, they merge into one polygon --
    # and their two via3 were then 0.165 um apart against `via3.2`'s 0.2.
    # `one_via_each` is `input_switch_route`'s answer to exactly this on the
    # ladder, reused: one merged shape needs one via. What makes it safe to
    # reuse rather than merely convenient is the gap it thins at,
    # `VIA3_APART` = 0.400 um, against what `_clear` permits two same-net
    # shapes to be -- overlapping, under 0.380, or a full 0.680 clear, with
    # nothing in between. So every pair it drops is a pair that merged, and
    # no via it drops was anything's only connection.
    for key, xs in sorted(reached.items()):
        target = lanes[key]
        for x in wire.one_via_each(xs):
            rectangle(top, (x - v3, target - v3), (x + v3, target + v3), sky130.VIA3_GDS)

    drawn = {}
    for key, xs in sorted(reached.items()):
        target = lanes[key]
        lo, hi = wire.grown_span(min(xs) - l_half, max(xs) + l_half)
        rectangle(top, (lo, target - l_half), (hi, target + l_half), sky130.METAL4_GDS)
        drawn[key] = (target, len(xs), lo, hi)

    # Drawn, then verified, for the reason `join_on_lanes` gives: the span
    # that was coloured is the pads' and the span that got drawn is the
    # risers', and a riser takes the nearest clear column, which can sit
    # outside its own pads. Two lanes sharing a track in one channel can
    # therefore finish closer than the process allows, and the colouring
    # cannot know it.
    for first, second in itertools.combinations(sorted(drawn), 2):
        if abs(drawn[first][0] - drawn[second][0]) > 1e-9:
            continue
        low, high = sorted((drawn[first], drawn[second]), key=lambda row: row[2])
        gap = high[2] - low[3]
        if gap < sky130.METAL4_SPACING - 1e-9:
            raise SystemExit(
                f"{first} and {second} share the lane at y {drawn[first][0]:.3f} and "
                f"their metal4 leaves {gap:.4f} um between them, under "
                f"METAL4_SPACING {sky130.METAL4_SPACING:.4f}: the colouring used pad "
                "spans and the risers reached wider"
            )
    # Every riser crosses no whole band, by construction rather than by
    # luck: `seat_options` only ever hands a pad a gap beside its own band.
    # Asserted because it is the property the whole scheme rests on, and a
    # future change to the seating that quietly reintroduced a long riser would
    # show up here and nowhere else until the column search failed.
    for index, channel in assigned.items():
        band = band_of((boxes[index][3] + boxes[index][4]) / 2, bands)
        if bands_crossed(band, channel) != 0:
            raise SystemExit(
                f"{boxes[index][0]}'s pad in band {band} was given channel "
                f"{channel}, which is {bands_crossed(band, channel)} whole bands "
                "away; every pad is supposed to take a gap beside its own band"
            )
    # And every anchored net was actually met. The seam is the one place a
    # break would be invisible: each half is drawn, each half is clean, and
    # the only thing that says they are one net is a via3 the ladder's
    # riser was supposed to have under it.
    met = {key[0] for key in seams}
    if met != set(anchors):
        raise SystemExit(
            f"{len(set(anchors) - met)} ladder gate nets got no via3 on their own "
            f"riser, so the seam is open on them: {sorted(set(anchors) - met)[:4]}"
        )
    assert len(rails) == len(bands) - (0 if ceiling else 1)
    return drawn
