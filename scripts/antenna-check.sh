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

# Magic runs with $OUT as its working directory, so this extraction cannot
# be the one the open finding describes -- eight LVS and PEX scripts clear
# `./*.ext` in the repository root, and two runs there read each other's
# half-deleted intermediates and report on them without complaining. Both
# paths are resolved first: a relative one would be read against $OUT, and
# Magic answers a GDS it cannot open by creating an empty cell, extracting
# it, and finding no antenna violation in it.
GDS=$(cd "$(dirname "$GDS")" && pwd)/$(basename "$GDS")
OUT=$(cd "$OUT" && pwd)

# The cell and the file need not share a name, and `load` takes the cell.
# Magic answers a cell it cannot find by **creating an empty one** and
# carrying on, so the check then runs on nothing and finds nothing. The
# routed tile is exactly that case -- its top cell is `sar_tile_draft`
# whatever the file is called -- and `docs/tile-routing.md` records the same
# trap costing four DRC decks that were quoted as five.
#
# So the cell is read out of the file rather than guessed from its name,
# which also means no caller has to know. A file with more than one top cell
# is ambiguous and falls back to the name, where the proof-of-run below is
# what refuses.
if [ -z "${CELL:-}" ]; then
    CELL=$(python3 - "$GDS" <<'PY' || true
import sys

import klayout.db as db

layout = db.Layout()
layout.read(sys.argv[1])
tops = [c.name for c in layout.top_cells()]
print(tops[0] if len(tops) == 1 else "")
PY
)
fi
CELL=${CELL:-$BLOCK}

cat > "$OUT/antenna.tcl" <<EOF
gds read $GDS
load $CELL
select top cell
extract do local
extract all
antennacheck debug
antennacheck
feedback save $OUT/$BLOCK.antenna.feedback
quit -noprompt
EOF

(cd "$OUT" && magic -dnull -noconsole \
    -rcfile "$PDK_ROOT/$PDK/libs.tech/magic/sky130A.magicrc" \
    antenna.tcl) > "$OUT/$BLOCK.antenna.log" 2>&1 || true

# `antennacheck` sets no exit status and prints its count nowhere, so a
# reader of the exit code alone sees a pass whatever it found.
#
# First, prove the check ran at all. A tcl error, a missing cell or a failed
# extraction all end with an empty feedback file, which is indistinguishable
# from clean.
if ! grep -q "antennacheck finished" "$OUT/$BLOCK.antenna.log"; then
    echo "antennacheck did not run on $BLOCK -- see $OUT/$BLOCK.antenna.log" >&2
    exit 2
fi

# **The feedback is not a count of violations.** It is the outline of each
# violating region, painted one box per edge, so a single violation files
# anywhere from a handful of boxes to dozens -- the DAC switches' two came
# to 34, and the control's one to 6. Counting `Antenna error` there reports
# the shape of the region and reads exactly like a violation count, which is
# what this script did until 2026-12-27 and what "70 violations" in the
# commit that introduced it was.
#
# `antennacheck debug` is what reports per violation, and it reports the
# quantity as well: the effective ratio, the limit it is against, the gate
# and the conductor. Two over a limit by 2.7x and 1.09x is a different
# problem from seventy of anything.
COUNT=$(grep -c "Antenna violation detected" "$OUT/$BLOCK.antenna.log" || true)
echo "antenna violations in $BLOCK: $COUNT"
if [ "$COUNT" -gt 0 ]; then
    grep -A3 "Antenna violation detected" "$OUT/$BLOCK.antenna.log" |
        grep -E "at plane|ratio" | paste - - | sed 's/^/  /'
    echo "feedback: $OUT/$BLOCK.antenna.feedback"
fi
[ "$COUNT" -eq 0 ]
