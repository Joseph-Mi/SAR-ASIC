"""Wiring for the input switches, net by net, each checked by extraction.

The block arrives here as 44 four-terminal devices -- `device_strap` put
every segment's fingers in parallel and the PDK's own `conn_gates` joined
their gates -- and leaves as the 16 nets `input_switches.sch` declares.
What makes that tractable is a fact about the packing rather than about
the router: a row holds one flavour at one finger width, so **every
segment in a row presents its rails at the same two heights**. Anything
joining a row is therefore a horizontal run at a known y, and only
crossing between rows needs a layer of its own.

The layer budget, and it is tight because two layers are already spoken
for. metal1 is the gencell's diffusion bars, its gate straps and the
guard rings; metal2 is the strap rails. So metal3 carries what crosses
rows and metal4 the buses that gather it, and metal5 is the platform's own
power grid and forbidden to this project.

`vs` is the exception and needs neither. Every source rail in a row sits
at one height and they are all the same net, so one metal2 bar joins the
row; the rows are then joined by one metal2 spine clear of the devices.
Same layer throughout, no via anywhere, because a short between two
pieces of one net is not a short.
"""

from __future__ import annotations

import math

import rings
import sky130
from array_bottom import rectangle as _rectangle

#: A metal2 run wide enough to be drawn, and to take a via2 later.
BAR_WIDTH = max(
    sky130.METAL2_WIDTH_MIN, sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL2_ENCLOSURE_ADJACENT
)

#: How far clear of the leftmost drawn shape the `vs` spine runs. The
#: spine is metal2 and so is every rail it must not touch, so this is a
#: real spacing and not a drawing preference.
SPINE_CLEARANCE = sky130.METAL2_SPACING + BAR_WIDTH


def landing(top, x, y, side, adjacent, plain, spec, rectangle) -> None:
    """A via landing: the adjacent figure on **all four** edges.

    `plain` is taken and not used, which is deliberate -- it is what the
    rule allows on the edges the adjacent figure does not have to cover,
    and the point here is that working out which edges those are is not
    worth the micrometre it saves.

    Three readings of `via2.4a` were tried against the deck. A pad sized
    to `side + adjacent + plain` and centred fails, because that is the
    smaller figure on every edge. Drawn asymmetrically -- the larger
    figure on one horizontal and one vertical edge, which is how
    `tech/sky130.py` words it and how `via1_landing` is built -- it still
    fails, on four 0.045 um corner slivers at the single-finger devices,
    because Magic codes this one as `surround ... directional` and means
    something narrower than the wording. The symmetric pad satisfies all
    three and costs 0.045 um a side on 44 vias.

    Worth the three attempts rather than the shortcut: the shortcut is to
    grow the pad until the deck stops complaining, which is this, but
    without knowing that the cheaper pad was tried and why it failed.
    """
    del plain
    half = side / 2 + adjacent
    rectangle(top, (x - half, y - half), (x + half, y + half), spec)


def rows_of(placed) -> dict:
    """Which segments sit in which row, in placement order."""
    rows: dict[str, list[str]] = {}
    for name, (row, _x) in placed.items():
        rows.setdefault(row, []).append(name)
    return rows


def rail_span(strapped, names, rail: str) -> tuple[float, float, float]:
    """The x range and the single y of one rail across a set of segments.

    Refuses a row whose segments disagree about the height, because that
    is the assumption the whole scheme rests on and it is cheap to check:
    a row of mixed finger widths would put two rails at two heights and a
    bar drawn at one of them would quietly miss the other.
    """
    rails = [strapped[name][rail] for name in names if strapped.get(name)]
    if not rails:
        raise ValueError(f"no {rail} rail among {sorted(names)}")
    heights = {round(r["y"], 6) for r in rails}
    if len(heights) != 1:
        raise ValueError(
            f"the {rail} rails of {sorted(names)} sit at {sorted(heights)}: "
            "a row must present one height or a bar cannot join it"
        )
    return (
        min(r["x"][0] for r in rails),
        max(r["x"][1] for r in rails),
        rails[0]["y"],
    )


def tie_sources(top, placed, strapped, left: float, rectangle=_rectangle) -> dict:
    """Join every segment's source rail into one net.

    One metal2 bar along each row, extended left to a common spine, and
    one metal2 spine joining the rows. The spine is clear of every device
    and every drain rail, so the only metal2 it meets is the bars it is
    there to meet.
    """
    spine_x = left - SPINE_CLEARANCE
    half = BAR_WIDTH / 2
    bars = {}
    for row, names in sorted(rows_of(placed).items()):
        lo, hi, y = rail_span(strapped, names, "source")
        rectangle(top, (spine_x - half, y - half), (hi, y + half), sky130.METAL2_GDS)
        bars[row] = (spine_x, hi, y)
    ys = [y for _, _, y in bars.values()]
    rectangle(
        top,
        (spine_x - half, min(ys) - half),
        (spine_x + half, max(ys) + half),
        sky130.METAL2_GDS,
    )
    return {"spine_x": spine_x, "rows": bars}


