"""The array's substrate guard ring (DD-13).

A closed p+ frame around everything the array draws, contacted along its whole
length and strapped on li and metal1 to `vss` -- the net the dummy tie already
brought to the block, so the ring joins it rather than introducing a second
ground.

Four stacked shapes, each sized by its own layer's rule and each centred on the
same line so the contacts sit in the middle of all of them:

    psdm   the implant, and the widest: it has a minimum width of its own and
           must also overhang the tap either side, which is what binds
    tap     the p+ silicon, wide enough to overhang its contact by `licon.5c`
    li      the local interconnect over the contacts, `li.5` either side
    met1    the strap, drawn at li's width so an mcon is enclosed without
            leaning on a rule the deck states only for "specific cells"

`licon.16` -- every tap must be contacted -- is why the contacts run the whole
perimeter at a fixed pitch rather than sitting at the corners. It is a
containment rule and not a dimension, so it cannot be satisfied by making a
number bigger; it has to be satisfied by the shape of the loop.
"""

from __future__ import annotations

import plates
import rings
import sky130
from array_bottom import metal2_width, rectangle, square
from array_place import Placement

#: How far the ring's inner edge sits from the outermost geometry the array
#: draws. The array's own plates are on met3 and met4 and the ring is on tap,
#: li and met1, so no capacitor rule reaches across the gap; what this has to
#: clear is the met1 row tracks and the met2 trunks of the bottom routing,
#: at their own layers' spacing.
CLEARANCE = max(sky130.METAL1_SPACING, sky130.METAL2_SPACING)

#: Centre-to-centre of the contacts along the ring: the contact plus its
#: spacing, so the run is as densely contacted as `licon.2` allows.
#: the licon and the mcon above it sit on one pitch, so it has to satisfy
#: whichever of the two spacings is stricter -- mcon's 0.19 against licon's
#: 0.17. Spacing them at licon's alone is what Magic's `mcon.2` caught.
rings.CONTACT_PITCH = sky130.LICON_SIDE + max(sky130.LICON_SPACING, sky130.MCON_SPACING)


def add_guard_ring(top, drawn: Placement) -> None:
    """Draw the ring around everything already in `top`, strapped to `vss`."""

    (bx0, by0), (bx1, by1) = top.get_bounding_box()
    half = rings.PSUB.width / 2
    inner = CLEARANCE + half
    centre = (
        (rings.snap(bx0 - inner), rings.snap(by0 - inner)),
        (rings.snap(bx1 + inner), rings.snap(by1 + inner)),
    )

    rings.draw(top, centre, rings.PSUB)

    _join_to_tie(top, centre)


def _join_to_tie(top, centre) -> None:
    """Bring the ring onto the net the dummy tie already carries.

    The ring must not be a *second* ground. Two shapes both labelled `vss` and
    not touching are two nets whatever they are called, and the saved-array
    checker counts nets rather than reading labels, so it is what says so.

    The join is made outside the array, never across it: the tie's trunk is
    the only metal2 out there, so a stub along it crosses nothing, whereas a
    metal1 run inward would pass over every row track in its column -- which
    is the defect that merged all eleven branches into one net when the tie
    itself was first drawn.

    The ring carries no label of its own for the same reason: the trunk's port
    is already on this net, and a second label naming it would be a second
    claim to keep true.
    """
    (_, y0), _ = centre
    label = next(
        (lab for lab in top.labels if lab.text == plates.DUMMY_TIE),
        None,
    )
    if label is None:  # pragma: no cover - the tie always labels its trunk
        raise ValueError(f"no {plates.DUMMY_TIE} terminal to join the ring to")
    x, y = float(label.position[0]), float(label.position[1])
    half = metal2_width() / 2
    # Past the via and not up to it: a stub ending on the via's centre covers
    # half of it, which is `met2.5`.
    overrun = sky130.VIA1_SIDE / 2 + sky130.VIA1_METAL2_ENCLOSURE
    rectangle(top, (x - half, y0 - overrun), (x + half, y), sky130.METAL2_GDS)
    square(top, x, y0, sky130.VIA1_SIDE, sky130.VIA1_GDS)
