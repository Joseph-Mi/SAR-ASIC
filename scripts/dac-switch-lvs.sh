#!/bin/sh
# Device LVS on the DAC switches: Magic extracts the layout, xschem
# netlists the sheet, netgen compares them.
#
# Derived from `phase-gen-lvs.sh`, whose structural lessons apply
# unchanged -- a stray *.mag beats the GDS, a property error hides behind
# a topological match, the cell must carry one name on both sides, and
# `+` continuations are folded on BOTH sides before anything is read off
# a line. What is particular to THIS block:
#
#   * It is two circuits in one cell. 21 switch devices form a binary
#     ladder whose drains are the per-branch nets `b0..b9`/`bd`, and 184
#     logic devices drive them. Both halves are drawn here, so a count
#     that agrees is a statement about both, and a defect in either shows
#     up as the same number.
#
#   * The ladder is folded. Branches 7, 8 and 9 are drawn as 2, 4 and 8
#     segments, so the layout carries 43 switch cells where the netlist
#     states 21 devices, and `ext2spice lvs` is what parallels them back.
#     The straps are what make that legal -- a finger whose diffusions
#     were not tied to its neighbours' would be a series chain and Magic
#     would have no grounds to parallel it -- so the switch count
#     agreeing is a statement about the straps and not only about the
#     wiring.
#
#   * `vref` is the pfet switches' SOURCE and `vdd` is their BULK, and
#     they are different nets. The n-well guard ring is the bulk tie, so
#     a p row carries both, a few micrometres apart, on the same flavour
#     of implant. Merging them is a short that no DRC deck reports and
#     that leaves every code converting from the wrong rail -- this is
#     the one net pair in the block whose separation only the extraction
#     can confirm.
#
#   * The port order is asserted. netgen matches a top cell's pins by
#     NAME and is blind to their order, while a SPICE instance wires by
#     POSITION, so `analog.dac_switch_terminals()`' 25 ports are compared
#     here as a sequence and not as a set.
#
# MEASURED, from a passing run. The sheet netlists 205 devices and
# declares 117 distinct nets, 25 of them ports (`analog.dac_switch_devices`,
# counted rather than quoted). Magic's extraction of the routed layout
# carries 227 instances, which is the 184 logic devices plus the ladder's 43
# folded segments, and `ext2spice lvs` parallels those back to the netlist's
# 21 switches. netgen then reads **205 devices and 117 nets on both sides**
# and reports `Final result: Circuits match uniquely`, with no property
# error.
#
# **Those figures were 120 nets against 117 until the supplies were joined,
# and the three extra were opens rather than shorts** -- which is why the
# header carried them for a commit, labelled as measured and not as passing.
# `vdd` extracted in three pieces, the ladder's two p-rings and their wells
# and then each logic p-row's ring on its own, because nothing joined a
# guard ring of one row to a ring of another; `vss` in two, the substrate
# with every ring on it and then the ladder's own nfet source spine. An open
# is an absence, so no DRC deck reports one and the net count is the only
# instrument that can. Both are closed now:
# `dac_switch_route.tie_rings_to_spine` runs a metal1 spine down the outside
# of the rows and merges every `vdd` ring into it, and
# `tie_sources_to_rings` puts a via1 where the `vss` source bar already
# crosses its own ring -- and skips the pfet rows, because there the source
# is `vref` and the ring is `vdd` and a via between them is the short two
# paragraphs above.
#
# Mutation-checked both ways, now against netgen itself rather than only
# against the net map (`build/dacsw/mutate.py`, `build/dacsw/mutant.sh`):
# bridging two metal4 lanes merges `gate_p1` with `gate_p3`, takes the count
# to 116, and fails as `Top level cell failed pin matching`; removing one of
# the two via3 on a lane splits `b7`, takes the extraction to 207 devices and
# 118 nets, and fails as `Netlists do not match`. **Both mutants are clean on
# all five DRC decks** -- magic COUNT 0 and 0 items in each of beol, feol,
# pincheck and zeroarea -- which is the whole reason the extraction is the
# gate and not the decks.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
OUT=${OUT:-build/dacsw/lvs}
GDS=${GDS:-build/layout/dac_switches.gds}
PYTHON=${PYTHON:-python3}
PATHS=tech:reference:model:sim:layout
BLOCK=dac_switches

test -f "$GDS" || { echo "no layout at $GDS -- run 'make dac-switch-layout' first"; exit 1; }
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
echo "   layout:    $fingers devices, fingers already parallelled"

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
