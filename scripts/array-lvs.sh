#!/bin/sh
# Device LVS on the capacitor array: Magic extracts the layout, xschem
# netlists the sheet, netgen compares them.
#
# Three things this script exists to get right, each learned by getting it
# wrong:
#
#   * A stray *.mag in the working directory wins over the GDS. Magic's `load`
#     finds it, reports "Creating new cell" and "There is nothing here to
#     extract", and nothing says why. Cleared below.
#
#   * A topological match can hide a property error, and the final line still
#     reads "Circuits match uniquely". A dummy accidentally shorted to a live
#     branch is exactly that case -- the branch merges and only the device
#     count disagrees. So this greps for property errors as well as for the
#     verdict, and fails on either.
#
#   * The cell has to be the same name on both sides. It is, through
#     `plates.BLOCK`; this script asserts that rather than renaming anything,
#     because a flow with a rename step can be pointed at the wrong cell.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
OUT=${OUT:-build/lvs}
GDS=${GDS:-build/layout/sar_array.gds}
PYTHON=${PYTHON:-python3}
PATHS=tech:reference:model:sim

test -f "$GDS" || { echo "no layout at $GDS -- run 'make array-layout' first"; exit 1; }
mkdir -p "$OUT/wd"

BLOCK=$(PYTHONPATH=tech:reference $PYTHON -c 'import plates; print(plates.BLOCK)')
echo "== device LVS on $BLOCK =="

# 1. the schematic, netlisted by the editor from the sheet itself
PYTHONPATH=$PATHS $PYTHON - "$OUT" "$BLOCK" <<'PY'
import pathlib, sys
import sheet
out, block = pathlib.Path(sys.argv[1]), sys.argv[2]
text = sheet.netlist(f"{block}.sch", out / "wd")
# xschem comments the subcircuit header when it netlists a sheet as a top
# level; LVS needs it declared.
text = text.replace("**.subckt", ".subckt").replace("**.ends", ".ends")
(out / f"{block}.sch.spice").write_text(text)
print(f"   schematic: {len(text.splitlines())} lines")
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
echo "   layout:    $(grep -c . "$OUT/$BLOCK.gds.spice") lines"

# 3. compare
netgen -batch lvs "$OUT/$BLOCK.gds.spice $BLOCK" "$OUT/$BLOCK.sch.spice $BLOCK" \
       "$PDK_ROOT/$PDK/libs.tech/netgen/sky130A_setup.tcl" "$OUT/compare.out" \
       > "$OUT/netgen.log" 2>&1 || true
test -f "$OUT/compare.out" || { echo "   netgen wrote no report"; exit 1; }

grep -E '^(Number of (devices|nets)|sky130_fd_pr__cap_mim_m3_1 \()' "$OUT/compare.out" | sed 's/^/   /'

fail=0
grep -q "Final result: Circuits match uniquely" "$OUT/compare.out" || {
    echo "   NOT a unique match:"; grep -E "Final result|Mismatch" "$OUT/compare.out" | sed 's/^/     /'
    fail=1; }
# A property error means the topology matched and the devices did not -- the
# shape a wrongly shorted unit takes.
if grep -qiE "property error|property failure" "$OUT/compare.out"; then
    echo "   property errors (devices differ where the topology did not):"
    grep -iE -A2 "property error|property failure" "$OUT/compare.out" | sed 's/^/     /'
    fail=1
fi
test "$fail" -eq 0 || { echo "== LVS FAILED -- see $OUT/compare.out =="; exit 1; }
echo "== LVS clean: circuits match uniquely, no property errors =="
echo "   report: $OUT/compare.out"
