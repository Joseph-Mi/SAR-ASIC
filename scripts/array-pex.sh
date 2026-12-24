#!/bin/sh
# Parasitic extraction on the capacitor array.
#
# This is the extraction DD-16 parked two of its axes on: "coupling onto the
# top plate -- nothing, cannot be evaluated without a layout" and "top-plate
# parasitic -- same". Both become measurable the moment the array is drawn,
# and it is. M3 Step 1 is the other consumer: a parasitic to a fixed
# potential moves no threshold, but it divides the comparator's input swing
# by C_tot/(C_tot+C_par), and the 0.999 that figure is quoted at comes from a
# model with no routing in it at all.
#
# Structured after `comparator-pex.sh`, and its central guard is repeated here
# unchanged because it is a property of the command and not of the block:
# `ext2spice lvs` sets cthresh and rthresh to infinity, which is how the LVS
# scripts get a device-only netlist out of the same call. A PEX run that
# forgets to put cthresh back produces the device-only netlist, silently, and
# every number drawn from it describes the ideal array. So a device-only
# extraction runs alongside as the control and the two are compared.
#
# What is specific to the array rather than the comparator:
#
#   * The question is a net, not a circuit. The comparator's extraction was
#     read as a whole (48 fF, and which couplings are asymmetric); here what
#     is wanted is one number per net -- what hangs on `top` -- so the report
#     is grouped by net and the top plate is called out.
#
#   * It is three orders of magnitude bigger. 1024 capacitors against 24
#     devices, so both Magic and anything that later simulates this netlist
#     may be slow. Nothing here assumes the result is simulable; it is a
#     measurement to read first.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
OUT=${OUT:-build/array/pex}
GDS=${GDS:-build/layout/cap_array.gds}
PYTHON=${PYTHON:-python3}
CTHRESH=${CTHRESH:-0.01}

test -f "$GDS" || { echo "no layout at $GDS -- run 'make array-layout' first"; exit 1; }
mkdir -p "$OUT"

BLOCK=$(PYTHONPATH=tech:reference $PYTHON -c 'import plates; print(plates.BLOCK)')
TOP=$(PYTHONPATH=tech:reference $PYTHON -c 'import plates; print(plates.TOP_PLATE)')
echo "array PEX: $GDS"

# A stray *.mag in the working directory wins over the GDS: Magic's `load`
# finds it, says "Creating new cell", and extracts nothing.
rm -f ./*.mag ./*.ext

extract_to() {   # $1 output file, $2 extra ext2spice lines
    # Flattened on purpose. The question is what hangs on one net, and in a
    # hierarchical extraction each branch's share of it sits inside that
    # branch's own subcell under a local node name -- so the top plate's
    # parasitic would be spread across 11 subcircuits and none of them would
    # name it. `extract no all` then `extract do local` keeps Magic from
    # re-deriving the cells it has just been told to forget.
    cat > "$OUT/extract.tcl" <<EOF
gds read $GDS
load $BLOCK
flatten ${BLOCK}_flat
load ${BLOCK}_flat
select top cell
extract do local
extract all
ext2spice lvs
$2
ext2spice -o $1
quit -noprompt
EOF
    magic -dnull -noconsole -rcfile "$PDK_ROOT/$PDK/libs.tech/magic/sky130A.magicrc" \
          "$OUT/extract.tcl" > "$OUT/$(basename "$1").log" 2>&1
    rm -f ./*.ext
    test -f "$1" || { echo "   extraction produced nothing -- see $OUT/$(basename "$1").log"; exit 1; }
}

echo "   extracting devices only (the control) ..."
extract_to "$OUT/$BLOCK.dev.spice" ""
echo "   extracting with parasitics at cthresh $CTHRESH fF ..."
extract_to "$OUT/$BLOCK.pex.spice" "ext2spice cthresh $CTHRESH"

PYTHONPATH=tech:reference $PYTHON - "$OUT/$BLOCK.dev.spice" "$OUT/$BLOCK.pex.spice" "$TOP" <<'PY'
import collections, pathlib, re, sys

dev, pex, top = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]

def devices(text):
    return len([l for l in text.splitlines() if l.startswith("X")])

SUFFIX = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1.0}


def farads(token):
    """A SPICE value with its unit suffix. `0.10861f` is 0.10861 femtofarads.

    float() refuses the suffix, and the first version of this parser caught
    that ValueError and skipped the line -- so it read every capacitor as
    absent and reported a parasitic extraction with no parasitics in it. The
    guard below is what caught it. Parse the suffix rather than tolerate it:
    a value this cannot read is an error, not a zero.
    """
    m = re.fullmatch(r"([-+0-9.eE]+)([a-zA-Z]*)", token)
    if not m:
        raise ValueError(f"not a SPICE value: {token!r}")
    scale = SUFFIX.get(m.group(2).lower().rstrip("f") or m.group(2).lower())
    if m.group(2).lower() in SUFFIX:
        scale = SUFFIX[m.group(2).lower()]
    elif m.group(2).lower() in ("ff",):
        scale = 1e-15
    if scale is None:
        raise ValueError(f"unknown unit on {token!r}")
    return float(m.group(1)) * scale


def caps(text):
    """Every C line as (net, net) -> farads. Magic writes C<name> a b <value>."""
    out = collections.Counter()
    for line in text.splitlines():
        f = line.split()
        if len(f) >= 4 and f[0].startswith("C") and not line.startswith(".") :
            out[frozenset((f[1], f[2]))] += farads(f[3])
    return out

dt, pt = dev.read_text(), pex.read_text()
dn, pn = devices(dt), devices(pt)
pc = caps(pt)
print(f"   devices:    {pn} (device-only extraction: {dn})")
print(f"   parasitics: {len(pc)} capacitances, {sum(pc.values())*1e15:.3f} fF in all")

if not pc:
    print("   no capacitances in a parasitic extraction: cthresh never took")
    print("   effect, and this netlist is the device-only one wearing its name")
    raise SystemExit(1)
if pn != dn:
    print(f"   device count moved under extraction: {pn} against {dn}")
    raise SystemExit(1)

# What hangs on the top plate, which is what DD-16 and M3 Step 1 want.
on_top = {k: v for k, v in pc.items() if top in k}
print(f"\n   on the {top!r} net: {len(on_top)} couplings, "
      f"{sum(on_top.values())*1e15:.3f} fF")
for k, v in sorted(on_top.items(), key=lambda kv: -kv[1])[:8]:
    other = (set(k) - {top}) or {top}
    print(f"     {v*1e15:9.4f} fF  to {sorted(other)[0]}")

by_net = collections.Counter()
for k, v in pc.items():
    for n in k:
        by_net[n] += v
print(f"\n   busiest nets:")
for n, v in by_net.most_common(6):
    print(f"     {v*1e15:9.3f} fF  {n}")
print(f"\n   wrote {pex}")
PY
