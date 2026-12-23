"""The comparator's own filter capacitance, drawn as MiM plates.

Why this exists at all, since a reader meeting `Cxp` in a netlist will take
it for a load model: it is not one. `Sizes.c_node` is "added deliberately...
a design knob and not a parasitic", and `docs/comparator.md` makes it
load-bearing -- the latch's noise goes as the root of
`efficiency * C_node * dV`, the worst corner carries only 1.48 times the
charge its target asks for, and half this capacitance puts four sigma at
0.58 LSB against a half-LSB budget. The block does not meet its noise
specification without these plates, so a layout without them is a layout of
a different circuit. LVS says so now rather than excusing them.

**Which flavour, and it is forced rather than chosen.** sky130 ships two
MiMs: `cap_mim_m3_1` on met3 under `capm`, and `cap_mim_m3_2` a level up on
met4 under `cap2m`. The second is the one that would cost no floor area,
because this block's met4 is empty -- and `docs/floorplan.md` forbids it:
"Analog may not use met5 at all", which is where `cap2m`'s contact goes. So
the flavour is the met3 one, and the only question left was where it fits.

**It does not fit over the block, and the figure that said it might was a
bound.** `capm.11` holds a plate 1.34 um off unrelated met3 (Magic's value;
the running klayout deck states 0.5 and the strict one is corroborated
twice -- see `tech/sky130.py`). Growing this block's twelve met3 trunks by
that leaves 199 um2 of the 415 um2 footprint free, against 250 um2 of plate
needed, which reads as a near miss. It is not a near miss: what is left
sits in bands about 3 um tall between the trunks, and no plate this design
draws is under 6.9 um on a side. A free *area* is not a free *rectangle*,
which is the error `docs/floorplan.md` records making with the array's own
pitch. So the capacitance is new area, below the devices.

**Every bottom plate is `vss`, and that is worth more than it sounds.** All
three capacitors return to the same rail, so the met3 under all five plates
is one polygon. Two plates on one bottom plate need only `capm.2a` (0.84)
between them; two on different bottom plates need those to be 1.2 apart as
metal, each running 0.14 past its own plate, for 1.48. Sharing the plane
therefore puts every pitch at the narrow figure -- the same distinction
`mim_pitch` draws for the array, where it decides grouped against
interleaved. It also settles the orientation in favour of the netlist as
already written: `c0` is the upper plate, so `Cxp xp vss` puts the signal on
`capm` and the rail underneath, where it shields the sensitive node from
the devices and routing below.

**The plates are identical squares on purpose.** `mim_unit` warns that the
plate bias acts on both dimensions, so two shapes of equal drawn area do not
end up with equal value. `Cxp` and `Cxn` face each other across the latch
and any difference between them is offset, so they are the same shape and
not merely the same area: five squares of one side, two each for the
integration nodes and one for the mirror.

**Common centroid was considered and not taken, and the number is why.**
Interleaving the two integration capacitors diagonally would cancel a
gradient across the band, and it cannot be wired without crossing met4 over
the plates, because the 0.84 gaps cannot carry met3 (`capm.11` again) and
met5 is forbidden. What it would buy: random mismatch at this area is
`CAP_A_C / sqrt(area)` = 0.047%, about 0.09 fF on 200 fF, against a latch
whose own threshold mismatch gives several LSB of offset -- and offset is
what DFT mode 4 measures in the field. So the term being cancelled is some
two orders below the term that dominates, and the price is coupling over
the quietest node in the block. Columns, and this paragraph instead.
"""

import math

import rings
import sky130
from array_bottom import rectangle as _rectangle
from array_gds import upper_pad_side

#: The order the columns are laid out in, left to right. Fixed rather than
#: taken from the targets' dict order, so the band does not quietly change
#: shape when a caller spells its argument differently -- and *this* order
#: rather than any other because it is what lets each capacitor rise
#: straight into its own trunk. The trunks as the router lays them span
#: bias 2.04..6.63, xn 7.14..23.46 and xp 9.69..20.40, and the columns sit
#: at 2.195, 9.985 and 17.775, so left to right the three agree. Any other
#: order needs a horizontal jog on met4, and `connect` explains why that is
#: not a small thing.
ORDER = ("bias", "xn", "xp")

#: What one plate is worth. Each capacitor is a whole number of these, so
#: every plate in the band is the same square and the matched pair matches
#: by construction rather than by a tolerance.
SEGMENT = 100e-15


