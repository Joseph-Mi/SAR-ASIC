"""Can a supply stripe cross the analog strip?

`tinytapeout.POWER_STRIPE_LAYER` is met4 and the stripes run **vertically,
spanning the tile**, at least `POWER_STRIPE_WIDTH_MIN` wide and stopping no
more than `POWER_STRIPE_INSET_MAX` from each edge. The analog blocks route on
met4 too -- the array's top plate is met4 -- so the question is whether any
vertical corridor of that width is free of met4 across the whole strip.

Measured off the assembled tile rather than argued from the blocks, because
it is a property of the placement and not of any one block.
"""

import pathlib
import sys

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / part) for part in ("tech", "reference", "model", "layout")]
import sky130  # noqa: E402
import template  # noqa: E402
import tinytapeout as tt  # noqa: E402

TILE = str(ROOT / "build/tile/sar_tile_draft.gds")
#: Read rather than restated: the strip's height is arithmetic on the
#: declared split, and a budget checked against a number in a file is
#: checked against nothing.
STRIP_WIDTH, STRIP_TOP = template.analog_strip()

layout = db.Layout()
layout.read(TILE)
top = layout.top_cell()
dbu = layout.dbu
met4 = db.Region(top.begin_shapes_rec(layout.layer(*sky130.METAL4_GDS)))

# Only the analog strip: the macro has its own met4 and its own PDN rules.
strip = db.Region(db.Box(0, 0, int(STRIP_WIDTH / dbu), int(STRIP_TOP / dbu)))
met4 = met4 & strip
print(
    f"met4 in the analog strip: {met4.count()} shapes, "
    f"{met4.area() * dbu * dbu:,.0f} um2 of {STRIP_WIDTH * STRIP_TOP:,.0f}"
)

want = tt.POWER_STRIPE_WIDTH_MIN
inset = tt.POWER_STRIPE_INSET_MAX
print(f"a stripe is >= {want} um wide, vertical, stopping <= {inset} um from each edge\n")

# Sweep a window of the required width across the strip and ask whether the
# met4 inside it leaves a vertical corridor. A stripe may stop `inset` from
# each edge, so it must be clear from y=inset to y=STRIP_TOP-inset.
step = 0.1
must_clear = db.Region(db.Box(0, int(inset / dbu), 1, int((STRIP_TOP - inset) / dbu)))
free = []
x = 0.0
while x + want <= STRIP_WIDTH:
    window = db.Region(
        db.Box(
            int(x / dbu), int(inset / dbu), int((x + want) / dbu), int((STRIP_TOP - inset) / dbu)
        )
    )
    if (met4 & window).is_empty():
        free.append(x)
    x += step

print(f"corridors {want} um wide that are met4-free over y {inset}..{STRIP_TOP - inset}:")
if not free:
    print("  NONE -- no supply stripe can cross the analog strip at this placement")
else:
    runs, start, prev = [], free[0], free[0]
    for v in free[1:]:
        if v - prev > step * 1.5:
            runs.append((start, prev + want))
            start = v
        prev = v
    runs.append((start, prev + want))
    for a, b in runs:
        print(f"  x {a:8.2f} .. {b:8.2f}   ({b - a:6.2f} um wide)")
    print(f"\n  {len(runs)} corridor(s); the platform paints two stripes (VDPWR, VGND)")
