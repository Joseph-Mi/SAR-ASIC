#!/usr/bin/env python3
"""The one statement of the compliant floorplan, so the config and the pin
template cannot disagree about it.

Every number here has a source and the source is in the comment.  Two of them
are choices rather than facts, and they say so.
"""

from __future__ import annotations

import os

# -- the tile, read from layout/tt_analog_2x2.def via tech.template ----------
TILE_WIDTH = 334.88
TILE_HEIGHT = 225.76

# -- the core margins.  Taken from the recovered run's resolved CORE_AREA
#    ([6, 6, 328.88, 74] at a 80 um die) so this walk's 80 um row is
#    comparable to the one measurement the record already has.  LibreLane's
#    own default rule (12 x met2 pitch sideways, 4 rows top and bottom) would
#    spend 21.8 um of every die on margin, which at a 55 um die is 40% of it.
CORE_MARGIN_X = 6.0
CORE_MARGIN_Y = 6.0
ROW_HEIGHT = 2.72  # sky130_fd_sc_hd site height

# -- power.  tinytapeout.com/specs/analog: "Power pins need to be vertical
#    stripes on met4 layer", minimum width 1.2 um, starting within the bottom
#    10 um and reaching the top 10 um of the module.  Width, pitch, offset and
#    spacing are LibreLane's defaults, kept because the platform states no
#    pitch rule; the pitch is therefore an ASSUMPTION of this measurement.
PDN_VWIDTH = float(os.environ.get("SAR_PDN_VWIDTH", 1.6))
PDN_VPITCH = float(os.environ.get("SAR_PDN_VPITCH", 153.6))
PDN_VOFFSET = 16.32
PDN_VSPACING = 1.7

# -- met4's own X track grid, from
#    $PDK_ROOT/sky130A/libs.tech/librelane/sky130_fd_sc_hd/tracks.info
MET4_TRACK_OFFSET = 0.46
MET4_TRACK_PITCH = 0.92

#: How far a met4 pin's centre must stay from a stripe's centre.  Half the
#: stripe (0.8) + met4's minimum spacing (0.3) + half the pin (0.15) = 1.25;
#: 3.0 is that with room for the pin's via landing.  Measured need: without
#: it, dac_b_o[8] shorted to VGND and the run failed DRC and LVS.
STRIPE_KEEPOUT = 3.0


def core_area(height: float) -> list[float]:
    """The core rectangle at a given die height, rows kept whole."""
    span = height - 2 * CORE_MARGIN_Y
    rows = int(span / ROW_HEIGHT + 1e-9)
    return [
        CORE_MARGIN_X,
        CORE_MARGIN_Y,
        TILE_WIDTH - CORE_MARGIN_X,
        CORE_MARGIN_Y + rows * ROW_HEIGHT,
    ]


def stripe_centres(height: float) -> list[float]:
    """Where OpenROAD puts the met4 power stripes, in micrometres.

    The offset is measured from the core's left edge and each pitch carries a
    pair (power then ground) separated by width + spacing -- read off the
    recovered 80 um run's own SPECIALNETS rather than guessed.
    """
    x0, _, x1, _ = core_area(height)
    centres = []
    x = x0 + PDN_VOFFSET
    while x <= x1:
        centres.append(x)
        partner = x + PDN_VWIDTH + PDN_VSPACING
        if partner <= x1:
            centres.append(partner)
        x += PDN_VPITCH
    return centres


def on_track(x: float) -> float:
    """The nearest met4 X track to `x`."""
    k = round((x - MET4_TRACK_OFFSET) / MET4_TRACK_PITCH)
    return round(MET4_TRACK_OFFSET + k * MET4_TRACK_PITCH, 6)


def clear_of_stripes(x: float, height: float) -> bool:
    return all(abs(x - c) >= STRIPE_KEEPOUT for c in stripe_centres(height))


if __name__ == "__main__":
    for h in (80.0, 70.0, 60.0, 55.0, 50.0):
        print(f"{h:5.1f}  core={core_area(h)}  stripes={[round(c, 2) for c in stripe_centres(h)]}")