def rectangle(cell, lower, upper, spec) -> None:
    """Grid-snapped, because off-grid geometry is seen by one deck of five."""
    _rectangle(
        cell,
        (rings.snap(lower[0]), rings.snap(lower[1])),
        (rings.snap(upper[0]), rings.snap(upper[1])),
        spec,
    )


def plate_side(target: float, corner: str = "typical") -> float:
    """The square, on grid, whose MiM capacitance reaches `target` farads.

    Bisected against the PDK's own expression rather than divided by a
    density, because the plate is biased outward on both dimensions and the
    bias is a larger fraction of a small plate than of a large one.
    """
    lo, hi = sky130.MIM_WIDTH_MIN, sky130.MIM_SIDE_MAX
    if sky130.mim_capacitance(hi, hi, corner) < target:
        raise ValueError(
            f"{target * 1e15:.1f} fF needs a plate past {hi} um, "
            f"which is the largest the process draws"
        )
    for _ in range(100):
        mid = (lo + hi) / 2
        if sky130.mim_capacitance(mid, mid, corner) < target:
            lo = mid
        else:
            hi = mid
    # An *even* number of grid steps, not merely a whole one. Everything
    # centred on this plate -- its contact, its met4 pad, its strap -- is
    # drawn as centre plus and minus a half, so an odd side puts the centre
    # on a half-grid point and the two edges snap in opposite directions.
    # Measured: a 6.925 um side gave a 0.205 um contact against via3's exact
    # 0.2, which only the BEOL deck saw.
    step = 2 * sky130.LAYOUT_GRID
    side = math.ceil(hi / step) * step
    if not sky130.MIM_WIDTH_MIN <= side <= sky130.MIM_SIDE_MAX:
        raise ValueError(f"{side} um is not a side the process draws a MiM at")
    return side


def segments(targets: dict) -> dict:
    """How many whole plates each capacitor is, refusing a target it cannot hit."""
    counts = {}
    for net in ORDER:
        if net not in targets:
            raise ValueError(f"no target given for {net}")
        want = targets[net]
        count = round(want / SEGMENT)
        if count < 1:
            raise ValueError(f"{net}: {want * 1e15:.1f} fF is less than one plate")
        if abs(count * SEGMENT - want) > 0.01 * want:
            raise ValueError(
                f"{net}: {want * 1e15:.1f} fF is not a whole number of "
                f"{SEGMENT * 1e15:.0f} fF plates (nearest is {count})"
            )
        counts[net] = count
    extra = set(targets) - set(ORDER)
    if extra:
        raise ValueError(f"{sorted(extra)} are not capacitors this band draws")
    return counts


def geometry(targets: dict, corner: str = "typical") -> dict:
    """Where every plate goes, in band coordinates with the origin bottom left.

    One column a capacitor, its plates stacked. Every pitch is the shared
    one, because the bottom plate is a single `vss` polygon under the lot.
    """
    counts = segments(targets)
    side = plate_side(SEGMENT, corner)
    pitch = rings.snap(side + sky130.MIM_SPACING)
    plates = []
    for column, net in enumerate(ORDER):
        for row in range(counts[net]):
            plates.append(
                {
                    "net": net,
                    "column": column,
                    "row": row,
                    "x": rings.snap(column * pitch),
                    "y": rings.snap(row * pitch),
                    "side": side,
                }
            )
    rows = max(counts.values())
    enclosure = sky130.MIM_PLATE_ENCLOSURE
    return {
        "plates": plates,
        "side": side,
        "pitch": pitch,
        "width": rings.snap((len(ORDER) - 1) * pitch + side + 2 * enclosure),
        "height": rings.snap((rows - 1) * pitch + side + 2 * enclosure),
        "enclosure": enclosure,
        "farads": {net: counts[net] * sky130.mim_capacitance(side, side, corner) for net in ORDER},
    }