def branch_of(name: str) -> str:
    """Which net of the array a segment's drain belongs to.

    `in9_3` and `inp9_3` are both branch 9, because the pair shares a
    bottom plate -- that is what makes it a transmission gate -- so the
    nfet and pfet halves land on one net and the router must not give
    them two. `ind` and `inpd` are the terminating unit, net `bd`.

    Returns the name the **netlist** uses -- `b9`, `bd` -- and not the
    bare index, so the ports can be labelled from the netlist's own order
    without this module and the sheet keeping two spellings of one net
    between them. The sheet is what the benches are measured against, so
    it is the one that names things.
    """
    base = name.partition("_")[0]
    digits = "".join(c for c in base if c.isdigit())
    return f"b{digits}" if digits else "bd"


#: A metal3 riser, and a metal4 bus: both sized by the via that lands on
#: them rather than by the layer's own minimum, because that is the
#: larger of the two on both layers.
RISER_WIDTH = max(
    sky130.METAL3_WIDTH_MIN, sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL3_ENCLOSURE_ADJACENT
)
#: How far a riser reaches from its column, which is **not** half its
#: width: the via3 landing is drawn asymmetrically to satisfy the
#: "2 adjacent edges" rule, so it reaches 0.190 where the riser reaches
#: 0.185. Taking the riser's own width gave a pitch 0.005 short and the
#: deck reported it.
RISER_REACH = max(RISER_WIDTH / 2, sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL3_ENCLOSURE_CORNER)
RISER_PITCH = 2 * RISER_REACH + sky130.METAL3_SPACING
BUS_WIDTH = max(sky130.METAL4_WIDTH_MIN, sky130.VIA3_SIDE + 2 * sky130.VIA3_METAL4_ENCLOSURE)
BUS_PITCH = BUS_WIDTH + sky130.METAL4_SPACING


def _clears(candidate: float, x: float, owner: str, net: str, pitch: float) -> bool:
    """May a riser for `net` sit at `candidate` with one for `owner` at `x`?

    Three cases and not two. A full pitch apart is clear for any pair. Closer
    than one riser is wide is clear only for one net, because the two shapes
    merge into one polygon of that net -- and merging is the whole reason a
    branch of eight segments on point rails is drawable. Anything between is
    refused: two polygons of one net too close together still breaks
    `met3.2`, which does not read net names.
    """
    apart = abs(candidate - x)
    if apart >= pitch - 1e-9:
        return True
    return owner == net and apart <= RISER_WIDTH - 1e-9


