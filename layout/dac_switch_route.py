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
import math

import input_switch_route as wire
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
    """
    spans = {}
    for row, groups in branches_of(placed, sizes, nets).items():
        channel = ringed[row]["gate_x"]
        for index, (net, _left, right) in enumerate(groups):
            last = index == len(groups) - 1
            if last:
                lo = hi = channel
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


def reach_ladder_gates(
    top, placed, centres, sizes, library, nets, columns, lanes, rectangle=_rectangle
):
    """Take every ladder branch's gate up to its own metal4 lane.

    `input_switch_route.tie_gates` draws one metal1 bar the length of a row,
    which is right when the row is one gate net and is a twenty-one-way short
    here. The bar is per *branch* instead: from the branch's own left edge
    across its segments to the riser in the gap on its right, stopping before
    the next branch begins. It merges with each segment's gate strap on the
    way, which is what ties a folded branch's gates together -- the same
    mechanism, at the right granularity.

    Everything above metal1 is `tie_gates`' stack unchanged, because the
    layers and their enclosures do not depend on how far the bar ran.
    """
    import device_strap

    half1 = sky130.via1_landing() / 2
    v1, v2, v3 = sky130.VIA1_SIDE / 2, sky130.VIA2_SIDE / 2, sky130.VIA3_SIDE / 2
    half_r = wire.RISER_WIDTH / 2
    bar = sky130.METAL1_WIDTH_MIN / 2
    drawn: dict[str, list] = {}
    for row, groups in branches_of(placed, sizes, nets).items():
        names = [n for n in placed if placed[n][0] == row]
        offsets = {device_strap.gate_strap_offset(library.cells[sizes[n][2]]) for n in names}
        if len(offsets) != 1:
            raise ValueError(f"row {row} presents its gates at {sorted(offsets)}")
        offset = offsets.pop()
        heights = {round(centres[n][1], 6) for n in names}
        if len(heights) != 1:
            raise ValueError(f"row {row} is not at one height, so no bar can join it")
        y = centres[names[0]][1] + offset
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
            lane_y = lanes[net]
            rectangle(
                top,
                (x - half_r, y - half_r),
                (x + half_r, lane_y + half_r),
                sky130.METAL3_GDS,
            )
            wire.landing(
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
            # The whole bar, not only its column. This riser crosses every
            # one of the logic's channels on its way out of the block, and
            # that is what the logic's half of the same net connects to --
            # `gate_anchors` says why a via3 on a passing riser is the
            # shortest thing a seam can be.
            drawn.setdefault(net, []).append((x, y, lane_y))
    half_b = wire.BUS_WIDTH / 2
    # The shortest metal4 a lane may be: `met4.4`'s minimum area over the bus
    # width, rounded up to the grid. Derived the way `route_drains` derives
    # it rather than restated, because a one-riser net's lane is a stub and
    # the rule is what stops it being a sliver.
    least = (
        math.ceil(sky130.METAL4_MIN_AREA / wire.BUS_WIDTH / sky130.LAYOUT_GRID) * sky130.LAYOUT_GRID
    )
    for net, risers in drawn.items():
        lane_y = lanes[net]
        xs = [x for x, _bar, _lane in risers]
        lo, hi = min(xs) - half_b, max(xs) + half_b
        if hi - lo < least:
            middle = (lo + hi) / 2
            lo, hi = middle - least / 2, middle + least / 2
        rectangle(top, (lo, lane_y - half_b), (hi, lane_y + half_b), sky130.METAL4_GDS)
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
    import rings
    import sky130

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
    """
    span = (count - 1) * wire.BUS_PITCH
    first = (channel[0] + channel[1]) / 2 - span / 2
    return [first + index * wire.BUS_PITCH for index in range(count)]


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

    An anchored net needs none: its ladder riser crosses every channel, so
    each of its lanes is joined to the same wire there, and joining them to
    each other as well would be a second path for no gain.
    """
    del boxes
    anchors = anchors or {}
    del assigned
    out = {}
    for net in sorted({key[0] for key in spans}):
        if net in anchors:
            continue
        used = sorted(channel for owner, channel in spans if owner == net)
        for low, high in zip(used, used[1:], strict=False):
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


def gate_anchors(gated) -> dict:
    """Where each ladder gate net may be met on its way out: `{net: (x, y0, y1)}`.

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
        out[net] = (x, min(low, high), max(low, high))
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
        for net, (x, low, high) in anchors.items():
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

    # Every anchored lane must sit inside the span of the riser it is
    # meeting, or the via3 would land on nothing. Checked rather than
    # assumed: `assign_lanes` is free to put a lane on any track its channel
    # holds, and only the riser's own extent says whether it reaches.
    for key, target in sorted(lanes.items()):
        net = key[0]
        if net not in anchors:
            continue
        _x, low, high = anchors[net]
        if not low + cap <= target <= high - cap:
            raise SystemExit(
                f"{net}'s lane in channel {key[1]} is at y {target:.3f}, outside the "
                f"{low:.3f}..{high:.3f} its ladder riser spans: a via3 there would "
                "land on no metal3 at all"
            )

    drawn_bars = []
    for (net, low, high), x in sorted(stitches.items()):
        y0 = lanes[(net, low)] - cap
        y1 = lanes[(net, high)] + cap
        drawn_bars.append((net, x - half, x + half, y0, y1))
    columns = assign_riser_columns(boxes, assigned, lanes, list(boxes) + list(foreign) + drawn_bars)

    # The seam's via3, on the riser the ladder already drew. The landing is
    # `reach_ladder_gates`' own -- the symmetric pad `landing` builds, which
    # is what `via3.5`'s two adjacent edges want and what that riser's other
    # end already carries -- so this adds a via and a widening and no wire.
    seams = {key: anchors[key[0]][0] for key in sorted(lanes) if key[0] in anchors}

    bars = list(drawn_bars)
    for index, x in sorted(columns.items()):
        net, x0, x1, y0, y1 = boxes[index]
        bars.append((net, *_riser(x, (x0, x1, y0, y1), lanes[(net, assigned[index])], half, cap)))
    bad = shorts_between(bars + [(None, *box[1:]) for box in foreign])
    if bad:
        first = bad[0]
        raise SystemExit(
            f"{len(bad)} metal3 pairs of different nets are neither apart nor "
            f"clear; the first is {first[0]} against {first[1]} at x "
            f"{first[2][0]:.3f} and {first[3][0]:.3f}"
        )

    reached: dict[tuple, list] = {}
    for _net, x0, x1, y0, y1 in drawn_bars:
        rectangle(top, (x0, y0), (x1, y1), sky130.METAL3_GDS)
        rectangle(
            top, (x0 + half - v3, y0 + cap - v3), (x0 + half + v3, y0 + cap + v3), sky130.VIA3_GDS
        )
        rectangle(
            top, (x0 + half - v3, y1 - cap - v3), (x0 + half + v3, y1 - cap + v3), sky130.VIA3_GDS
        )
    for (net, low, high), x in sorted(stitches.items()):
        reached.setdefault((net, low), []).append(x)
        reached.setdefault((net, high), []).append(x)
    for key, x in sorted(seams.items()):
        target = lanes[key]
        wire.landing(
            top,
            x,
            target,
            sky130.VIA3_SIDE,
            sky130.VIA3_METAL3_ENCLOSURE_CORNER,
            sky130.VIA3_METAL3_ENCLOSURE,
            sky130.METAL3_GDS,
            rectangle,
        )
        rectangle(top, (x - v3, target - v3), (x + v3, target + v3), sky130.VIA3_GDS)
        reached.setdefault(key, []).append(x)
    for index, x in sorted(columns.items()):
        net, x0, x1, y0, y1 = boxes[index]
        target = lanes[(net, assigned[index])]
        bar = _riser(x, (x0, x1, y0, y1), target, half, cap)
        rectangle(top, (bar[0], bar[2]), (bar[1], bar[3]), sky130.METAL3_GDS)
        rectangle(top, (min(x - half, x0), y0), (max(x + half, x1), y1), sky130.METAL3_GDS)
        rectangle(top, (x - v3, target - v3), (x + v3, target + v3), sky130.VIA3_GDS)
        reached.setdefault((net, assigned[index]), []).append(x)

    least = (
        math.ceil(sky130.METAL4_MIN_AREA / wire.BUS_WIDTH / sky130.LAYOUT_GRID) * sky130.LAYOUT_GRID
    )
    drawn = {}
    for key, xs in sorted(reached.items()):
        target = lanes[key]
        lo, hi = min(xs) - l_half, max(xs) + l_half
        if hi - lo < least:
            centre = (lo + hi) / 2
            lo, hi = centre - least / 2, centre + least / 2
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
    assert len(rails) == len(bands) - (0 if ceiling else 1)
    return drawn