def place(top, plan: dict, origin: tuple) -> dict:
    """Draw the band at `origin`, the lower-left of its `vss` bottom plate.

    Returns each net's met4 landing, which is where the strap to its trunk
    starts: the capacitors' own wiring stops at the top of the band so that
    the router owns everything above it.
    """
    import gdspy

    ox, oy = origin
    enclosure = plan["enclosure"]
    # One bottom plate for the lot. Every capacitor returns to vss, so the
    # metal under them is one net and one polygon -- which is what buys the
    # narrow pitch above, and what shields the plates from below.
    rectangle(
        top,
        (ox, oy),
        (ox + plan["width"], oy + plan["height"]),
        sky130.MIM_GDS_BOTTOM,
    )
    pad = upper_pad_side()
    landings: dict = {}
    for spec in plan["plates"]:
        x = ox + enclosure + spec["x"]
        y = oy + enclosure + spec["y"]
        side = spec["side"]
        rectangle(top, (x, y), (x + side, y + side), sky130.MIM_GDS_PLATE)
        cx, cy = x + side / 2, y + side / 2
        for layer, extent in (
            (sky130.MIM_GDS_CONTACT, sky130.MIM_CONTACT_SIDE),
            (sky130.MIM_GDS_UPPER, pad),
        ):
            rectangle(
                top,
                (cx - extent / 2, cy - extent / 2),
                (cx + extent / 2, cy + extent / 2),
                layer,
            )
        landings.setdefault(spec["net"], []).append((cx, cy))
    # Join each capacitor's own plates on met4, up the column, and leave the
    # top of that run as the handoff to the router.
    width = max(sky130.METAL4_WIDTH_MIN, pad)
    exits = {}
    band_top = oy + plan["height"]
    for net, points in landings.items():
        cx = points[0][0]
        lo = min(p[1] for p in points)
        # Every column is taken to the band's top edge, not merely to its own
        # highest plate, so the three exits share a y and the router meets
        # them on one line. `bias` is a single plate and would otherwise hand
        # off a pitch lower than the others for no reason.
        rectangle(
            top,
            (cx - width / 2, lo),
            (cx + width / 2, band_top),
            sky130.MIM_GDS_UPPER,
        )
        exits[net] = (rings.snap(cx), rings.snap(band_top))
    assert isinstance(top, gdspy.Cell)
    return {"exits": exits, "width": plan["width"], "height": plan["height"]}


def via_landing(side: float, enclosure: float) -> float:
    """A square landing that encloses a via on every edge.

    The *adjacent* enclosure, not the plain one: sky130 states both, and the
    directional figure is what a square landing has to meet on two of its
    edges whichever way round it is drawn. Reading the plain one is what put
    411 errors in this block's first routing.
    """
    return rings.snap(side + 2 * enclosure)


def tie_bottom_plate(top, plan: dict, origin: tuple, rail_y: float, xs) -> int:
    """Stitch the `vss` bottom plate up to the rail's metal1, met3-met2-met1.

    Taken straight up at the band's own x rather than routed, because the
    band sits directly beneath the block and nothing of the trunks reaches
    this far down -- the lowest of them is more than four micrometres above
    the plates. The stack is via2 over via1 at one point, each with a landing
    that encloses it on all four edges.
    """
    ox, oy = origin
    top_y = oy + plan["height"]
    m1 = via_landing(sky130.VIA1_SIDE, sky130.VIA1_METAL1_ENCLOSURE_ADJACENT)
    m2 = max(
        via_landing(sky130.VIA1_SIDE, sky130.VIA1_METAL2_ENCLOSURE),
        via_landing(sky130.VIA2_SIDE, sky130.VIA2_METAL2_ENCLOSURE_ADJACENT),
    )
    m3 = via_landing(sky130.VIA2_SIDE, sky130.VIA2_METAL3_ENCLOSURE_ADJACENT)
    drawn = 0
    for x in xs:
        if not ox <= x <= ox + plan["width"]:
            raise ValueError(f"x {x} is outside the band {ox}..{ox + plan['width']}")
        # Past the rail by its own landing, not up to it: a run that stops at
        # the via leaves the via's far half hanging off the end of its metal,
        # which is `m3.4_a` and was 2 of this band's first 12 errors.
        lo = min(top_y, rail_y) - m3 / 2
        hi = max(top_y, rail_y) + m3 / 2
        rectangle(top, (x - m3 / 2, lo), (x + m3 / 2, hi), sky130.METAL3_GDS)
        for spec, pad in (
            (sky130.METAL2_GDS, m2),
            (sky130.METAL1_GDS, m1),
        ):
            rectangle(
                top,
                (x - pad / 2, rail_y - pad / 2),
                (x + pad / 2, rail_y + pad / 2),
                spec,
            )
        for via, side in (
            (sky130.VIA2_GDS, sky130.VIA2_SIDE),
            (sky130.VIA1_GDS, sky130.VIA1_SIDE),
        ):
            half = side / 2
            rectangle(
                top,
                (x - half, rail_y - half),
                (x + half, rail_y + half),
                via,
            )
        drawn += 1
    return drawn