def assign_columns(spans, pitch: float = RISER_PITCH, reserved=()) -> dict:
    """Give everything that climbs to a lane a metal3 column of its own.

    `spans` is `{key: (lo, hi, net)}`: where that riser may sit and what
    it carries. One function for the drains and the gates together,
    because they compete for the same layer and resolving them
    separately is how the first version failed -- the gates were placed
    first at a fixed x and a drain riser with **no** alternative then had
    nowhere to go.

    Every riser climbs to a lane above the block, so any two share the
    whole height above the higher one and cannot share an x unless they
    are the same net. Two risers of one net may sit in one column
    exactly, which is what makes a branch of eight segments ask for one
    column rather than eight; two *different* columns of one net are two
    shapes and `met3.2` does not care that they carry the same signal.

    **And a net's own risers have a forbidden band between those two
    cases, which this allowed for three blocks and the DAC's ladder was
    the first to land in.** Crowding is legal because crowded risers
    *merge* -- branch 0's two point rails sit 0.185 um apart, closer than
    one riser is wide, so they are one polygon. That argument holds only
    while they overlap. At a separation of `RISER_WIDTH` or more they are
    two polygons, and until `RISER_WIDTH + METAL3_SPACING` they are two
    polygons too close together: 0.370 to 0.670 um is neither merged nor
    spaced. The DAC ladder drew a pair at 0.580 and `met3.2` reported the
    0.205 um between them. So a same-net candidate must either overlap or
    stand a full pitch off, and the band between is refused like any
    other conflict.

    Least freedom first, and that ordering is load-bearing: a
    single-finger device's rail is a point, so it has one column and no
    second choice, and a wide rail that takes it first fails the
    assignment on a segment that never had an alternative.

    Raises rather than overlapping, because a riser dropped on another's
    column is a short that every DRC deck calls clean.

    **`reserved` is metal3 that is already somewhere else's, as
    `[(x, net)]`, and the DAC's ladder is what needed it.** That block's
    risers climb past four rows of logic whose own metal3 pads are at a
    fixed x -- the pad is the device's, so it has no freedom and the riser
    has all of it. Resolved without them, 60 of the ladder's risers landed
    *on* a logic pad and 50 more came closer than `met3.2` allows, and the
    60 are shorts that no deck reports. A pad centre is the right thing to
    seed `taken` with rather than its box, because the pitch is exactly
    what clears one: half a pad plus half a riser plus the spacing is
    0.670 um against a 0.680 um pitch. A reserved column carries its own
    net, so a riser of that net may still merge with it -- which is the
    seam the DAC's gate nets are joined by.
    """
    taken: list[tuple[float, str]] = [(float(x), net) for x, net in reserved]
    columns = {}
    for key in sorted(spans, key=lambda k: (spans[k][1] - spans[k][0], spans[k][0], str(k))):
        lo, hi, net = spans[key]
        shared = [x for x, owner in taken if owner == net and lo <= x <= hi]
        if shared:
            columns[key] = shared[0]
            continue
        for candidate in _candidates(lo, hi, pitch):
            if all(_clears(candidate, x, owner, net, pitch) for x, owner in taken):
                columns[key] = candidate
                taken.append((candidate, net))
                break
        else:
            raise ValueError(
                f"{key} has no free metal3 column in {lo:.2f}..{hi:.2f}: "
                f"{len(taken)} are taken ({len(reserved)} of them reserved by "
                f"metal3 that is already drawn) and they need {pitch:.2f} um apart"
            )
    return columns


#: How far apart two via3 of one net must sit to stay two shapes.
#: `via3.1` is an **exact size** rule -- 0.2 um square and nothing else
#: -- so two landings that touch merge into one 0.38 um shape and the
#: BEOL deck calls it a wrong-sized via. Magic did not.
VIA3_APART = sky130.VIA3_SIDE + sky130.VIA3_SPACING


def one_via_each(columns) -> list:
    """Thin a net's columns to those that can carry a via of their own.

    Same-net risers are allowed to crowd, because branch 0's two
    single-finger devices have point rails 0.185 um apart and no choice.
    Crowded risers *merge*, which is what makes that legal on metal3 --
    and their vias would merge too, which is not legal on via3 at all.
    One merged shape needs one via, so the extra columns give theirs up.
    """
    kept = []
    for x in sorted(columns):
        if not kept or x - kept[-1] >= VIA3_APART - 1e-9:
            kept.append(x)
    return kept


def bridges(columns, spans, pitch: float = RISER_PITCH) -> list:
    """Same-net column pairs that are too close to stand apart.

    Two risers of one net closer than a pitch are legal only if they are
    one shape, so the drawer joins them at the lane and they merge. That
    is why `assign_columns` lets a net crowd itself: branch 0's two
    single-finger devices have **no** freedom at all -- each rail is a
    point -- and they land 0.185 um apart, which is neither a pitch nor a
    choice.

    Nothing of another net can lie between such a pair, because the
    assignment kept every other column a full pitch from both, so the
    bridge cannot cross a net it does not belong to.
    """
    out = []
    for net in {net for _, _, net in spans.values()}:
        xs = sorted({columns[key] for key in spans if spans[key][2] == net})
        for lower, upper in zip(xs, xs[1:], strict=False):
            if upper - lower < pitch - 1e-9:
                out.append((net, lower, upper))
    return out


def drain_spans(placed, strapped, nets) -> dict:
    """Where each segment's riser may sit: inside its own drain rail."""
    return {
        name: (strapped[name]["drain"]["x"][0], strapped[name]["drain"]["x"][1], nets[name])
        for name in placed
    }


#: How far a gate riser may move inside its reserved channel, and how
#: wide the channel therefore has to be.
#:
#: One pitch was not enough, and the way it failed is the argument for
#: the number. The terminating branch puts a single-finger device near
#: the end of a row, with **no** freedom -- its rail is a point -- and
#: the pfet row's sits 0.13 um from the nfet row's gate channel. With one
#: pitch of room the gate had nowhere left; with three it steps past both
#: neighbours. The block has 225 um of unused strip width and this costs
#: two of them.
GATE_FREEDOM = 3 * RISER_PITCH

