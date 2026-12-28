#!/bin/sh
# Metal pattern density on a drawn block, which nothing here had ever run.
#
# sky130A states density two ways and only one of them is answerable at block
# scope. Both were read out of the PDK rather than recalled:
#
#   * MAXIMUM, as a complementary area. `klayout/drc/met_min_ca_density.lydrc`
#     computes `ca = 1 - (drawing + fill) / area(235/4)` over the WHOLE
#     boundary and fires when `ca` is under 0.4 for li1 and metal1..4 and
#     under 0.24 for metal5 -- that is, when a layer covers more than 60% of
#     the block, or metal5 more than 76%. This is what the script below runs.
#
#   * MINIMUM, 35% for li and metal1..4 and 45% for metal5, in
#     `magic/check_density.py`, measured in a 700 x 700 um window stepped by
#     70 um. That script refuses anything smaller than one window
#     (`xtiles < 10 or ytiles < 10`, line 396), and the whole Tiny Tapeout
#     tile is 334.88 x 225.76 um -- under half a window on each axis. So a
#     minimum-density figure for a 368 um2 block is not a quantity the
#     process defines, and filling a block to 35% locally would add metal
#     over its own signals to satisfy a rule evaluated over an area 1,300
#     times larger. Minimum density is the shuttle's, at chip assembly.
#
# `sak-drc.sh` runs the maximum deck only at `-l regular`, and at that level
# it also runs Magic with `--antenna`; the default `macro` level skips both.
#
#   OUT=build/<name>/density GDS=build/layout/<block>.gds sh scripts/density-check.sh
#
# Exits non-zero when the deck reports an item, and ALSO when the densities it
# logged are not finite -- see scripts/stamp-boundary.py for why that second
# check is the one that matters.
set -eu

: "${GDS:?set GDS to the layout to check}"
: "${OUT:=build/density}"
PYTHON=${PYTHON:-python3}
BLOCK=$(basename "$GDS" .gds)
ROOT=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$OUT"
ABS=$(cd "$OUT" && pwd)

# A relative -rd report= is resolved against the INPUT's directory, fails with
# errno 2, still exits 0 and writes no XML. Absolute, then.
rm -f "$ABS/$BLOCK.density.xml" "$ABS/$BLOCK.density.log" "$OUT/$BLOCK.bounded.gds"
"$PYTHON" "$ROOT/scripts/stamp-boundary.py" "$GDS" "$OUT/$BLOCK.bounded.gds"

klayout -b \
    -rd "input=$(cd "$(dirname "$OUT/$BLOCK.bounded.gds")" && pwd)/$BLOCK.bounded.gds" \
    -rd "top_cell=$BLOCK" \
    -rd "report=$ABS/$BLOCK.density.xml" \
    -r "$PDK_ROOT/$PDK/libs.tech/klayout/drc/met_min_ca_density.lydrc" \
    > "$ABS/$BLOCK.density.log" 2>&1 || true

test -f "$ABS/$BLOCK.density.xml" || {
    echo "the density deck wrote no report for $BLOCK -- see $ABS/$BLOCK.density.log" >&2
    exit 2; }

# Prove it measured something. A boundary of zero area gives -Infinity and NaN
# and an empty report, which reads exactly like clean.
LINES=$(grep -c "_ca_density is" "$ABS/$BLOCK.density.log" || true)
if [ "$LINES" -lt 6 ]; then
    echo "the deck logged $LINES densities, not 6 -- it did not run on $BLOCK" >&2
    exit 2
fi
if grep -qE "_ca_density is (-?Infinity|NaN)" "$ABS/$BLOCK.density.log"; then
    echo "the deck measured against an empty boundary on $BLOCK:" >&2
    grep "_ca_density is" "$ABS/$BLOCK.density.log" >&2
    exit 2
fi

awk '/_ca_density is/ {
        split($1, a, "_ca_density"); gsub(/_ca_density.*/, "", $1);
        printf "   %-5s %6.2f%% drawn   (rule: at most %s%%)\n", a[1], (1 - $NF) * 100,
               (a[1] == "m5" ? "76" : "60") }' "$ABS/$BLOCK.density.log"

COUNT=$(grep -c "<item>" "$ABS/$BLOCK.density.xml" || true)
echo "density violations in $BLOCK: $COUNT"
[ "$COUNT" -eq 0 ]