#: How far the band sits below the block. Only clearance now -- the straps
#: no longer need lanes -- but kept so the plates are not flush against the
#: devices' own geometry.
CLEARANCE = 2.5


def column_centre(plan: dict, index: int, origin_x: float) -> float:
    """Where column `index` has its vertical centreline, snapped.

    One definition, used by the placement, the solve and the strap. Two
    routes to this number is how a boundary case slips through: the solve
    computed it unsnapped and the strap read it back snapped, and they
    disagreed by three parts in a quadrillion -- enough to put a column
    0.0000000000000003 um outside a trunk it is in fact inside.
    """
    return rings.snap(origin_x + plan["enclosure"] + index * plan["pitch"] + plan["side"] / 2)


def band_origin_x(plan: dict, trunks: dict, preferred: float) -> float:
    """The band's left edge, placed so every column rises into its own trunk.

    Solved rather than nudged. Each column's centre is a fixed offset from
    the band's left edge, and its via3 has to land on met3 that exists, so
    each net gives an interval the left edge may sit in; the band goes at
    whichever point of their intersection is nearest `preferred`. The first
    attempt placed the band flush with the block and missed by one grid
    step -- 2.195 against a trunk starting, after enclosure, at 2.200 --
    which is exactly the kind of miss worth computing rather than patching.
    """
    margin = sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL3_ENCLOSURE
    lo, hi = float("-inf"), float("inf")
    for index, net in enumerate(ORDER):
        if net not in trunks:
            raise ValueError(f"{net} has no trunk to reach")
        left, _, right = trunks[net]
        offset = column_centre(plan, index, 0.0)
        lo = max(lo, left + margin - offset)
        hi = min(hi, right - margin - offset)
    # A grid step of slack, because the answer is snapped afterwards and a
    # bound met exactly is a bound a rounding can cross.
    lo += sky130.LAYOUT_GRID
    hi -= sky130.LAYOUT_GRID
    if lo > hi:
        raise ValueError(
            "no x places every capacitor under its own trunk: "
            + ", ".join(f"{net} {trunks[net][0]:.3f}..{trunks[net][2]:.3f}" for net in ORDER)
            + ". Reorder ORDER, or lengthen a trunk."
        )
    return rings.snap(min(max(preferred, lo), hi))


def connect(top, exits: dict, trunks: dict, band_top: float) -> dict:
    """Carry each capacitor from the band up to its net's met3 trunk.

    On met4 throughout, which is what makes this routable at all: the trunks
    run horizontally and a met3 strap climbing past them would cross a
    different net almost anywhere -- the widest of them spans all but three
    micrometres of the block. met4 carries none of the block's own wiring, so
    a vertical run on it crosses nothing, and the only via it needs is the
    one that lands on the trunk.

    **Straight up, and that is the whole design.** The first version gave
    each capacitor a horizontal lane at its own height and jogged across to
    its trunk, which reads as the obvious thing and shorted all three nets
    together: a net's vertical riser climbs *through* the lanes of every net
    whose lane sits above it, and met4 is one layer, so a crossing is a
    short. Five plates extracted onto one net and all five DRC decks called
    it clean -- a short merges into a single polygon, so only the extraction
    can see it. `ORDER` is chosen so no jog is needed, and the check below
    refuses to draw one rather than drawing a short.
    """
    width = max(sky130.METAL4_WIDTH_MIN, upper_pad_side())
    margin = sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL3_ENCLOSURE
    drawn = {}
    for net in ORDER:
        if net not in exits:
            raise ValueError(f"the band drew no {net}")
        if net not in trunks:
            raise ValueError(f"{net} has no trunk to reach")
        cx, _ = exits[net]
        left, trunk_y, right = trunks[net]
        if not left + margin <= cx <= right - margin:
            raise ValueError(
                f"{net}: its column sits at x {cx:.3f} and its trunk spans "
                f"{left:.3f}..{right:.3f}, so the strap would need a jog across "
                f"met4 -- which is how the first version shorted every capacitor "
                f"onto one net. Reorder ORDER, or move the band, rather than "
                f"adding the jog."
            )
        rectangle(
            top,
            (cx - width / 2, band_top),
            (cx + width / 2, trunk_y + width / 2),
            sky130.MIM_GDS_UPPER,
        )
        half = sky130.VIA3_SIDE / 2
        rectangle(top, (cx - half, trunk_y - half), (cx + half, trunk_y + half), sky130.VIA3_GDS)
        drawn[net] = {"x": cx, "trunk_y": trunk_y}
    return drawn