#: What the ring must leave clear past a row's last segment: the landing
#: itself, clear of the last rail and of the ring, plus the room above.
GATE_CHANNEL = (
    sky130.VIA2_SIDE
    + 2 * sky130.VIA2_METAL2_ENCLOSURE_ADJACENT
    + 2 * sky130.METAL2_SPACING
    + GATE_FREEDOM
)


def gate_spans(placed, ringed) -> dict:
    """Where each row's gate riser may sit: inside its reserved channel."""
    return {
        ("gate", row): (
            ringed[row]["gate_x"] - GATE_FREEDOM / 2,
            ringed[row]["gate_x"] + GATE_FREEDOM / 2,
            GATE_NETS[row[0]],
        )
        for row in sorted(rows_of(placed))
    }


def _candidates(lo: float, hi: float, pitch: float):
    """Columns to try inside a rail, from its middle outward.

    Outward from the middle so a wide rail gives up its edges last: the
    edges are where a neighbouring branch's narrow rail has no choice,
    and a narrow rail that finds nothing free is a failure rather than a
    longer wire.

    The last offer is the window's own edge, and it has to be made
    explicitly: the walk advances half a pitch at a time, so a window
    narrower than a pitch would otherwise be tried at its middle alone and
    refused while part of it was free.
    """
    middle = (lo + hi) / 2
    step = pitch / 2
    reach = max(0.0, (hi - lo) / 2)
    offsets, offset = [], 0.0
    while offset <= reach + 1e-9:
        offsets.append(offset)
        offset += step
    # The walk steps by half a pitch, so a window **narrower than one pitch**
    # is represented by its middle and nothing else -- its own edges are never
    # reached. That failed the DAC ladder's `gate_n9`, whose 0.600 um window
    # sits 0.635 um from a point riser: the middle is 0.045 short of the pitch
    # and the free quarter of the window to its left was never offered. The
    # edge is added when the walk falls short of it, which changes nothing for
    # a window a pitch or more wide.
    if reach > 1e-9 and offsets[-1] < reach - 1e-9:
        offsets.append(reach)
    for offset in offsets:
        yield middle + offset
        if offset:
            yield middle - offset


#: The smallest metal2 a via2 may sit in, and the smallest metal3.
#:
#: Both read the same way as the via1 stack in `device_strap`: the
#: "2 adjacent edges" rules want the larger figure on one horizontal and
#: one vertical edge and the smaller elsewhere, so a landing is
#: `side + adjacent + plain` across. The metal2 figure, 0.325, is wider
#: than the strap rail's own 0.320, so a via2 on a rail needs the rail
#: widened where it lands -- by five thousandths, which is exactly the
#: kind of miss that passes a reading of the rule and fails a deck.
VIA2_LANDING = (
    sky130.VIA2_SIDE + sky130.VIA2_METAL2_ENCLOSURE_ADJACENT + sky130.VIA2_METAL2_ENCLOSURE
)
VIA3_LANDING = sky130.VIA3_SIDE + sky130.VIA3_METAL3_ENCLOSURE_CORNER + sky130.VIA3_METAL3_ENCLOSURE


def bus_heights(nets, top: float, clearance: float) -> dict:
    """One metal4 lane per net, stacked above the block.

    Above rather than through it: a lane crossing the rows would have to
    dodge every riser that is not its own, and there is no height between
    two rows to dodge into. Stacked above, a riser passes *under* every
    lane but its own on a different layer, so a crossing costs nothing
    and the only connection is the via3 that is drawn on purpose.
    """
    base = top + clearance + BUS_WIDTH / 2
    return {net: base + index * BUS_PITCH for index, net in enumerate(sorted(nets))}


#: The shortest a metal4 lane may be drawn, in micrometres.
#:
#: A lane with one riser is a 0.33 um square, which is 0.109 um2 against
#: `met4.4a`'s 0.240 -- a minimum *area*, so a short lane fails a rule that a
#: long one never meets. Snapped **up** to the grid, because this is a ratio
#: and lands between grid points: 0.240 / 0.330 is 0.72727..., and twelve
#: short lanes drawn to it were twelve `m4_OFFGRID` shapes that only the FEOL
#: deck saw. Up and not to-nearest, since rounding down would leave the lane
#: under the area it is being grown to meet.
LANE_LEAST = math.ceil(sky130.METAL4_MIN_AREA / BUS_WIDTH / sky130.LAYOUT_GRID) * sky130.LAYOUT_GRID


