#!/bin/sh
# Device LVS on the forced-input glue: Magic extracts the layout, netgen
# compares it with the netlist the benches build (`analog.force_glue_devices`).
# Port order is asserted as well as the match, since netgen matches pins by
# name and a SPICE instance wires by position.
#
# Not the sheet, though `xschem/glue.sch` exists now: the sheet is held to
# this same netlist device by device (`sim/tests/test_glue_sheet.py`), so
# extracting it here would compare the layout against the netlist by a longer
# route, through a second tool, and call the result a different check.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
OUT=${OUT:-build/glue/lvs}
GDS=${GDS:-build/layout/glue.gds}
PYTHON=${PYTHON:-python3}
BLOCK=glue

test -f "$GDS" || { echo "no layout at $GDS -- run 'make glue-layout' first"; exit 1; }
mkdir -p "$OUT"
rm -f "$OUT/$BLOCK.gds.spice" "$OUT/compare.out"
echo "== device LVS on $BLOCK =="

PYTHONPATH=tech:reference:model:sim:layout $PYTHON - "$OUT" <<'PY'
import importlib.util, pathlib, sys
spec = importlib.util.spec_from_file_location("glue_layout", "scripts/glue-layout.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
text = module.netlist()
(pathlib.Path(sys.argv[1]) / "glue.sch.spice").write_text(text)
print(f"   netlist: {sum(line.startswith('X') for line in text.splitlines())} devices")
PY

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

unwrap() { awk '/^\+/ { sub(/^\+ */, ""); line = line " " $0; next }
                NR > 1 { print line } { line = $0 } END { print line }' "$1" | tr -s ' ' | sed 's/ $//'; }
want=$(unwrap "$OUT/$BLOCK.sch.spice" | grep -E "^.subckt $BLOCK " | head -1)
got=$(unwrap "$OUT/$BLOCK.gds.spice" | grep -E "^.subckt $BLOCK " | head -1)
if [ "$want" != "$got" ]; then
    echo "   port order differs:"
    echo "     netlist: $want"
    echo "     layout:  $got"
    exit 1
fi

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
    echo "   property errors:"
    grep -iE -A2 "property error|property failure" "$OUT/compare.out" | sed 's/^/     /'
    fail=1
fi
test "$fail" -eq 0 || { echo "== LVS FAILED -- see $OUT/compare.out =="; exit 1; }
echo "== LVS clean: circuits match uniquely, no property errors =="
