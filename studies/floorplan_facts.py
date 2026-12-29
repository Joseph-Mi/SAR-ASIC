"""Every number `floorplan.png` is drawn from, as text a digest can be taken of.

`docs/img/MANIFEST.txt` records what each committed figure was drawn from, so
that a figure which no longer agrees with its data says so. For seven of the
eight figures the inputs are files and hashing the files is exactly right:
the drawing code and the committed baselines are what they draw.

The floorplan diagram is the exception, and it has cried wolf three times.
Its inputs are not files, they are *answers* -- the die and the split from
`template`, the blocks and the areas from `floorplan`, each computed at draw
time from the vendored DEF and the ledger. Hashing those modules whole makes
every edit to either one a stale figure, and both are among the most-edited
files here: a docstring, a new function, a renamed local, none of which can
move a pixel. `tech/template.py` staled this figure twice in two days for
exactly that reason, and the second time the figure redrew byte-identical.

So this module answers with the numbers instead. The manifest digests what
the figure *reads* rather than the files it reads them from, which is the
rule this repository already states for a committed measurement -- record the
setting, not the name of the rule that chose it. A refactor that moves no
number moves no digest; a DEF, a ledger entry or a split that moves does,
because the answer moves with it.

What makes that safe rather than merely quieter is a control:
`tests/test_readme_figures.py` reads the drawing module and fails if it
reaches for anything of `template`'s or `floorplan`'s that is not recorded
here. The hazard of a narrower provenance is that it stops noticing, so the
thing to hold is the coverage and not the count.

Standard library only, and it imports only `tech`, so `--check` keeps the
property that every CI job can run it with no plotting stack and no PDK.
"""

from __future__ import annotations

import floorplan
import template
from interface import PORTS

#: The three analog pins, which cross the tile's edge rather than the
#: internal boundary and are therefore not counted among the wires below.
#: Here rather than in the drawing because the count and the labels have to
#: be the same three, and two tuples cannot be held to each other.
ANALOG_PINS = ("vin", "vref", "vcm")


def boundary_signals() -> tuple[int, int]:
    """Wires down to the analog half and back up, from the frozen interface."""
    down = sum(p.width for p in PORTS if p.direction == "in" and p.name not in ANALOG_PINS)
    up = sum(p.width for p in PORTS if p.direction == "out")
    return down, up


#: Dimensions are written to the nanometre. Every figure in this project is
#: drawn from micrometres with three decimals, and the database unit is
#: 0.001 um, so a difference finer than this is not a difference a layout
#: can hold.
PLACES = 3


def facts() -> list[str]:
    """One line per quantity, in a fixed order, independent of dict order."""
    die_w, die_h = template.die_area()
    strip_w, strip_h = template.analog_strip()
    out = [
        f"die {die_w:.{PLACES}f} x {die_h:.{PLACES}f}",
        f"split {template.DIGITAL_HEIGHT:.{PLACES}f}",
        f"strip {strip_w:.{PLACES}f} x {strip_h:.{PLACES}f}",
        f"strip_area {floorplan.strip_area():.{PLACES}f}",
        f"drawn_area {floorplan.drawn_area():.{PLACES}f}",
        f"utilisation {floorplan.utilisation():.6f}",
        "wires {} down {} up".format(*boundary_signals()),
        "dac_estimate "
        + " ".join(f"{v:.{PLACES}f}" for v in floorplan.DAC_ESTIMATE_UM2),
    ]
    for block in floorplan.drawn():
        out.append(
            f"block {block.name} {block.drawn[0]:.{PLACES}f} x {block.drawn[1]:.{PLACES}f}"
        )
    for pin in template.pins():
        out.append(
            f"pin {pin.declaration} {pin.direction} {pin.layer} "
            f"{pin.x:.{PLACES}f} {pin.y:.{PLACES}f}"
        )
    return out


def text() -> str:
    """The facts as one block of text, which is what the digest is taken of."""
    return "\n".join(facts()) + "\n"
