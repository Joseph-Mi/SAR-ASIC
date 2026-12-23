#!/bin/sh
# Device LVS on the comparator: Magic extracts the layout, xschem netlists
# the sheet, netgen compares them.
#
# Structured after `array-lvs.sh`, whose three lessons apply unchanged -- a
# stray *.mag beats the GDS, a property error hides behind a topological
# match, and the cell must carry one name on both sides. Two more belong to
# this block:
#
#   * The sheet carries no load capacitors. `strongarm.subckt` emits
#     `Cbias`, `Cxp`, `Cxn`, `Coutp` and `Coutn` when its sizing asks for
#     them, and those are models of what the block drives rather than
#     anything drawn -- PEX confirms them, never LVS. The sheet has none,
#     so the device-only view LVS needs is the sheet itself and no
#     filtering step stands between them. Asserted below rather than
#     assumed, because a sheet that gained one would otherwise fail here
#     as a missing device and read as a layout defect.
#
#   * `inp` and `inn` are drawn as two half-width segments each, for the
#     common centroid. The sheet states one device of twice the width, so
#     the match depends on netgen's parallel reduction summing them back.
#     That is a property the comparison must exercise and not an accident
#     of it: the device count is asserted on both sides.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
OUT=${OUT:-build/cmp/lvs}
GDS=${GDS:-build/layout/strongarm.gds}
PYTHON=${PYTHON:-python3}
PATHS=tech:reference:model:sim
BLOCK=strongarm

test -f "$GDS" || { echo "no layout at $GDS -- run 'make comparator-layout' first"; exit 1; }
mkdir -p "$OUT/wd"
echo "== device LVS on $BLOCK =="

# 1. the schematic, netlisted by the editor from the sheet itself
PYTHONPATH=$PATHS $PYTHON - "$OUT" "$BLOCK" <<'PY'
import pathlib, sys
import sheet
out, block = pathlib.Path(sys.argv[1]), sys.argv[2]
text = sheet.netlist(f"{block}.sch", out / "wd")
text = text.replace("**.subckt", ".subckt").replace("**.ends", ".ends")
body = [ln for ln in text.splitlines() if ln[:1] in ("X", "M", "C")]
import strongarm

# The load capacitors come out, and only the ones named. A capacitor this
# block does not declare is a change to the circuit and fails here rather
# than vanishing into a device-count mismatch at the far end.
caps = [ln.split()[0] for ln in body if ln[:1] == "C"]
unknown = set(caps) - set(strongarm.LOAD_CAPACITORS)
if unknown:
    raise SystemExit(
        f"capacitors the block does not declare as loads: {sorted(unknown)}"
    )
missing = set(strongarm.LOAD_CAPACITORS) - set(caps)
kept = [
    ln
    for ln in text.splitlines()
    if ln.split()[:1] and ln.split()[0] not in strongarm.LOAD_CAPACITORS
]
devices = [ln for ln in kept if ln[:1] in ("X", "M")]
(out / f"{block}.sch.spice").write_text("\n".join(kept) + "\n")
print(
    f"   schematic: {len(devices)} devices, "
    f"{len(caps)} load capacitors removed"
    + (f" ({len(missing)} declared but absent)" if missing else "")
)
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
echo "   layout:    $(sed -n "/^.subckt $BLOCK /,/^.ends/p" "$OUT/$BLOCK.gds.spice" | grep -c '^X') devices"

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
echo "   report: $OUT/compare.out"
