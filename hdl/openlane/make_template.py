#!/usr/bin/env python3
"""Derive a per-height DEF pin template for the digital macro from the
vendored TinyTapeout tile template.

Why a derived file and not the vendored one: LibreLane's Odb.ApplyDEFTemplate
copies pin boxes verbatim, so the template's die must be the *macro's* die.
The vendored file is the whole 334.88 x 225.76 um tile; the macro is the top
`DIGITAL_HEIGHT` of it.  The digital pins sit 0.5 um below the tile's top
edge, so in the macro's own frame they sit 0.5 um below *its* top edge --
which is the only transformation applied to them.  Their x, their layer and
their box are copied without change, because the platform says "do not change
the pin sizes or positions".

What is dropped: `ena` (read at the tile top, not by this macro) and `ua[*]`
(the analog pins, on the tile's bottom edge, in the other half).

What is added: the frozen analog boundary of `sar_top`, which the platform's
template cannot name because it is internal to the tile.  Those go on the
macro's bottom edge, facing the analog strip.  Their x is a choice and is
documented as an assumption, not a platform fact.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import plan  # noqa: E402
from tech import template  # noqa: E402

UNITS = 1000
WIDTH_DBU = 334880

#: Pins of the vendored template this macro does not carry.
DROPPED = {"ena"} | {f"ua[{i}]" for i in range(8)}

#: The analog boundary of sar_top, in the order `interface.PORTS` declares it
#: as far as this macro is concerned: the bus, then the phases, then the two
#: latch outputs coming back.
ANALOG_PORTS = [(f"dac_b_o[{i}]", "OUTPUT") for i in range(10)] + [
    ("sample_o", "OUTPUT"),
    ("cmp_clk_o", "OUTPUT"),
    ("force_en_o", "OUTPUT"),
    ("force_hi_o", "OUTPUT"),
    ("cmp_out_i", "INPUT"),
    ("cmp_out_n_i", "INPUT"),
]

#: The box the template draws around a signal pin, in database units relative
#: to the placement point.  Copied rather than invented for the platform pins;
#: reused for the analog ones so the two edges are drawn the same way.
SIGNAL_BOX = (-150, -500, 150, 500)


def analog_x(count: int, height: float) -> list[int]:
    """Where the analog boundary's pins go along the macro's bottom edge.

    Spread evenly across the full width rather than clustered, because the
    array the bus drives spans 274 um of the strip and DD-18's per-branch
    drivers sit at its edge -- so a bus that fans out is what the layout is
    going to want.  It is an assumption either way: nothing in the platform
    or in a drawn block fixes these yet.

    Two things are not assumptions.  Each pin lands on a met4 track, because a
    pin off-track is one the router cannot reach.  And each clears the met4
    power stripes by `plan.STRIPE_KEEPOUT`: the first attempt did not, and
    `dac_b_o[8]` came out shorted to `VGND` -- two routing DRC errors and a
    failed LVS pin match, caught by the gate rather than by reading.
    """
    margin = 10.0
    span = plan.TILE_WIDTH - 2 * margin
    step = span / (count - 1)
    chosen: list[int] = []
    for i in range(count):
        want = margin + i * step
        for nudge in range(0, 40):
            for sign in (1, -1) if nudge else (1,):
                x = plan.on_track(want + sign * nudge * plan.MET4_TRACK_PITCH)
                if not plan.clear_of_stripes(x, height):
                    continue
                if (
                    margin / 2 <= x <= plan.TILE_WIDTH - margin / 2
                    and int(round(x * UNITS)) not in chosen
                ):
                    chosen.append(int(round(x * UNITS)))
                    break
            else:
                continue
            break
        else:
            raise ValueError(f"no met4 track clear of the stripes near x={want}")
    return chosen


def build(height_um: float) -> str:
    height_dbu = int(round(height_um * UNITS))
    top_y = height_dbu - 500
    bottom_y = 500

    placed = []
    for pin in template.pins():
        if pin.declaration in DROPPED:
            continue
        if abs(pin.y - 225.260) > 1e-9:
            raise ValueError(f"{pin.declaration} is not on the tile's top edge: y={pin.y}")
        if abs(plan.on_track(pin.x) - pin.x) > 1e-9:
            raise ValueError(f"{pin.declaration} at x={pin.x} is not on a met4 track")
        if not plan.clear_of_stripes(pin.x, height_um):
            raise ValueError(
                f"the platform's own pin {pin.declaration} at x={pin.x} sits in a met4 power "
                f"stripe at this stripe plan -- the stripes have to move, not the pin"
            )
        x_dbu = int(round(pin.x * UNITS))
        placed.append((pin.declaration, pin.direction, pin.layer, x_dbu, top_y))

    xs = analog_x(len(ANALOG_PORTS), height_um)
    for (name, direction), x_dbu in zip(ANALOG_PORTS, xs, strict=True):
        placed.append((name, direction, "met4", x_dbu, bottom_y))

    seen_x = {}
    for name, _, _, x, y in placed:
        if (x, y) in seen_x:
            raise ValueError(f"{name} and {seen_x[(x, y)]} share a position")
        seen_x[(x, y)] = name

    lines = [
        "VERSION 5.8 ;",
        'DIVIDERCHAR "/" ;',
        'BUSBITCHARS "[]" ;',
        "DESIGN sar_top ;",
        f"UNITS DISTANCE MICRONS {UNITS} ;",
        f"DIEAREA ( 0 0 ) ( {WIDTH_DBU} {height_dbu} ) ;",
        "COMPONENTS 0 ;",
        "END COMPONENTS",
        f"PINS {len(placed)} ;",
    ]
    x0, y0, x1, y1 = SIGNAL_BOX
    for name, direction, layer, x, y in placed:
        lines += [
            f"    - {name} + NET {name} + DIRECTION {direction} + USE SIGNAL",
            "      + PORT",
            f"        + LAYER {layer} ( {x0} {y0} ) ( {x1} {y1} )",
            f"        + PLACED ( {x} {y} ) N ;",
        ]
    lines += ["END PINS", f"NETS {len(placed)} ;"]
    for name, *_ in placed:
        lines.append(f"    - {name} ( PIN {name} ) + USE SIGNAL ;")
    lines += ["END NETS", "END DESIGN", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    height = float(sys.argv[1])
    out = pathlib.Path(sys.argv[2])
    out.write_text(build(height))
    print(f"wrote {out} for a {height} um macro")
