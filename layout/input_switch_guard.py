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


def add_rings(top, arranged, centres, sizes, channel: float = GATE_CHANNEL) -> dict:
    """Draw one ring per row present in the placement.

    Built against the centres Magic *reported* rather than the x the
    placement asked for -- `comparator_guard.row_extent` says why, and it
    is the same reason here: `move to` does not put a cell's centre on the
    coordinate it is handed.
    """
    drawn = {}
    for row in sorted({key for key, _ in arranged.values()}):
        flavour = flavour_of(row)
        x0, y0, x1, y1 = comparator_guard.row_extent(arranged, centres, sizes, row)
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
        drawn[row] = {
            "taps": len(rings.draw(top, centre, flavour)),
            "gate_x": rings.snap(gate_x),
            "centre": centre,
        }
    if not drawn:
        raise ValueError("no rows to ring, so nothing was tied to a rail")
    return drawn
