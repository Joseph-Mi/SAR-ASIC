#!/bin/sh
# Device LVS on the top switch: Magic extracts the layout, xschem netlists
# the sheet, netgen compares them.
#
# The sheet is the authority on purpose, as it is for the comparator: a
# generated layout compared against a generated netlist compares the
# generator with itself. `xschem/top_switch.sch` carries the one device and
# `analog.top_switch_terminals` fixes its port order.
#
# The layout deliberately draws one 8 um finger where the netlist states two
# 4 um copies, so this gate is also the check on that decision: netgen's
# parallel reduction has to sum the sheet's device back to the same width,
# and a property error is what it looks like if it does not.
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
OUT=${OUT:-build/topsw/lvs}
GDS=${GDS:-build/layout/top_switch.gds}
PYTHON=${PYTHON:-python3}
PATHS=tech:reference:model:sim:layout
BLOCK=top_switch

test -f "$GDS" || { echo "no layout at $GDS -- run 'make top-switch-layout' first"; exit 1; }
mkdir -p "$OUT/wd"
echo "== device LVS on $BLOCK =="

# 1. the schematic, netlisted by the editor from the sheet itself
PYTHONPATH=$PATHS $PYTHON - "$OUT" "$BLOCK" <<'PY'
import pathlib
import sys

import sheet

out, block = pathlib.Path(sys.argv[1]), sys.argv[2]
text = sheet.netlist(f"{block}.sch", out / "wd")
text = text.replace("**.subckt", ".subckt").replace("**.ends", ".ends")
# Fold continuations BEFORE filtering by first character, or a device's
# tail is dropped: the PDK FET symbol's format spills `sd mult m` onto a
# `+` line, and filtering first compared an 8 um layout against a 4 um
# schematic. The multiplier is exactly the quantity M3 Step 6 lost.
text = sheet.joined(text)
body = [ln for ln in text.splitlines() if ln[:1] in ("X", "M", "C")]

import analog

ports = " ".join(analog.top_switch_terminals())
netlist = [f".subckt {block} {ports}", *body, ".ends", ""]
(out / f"{block}.sch.spice").write_text("\n".join(netlist))
print(f"   schematic: {len(body)} device(s) from {block}.sch")
PY

# 2. the layout, extracted by Magic. The strays go first.
rm -f ./*.mag ./*.ext
cat > "$OUT/extract.tcl" <<EOF
gds read $GDS
load $BLOCK
select top cell
extract do local
extract all
ext2spice lvs
ext2spice -o $OUT/$BLOCK.gds.spice
quit -noprompt
EOF
magic -dnull -noconsole -rcfile "$PDK_ROOT/$PDK/libs.tech/magic/sky130A.magicrc" \
      "$OUT/extract.tcl" > "$OUT/extract.log" 2>&1
rm -f ./*.ext
test -f "$OUT/$BLOCK.gds.spice" || {
    echo "   extraction produced nothing -- see $OUT/extract.log"; exit 1; }
grep -q "^.subckt $BLOCK " "$OUT/$BLOCK.gds.spice" || {
    echo "   extraction has no ports: labels are not pins"; exit 1; }
echo "   layout:    $(sed -n "/^.subckt $BLOCK /,/^.ends/p" "$OUT/$BLOCK.gds.spice" | grep -c '^X') device(s)"

# The port ORDER, not the set: netgen matches pins by name and is blind to
# it, while a SPICE instance wires by position. Fourth time this project
# would have been bitten by an order whose set was right.
want=$(grep -E "^.subckt $BLOCK " "$OUT/$BLOCK.sch.spice" | head -1)
got=$(grep -E "^.subckt $BLOCK " "$OUT/$BLOCK.gds.spice" | head -1)
if [ "$want" != "$got" ]; then
    echo "   port order differs, and an instance wires by position:"
    echo "     schematic: $want"
    echo "     layout:    $got"
    exit 1
fi
echo "   ports:     $(echo "$got" | cut -d' ' -f3-) (same order both sides)"

# 3. compare
netgen -batch lvs "$OUT/$BLOCK.gds.spice $BLOCK" "$OUT/$BLOCK.sch.spice $BLOCK" \
       "$PDK_ROOT/$PDK/libs.tech/netgen/sky130A_setup.tcl" "$OUT/compare.out" \
       > "$OUT/netgen.log" 2>&1 || true
test -f "$OUT/compare.out" || { echo "   netgen wrote no report"; exit 1; }

grep -E '^(Number of (devices|nets))' "$OUT/compare.out" | sed 's/^/   /'

fail=0
grep -q "Final result: Circuits match uniquely" "$OUT/compare.out" || {
    echo "   NOT a unique match:"
    grep -E "Final result|Mismatch|not match" "$OUT/compare.out" | sed 's/^/     /'
    fail=1; }
if grep -qiE "property error|property failure" "$OUT/compare.out"; then
    echo "   property errors (devices differ where the topology did not):"
    grep -iE -A2 "property error|property failure" "$OUT/compare.out" | sed 's/^/     /'
    fail=1
fi
test "$fail" -eq 0 || { echo "== LVS FAILED -- see $OUT/compare.out =="; exit 1; }
echo "== LVS clean: circuits match uniquely, no property errors =="
