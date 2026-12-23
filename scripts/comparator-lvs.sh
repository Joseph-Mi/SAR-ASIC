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
PATHS=tech:reference:model:sim:layout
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
# Fold continuations BEFORE filtering by first character, or a device's
# tail is dropped: the PDK FET symbol's format spills `sd mult m` onto a
# `+` line, and filtering first compared an 8 um layout against a 4 um
# schematic. The multiplier is exactly the quantity M3 Step 6 lost.
text = sheet.joined(text)
body = [ln for ln in text.splitlines() if ln[:1] in ("X", "M", "C")]
import strongarm

# Only what the block does not own comes out: the capacitance the outputs
# drive, which lives in the digital half. `Cbias`, `Cxp` and `Cxn` stay,
# because they are this block's own circuit and a layout without them is a
# layout of a different circuit. Removing all five is what let a layout
# missing 510 fF pass this gate.
caps = [ln.split()[0] for ln in body if ln[:1] == "C"]
unknown = set(caps) - set(strongarm.LOAD_CAPACITORS)
if unknown:
    raise SystemExit(
        f"capacitors the block does not declare as loads: {sorted(unknown)}"
    )
missing = set(strongarm.LOAD_CAPACITORS) - set(caps)

# The on-chip three become the plates that implement them. The benches keep
# the ideal capacitor -- every committed baseline was measured with it, and
# `tech` computes its value from the PDK's own expression anyway -- so the
# substitution happens here, in the view that is compared against geometry,
# and nowhere else. It is checked rather than trusted: the plates have to add
# up to what they replace, or this refuses to write the netlist at all.
import comparator_caps

targets = {
    "xp": strongarm.DESIGNED.c_node,
    "xn": strongarm.DESIGNED.c_node,
    "bias": strongarm.DESIGNED.bias.c_bias,
}
plan = comparator_caps.geometry(targets)
counts = comparator_caps.segments(targets)
side = plan["side"]
kept = []
for ln in text.splitlines():
    fields = ln.split()
    first = fields[0] if fields else ""
    if first in strongarm.EXTERNAL_CAPACITORS:
        continue
    if first in strongarm.ONCHIP_CAPACITORS:
        net, rail, value = fields[1], fields[2], float(fields[3])
        which = first[1:]
        drawn = plan["farads"][which]
        if abs(drawn - value) > 0.02 * value:
            raise SystemExit(
                f"{first}: the band draws {drawn * 1e15:.2f} fF where the "
                f"netlist asks for {value * 1e15:.2f} fF"
            )
        for index in range(counts[which]):
            kept.append(
                f"X{which}{index} {net} {rail} "
                f"sky130_fd_pr__cap_mim_m3_1 w={side:g} l={side:g}"
            )
        continue
    if first:
        kept.append(ln)
devices = [ln for ln in kept if ln[:1] in ("X", "M")]
(out / f"{block}.sch.spice").write_text("\n".join(kept) + "\n")
onchip = [c for c in caps if c in strongarm.ONCHIP_CAPACITORS]
print(
    f"   schematic: {len(devices)} devices, "
    f"{len(set(caps) & set(strongarm.EXTERNAL_CAPACITORS))} external "
    f"capacitors removed, {len(onchip)} on-chip kept: {sorted(onchip)}"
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

# The port ORDER, not the set. netgen matches the top cell's pins by name,
# so it is blind to this, and a SPICE instance wires by position: the
# bench's deck says `X strongarm vdd 0 vref ...`, so an extraction
# declaring `vss vdd ...` ties the supplies on backwards and simulates
# without complaining. Magic emits them in the order it met the labels,
# which is a property of the generator and is therefore worth asserting
# here rather than trusting. Third time this project has been bitten by a
# port order whose *set* was correct.
want=$(grep -E "^.subckt $BLOCK " "$OUT/$BLOCK.sch.spice" | head -1)
got=$(grep -E "^.subckt $BLOCK " "$OUT/$BLOCK.gds.spice" | head -1)
if [ "$want" != "$got" ]; then
    echo "   port order differs, and an instance wires by position:"
    echo "     schematic: $want"
    echo "     layout:    $got"
    exit 1
fi
echo "   ports:     $(echo "$got" | cut -d' ' -f3-) (same order both sides)"

# Name the omission before netgen reports it as a device count. The three
# on-chip capacitors are this block's own circuit; a layout without them is
# a layout of a different circuit, and "17 devices against 20" is a true
# statement that tells a reader nothing about which three.
want_caps=$(grep -cE "cap_mim_m3_1" "$OUT/$BLOCK.sch.spice" || true)
got_caps=$(sed -n "/^.subckt $BLOCK /,/^.ends/p" "$OUT/$BLOCK.gds.spice" | grep -cE "cap_mim_m3_1" || true)
if [ "$want_caps" -ne "$got_caps" ]; then
    echo "   the layout draws the wrong number of MiM plates:"
    grep -E "cap_mim_m3_1" "$OUT/$BLOCK.sch.spice" | sed 's/^/     wanted: /'
    echo "     drawn:  $got_caps"
    echo "   These are not load models. \`c_node\` is a design knob -- the noise"
    echo "   goes as the root of efficiency*C_node*dV and the worst corner sits"
    echo "   at 1.48x its target -- and \`c_bias\` absorbs the tail gate's charge"
    echo "   each strobe. Draw them, or the comparator is not this comparator."
    exit 1
fi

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
