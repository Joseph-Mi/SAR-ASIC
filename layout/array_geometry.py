"""Routing dimensions derived from process rules for contacted MiM units.

Contract: a bottom contact sits outside capm; channel spacing accounts for
via landings, not just the narrower minimum metal width.
"""

from __future__ import annotations

import math

import sky130

ROUNDING_TOLERANCE = 1e-9


def on_grid(value: float, multiple: int = 1) -> float:
    """Round upward, allowing for floating-point error at an exact grid point."""
    step = multiple * sky130.LAYOUT_GRID
    return math.ceil(value / step - ROUNDING_TOLERANCE) * step


def metal1_width() -> float:
    return on_grid(sky130.VIA1_SIDE + 2 * sky130.VIA_LANDING_ENCLOSURE, multiple=2)


def metal2_width() -> float:
    return on_grid(
        max(sky130.VIA1_SIDE, sky130.VIA2_SIDE) + 2 * sky130.VIA_LANDING_ENCLOSURE, multiple=2
    )


def track_pitch() -> float:
    return on_grid(
        max(metal1_width(), metal2_width()) + max(sky130.METAL1_SPACING, sky130.METAL2_SPACING),
        multiple=2,
    )


def bottom_offset() -> float:
    """Distance left of capm to the bottom contact centre."""
    return on_grid(sky130.MIM_VIA2_SPACING + sky130.VIA2_SIDE / 2)


def contact_reach() -> float:
    """How far the contacted bottom metal projects left of capm."""
    return on_grid(bottom_offset() + sky130.VIA2_SIDE / 2 + sky130.VIA2_METAL3_ENCLOSURE)


def pitch_x(side: float) -> float:
    return on_grid(
        max(sky130.mim_pitch(side), side + contact_reach() + sky130.MIM_METAL_SPACING), multiple=2
    )


#: Metal1 lanes reserved in every row's pitch.
#:
#: This is the quantity the row pitch is made of, and it used to be
#: `n_bits + 1` -- one lane per *electrical owner*, the ten weighted branches
#: plus the terminating capacitor, handed to every row whether or not that row
#: holds a unit of that branch. At ten bits that is eleven lanes, and measured
#: over the committed `PLACEMENT_BLOCK` = 16 placement the busiest row holds
#: **eight** distinct branches (0,1,2,3,4,7,8,9 -- the whole LSB chunk lands in
#: one row) while most hold three or four. So three lanes a row were reserved
#: and never used, and since `pitch_y` is routing-bound rather than
#: plate-bound -- `max(mim_pitch(side), lanes * track_pitch())`, where the
#: capacitor term loses at every drawable unit size -- those three lanes were
#: 18% of the array's height.
#:
#: Eight is a fixed point and not a free parameter. Shrinking the pitch gives
#: more rows, which gives fewer columns per row, which changes how many
#: branches land in a row: 11 -> 8 lanes takes the field from 17 rows x 71
#: columns to 23 x 51, and at 51 columns a row the busiest still needs 8 (7
#: branches plus the dummy tie's lane, which `route_dummy_tie` borrows rather
#: than adding). Seven also closes DRC and is 2,197 um2 smaller, and is not
#: taken: at seven the demand is *exactly* seven, so row 1 has no spare lane
#: at all, and two MiM spacing rules come to 0.09 um of margin. Eight keeps a
#: lane in hand. `test_array_lanes.py` pins the fixed point and fails if the
#: demand ever exceeds what is reserved.
ROW_LANES = 8

#: The lane a row's first branch takes; the rest follow upward.
#:
#: Not zero, and which lane a wire is on is a linearity term. The row's lanes
#: span +-1.785 um about the plate centre and the bottom plate's metal3 covers
#: only +-1.14, so the outer lanes are exposed to the top plate and cost about
#: 0.3 to 0.5 fF more per row segment than the inner ones. Packing from lane 0
#: put the light branches out there and the MSB, which ranks last, under the
#: plate: p_k / 2^k then spread from 0.365 (b9) to 0.399 and a code folded.
#: Measured by extraction at PLACEMENT_BLOCK = 16, worst DNL by first lane:
#: 0 -> -1.416, 1 -> -0.907, 2 -> -0.307, 3 -> -0.102 (INL 0.179 p-p). A row
#: too full to start here is pushed down to fit.
FIRST_LANE = 3


def pitch_y(lanes: int, side: float) -> float:
    """Row pitch for `lanes` reserved metal1 tracks under a `side` plate.

    Takes a lane count rather than a resolution because the two stopped being
    the same number: a row reserves what its own branches need, not one track
    per branch in the array.
    """
    return on_grid(max(sky130.mim_pitch(side), lanes * track_pitch()))


#: Vertical pitch of the branch ports on the right face.
#:
#: The trunks step one `track_pitch` (0.51) in x, which is legal for metal2 and
#: not for the metal3 wire an inter-block router leaves on: two of those need
#: width plus spacing, 0.6. Spreading the ports in y instead costs no area, and
#: 2.0 rather than 0.6 leaves the router room for a via3 landing on each.
PORT_PITCH = 2.0


def port_side() -> float:
    """Width of a port's metal3 stub: a via2 landing with its wider enclosure."""
    return on_grid(sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL3_ENCLOSURE_ADJACENT, multiple=2)


def output_margin(n_bits: int) -> float:
    return sky130.MIM_METAL_SPACING + (n_bits + 1) * track_pitch() + metal2_width()
