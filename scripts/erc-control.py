"""A deliberate electrical error, as the control for `erc-check.sh`.

The reason to have one is the reason the antenna control exists: an
instrument that has never been seen to fail reports a pass the same way it
reports a clean block. `extract warn` prints *nothing at all* when there is
nothing to say, so silence is also what a tcl error, a wrong cell name and a
failed extraction produce.

The error drawn here is the one the check is for. Two metal1 squares that do
not touch, each carrying the label `vdd`, are two nodes with one name: the
layout says `vdd` is a net and the geometry says it is two. On silicon that
is an **open**, and nothing else in this project's gates can see it -- DRC
grades shapes, and LVS sees it only where the net reaches the schematic, so
an internal one passes.

A second pair, `vss`, is drawn touching, as the control's own control: the
check must warn about the pair that is apart and not about the pair that is
joined, or what it is reporting is "two shapes with a label" rather than a
node count.
"""

import pathlib
import sys

import gdspy

ROOT = pathlib.Path(__file__).resolve().parents[1]
for part in ("tech", "reference", "model", "layout"):
    sys.path.insert(0, str(ROOT / part))

import sky130  # noqa: E402
from array_bottom import rectangle  # noqa: E402

NAME = "ercctl"

#: Comfortably over met1's spacing, so the gap is a gap and not a DRC
#: question: what is under test is how many nodes Magic counts.
GAP = 2.0
SIDE = 2.0

#: How far the second `vss` square sits from the first. Three quarters of a
#: side rather than a half, so the two overlap by half a micrometre and each
#: square's centre -- where `_named` puts its label -- lies strictly inside
#: that square and outside the other. At a half the two centres land on each
#: other's edge, which leaves "which square does this name sit on" to a
#: boundary convention.
VSS_OFFSET = SIDE * 0.75


def _named(top, lower, name: str) -> None:
    x, y = lower
    rectangle(top, (x, y), (x + SIDE, y + SIDE), sky130.METAL1_GDS)
    top.add(
        gdspy.Label(
            name,
            (x + SIDE / 2, y + SIDE / 2),
            layer=sky130.METAL1_LABEL_GDS[0],
            texttype=sky130.METAL1_LABEL_GDS[1],
        )
    )


def build(path: pathlib.Path) -> None:
    gdspy.current_library = gdspy.GdsLibrary(unit=1e-6, precision=1e-9)
    top = gdspy.current_library.new_cell(NAME)

    # Two nodes, one name: the error.
    _named(top, (0.0, 0.0), "vdd")
    _named(top, (SIDE + GAP, 0.0), "vdd")

    # One node, one name, drawn as two overlapping squares: the control's
    # control. A check that counts shapes warns here too, and must not.
    _named(top, (0.0, SIDE + GAP), "vss")
    _named(top, (VSS_OFFSET, SIDE + GAP), "vss")

    gdspy.current_library.write_gds(str(path))


if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build/erc/control"
    out.mkdir(parents=True, exist_ok=True)
    build(out / f"{NAME}.gds")
    print(f"wrote {out / f'{NAME}.gds'}: vdd on two nodes, vss on one")