def grown_span(lo, hi) -> tuple:
    """`lo`..`hi` widened to `LANE_LEAST` if it is shorter, on the grid.

    Grown about its own middle so it stays over the risers that need it,
    and then snapped, which is the half of this that was missing. `LANE_LEAST`
    is a whole number of grid steps, so the *width* was always on the grid
    and the *edges* were not: a lane whose risers are an odd number of steps
    apart has a half-step middle, and the one at 10.932..11.662 was four more
    `m4_OFFGRID` edges -- the same rounding, one axis over, found by the same
    deck and by no other. Snapping the left edge and adding the width puts
    both on it.

    One definition, because the first fix landed in one of the two callers
    and this repository has recorded that failure shape more than once.
    """
    if hi - lo >= LANE_LEAST:
        return lo, hi
    lo = round((lo + hi - LANE_LEAST) / 2 / sky130.LAYOUT_GRID) * sky130.LAYOUT_GRID
    return lo, lo + LANE_LEAST


def route_drains(top, placed, strapped, nets, columns, lanes, rectangle=_rectangle) -> dict:
    """Climb every drain rail to its net's lane, and draw the lanes.

    metal2 rail -> via2 -> metal3 riser -> via3 -> metal4 lane, which is
    the shortest stack that can cross rows at all given metal1 and metal2
    are already spoken for by the gencell and the straps.

    **The riser is written from the rail outward rather than always
    upward**, because a lane need not be above the block: the DAC's ladder
    puts its branch and bulk lanes in the gaps *between* its own rows
    (`dac_switch_route.ladder_lanes`), so a rail two rows above its net's
    lane climbs downward. Identical geometry while the lane is above --
    `sorted` of one pair -- so the input switches draw exactly what they
    drew before.
    """
    # Only the nets that have a drain here: `lanes` also carries the
    # phase lines, which arrive from the gates and not from a rail.
    drawn = {net: [] for net in set(nets.values())}
    half_r, half_b = RISER_WIDTH / 2, BUS_WIDTH / 2
    v2, v3 = sky130.VIA2_SIDE / 2, sky130.VIA3_SIDE / 2
    for name in sorted(placed):
        net = nets[name]
        x = columns[name]
        rail_y = strapped[name]["drain"]["y"]
        lane_y = lanes[net]
        landing(
            top,
            x,
            rail_y,
            sky130.VIA2_SIDE,
            sky130.VIA2_METAL2_ENCLOSURE_ADJACENT,
            sky130.VIA2_METAL2_ENCLOSURE,
            sky130.METAL2_GDS,
            rectangle,
        )
        rectangle(top, (x - v2, rail_y - v2), (x + v2, rail_y + v2), sky130.VIA2_GDS)
        low, high = sorted((rail_y, lane_y))
        rectangle(top, (x - half_r, low - half_r), (x + half_r, high + half_r), sky130.METAL3_GDS)
        drawn[net].append(x)
    # The climb to the lane is per *column* and not per segment, because
    # two crowded same-net risers are one metal3 shape and one shape
    # takes one via.
    for net, xs in drawn.items():
        lane_y = lanes[net]
        for x in one_via_each(xs):
            landing(
                top,
                x,
                lane_y,
                sky130.VIA3_SIDE,
                sky130.VIA3_METAL3_ENCLOSURE_CORNER,
                sky130.VIA3_METAL3_ENCLOSURE,
                sky130.METAL3_GDS,
                rectangle,
            )
            rectangle(top, (x - v3, lane_y - v3), (x + v3, lane_y + v3), sky130.VIA3_GDS)
    for net, xs in drawn.items():
        lane_y = lanes[net]
        lo, hi = grown_span(min(xs) - half_b, max(xs) + half_b)
        rectangle(top, (lo, lane_y - half_b), (hi, lane_y + half_b), sky130.METAL4_GDS)
    return {net: sorted(xs) for net, xs in drawn.items()}


#: Which phase line opens each flavour's switches. The nfet passes the
#: bottom of the input range and the pfet the top, and they are driven by
#: complements, so a row's flavour decides its gate net outright.
GATE_NETS = {"n": "phi_bot", "p": "phi_bot_n"}


