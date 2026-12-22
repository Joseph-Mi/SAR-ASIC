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
CONTACT_PITCH = sky130.LICON_SIDE + max(sky130.LICON_SPACING, sky130.MCON_SPACING)


def tap_width() -> float:
    """`licon.5c` either side of a contact, or the bare tap minimum."""
    return max(sky130.TAP_WIDTH_MIN, sky130.LICON_SIDE + 2 * sky130.LICON_TAP_ENCLOSURE)


def strap_width() -> float:
    """`li.5` either side of a contact, or the bare li minimum."""
    return max(sky130.LI_WIDTH_MIN, sky130.LICON_SIDE + 2 * sky130.LI_LICON_ENCLOSURE)


def implant_width() -> float:
    """`PSDM_TAP_ENCLOSURE` either side of the tap, or psdm's own minimum."""
    return max(sky130.PSDM_WIDTH_MIN, tap_width() + 2 * sky130.PSDM_TAP_ENCLOSURE)


def width() -> float:
    """The ring's whole footprint: the widest of the stacked shapes.

    Equal to `sky130.guard_ring_width()` by construction, and a test holds the
    two together -- the rule layer states what the process allows and this
    module states what is drawn, and they are allowed to be different files
    but not different numbers.
    """
    return max(tap_width(), strap_width(), implant_width())


def _snap(value: float) -> float:
    """Round to the manufacturing grid.

    Needed because the contact walk divides a side into equal steps, and an
    equal division of an arbitrary span lands between grid points: the first
    ring drew 6512 `licon_OFFGRID` and as many `ct_OFFGRID`, which is the one
    class of error neither Magic nor the BEOL deck reported.
    """
    grid = sky130.LAYOUT_GRID
    return round(value / grid) * grid


def _frame(cell, centre, half, spec) -> None:
    """Four overlapping bars: a closed loop of `spec`, 2*`half` wide, whose
    centreline is the rectangle `centre`."""
    (x0, y0), (x1, y1) = centre
    rectangle(cell, (x0 - half, y0 - half), (x1 + half, y0 + half), spec)
    rectangle(cell, (x0 - half, y1 - half), (x1 + half, y1 + half), spec)
    rectangle(cell, (x0 - half, y0 - half), (x0 + half, y1 + half), spec)
    rectangle(cell, (x1 - half, y0 - half), (x1 + half, y1 + half), spec)


def _contact_runs(centre) -> list[tuple[float, float]]:
    """Contact centres all the way round the centreline, corners included.

    Walks each side at `CONTACT_PITCH` and keeps the corners exactly, so the
    loop closes rather than leaving the four turns bare -- which is where a
    pitch that does not divide the side would otherwise leave a gap, and
    `licon.16` does not forgive one.
    """
    (x0, y0), (x1, y1) = centre

    def walk(lo: float, hi: float) -> list[float]:
        span = hi - lo
        steps = max(1, int(span // CONTACT_PITCH))
        return [_snap(lo + span * i / steps) for i in range(steps + 1)]

    points = set()
    for x in walk(x0, x1):
        points.add((x, y0))
        points.add((x, y1))
    for y in walk(y0, y1):
        points.add((x0, y))
        points.add((x1, y))
    return sorted(points)


def add_guard_ring(top, drawn: Placement) -> None:
    """Draw the ring around everything already in `top`, strapped to `vss`."""

    (bx0, by0), (bx1, by1) = top.get_bounding_box()
    half = width() / 2
    inner = CLEARANCE + half
    centre = (
        (_snap(bx0 - inner), _snap(by0 - inner)),
        (_snap(bx1 + inner), _snap(by1 + inner)),
    )

    _frame(top, centre, implant_width() / 2, sky130.PSDM_GDS)
    _frame(top, centre, tap_width() / 2, sky130.TAP_GDS)
    _frame(top, centre, strap_width() / 2, sky130.LI_GDS)
    _frame(top, centre, strap_width() / 2, sky130.METAL1_GDS)

    for x, y in _contact_runs(centre):
        square(top, x, y, sky130.LICON_SIDE, sky130.LICON_GDS)
        square(top, x, y, sky130.MCON_SIDE, sky130.MCON_GDS)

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
