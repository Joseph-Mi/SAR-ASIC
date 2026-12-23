"""A contacted tap ring, in either flavour.

One piece of geometry with the implant swapped, because that is what the
process says it is: `licon.1` and `licon.7` are the same rules for a p-tap
and an n-tap -- Magic words each twice and states the same figure -- and
nsdm's width, spacing and enclosure of the tap equal psdm's to the digit.
Keeping two copies would be keeping one fact twice, which is the defect this
repository keeps finding.

The two differ in what they are *for*, not in how they are drawn. A p-ring
sits in the substrate and ties it to ground. An n-ring sits inside an n-well
and ties it to a supply, and there it is not optional: `nwell.4` says every
well must contain a metal-connected n+ tap, so a row of pfets drawn without
the gencell's own guard is obliged to have one put back around it.
"""

from __future__ import annotations

import dataclasses

import sky130
from array_bottom import rectangle, square


@dataclasses.dataclass(frozen=True)
class Flavour:
    """Which tap ring, named by what it ties."""

    implant: tuple[int, int]
    enclosure: float
    implant_min: float

    @property
    def tap_width(self) -> float:
        """`licon.7` either side of a contact, or the bare tap minimum."""
        return max(
            sky130.TAP_WIDTH_MIN,
            sky130.LICON_SIDE + 2 * sky130.LICON_TAP_ENCLOSURE,
        )

    @property
    def strap_width(self) -> float:
        """`li.5` either side of a contact, or the bare li minimum."""
        return max(
            sky130.LI_WIDTH_MIN,
            sky130.LICON_SIDE + 2 * sky130.LI_LICON_ENCLOSURE,
        )

    @property
    def implant_width(self) -> float:
        return max(self.implant_min, self.tap_width + 2 * self.enclosure)

    @property
    def width(self) -> float:
        """The ring's whole footprint: the widest of the stacked shapes."""
        return max(self.tap_width, self.strap_width, self.implant_width)


#: Substrate, tied to ground.
PSUB = Flavour(sky130.PSDM_GDS, sky130.PSDM_TAP_ENCLOSURE, sky130.PSDM_WIDTH_MIN)

#: Inside an n-well, tied to a supply. Required by `nwell.4`.
NWELL = Flavour(sky130.NSDM_GDS, sky130.NSDM_TAP_ENCLOSURE, sky130.NSDM_WIDTH_MIN)

#: Centre-to-centre of the contacts: the licon and the mcon above it share one
#: pitch, so it must meet whichever spacing is stricter.
CONTACT_PITCH = sky130.LICON_SIDE + max(sky130.LICON_SPACING, sky130.MCON_SPACING)


def snap(value: float) -> float:
    """Round to the manufacturing grid.

    An equal division of an arbitrary span lands between grid points, and the
    first ring drawn here produced 6512 `licon_OFFGRID` and as many
    `ct_OFFGRID` -- the one class of error neither Magic nor the BEOL deck
    reported, so only the FEOL deck stood between it and a clean verdict.
    """
    return round(value / sky130.LAYOUT_GRID) * sky130.LAYOUT_GRID


def frame(cell, centre, half, spec) -> None:
    """Four overlapping bars: a closed loop whose centreline is `centre`."""
    (x0, y0), (x1, y1) = centre
    rectangle(cell, (x0 - half, y0 - half), (x1 + half, y0 + half), spec)
    rectangle(cell, (x0 - half, y1 - half), (x1 + half, y1 + half), spec)
    rectangle(cell, (x0 - half, y0 - half), (x0 + half, y1 + half), spec)
    rectangle(cell, (x1 - half, y0 - half), (x1 + half, y1 + half), spec)


def contact_runs(centre) -> list[tuple[float, float]]:
    """Contact centres all the way round, corners kept exactly.

    `licon.16` -- every tap must be contacted -- is a containment rule, so it
    cannot be satisfied by making a number bigger. A pitch that does not
    divide a side would leave the four turns bare, which is why the walk
    keeps both ends of each side rather than stepping blindly.
    """
    (x0, y0), (x1, y1) = centre

    def walk(lo: float, hi: float) -> list[float]:
        span = hi - lo
        steps = max(1, int(span // CONTACT_PITCH))
        return [snap(lo + span * i / steps) for i in range(steps + 1)]

    points = set()
    for x in walk(x0, x1):
        points.add((x, y0))
        points.add((x, y1))
    for y in walk(y0, y1):
        points.add((x0, y))
        points.add((x1, y))
    return sorted(points)


def draw(cell, centre, flavour: Flavour) -> list[tuple[float, float]]:
    """Draw the ring on `centre`'s centreline; return the contact positions."""
    frame(cell, centre, flavour.implant_width / 2, flavour.implant)
    frame(cell, centre, flavour.tap_width / 2, sky130.TAP_GDS)
    frame(cell, centre, flavour.strap_width / 2, sky130.LI_GDS)
    frame(cell, centre, flavour.strap_width / 2, sky130.METAL1_GDS)
    points = contact_runs(centre)
    for x, y in points:
        square(cell, x, y, sky130.LICON_SIDE, sky130.LICON_GDS)
        square(cell, x, y, sky130.MCON_SIDE, sky130.MCON_GDS)
    return points
