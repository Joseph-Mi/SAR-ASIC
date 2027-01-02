"""Where a supply stripe can cross the analog strip, and what blocks it.

The supplies are vertical met4, `POWER_STRIPE_WIDTH_DRAWN` wide, running
y = `POWER_STRIPE_INSET_DRAWN` to the same below the tile's top, at x
positions **the project supplies** -- the shape `magic_init_project.tcl` draws
when a designer runs it to start an analog project. The project draws them;
this file used to say the platform painted them at submission, and
`layout/power_stripes.py` has the correction. So a lane is this project's to
choose and clearing one is the half of the work that comes first.

A stripe painted over existing met4 does not fail DRC -- the two merge into a
single legal polygon, which is a short between the supply and whatever that
metal carried. Every deck calls it clean, which is how the comparator once
read 11 nets against 14. So this is measured as geometry and the answer is a
corridor, not a verdict from a deck.

Reported at the width the script draws and at the width electromigration
wants, because they differ and only the first is a platform requirement:
`model/pdn.py` sizes a stripe for this project's own current budget.
"""

import pathlib
import sys

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / part) for part in ("tech", "reference", "model", "layout")]

import pdn  # noqa: E402
import sky130  # noqa: E402
import template  # noqa: E402
import tinytapeout as tt  # noqa: E402

TILE = str(ROOT / "build/tile/sar_tile_draft.gds")
STRIP_WIDTH, STRIP_TOP = template.analog_strip()
STEP = 0.1


def corridors(met4, width, inset, dbu):
    """Vertical lanes of `width` clear of met4 over the stripe's full run."""
    free, x = [], 0.0
    while x + width <= STRIP_WIDTH:
        window = db.Region(
            db.Box(
                int(x / dbu),
                int(inset / dbu),
                int((x + width) / dbu),
                int((STRIP_TOP - inset) / dbu),
            )
        )
        if (met4 & window).is_empty():
            free.append(x)
        x += STEP
    runs = []
    if free:
        start = prev = free[0]
        for v in free[1:]:
            if v - prev > STEP * 1.5:
                runs.append((start, prev + width))
                start = v
            prev = v
        runs.append((start, prev + width))
    return runs


def main():
    layout = db.Layout()
    layout.read(TILE)
    dbu = layout.dbu
    met4 = db.Region(layout.top_cell().begin_shapes_rec(layout.layer(*sky130.METAL4_GDS)))
    met4 = met4 & db.Region(db.Box(0, 0, int(STRIP_WIDTH / dbu), int(STRIP_TOP / dbu)))
    area = met4.area() * dbu * dbu
    print(
        f"met4 in the analog strip: {met4.count()} shapes, {area:,.0f} um2 "
        f"of {STRIP_WIDTH * STRIP_TOP:,.0f} ({100 * area / (STRIP_WIDTH * STRIP_TOP):.1f}%)"
    )
    print(
        f"the platform draws {tt.POWER_STRIPE_WIDTH_DRAWN} um wide over "
        f"y {tt.POWER_STRIPE_INSET_DRAWN} .. {225.76 - tt.POWER_STRIPE_INSET_DRAWN}, "
        f"at x positions this project supplies"
    )
    met4_spec = sky130.conductor("met4", "max")
    em = pdn.width_for_current(tt.I_PDN_DROP, met4_spec.dc)
    print(f"electromigration at this project's budget wants {em:.2f} um\n")

    for width, label in (
        (tt.POWER_STRIPE_WIDTH_MIN, "the specification's floor"),
        (tt.POWER_STRIPE_WIDTH_DRAWN, "what the script draws"),
        (em, "what electromigration wants"),
    ):
        runs = corridors(met4, width, tt.POWER_STRIPE_INSET_DRAWN, dbu)
        wide = [(a, b) for a, b in runs if b - a >= 2 * width + sky130.METAL4_SPACING]
        print(f"  {width:5.2f} um -- {label}")
        if not runs:
            print("      no corridor: no supply stripe can cross the strip\n")
            continue
        for a, b in sorted(runs, key=lambda r: -(r[1] - r[0]))[:4]:
            room = "holds both stripes" if (a, b) in wide else ""
            print(f"      x {a:8.2f} .. {b:8.2f}  ({b - a:6.2f} um)  {room}")
        print()


if __name__ == "__main__":
    main()
