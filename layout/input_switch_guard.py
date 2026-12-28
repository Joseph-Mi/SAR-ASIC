"""A guard ring per row of the input switch block, and why per row.

**The rings are not shielding here.** They are the body tie, and the
process requires them: run at Magic's full DRC style the unringed block
reports 1108 errors under exactly three rules, and all three are the same
thing said three ways --

  nwell.4   all n-wells must contain metal-connected N+ taps
  LU.2      n-diffusion within 15.0 um of a p-tap
  LU.3      p-diffusion within 15.0 um of an n-tap

An untied n-well floats, which shifts the pfet's threshold and arms the
parasitic thyristor every CMOS process carries; the LU pair is the
latch-up rule that says a tap must be *near*, not merely present. Shielding
is a real property of a ring and it is a bonus here rather than the reason:
DD-13 assigns the shielding duty to the array and the comparator, whose
node is the single-ended top plate, and says nothing about these switches,
whose own injection DD-11 shows lands on bottom plates that are about to be
driven anyway.

**Per row, because of the 15 um.** One ring around each flavour's whole
group would satisfy nwell.4 and fail LU: the group is about 106 um wide, so
a segment in the middle of a row sits some 53 um from the nearest side tap.
A ring per row puts a tap within a couple of micrometres of every
diffusion, vertically, whatever the row's length.

**What it costs is the row pitch**, and that is where the n-well spacing
turns up a second time. Each pfet row carries its own well, so consecutive
wells have to clear `nwell.2a` vertically exactly as the segments in a row
had to clear it horizontally -- the same rule, the same 1.27 um, found
twice in one block because it binds in both directions.
"""

from __future__ import annotations

import comparator_guard
import device_strap
import rings
import sky130
from array_bottom import rectangle

#: Which flavour a row key gets. The key is the flavour letter and an
#: index, so the letter is what decides, and an unknown letter is refused
#: rather than silently given a substrate ring -- an n-well row drawn as
#: p-substrate is a short, and a short is not a DRC error.
FLAVOURS = {"n": rings.PSUB, "p": rings.NWELL}


def flavour_of(row: str):
    letter = row[0]
    if letter not in FLAVOURS:
        raise ValueError(
            f"row {row!r} names no flavour; a row drawn with the wrong implant is "
            "a short, and a short is not something DRC reports"
        )
    return FLAVOURS[letter]


def ring_allowance(row: str) -> float:
    """How far the ring reaches past its row's devices, one side, um.

    The strap rails sit *outside* the devices -- the nfet unit is 0.5 um
    and two stacked rails need 0.78 -- so the ring has to clear the rails
    and not merely the devices, or it is drawn through its own row's
    metal2.
    """
    return device_strap.outside_reach() + comparator_guard.CLEARANCE + flavour_of(row).width


#: What must separate two neighbouring rings of each flavour.
#:
#: The implant's own spacing, not the diffusion's. This read
#: `DIFFTAP_SPACING` first, which is 0.27 against psdm.2's 0.38, so
#: consecutive substrate rings sat 0.27 um apart and the FEOL deck reported
#: 23 edge pairs -- while Magic, at its full style, reported none. The
#: layer that spaces two rings is the layer the rings are made of.
IMPLANT_SPACING = {"n": sky130.PSDM_SPACING, "p": sky130.NSDM_SPACING}


def row_gap(row: str) -> float:
    """Clearance between this row's ring and the next row's.

    A pfet row owes `nwell.2a` as well, because two wells closer than that
    must instead be one -- the same rule that spaces the segments along a
    row, binding vertically too -- and the well reaches past its ring by
    the tap enclosure at each side.
    """
    implant = IMPLANT_SPACING[row[0]]
    if flavour_of(row) is rings.NWELL:
        return max(implant, sky130.NWELL_SPACING + 2 * sky130.NWELL_TAP_ENCLOSURE)
    return max(implant, sky130.DIFFTAP_SPACING)


#: Room kept inside each row's ring, past its last segment, for the gate
#: to leave on.
#:
#: It has to leave there and nowhere else. `conn_gates` straps the gates
#: on metal1 across the cell, and the strap rail runs on metal2 directly
#: over it for the cell's whole width, so a via1 anywhere along a segment
#: would tie the gate to the drain or the source. The gaps between
#: segments are 0.27 um on an nfet row, which does not hold a landing.
#:
#: The size is the router's to state, since it is the one that knows what
#: a metal3 column costs; this module only has to leave the room.
GATE_CHANNEL = 0.0


