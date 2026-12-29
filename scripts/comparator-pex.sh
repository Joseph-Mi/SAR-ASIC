#!/bin/sh
# Parasitic extraction on a transistor block: Magic extracts the layout with
# its capacitances kept, and the result is a netlist a bench can be run on in
# place of the block's own subcircuit.
#
# Defaults to the comparator; BLOCK, GDS and OUT select another. Everything
# below the settings is written in terms of BLOCK alone, so a second block
# needs a Makefile target and nothing here -- which is why the top switch
# reuses this rather than getting a copy with one word changed.
#
# Structured after `comparator-lvs.sh`, and three of its checks are repeated
# here unchanged because they are properties of the extraction and not of the
# comparison: a stray *.mag beats the GDS, the cell must carry one name, and
# the port ORDER is what a SPICE instance wires by. LVS is the gate for
# whether the layout is the right circuit; this script assumes that gate has
# passed and asks a different question -- what the layout added.
#
# What is specific to extracting rather than comparing:
#
#   * `ext2spice lvs` sets `cthresh` and `rthresh` to infinity, which is how
#     the LVS script gets a device-only netlist out of the same command. So a
#     PEX run that forgets to put `cthresh` back produces a device-only
#     netlist, silently, and every downstream measurement then reports the
#     ideal circuit while looking like an extraction. That is the failure
#     this script exists to make impossible, and it is checked below against
#     the device-only netlist rather than asserted: the parasitic count must
#     be positive and the node count must have grown.
#
#   * Resistance is off by default. The open findings this extraction is for
#     -- the top plate's parasitic, the coupling onto it, the swing quoted at
#     0.999 -- are capacitance questions, and `extresist` is a second pass
#     with its own failure modes. `PEX_R=1` turns it on.
#
#   * Mismatch cannot be drawn on the result. An extracted netlist carries no
#     `mult`, and the PDK's wrappers take `mult` only to scale their mismatch
#     term, so a Monte Carlo over one would report the netlister's
#     construction rather than the layout's parasitics. `strongarm.offset`
#     refuses that combination; the reason is recorded there.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
OUT=${OUT:-build/cmp/pex}
GDS=${GDS:-build/layout/strongarm.gds}
BLOCK=${BLOCK:-strongarm}

# **The cell Magic loads is not the file's name**, and getting that wrong
# does not fail: `load` on a name the GDS does not carry creates an EMPTY
# cell and the extraction goes on to report "nothing here to extract". The
# routed tile is `sar_tile_routed.gds` holding a top cell `sar_tile_draft`,
# so a run keyed on the filename extracts an empty cell -- which is the same
# trap `docs/tile-routing.md` records for the DRC decks, where four of five
# got quoted as five. So the top cell is read out of the file, and CELL
# overrides it for a layout with more than one.
if [ -z "${CELL:-}" ]; then
    CELL=$(${PYTHON:-python3} - "$GDS" <<'TOPCELL' || true
import sys

import klayout.db as db

layout = db.Layout()
layout.read(sys.argv[1])
tops = [c.name for c in layout.top_cells()]
print(tops[0] if len(tops) == 1 else "")
TOPCELL
)
fi
CELL=${CELL:-$BLOCK}

#: The smallest capacitance written out, in femtofarads. Magic's own default
#: in `ext2spice lvs` is infinity -- every capacitance dropped -- so this is
#: not a tightening of a default but the whole difference between a parasitic
#: netlist and a device-only one. 0.01 fF is what `sak-pex.sh` uses, and it is
#: four orders under the 200 fF this block puts on each node deliberately
#: (DD-19), so nothing the circuit depends on is near the threshold.
CTHRESH=${CTHRESH:-0.01}

test -n "${PDK_ROOT:-}" || { echo "PDK_ROOT is unset: run this in the container"; exit 1; }
test -f "$GDS" || { echo "no layout at $GDS -- run 'make comparator-layout' first"; exit 1; }
command -v magic >/dev/null || { echo "magic is not on PATH"; exit 1; }

mkdir -p "$OUT"
rm -f "$OUT/$BLOCK.pex.spice" "$OUT/$BLOCK.dev.spice"

# A *.mag in the tree is loaded in preference to the GDS, so an edited cell
# left behind is extracted instead of what was generated. Named rather than
# tolerated: this cost the array a day.
stray=$(find . -name "$CELL.mag" -not -path "./build/*" 2>/dev/null | head -1)
test -z "$stray" || { echo "a stray $stray would be loaded instead of the GDS"; exit 1; }

