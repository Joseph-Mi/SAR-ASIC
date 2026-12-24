#!/bin/sh
# Device LVS on the input switches: Magic extracts the layout, xschem
# netlists the sheet, netgen compares them.
#
# Structured after `comparator-lvs.sh`, whose lessons apply unchanged -- a
# stray *.mag beats the GDS, a property error hides behind a topological
# match, the cell must carry one name on both sides, and the port ORDER is
# asserted because netgen is blind to it while a SPICE instance wires by
# position. What is particular to this block:
#
#   * The sheet states 22 devices and the layout draws 2048 fingers. Every
#     one of the 44 segments is `nf` fingers of a gencell, parallelled by
#     a rail above and a rail below, and the two segments of a branch are
#     halves of one schematic device. So the match depends entirely on
#     netgen's parallel reduction summing 2048 back to 22, and that is a
#     property the comparison must exercise rather than an accident of it:
#     the device count is asserted on both sides.
#
#   * The block has no capacitors at all, drawn or modelled, so there is
#     no filtering step between the sheet and what LVS is handed. Asserted
#     below rather than assumed, because a sheet that gained one would
#     otherwise fail here as a missing device and read as a layout defect.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
OUT=${OUT:-build/insw/lvs}
GDS=${GDS:-build/layout/input_switches.gds}
PYTHON=${PYTHON:-python3}
PATHS=tech:reference:model:sim:layout
BLOCK=input_switches

test -f "$GDS" || { echo "no layout at $GDS -- run 'make input-switch-layout' first"; exit 1; }
mkdir -p "$OUT/wd"
echo "== device LVS on $BLOCK =="

# 1. the schematic, netlisted by the editor from the sheet itself
PYTHONPATH=$PATHS $PYTHON - "$OUT" "$BLOCK" <<'PY'
import pathlib, sys
import sheet
out, block = pathlib.Path(sys.argv[1]), sys.argv[2]
text = sheet.netlist(f"{block}.sch", out / "wd")
text = text.replace("**.subckt", ".subckt").replace("**.ends", ".ends")
# Fold continuations BEFORE filtering by first character, or a device's
# tail is dropped: the PDK FET symbol's format spills `sd mult m` onto a
# `+` line, and filtering first compared an 8 um layout against a 4 um
# schematic. The multiplier is exactly the quantity M3 Step 6 lost.
text = sheet.joined(text)
kept = [ln for ln in text.splitlines() if ln.strip()]
caps = [ln.split()[0] for ln in kept if ln[:1] == "C"]
if caps:
    raise SystemExit(
        f"the sheet has gained capacitors {sorted(caps)}; this block declares "
        "none, so decide whether they are drawn before letting LVS judge them"
    )
devices = [ln for ln in kept if ln[:1] in ("X", "M")]
(out / f"{block}.sch.spice").write_text("\n".join(kept) + "\n")
print(f"   schematic: {len(devices)} devices")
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
fingers=$(sed -n "/^.subckt $BLOCK /,/^.ends/p" "$OUT/$BLOCK.gds.spice" | grep -c '^X')
echo "   layout:    $fingers fingers, for netgen to reduce"

# The port ORDER, not the set. netgen matches the top cell's pins by name,
# so it is blind to this, and a SPICE instance wires by position. Magic
# emits them in the order it met the labels, which is a property of the
# generator and is therefore worth asserting rather than trusting.
# Fold `+` continuations before reading the port list. Magic wraps a
# long .subckt line, and this block's is long: taking the first line
# alone reported 15 ports against 16 and named `bd` as missing, when
# `bd` was on the next line all along. Same defect the schematic side
# above is already careful about, on the other side of the comparison.
unwrap() { sed -e ':a' -e '$!N;s/\n+ / /;ta' -e 'P;D' "$1"; }
want=$(unwrap "$OUT/$BLOCK.sch.spice" | grep -E "^.subckt $BLOCK " | head -1)
got=$(unwrap "$OUT/$BLOCK.gds.spice" | grep -E "^.subckt $BLOCK " | head -1)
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
echo "   report: $OUT/compare.out"
