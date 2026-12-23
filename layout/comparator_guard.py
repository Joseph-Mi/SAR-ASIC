"""The comparator's two row rings.

One per well, which is the point of dropping the gencell's per-device
`guard`: seventeen rings is what made the first placement three times too
wide and left the matched pair 7.4 um apart.

* The **n-row** sits in the substrate, so its ring is p+ tapped to `vss`.
* The **p-row** sits in an n-well, so its ring is n+ tapped to `vdd`, and
  `nwell.4` makes it compulsory rather than advisable -- every well must
  contain a metal-connected n+ tap.

The well is drawn here as one rectangle over the whole row, and that is what
fixes `nwell.2a`. Each pfet arrives from the gencell carrying a well of its
own; at a diffusion-spacing pitch those wells land too close to be legal and
too far to merge, which is the band the rule forbids. Overlapping shapes on
one layer are one shape, so a rectangle across the row dissolves the
question rather than tuning a gap until it passes.
"""

from __future__ import annotations

import rings
import sky130
from array_bottom import rectangle

#: Devices to the ring's inner edge.
#: Devices to the ring's inner edge. It has to clear the devices' own
#: contacts, not their diffusion: a device brings li, licon, mcon and metal1
#: right to its edge, and the ring brings the same four. So this is the
#: worst of those spacings with room to spare, found by DRC rather than
#: derived -- 0.6 put ring contacts inside device contacts 61 times.
CLEARANCE = (
    max(
        sky130.LI_SPACING,
        sky130.MCON_SPACING,
        sky130.LICON_SPACING,
        sky130.METAL1_SPACING,
        sky130.DIFFTAP_SPACING,
    )
    + 0.3
)


def _bounds(points):
    xs = [x for x, _ in points]
    ys = [y for _, y in points]
    return min(xs), min(ys), max(xs), max(ys)


def row_extent(arranged, centres, sizes, kind):
    """The rectangle a row's devices occupy.

    Built from the centres Magic *reported*, not from the x the arrangement
    asked for. `move to` does not place a cell's centre at the coordinate it
    is given, so the two differ -- and a ring drawn against the request
    rather than the result lands on top of its own devices, which is exactly
    what the first attempt did: 170 errors, mostly ring contacts inside
    device contacts.
    """
    corners = []
    for name, (row, _) in arranged.items():
        if row != kind:
            continue
        cx, cy = centres[name]
        w, h = sizes[name][:2]
        corners += [(cx - w / 2, cy - h / 2), (cx + w / 2, cy + h / 2)]
    if not corners:
        raise ValueError(f"no devices in the {kind}-row")
    return _bounds(corners)


def add_rings(top, arranged, centres, sizes) -> dict:
    """Draw a ring per row the block has, and the p-row's well.

    Per row that is *there*: a block of one flavour has no row for the other,
    and the comparator -- which has both -- could afford to assume the pair.
    `row_extent` raises on an absent row rather than returning an empty one,
    which is the right refusal and is why this reads the rows off the
    placement instead of being told them.

    Returns what was drawn, keyed by row.
    """
    present = {row for row, _ in arranged.values()}
    drawn = {}
    for kind, flavour in (("n", rings.PSUB), ("p", rings.NWELL)):
        if kind not in present:
            continue
        x0, y0, x1, y1 = row_extent(arranged, centres, sizes, kind)
        inner = CLEARANCE + flavour.width / 2
        centre = (
            (rings.snap(x0 - inner), rings.snap(y0 - inner)),
            (rings.snap(x1 + inner), rings.snap(y1 + inner)),
        )
        if flavour is rings.NWELL:
            # The well has to contain the ring, not merely the devices: the
            # taps are n+ in n-well, and n+ outside a well is a different
            # device entirely.
            (wx0, wy0), (wx1, wy1) = centre
            pad = flavour.width / 2 + sky130.NWELL_TAP_ENCLOSURE
            rectangle(
                top,
                (wx0 - pad, wy0 - pad),
                (wx1 + pad, wy1 + pad),
                sky130.NWELL_GDS,
            )
        drawn[kind] = len(rings.draw(top, centre, flavour))
    return drawn