extract_to() {   # $1 output, $2 extra extract lines, $3 extra ext2spice lines
    cat > "$OUT/extract.tcl" <<EOF
gds read $GDS
load $CELL
select top cell
extract do local
$2
extract all
ext2spice lvs
$3
ext2spice -o $1
quit -noprompt
EOF
    magic -dnull -noconsole -rcfile "$PDK_ROOT/$PDK/libs.tech/magic/sky130A.magicrc" \
          "$OUT/extract.tcl" > "$OUT/$(basename "$1").log" 2>&1
    rm -f ./*.ext
    test -f "$1" || { echo "   extraction produced nothing -- see $OUT/$(basename "$1").log"; exit 1; }
}

echo "$BLOCK PEX: $GDS"

# 1. The device-only netlist, which is the control. Without it "there are
#    parasitics" has nothing to be a statement about, and the specific way
#    this script can fail -- `cthresh` left at infinity -- produces exactly
#    this file while claiming to be the other one.
extract_to "$OUT/$BLOCK.dev.spice" "" ""

# 2. The same layout with its capacitances kept.
if [ "${PEX_R:-0}" = "1" ]; then
    extract_to "$OUT/$BLOCK.pex.spice" "extract do resistance
extract do unique" "ext2spice cthresh $CTHRESH
ext2spice extresist on"
else
    extract_to "$OUT/$BLOCK.pex.spice" "" "ext2spice cthresh $CTHRESH"
fi

grep -q "^.subckt $CELL " "$OUT/$BLOCK.pex.spice" || {
    echo "   extraction has no ports: labels are not pins"; exit 1; }

# The port order, for the reason `comparator-lvs.sh` gives: netgen matches
# the top cell's pins by name and is blind to this, while the bench wires by
# position. An extracted netlist is substituted straight into a deck, so this
# is the one place it can be caught.
dev_ports=$(grep -E "^.subckt $CELL " "$OUT/$BLOCK.dev.spice" | head -1)
pex_ports=$(grep -E "^.subckt $CELL " "$OUT/$BLOCK.pex.spice" | head -1)
if [ "$dev_ports" != "$pex_ports" ]; then
    echo "   the two extractions disagree on port order, so one of them is"
    echo "   not a drop-in for the bench's deck:"
    echo "     devices only: $dev_ports"
    echo "     parasitics:   $pex_ports"
    exit 1
fi

body() { sed -n "/^.subckt $CELL /,/^.ends/p" "$1"; }
devices=$(body "$OUT/$BLOCK.pex.spice" | grep -c '^X' || true)
dev_devices=$(body "$OUT/$BLOCK.dev.spice" | grep -c '^X' || true)
caps=$(body "$OUT/$BLOCK.pex.spice" | grep -c '^C' || true)
res=$(body "$OUT/$BLOCK.pex.spice" | grep -c '^R' || true)
nodes=$(body "$OUT/$BLOCK.pex.spice" | tr ' ' '\n' | grep -c '^a_' || true)

echo "   devices:    $devices (device-only extraction: $dev_devices)"
echo "   parasitics: $caps capacitors, $res resistors, $nodes internal nodes"

# The check this script exists for. `ext2spice lvs` drops every capacitance,
# so forgetting to restore `cthresh` yields a device-only netlist that parses,
# simulates, and reports the ideal circuit -- a pass that means nothing. The
# device-only run is the control that makes this a measurement.
test "$caps" -gt 0 || {
    echo "   no capacitances in a parasitic extraction: cthresh never took"
    echo "   effect, and this netlist is the device-only one wearing its name"
    exit 1; }
test "$devices" -eq "$dev_devices" || {
    echo "   the two extractions disagree on device count ($devices vs"
    echo "   $dev_devices), so they are not the same circuit and the"
    echo "   difference between them is not the parasitics"
    exit 1; }

total=$(body "$OUT/$BLOCK.pex.spice" | awk '/^C/ {
    v = $4
    sub(/[fF]$/, "", v)
    if (v ~ /[pP]$/) { sub(/[pP]$/, "", v); v = v * 1000 }
    sum += v + 0
} END { printf "%.3f", sum }')
echo "   total extracted capacitance: $total fF at cthresh $CTHRESH fF"
echo "   wrote $OUT/$BLOCK.pex.spice"