def pair_rows(rows, baseline, flavours=None) -> list[tuple[str, ...]]:
    """Group stacked same-flavour rows so each pair can share one ring.

    `flavours` restricts which flavour letters may pair, and must match what
    the placer was given: the rings and the row pitch are two halves of one
    decision, so a ring drawn around a pair the placer spaced apart encloses
    a gap nobody asked for, and a pair the placer packed with no ring around
    it is worse than that. `None` allows every adjacent same-flavour pair.

    Two rows may share a ring only if they are adjacent in y and of the same
    flavour -- a shared ring is one implant and, for pfets, one well, so a
    mixed pair is not a ring but a rule violation.

    Greedy up the stack, which is optimal here because the relation is an
    interval graph on one axis: a row can only pair with the row above or
    below it, so taking the first available partner never blocks a better
    one.
    """
    order = sorted(rows, key=lambda r: baseline[r])
    allowed = None if flavours is None else set(flavours)
    out: list[tuple[str, ...]] = []
    i = 0
    while i < len(order):
        a = order[i]
        pairs = (
            i + 1 < len(order)
            and flavour_of(order[i + 1]) is flavour_of(a)
            and (allowed is None or a[0] in allowed)
        )
        if pairs:
            out.append((a, order[i + 1]))
            i += 2
        else:
            out.append((a,))
            i += 1
    return out


def add_rings(top, arranged, centres, sizes, channel: float = GATE_CHANNEL, groups=None) -> dict:
    """Draw one ring per row, or per group of rows when `groups` is given.

    **Why a group is allowed at all.** Every row pays `2 * ring_allowance` =
    3.380 um of its own, because this drew one rectangle per row and nothing
    in the process requires that shape -- `nwell.4`, `LU.2`/`LU.3` and the
    implant rules are satisfied by any rectilinear closed loop. Two stacked
    same-flavour rows under one ring pay it once. What that is worth is the
    allowance a pair stops paying twice LESS the gap the rows still need,
    and that gap is not the implant's: each device's metal2 rails run
    outside it, so the rows are held apart rail to rail --
    `2 * device_strap.outside_reach() + device_strap.RAIL_GAP` = 1.060 um
    against the implant's 0.380. So 2.700 um an nfet pair and 3.950 a pfet
    one, the pfet worth more because `nwell.2a` makes its `row_gap` 1.630.
    `layout/tests/test_shared_rings.py` holds that arithmetic against the
    modules rather than as literals.

    **What that costs, and why it is acceptable here but not generally.**
    What disappears is the ring segment *between* the two rows, so an inner
    device's nearest tap goes from about 1.690 um to a row height and a gap.
    The isolation that matters is between *blocks*, and the group's outer
    perimeter is unchanged. So this is for rows of one block carrying the
    same kind of signal, and it answers the objection this module raises
    against group rings only because the grouping is vertical: a ring
    spread *horizontally* over several rows leaves a mid-row device 50 um
    from the nearest tap against `LU.2`, where two stacked rows leave every
    device within a row height of one. Rows are grouped up the stack and
    never along their length.

    `groups` is a list of row-name tuples, as `pair_rows` builds. Omitted,
    every row gets its own ring and the behaviour is exactly as before --
    which is what the input switches still do.

    Built against the centres Magic *reported* rather than the x the
    placement asked for -- `comparator_guard.row_extent` says why, and it
    is the same reason here: `move to` does not put a cell's centre on the
    coordinate it is handed.
    """
    present = sorted({key for key, _ in arranged.values()})
    if groups is None:
        groups = [(row,) for row in present]
    seen = [r for g in groups for r in g]
    if sorted(seen) != present or len(seen) != len(set(seen)):
        raise ValueError(f"the groups do not partition the rows: {sorted(seen)} against {present}")
    for group in groups:
        if len({flavour_of(r).implant for r in group}) != 1:
            raise ValueError(
                f"group {group} mixes flavours, so it is one implant around two kinds "
                "of device rather than a guard ring"
            )

    drawn = {}
    for group in groups:
        flavour = flavour_of(group[0])
        boxes = [comparator_guard.row_extent(arranged, centres, sizes, r) for r in group]
        x0 = min(b[0] for b in boxes)
        y0 = min(b[1] for b in boxes)
        x1 = max(b[2] for b in boxes)
        y1 = max(b[3] for b in boxes)
        gate_x = x1 + channel / 2
        x1 += channel
        inner = comparator_guard.CLEARANCE + flavour.width / 2
        centre = (
            (rings.snap(x0 - inner), rings.snap(y0 - inner)),
            (rings.snap(x1 + inner), rings.snap(y1 + inner)),
        )
        if flavour is rings.NWELL:
            # The well contains the ring, not merely the devices: the taps
            # are n+ in n-well, and n+ outside a well is a different device.
            (wx0, wy0), (wx1, wy1) = centre
            pad = flavour.width / 2 + sky130.NWELL_TAP_ENCLOSURE
            rectangle(top, (wx0 - pad, wy0 - pad), (wx1 + pad, wy1 + pad), sky130.NWELL_GDS)
        taps = len(rings.draw(top, centre, flavour))
        for row in group:
            # Every row of a group reports the group's ring, which is what
            # its devices are really tied to. The bulk feed downstream takes
            # the centre's midpoint, and for a pair that midpoint is the
            # shared ring's -- which is the correct y to drop a bulk tie on,
            # not an approximation of two separate ones.
            drawn[row] = {
                "taps": taps,
                "gate_x": rings.snap(gate_x),
                "centre": centre,
                "group": group,
            }
    if not drawn:
        raise ValueError("no rows to ring, so nothing was tied to a rail")
    return drawn
