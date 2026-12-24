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
rows and metal4 the buses that gather it, and metal5 is forbidden by
`docs/floorplan.md`.

`vs` is the exception and needs neither. Every source rail in a row sits
at one height and they are all the same net, so one metal2 bar joins the
row; the rows are then joined by one metal2 spine clear of the devices.
Same layer throughout, no via anywhere, because a short between two
pieces of one net is not a short.
"""

from __future__ import annotations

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
    """
    base = name.partition("_")[0]
    digits = "".join(c for c in base if c.isdigit())
    return digits if digits else "d"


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


def assign_risers(placed, strapped, nets, pitch: float = RISER_PITCH) -> dict:
    """Give every segment a metal3 column inside its own drain rail.

    Every riser climbs to a bus above the block, so any two of them share
    the whole height above the higher one and **cannot** share an x unless
    they are the same net. That is the only constraint here, and it is why
    this is an assignment and not a formula: a riser has to sit inside its
    own rail's span, and the spans are where the packing put them.

    Two risers of one net may overlap and are allowed to, which is what
    makes the problem feasible -- a branch with eight segments asks for
    one column, not eight.

    Raises rather than overlapping. A router that silently drops a riser
    on top of another's column draws a short that every DRC deck calls
    clean, which is the defect this block has already produced twice.
    """
    taken: list[tuple[float, str]] = []
    columns = {}
    for name in sorted(placed, key=lambda n: (strapped[n]["drain"]["x"][0], n)):
        net = nets[name]
        lo, hi = strapped[name]["drain"]["x"]
        shared = [x for x, owner in taken if owner == net and lo <= x <= hi]
        if shared:
            columns[name] = shared[0]
            continue
        for candidate in _candidates(lo, hi, pitch):
            if all(abs(candidate - x) >= pitch - 1e-9 or owner == net for x, owner in taken):
                columns[name] = candidate
                taken.append((candidate, net))
                break
        else:
            raise ValueError(
                f"{name} has no free metal3 column in {lo:.2f}..{hi:.2f}: "
                f"{len(taken)} are taken and they need {pitch:.2f} um apart"
            )
    return columns


def _candidates(lo: float, hi: float, pitch: float):
    """Columns to try inside a rail, from its middle outward.

    Outward from the middle so a wide rail gives up its edges last: the
    edges are where a neighbouring branch's narrow rail has no choice,
    and a narrow rail that finds nothing free is a failure rather than a
    longer wire.
    """
    middle = (lo + hi) / 2
    step = pitch / 2
    reach = max(0.0, (hi - lo) / 2)
    offset = 0.0
    while offset <= reach + 1e-9:
        yield middle + offset
        if offset:
            yield middle - offset
        offset += step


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


def route_drains(top, placed, strapped, nets, columns, lanes, rectangle=_rectangle) -> dict:
    """Climb every drain rail to its net's lane, and draw the lanes.

    metal2 rail -> via2 -> metal3 riser -> via3 -> metal4 lane, which is
    the shortest stack that can cross rows at all given metal1 and metal2
    are already spoken for by the gencell and the straps.
    """
    drawn = {net: [] for net in lanes}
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
        rectangle(
            top, (x - half_r, rail_y - half_r), (x + half_r, lane_y + half_r), sky130.METAL3_GDS
        )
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
        drawn[net].append(x)
    # A lane with one riser is a 0.33 um square, which is 0.109 um2 against
    # `met4.4a`'s 0.240 -- a minimum *area*, so a short lane fails a rule
    # that a long one never meets. Grown about its own middle so it stays
    # over the riser that needs it.
    least = sky130.METAL4_MIN_AREA / BUS_WIDTH
    for net, xs in drawn.items():
        lane_y = lanes[net]
        lo, hi = min(xs) - half_b, max(xs) + half_b
        if hi - lo < least:
            middle = (lo + hi) / 2
            lo, hi = middle - least / 2, middle + least / 2
        rectangle(top, (lo, lane_y - half_b), (hi, lane_y + half_b), sky130.METAL4_GDS)
    return {net: sorted(xs) for net, xs in drawn.items()}