def tie_gates(top, placed, centres, sizes, library, columns, lanes, rectangle=_rectangle):
    """Join every gate in a row, and take each row to its phase line.

    Along the row on metal1, because that is the layer the generator
    already strapped each cell's gates on, so a bar at the strap's own
    height merges with all of them and no via is needed to collect a row.
    Out of the row in the reserved channel, because the strap rail covers
    the gate strap for the cell's whole width and a via1 under it would
    tie the gate to the drain or the source.
    """
    import device_strap

    half1 = sky130.via1_landing() / 2
    v1 = sky130.VIA1_SIDE / 2
    v2, v3 = sky130.VIA2_SIDE / 2, sky130.VIA3_SIDE / 2
    half_r, half_b = RISER_WIDTH / 2, BUS_WIDTH / 2
    drawn = {}
    for row, names in sorted(rows_of(placed).items()):
        offsets = {device_strap.gate_strap_offset(library.cells[sizes[name][2]]) for name in names}
        if len(offsets) != 1:
            raise ValueError(f"row {row} presents its gates at {sorted(offsets)}")
        y = centres[names[0]][1] + offsets.pop()
        if len({round(centres[name][1], 6) for name in names}) != 1:
            raise ValueError(f"row {row} is not at one height, so one bar cannot join it")
        gate_x, net = columns[("gate", row)], GATE_NETS[row[0]]
        x0 = min(centres[name][0] - sizes[name][0] / 2 for name in names)
        bar = sky130.METAL1_WIDTH_MIN / 2
        rectangle(top, (x0, y - bar), (gate_x + half1, y + bar), sky130.METAL1_GDS)
        # The same symmetric landing as the vias above it.
        # `via1_landing` is `side + plain + adjacent` drawn square, which
        # is 0.070 a side -- enough where it merges with a bar microns
        # tall, as the strap uses it, and not enough for a pad of its own
        # on a 0.14 um gate line. 96 errors under `via.5a`.
        landing(
            top,
            gate_x,
            y,
            sky130.VIA1_SIDE,
            sky130.VIA1_METAL1_ENCLOSURE_ADJACENT,
            sky130.VIA1_METAL1_ENCLOSURE,
            sky130.METAL1_GDS,
            rectangle,
        )
        rectangle(top, (gate_x - v1, y - v1), (gate_x + v1, y + v1), sky130.VIA1_GDS)
        landing(
            top,
            gate_x,
            y,
            sky130.VIA2_SIDE,
            sky130.VIA2_METAL2_ENCLOSURE_ADJACENT,
            sky130.VIA2_METAL2_ENCLOSURE,
            sky130.METAL2_GDS,
            rectangle,
        )
        rectangle(top, (gate_x - v2, y - v2), (gate_x + v2, y + v2), sky130.VIA2_GDS)
        lane_y = lanes[net]
        rectangle(
            top,
            (gate_x - half_r, y - half_r),
            (gate_x + half_r, lane_y + half_r),
            sky130.METAL3_GDS,
        )
        landing(
            top,
            gate_x,
            lane_y,
            sky130.VIA3_SIDE,
            sky130.VIA3_METAL3_ENCLOSURE_CORNER,
            sky130.VIA3_METAL3_ENCLOSURE,
            sky130.METAL3_GDS,
            rectangle,
        )
        rectangle(top, (gate_x - v3, lane_y - v3), (gate_x + v3, lane_y + v3), sky130.VIA3_GDS)
        drawn.setdefault(net, []).append(gate_x)
    for net, xs in drawn.items():
        lane_y = lanes[net]
        # Through `grown_span`, because a net with ONE riser in this channel
        # draws a bus-wide square -- 0.330 on a side, 0.1089 um2 against
        # `met4.4a`'s 0.240 -- and `grown_span` is the one place that knows
        # it. That function's own docstring says "one definition, because
        # the first fix landed in one of the two callers"; there are four
        # callers now and this was the second to miss it. It stayed hidden
        # because every net here had two or more risers until the DAC's
        # pfet rows were packed closer and a channel came down to two
        # tracks, which is the shape of a latent rule violation: not wrong
        # until the geometry that triggers it exists.
        lo, hi = grown_span(min(xs) - half_b, max(xs) + half_b)
        rectangle(top, (lo, lane_y - half_b), (hi, lane_y + half_b), sky130.METAL4_GDS)
    return drawn


#: Which rail each flavour's ring ties to. The nfet's body is the
#: substrate and the pfet's is its own n-well, and the ring *is* the tie
#: -- `input_switch_guard` draws it for `LU.2` and `nwell.4`, not for
#: shielding -- so this is the netlist's own bulk connection and not a
#: convenience.
BULK_NETS = {"n": "vss", "p": "vdd"}

#: How far a ring's riser may move along its segment. The ring is 0.66 um
#: wide and the riser 0.37, so a tenth either way stays well inside it.
BULK_FREEDOM = 0.1


def ring_stacks(placed, ringed) -> list:
    """The rows of each flavour, bottom first: rings that are one net."""
    stacks: dict[str, list[str]] = {}
    for row in rows_of(placed):
        stacks.setdefault(row[0], []).append(row)
    return [sorted(s, key=lambda r: ringed[r]["centre"][0][1]) for s in stacks.values()]


