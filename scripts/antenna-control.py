"""A deliberate antenna violation, as the control for `antenna-check.sh`.

A clean result from an instrument that has never been seen to fail is the
defect this project has catalogued fourteen times. So before any block's
"0 violations" is believed, the same command has to report a violation on a
layout built to have one.

sky130's rule for metal1 is `antenna m1,m2,m3 sidewall 400 2200 400`, and
what it grades is not the area ratio. One minimum transistor under a 60 um
square of metal1, with no via to any higher layer, is 57,000 times the gate
by area and comes out at an **effective ratio of 1371.89 against a limit of
400** -- measured, by running it. So the margin is 3.4x and not the four
orders of magnitude the arithmetic suggests, because `sidewall` grades the
conductor's perimeter against the gate's area and a slab is mostly interior.

Which is the reason that figure is quoted here rather than the area: a
reader shrinking this slab would have believed there were four decimal
orders to spend, and there is a factor of three. Swept, same check:

    slab um      5      10      15      20      30      60
    ratio     clean   clean   clean   457.6   686.2  1371.9

The ratio is linear in the *side*, which is linear in the perimeter and is
the corroboration that `sidewall` means what it says -- doubling the side
quadruples the area and doubles the ratio. So the control stops firing
between 15 and 20 um, and 60 is three times clear of that.
"""

import pathlib
import sys

import gdspy

ROOT = pathlib.Path(__file__).resolve().parents[1]
for part in ("tech", "reference", "model", "layout"):
    sys.path.insert(0, str(ROOT / part))

import sky130  # noqa: E402
from array_bottom import rectangle  # noqa: E402

#: sky130's poly, which `tech/sky130.py` does not declare because nothing in
#: this project draws a transistor by hand -- every device is a PDK gencell.
#: A wrong layer here draws no transistor, so `antennacheck` finds no gate
#: and reports clean -- which `make antenna` fails on, because a control that
#: passes is the one result this control may not produce.
POLY_GDS = (66, 20)

NAME = "antctl"
SLAB = 60.0  # um of metal1 on one minimum gate


def build(path: pathlib.Path, slab: float) -> None:
    gdspy.current_library = gdspy.GdsLibrary(unit=1e-6, precision=1e-9)
    top = gdspy.current_library.new_cell(NAME)

    # One minimum nfet: diffusion crossed by poly, inside nsdm.
    rectangle(top, (0.0, 0.0), (1.5, 0.42), sky130.DIFF_GDS)
    rectangle(top, (0.6, -0.2), (0.75, 0.62), POLY_GDS)
    rectangle(top, (-0.3, -0.3), (1.8, 0.72), sky130.NSDM_GDS)

    # The poly runs out to a licon, and from there a slab of metal1 with no
    # via to metal2 -- so the whole slab's charge has nowhere to go but the
    # gate during the etch.
    rectangle(top, (0.6, 0.62), (0.75, 1.4), POLY_GDS)
    rectangle(top, (0.635, 1.1), (0.805, 1.27), sky130.LICON_GDS)
    rectangle(top, (0.5, 1.0), (1.0, 1.5), sky130.LI_GDS)
    rectangle(top, (0.635, 1.1), (0.805, 1.27), sky130.MCON_GDS)
    rectangle(top, (0.5, 1.0), (0.5 + slab, 1.0 + slab), sky130.METAL1_GDS)

    gdspy.current_library.write_gds(str(path))


if __name__ == "__main__":
    out = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build/antenna/control"
    out.mkdir(parents=True, exist_ok=True)
    build(out / f"{NAME}.gds", SLAB)
    print(f"wrote {out / f'{NAME}.gds'} with a {SLAB} x {SLAB} um metal1 slab on one gate")
