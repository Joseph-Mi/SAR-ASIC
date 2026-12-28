#!/bin/sh
# Antenna check on a drawn block, which nothing in this project has ever run.
#
# `sak-drc.sh` runs Magic's DRC and four KLayout decks, and **none of them
# checks antenna**: the running KLayout decks contain no antenna rule at all,
# and Magic's `sky130A.tech` carries ten but they are reached by a separate
# `antennacheck` command that the DRC flow never issues. So five decks come
# back clean on a question none of them asked.
#
# What the rule is about: during fabrication a long conductor attached to a
# gate collects charge from the plasma etch, and if the conductor's area is
# too large a multiple of the gate's the oxide breaks down before any
# higher-layer path exists to bleed it away. It is a *process* failure, so it
# is invisible to every electrical check as well -- LVS and extraction see a
# finished chip, and the damage happens while it is being built.
#
# Magic needs the layout extracted before it can judge this, because the
# question is per connected conductor and per gate, so this does the same
# `extract do local; extract all` the LVS script does and then asks.
#
#   OUT=build/<name>/antenna GDS=build/layout/<block>.gds sh scripts/antenna-check.sh
#
# Writes <block>.antenna.log and the feedback Magic produces. Exits non-zero
# when Magic reports violations, so it can be a gate.
set -eu

: "${GDS:?set GDS to the layout to check}"
: "${OUT:=build/antenna}"
BLOCK=$(basename "$GDS" .gds)
mkdir -p "$OUT"

cat > "$OUT/antenna.tcl" <<EOF
gds read $GDS
load $BLOCK
select top cell
extract do local
extract all
antennacheck
feedback save $OUT/$BLOCK.antenna.feedback
quit -noprompt
EOF

magic -dnull -noconsole \
    -rcfile "$PDK_ROOT/$PDK/libs.tech/magic/sky130A.magicrc" \
    "$OUT/antenna.tcl" > "$OUT/$BLOCK.antenna.log" 2>&1 || true

# Violations go to the **feedback**, not to the log, and `antennacheck` sets
# no exit status -- so a reader of either alone sees a pass. The first
# version of this script counted log lines and reported 0 on a layout built
# to be over by orders of magnitude; the control below is what caught it.
#
# First, prove the check ran at all. A tcl error, a missing cell or a failed
# extraction all end with an empty feedback file, which is indistinguishable
# from clean.
if ! grep -q "antennacheck finished" "$OUT/$BLOCK.antenna.log"; then
    echo "antennacheck did not run on $BLOCK -- see $OUT/$BLOCK.antenna.log" >&2
    exit 2
fi

COUNT=$(grep -c "Antenna error" "$OUT/$BLOCK.antenna.feedback" 2>/dev/null || true)
echo "antenna violations in $BLOCK: $COUNT"
if [ "$COUNT" -gt 0 ]; then
    echo "feedback: $OUT/$BLOCK.antenna.feedback"
fi
[ "$COUNT" -eq 0 ]