def bulk_spans(placed, ringed, stacked: bool = False) -> dict:
    """Where each ring's riser may sit: on its own right-hand segment.

    With `stacked`, one riser a flavour, on its topmost ring. The rings of one
    flavour are one net, so `tie_bulk` joins them on metal1 in the gap between
    rows, which costs no metal3 column. One riser a ring does cost one, and an
    nfet and a pfet row ending at nearly the same x then ask for two columns
    0.035 um apart on different nets -- which no assignment order can satisfy.

    The right-hand side because the left is where the `vs` spine runs, and
    a metal2 landing there would sit a tenth of a micrometre from it --
    which is a short between the source of every switch and the body of
    half of them.
    """
    spans = {}
    if stacked:
        rows = [stack[-1] for stack in ring_stacks(placed, ringed)]
    else:
        rows = sorted(rows_of(placed))
    for row in rows:
        (_, _), (x1, _) = ringed[row]["centre"]
        spans[("bulk", row)] = (x1 - BULK_FREEDOM, x1 + BULK_FREEDOM, BULK_NETS[row[0]])
    return spans


def tie_bulk(top, placed, ringed, columns, lanes, rectangle=_rectangle, stacked=False):
    """Take each ring up to its rail.

    With `stacked`, ring to ring is a metal1 strap across the gap between rows, at the right
    side of whichever of the two is narrower, so it lands on both, and only the
    topmost ring of each flavour climbs. The climb
    is one tap on the ring's own metal1, then the same climb every other net
    makes. It is written from the ring outward for the reason
    `route_drains` gives: a lane in a channel can sit below the ring that
    feeds it.
    """
    strap = rings.PSUB.strap_width / 2
    for stack in ring_stacks(placed, ringed) if stacked else []:
        for lower, upper in zip(stack, stack[1:], strict=False):
            (_, _), (xa, ya) = ringed[lower]["centre"]
            (_, yb), (xb, _) = ringed[upper]["centre"]
            if ringed[lower]["centre"] == ringed[upper]["centre"]:
                continue
            x = min(xa, xb)
            rectangle(top, (x - strap, ya), (x + strap, yb), sky130.METAL1_GDS)
    v1, v2, v3 = sky130.VIA1_SIDE / 2, sky130.VIA2_SIDE / 2, sky130.VIA3_SIDE / 2
    half_r, half_b = RISER_WIDTH / 2, BUS_WIDTH / 2
    drawn = {}
    for _, row in sorted(bulk_spans(placed, ringed, stacked)):
        (_, y0), (_, y1) = ringed[row]["centre"]
        x = columns[("bulk", row)]
        y = (y0 + y1) / 2
        net = BULK_NETS[row[0]]
        landing(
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
        landing(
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
        lane_y = lanes[net]
        low, high = sorted((y, lane_y))
        rectangle(top, (x - half_r, low - half_r), (x + half_r, high + half_r), sky130.METAL3_GDS)
        landing(
            top,
            x,
            lane_y,
            sky130.VIA3_SIDE,
            sky130.VIA3_METAL3_ENCLOSURE_CORNER,
            sky130.VIA3_METAL3_ENCLOSURE,
            sky130.METAL3_GDS,
            rectangle,
        )
        rectangle(top, (x - v3, lane_y - v3), (x + v3, lane_y + v3), sky130.VIA3_GDS)
        drawn.setdefault(net, []).append(x)
    for net, xs in drawn.items():
        lane_y = lanes[net]
        # Through `grown_span`, because a net with ONE riser in this channel
        # draws a bus-wide square -- 0.330 on a side, 0.1089 um2 against
        # `met4.4a`'s 0.240 -- and `grown_span` is the one place that knows
        # it. That function's own docstring says "one definition, because
        # the first fix landed in one of the two callers"; there are four
        # callers now and this was the second to miss it. It stayed hidden
        # because every net here had two or more risers until the DAC's
        # pfet rows were packed closer and a channel came down to two
        # tracks, which is the shape of a latent rule violation: not wrong
        # until the geometry that triggers it exists.
        lo, hi = grown_span(min(xs) - half_b, max(xs) + half_b)
        rectangle(top, (lo, lane_y - half_b), (hi, lane_y + half_b), sky130.METAL4_GDS)
    return drawn


#: How big a port pin is drawn. Magic takes the label's *point* as the
#: port, but a pin shape with nothing under it is what the pincheck deck
#: catches -- the comparator shipped one hanging off the end of its own
#: metal and only that deck saw it -- so the pin is drawn inside the
#: conductor it names and never at its edge.
PIN_SIDE = sky130.METAL4_WIDTH_MIN


#: The square an inter-block router lands on a metal4 port: the smallest the
#: minimum-area rule allows, so it overhangs the lane under it.
PORT_LANDING = math.ceil(math.sqrt(sky130.METAL4_MIN_AREA) / sky130.LAYOUT_GRID) * (
    sky130.LAYOUT_GRID
)

#: How far a port's centre must sit, along the lanes, from the end of the lane
#: above or below it. The lanes are `METAL4_SPACING` apart, so a landing on one
#: has no room beside another and has to be somewhere the other is not.
PORT_CLEAR = PORT_LANDING / 2 + sky130.METAL4_SPACING


def fan_ports(spans, preferred, bounds) -> dict:
    """An x along its own lane for every port, clear of the lanes beside it.

    `spans` is `{net: (lo, hi)}` in lane order, bottom first, `preferred` the x
    each port would take if nothing were in its way and `bounds` the range a
    port's centre may take. A port off the end of its lane means the lane is
    to be extended to it, which then counts against its neighbours' ports.

    A search rather than a greedy pass, because an extension that frees one
    port can bury the next. It minimises the metal4 added, since every
    micrometre of it loads a net.
    """
    order = list(spans)
    tolerance = sky130.LAYOUT_GRID / 100
    half = BUS_WIDTH / 2

    def on_grid(x):
        return round(x / sky130.LAYOUT_GRID) * sky130.LAYOUT_GRID

    def reach(net, x):
        lo, hi = spans[net]
        return min(lo, x - half), max(hi, x + half)

    def clear(x, span):
        return x <= span[0] - PORT_CLEAR + tolerance or x >= span[1] + PORT_CLEAR - tolerance

    edges = [e for lo, hi in spans.values() for e in (lo - PORT_CLEAR, hi + PORT_CLEAR)]
    # The end of one lane is not enough once two have to step past it in turn.
    step = PORT_CLEAR + half
    shared = [on_grid(e + k * step) for e in edges for k in (-1, 0, 1)]
    options = {}
    for net in order:
        found = {on_grid(x) for x in [preferred[net], *shared]}
        lo, hi = spans[net]
        options[net] = sorted(
            (max(0.0, lo - x + half) + max(0.0, x + half - hi), abs(x - preferred[net]), x)
            for x in found
            if bounds[0] - tolerance <= x <= bounds[1] + tolerance
        )

    best: list = [math.inf, None]

    def search(index, chosen, spent):
        if spent >= best[0]:
            return
        if index == len(order):
            best[:] = [spent, dict(chosen)]
            return
        net = order[index]
        below = order[index - 1] if index else None
        above = order[index + 1] if index + 1 < len(order) else None
        for added, moved, x in options[net]:
            if below and not (
                clear(x, reach(below, chosen[below])) and clear(chosen[below], reach(net, x))
            ):
                continue
            if above and not clear(x, spans[above]):
                continue
            chosen[net] = x
            search(index + 1, chosen, spent + added + moved * 1e-3)
            del chosen[net]

    search(0, {}, 0.0)
    if best[1] is None:
        raise ValueError("no arrangement of ports clears every neighbouring lane")
    return best[1]


def add_ports(top, order, places, rectangle=_rectangle) -> list:
    """Label the block's terminals, in the order the netlist declares.

    The order is the whole point and the set is not. netgen matches a top
    cell's pins by name and is blind to their order; a SPICE instance
    wires by **position**. Magic emits ports in the order it meets the
    labels, so the order is a property of this generator, and this
    project has been bitten three times by a port order whose set was
    right -- the analog symbol that tied the strobe to the sampling
    phase, the comparator symbol that tied `vdd` to `vref`, and the
    generated sheet before its records were put in the subcircuit's
    order.

    So `order` comes from the netlist rather than from a list kept here.
    A list here could be written to agree with a mistake; the netlist is
    what the benches are measured against.
    """
    import gdspy

    half = PIN_SIDE / 2
    placed = []
    for net in order:
        if net not in places:
            raise ValueError(f"{net} is declared by the netlist and not drawn")
        x, y, pin_spec, label_spec = places[net]
        rectangle(top, (x - half, y - half), (x + half, y + half), pin_spec)
        top.add(
            gdspy.Label(net, (x, y), layer=label_spec[0], texttype=label_spec[1], magnification=0.3)
        )
        placed.append(net)
    extra = set(places) - set(order)
    if extra:
        raise ValueError(f"drawn but not declared by the netlist: {sorted(extra)}")
    return placed
