#!/bin/sh
# Metal pattern density on the tile, which no DRC run in this project has
# ever asked for.
#
# The deck ships with the PDK and `sak-drc.sh` knows how to run it -- at
# `-l regular`. Every DRC call here takes the default, which is `macro`, and
# macro sets `SKY130_DENSITY=0`. That is the right level for a block, since
# density is a property of a die and not of a cell, and it is the wrong one
# for the tile, which IS the die. (The script's own help also says macro
# "skips chip-level density and antenna"; there is no antenna deck among the
# five KLayout decks at all, which is the finding `antenna-check.sh` exists
# for.)
#
# **What the deck grades is the empty fraction, not the metal fraction.**
# `met_min_ca_density.lydrc` computes `1 - metal_area/boundary_area` per
# layer and fails below a floor -- 0.4 for li1 through met4, 0.24 for met5 --
# so these are MAXIMUM metal density rules wearing a minimum's name, and a
# tile fails them by being too full rather than too empty. Reading the name
# the other way round sends a reader looking for fill to add.
#
#   OUT=build/tile/density GDS=build/tile/sar_tile_routed.gds \
#       sh scripts/density-check.sh
#
# Exits non-zero when a layer is under its floor, so it can be a gate.
set -eu

: "${GDS:?set GDS to the layout to check}"
: "${OUT:=build/tile/density}"
BLOCK=$(basename "$GDS" .gds)
mkdir -p "$OUT"
GDS=$(cd "$(dirname "$GDS")" && pwd)/$(basename "$GDS")
OUT=$(cd "$OUT" && pwd)

DECK="$PDK_ROOT/$PDK/libs.tech/klayout/drc/met_min_ca_density.lydrc"
test -f "$DECK" || { echo "no density deck at $DECK"; exit 2; }

# Absolute, because the deck resolves `$report` against the input's own
# directory and a relative path is appended to it twice -- which fails
# *after* every density has been computed and printed, so the run looks
# finished and leaves no report.
klayout -b -rd input="$GDS" -rd report="$OUT/$BLOCK.density.xml" -r "$DECK" \
    > "$OUT/$BLOCK.density.log" 2>&1 || true

grep -q '_ca_density is' "$OUT/$BLOCK.density.log" || {
    echo "the density deck did not run on $BLOCK -- see $OUT/$BLOCK.density.log" >&2
    exit 2; }

# **The denominator and the numerator have to be the same region, and the
# deck does not check that.** It computes `1 - metal_area / boundary_area`
# with the metal summed over the WHOLE layout and the boundary read from
# layer 235/4, and it never clips the one to the other. So a layout whose
# 235/4 covers part of itself divides one region's metal by another region's
# area and prints a number in [0,1] that is not a density of anything.
#
# Which is what this tile does. The only 235/4 in it belongs to the imported
# `sar_top` macro -- the digital half, 334.88 x 70.00 um at y 155.76 -- while
# every analog block sits below y 95.76 and contributes all the metal. Run
# against it, li1 reported 60.37% and met1 61.67%, both "over" a 60%
# ceiling, and both are the analog strip's metal over the digital half's
# area. The first run of this script reported exactly that and it was wrong
# in the way this project keeps a list of: the instrument answered, and what
# it answered was about itself.
python3 - "$GDS" <<'PY' || exit $?
import sys

import klayout.db as db

layout = db.Layout()
layout.read(sys.argv[1])
top = layout.top_cell()
boundary = db.Region(top.begin_shapes_rec(layout.layer(235, 4))).merged()
if boundary.is_empty():
    print("  no 235/4 boundary: the deck would divide by zero", file=sys.stderr)
    sys.exit(2)
# Every layer the deck sums, by the same wildcards it uses.
metal = db.Region()
for spec in ((67, 20), (68, 20), (69, 20), (70, 20), (71, 20), (72, 20)):
    metal += db.Region(top.begin_shapes_rec(layout.layer(*spec)))
outside = (metal.merged() - boundary).area() * layout.dbu**2
if outside > 0:
    b = boundary.bbox().to_dtype(layout.dbu)
    print(
        f"  {outside:.1f} um2 of metal lies outside the 235/4 boundary {b},"
        "\n  so the deck is dividing this layout's metal by part of its own"
        "\n  area. Draw the boundary over the whole die before believing a"
        "\n  density from it.",
        file=sys.stderr,
    )
    sys.exit(2)
PY

# The floors come out of the deck, not out of this script. A rule restated
# here is a rule that can disagree with the one being run.
bad=0
for layer in li1 m1 m2 m3 m4 m5; do
    floor=$(sed -n "s/.*if ${layer}_ca_density &lt; \([0-9.]*\).*/\1/p" "$DECK" | head -1)
    value=$(sed -n "s/^${layer}_ca_density is \(.*\)$/\1/p" "$OUT/$BLOCK.density.log" | head -1)
    test -n "$floor" || { echo "no floor for $layer in the deck"; exit 2; }
    test -n "$value" || { echo "no $layer density in the log"; exit 2; }
    verdict=$(awk -v v="$value" -v f="$floor" 'BEGIN{print (v < f) ? "OVER" : "ok"}')
    [ "$verdict" = OVER ] && bad=1
    printf '  %-4s empty %7.4f  floor %4.2f  metal %6.2f%%  %s\n' \
        "$layer" "$value" "$floor" \
        "$(awk -v v="$value" 'BEGIN{printf "%.2f", 100*(1-v)}')" "$verdict"
done

echo "density on $BLOCK: $( [ "$bad" -eq 0 ] && echo "every layer inside its floor" \
    || echo "a layer carries more metal than the die allows" )"
exit $bad
