#!/bin/sh
# LVS on the routed analog half of the tile: Magic extracts the six analog
# blocks plus `inter_block_routes`, xschem netlists `xschem/sar_analog.sch`,
# netgen compares them. DRC cannot see a short (overlapping metal is one
# legal polygon) or an open (an absence); this is what can.
#
# What is compared, and what is not:
#
#   * The digital macro is left out by CELL SELECTION, not by a bounding box:
#     the tile's top cell must hold exactly the six analog blocks,
#     `inter_block_routes` (absent on the draft) and `sar_top`. `sar_top` is
#     dropped; any other instance, or a missing block, is refused.
#
#   * So wires to the macro and to the analog pads are not checked. A net
#     with one terminal among the six blocks has nothing here to be open
#     against. The forced-input glue is not on the sheet and not in the tile.
#
#   * `vss` pieces can be joined by the shared p-substrate, which Magic treats
#     as one node. An unrouted `vss` can therefore read as whole.
#
# Labels are the thing to get right. Each block carries its own labels
# (`vdd`, `b0`, `top` ...), and in one flat cell equal names are joined into
# one net -- which would hide exactly the opens this exists to find. So every
# label is deleted and each block terminal is relabelled with a UNIQUE name,
# except that one terminal per tile port carries the port's own name. The
# `equiv` records of Magic's `.ext` then say which terminals share a node,
# which is the open/short report.
#
# TILE_LVS_ASSUME="net net ..." treats those nets as wired: their terminals
# carry the net's name and the extracted netlist's equal names are joined.
# TILE_LVS_ASSUME=all is the positive control. It must pass on the unrouted
# draft, which is what says a failure on a routed tile is the routing. A
# partial list isolates the other nets' metal; it is never a signoff.
#
# Magic runs in a private scratch directory, so this neither deletes nor is
# broken by another extraction's intermediates in the repository root.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
OUT=${OUT:-build/tilelvs/run}
GDS=${GDS:-build/tile/sar_tile_routed.gds}
PYTHON=${PYTHON:-python3}
ASSUME=${TILE_LVS_ASSUME:-}
PATHS=$ROOT/tech:$ROOT/reference:$ROOT/model:$ROOT/sim:$ROOT/layout
CELL=sar_analog

test -f "$GDS" || { echo "no layout at $GDS -- run 'make route-two-layer' first"; exit 1; }
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
# No report from an earlier run may survive to be read as this one's.
for stale in compare.out nets.txt verdict.txt "$CELL.gds.spice" "$CELL.ext"; do
    : > "${OUT:?}/$stale"
done
WORK=$(mktemp -d "$OUT/wd.XXXXXX")
trap 'rm -rf "${WORK:?}"' EXIT
# A snapshot, so a router rewriting the file mid-run cannot change the input.
cp "$GDS" "$WORK/input.gds"
echo "== tile LVS on the analog half of $GDS =="
echo "   input sha256: $(sha256sum "$WORK/input.gds" | cut -c1-16)"
test -z "$ASSUME" || echo "   CONTROL MODE, not a signoff: assumed wired by name: $ASSUME"

# 1. the schematic, netlisted by the editor from the sheet itself
mkdir -p "$WORK/xschem"
PYTHONPATH=$PATHS $PYTHON - "$OUT" "$WORK/xschem" "$CELL" <<'PY'
import pathlib
import re
import sys

import comparator_caps
import sheet
import strongarm

out, wd, cell = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
text = sheet.netlist(f"{cell}.sch", wd)
# The top level's header comes commented, continuation lines included, and
# names the bus as one comma-separated token.
head = re.search(r"^\*\*\.subckt .*(?:\n\*\+.*)*", text, re.M)
if head is None:
    raise SystemExit("the netlist has no top-level header")
ports = head.group(0).replace("**.subckt", "").replace("\n*+", " ").replace(",", " ").split()[1:]
text = text[: head.start()] + f".subckt {cell} {' '.join(ports)}" + text[head.end() :]
text = sheet.joined(text.replace("**.ends", ".ends"))

# The comparator's capacitors, as `comparator-lvs.sh` treats them: the loads
# it drives come out, the three on-chip ones become the drawn MiM plates.
targets = {
    "xp": strongarm.DESIGNED.c_node,
    "xn": strongarm.DESIGNED.c_node,
    "bias": strongarm.DESIGNED.bias.c_bias,
}
plan = comparator_caps.geometry(targets)
counts = comparator_caps.segments(targets)
side = plan["side"]
kept = []
for line in text.splitlines():
    fields = line.split()
    first = fields[0] if fields else ""
    if first in strongarm.EXTERNAL_CAPACITORS:
        continue
    if first in strongarm.ONCHIP_CAPACITORS:
        net, rail, value = fields[1], fields[2], float(fields[3])
        which = first[1:]
        if abs(plan["farads"][which] - value) > 0.02 * value:
            raise SystemExit(f"{first}: the drawn plates and the netlist disagree")
        kept += [
            f"X{which}{i} {net} {rail} sky130_fd_pr__cap_mim_m3_1 w={side:g} l={side:g}"
            for i in range(counts[which])
        ]
        continue
    if first.startswith("C"):
        raise SystemExit(f"a capacitor nothing here accounts for: {line}")
    if first and not first.startswith("*"):
        kept.append(line)
(out / f"{cell}.sch.spice").write_text("\n".join(kept) + "\n")
(out / "ports.txt").write_text("\n".join(ports) + "\n")
PY

# 2. the analog half alone, flat, with every block terminal labelled
PYTHONPATH=$PATHS $PYTHON - "$WORK" "$OUT" "$CELL" "$ASSUME" <<'PY'
import json
import pathlib
import sys

import klayout.db as db

import crossing_nets

work, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
cell, assume = sys.argv[3], set(sys.argv[4].split())
blocks = set(crossing_nets.INSTANCES)
ROUTES, MACRO = "inter_block_routes", "sar_top"

layout = db.Layout()
layout.read(str(work / "input.gds"))
tops = layout.top_cells()
if len(tops) != 1:
    raise SystemExit(f"expected one top cell, found {[c.name for c in tops]}")
top = tops[0]
if any(s for li in layout.layer_indexes() for s in top.shapes(li).each()):
    print("   note: the tile's top cell has shapes of its own; they are compared too")
instances = {}
for inst in top.each_inst():
    name = inst.cell.name
    if name in instances or name not in blocks | {ROUTES, MACRO}:
        raise SystemExit(f"unexpected instance {name!r} in {top.name}")
    instances[name] = inst
if missing := blocks - set(instances):
    raise SystemExit(f"blocks missing from the tile: {sorted(missing)}")
print(f"   routes:    {'present' if ROUTES in instances else 'ABSENT (unrouted tile)'}")

every = {net for block in blocks for net in crossing_nets.terminals(block).values()}
if assume == {"all"}:
    assume = every
if unknown := assume - every:
    raise SystemExit(f"TILE_LVS_ASSUME names no tile net: {sorted(unknown)}")
(out / "assumed.txt").write_text("\n".join(sorted(assume)))
ports = (out / "ports.txt").read_text().split()
named, labels = set(), []
for block in sorted(blocks):
    inst = instances[block]
    nets = crossing_nets.terminals(block)
    seen = set()
    for li in layout.layer_indexes():
        for shape in inst.cell.shapes(li).each():
            if not shape.is_text() or shape.text.string not in nets:
                continue
            terminal = shape.text.string
            net = nets[terminal]
            unique = f"tl_{block}__{terminal}_{len(labels)}".replace("[", "_").replace("]", "")
            if net in assume:
                label = net
            elif net in ports and net not in named:
                label = net
                named.add(net)
            else:
                label = unique
            where = inst.trans * db.Point(shape.text.x, shape.text.y)
            labels.append((li, where, label, net, block, terminal))
            seen.add(terminal)
    if lost := set(nets) - seen:
        raise SystemExit(f"{block}: no label for terminals {sorted(lost)}")

if MACRO in instances:
    layout.prune_cell(instances[MACRO].cell.cell_index(), -1)
top.name = cell
top.flatten(-1, True)
for li in layout.layer_indexes():
    for shape in [s for s in top.shapes(li).each() if s.is_text()]:
        shape.delete()
for li, where, label, *_ in labels:
    top.shapes(li).insert(db.Text(label, db.Trans(where.x, where.y)))
options = db.SaveLayoutOptions()
options.select_cell(top.cell_index())
layout.write(str(work / f"{cell}.gds"), options)
(out / "labels.json").write_text(
    json.dumps([[label, net, block, terminal] for _, _, label, net, block, terminal in labels])
)
PY

# 3. extract, with the scratch directory as Magic's working directory
cat > "$WORK/extract.tcl" <<TCL
gds read $WORK/$CELL.gds
load $CELL
select top cell
extract do local
extract all
ext2spice lvs
ext2spice -o $OUT/$CELL.gds.spice
quit -noprompt
TCL
(cd "${WORK:?}" && magic -dnull -noconsole \
    -rcfile "$PDK_ROOT/$PDK/libs.tech/magic/sky130A.magicrc" extract.tcl) \
    > "$OUT/extract.log" 2>&1
test -s "$OUT/$CELL.gds.spice" || {
    echo "   extraction produced nothing -- see $OUT/extract.log"; exit 1; }
cp "$WORK/$CELL.ext" "$OUT/$CELL.ext"
grep -q "^.subckt $CELL " "$OUT/$CELL.gds.spice" || {
    echo "   extraction has no ports: labels are not pins"; exit 1; }

# Magic makes a pin of every label, so the block terminals arrive as pins the
# sheet does not have; and a tile port no block reaches (`dac_b`, `force_hi`:
# the glue is not drawn) has no geometry. Both headers are cut to the tile's
# ports that do reach a block. The control also joins names here: Magic keeps
# unconnected nodes of one name apart, as `b0`, `b0_uq0`, ...
PYTHONPATH=$PATHS $PYTHON - "$OUT" "$CELL" <<'PY'
import json
import pathlib
import re
import sys

out, cell = pathlib.Path(sys.argv[1]), sys.argv[2]
assumed = (out / "assumed.txt").read_text().split()
reached = {net for _, net, _, _ in json.loads((out / "labels.json").read_text())}
ports = (out / "ports.txt").read_text().split()
kept = [port for port in ports if port in reached]
header = f".subckt {cell} {' '.join(kept)}"
for name in (f"{cell}.gds.spice", f"{cell}.sch.spice"):
    path = out / name
    text = path.read_text().replace("\n+", "")
    if name.endswith("gds.spice"):
        for net in assumed:
            text = re.sub(rf"(?<=\s){re.escape(net)}_uq\d+(?=\s|$)", net, text, flags=re.M)
    text, found = re.subn(rf"^\.subckt {cell} .*$", header, text, flags=re.M)
    if found != 1:
        raise SystemExit(f"{name}: expected one {cell} subcircuit, found {found}")
    path.write_text(text)
absent = [port for port in ports if port not in reached]
print(f"   ports compared: {len(kept)}; no block terminal, left out: {' '.join(absent)}")
PY

# 4. which block terminals share a node, from Magic's own extraction
PYTHONPATH=$PATHS $PYTHON - "$OUT" "$CELL" <<'PY'
import json
import pathlib
import re
import sys

out, cell = pathlib.Path(sys.argv[1]), sys.argv[2]
labels = json.loads((out / "labels.json").read_text())
parent: dict[str, str] = {}


def find(name):
    parent.setdefault(name, name)
    while parent[name] != name:
        parent[name] = parent[parent[name]]
        name = parent[name]
    return name


assumed = set((out / "assumed.txt").read_text().split())


def plain(name):
    """An assumed net's `top_uq1` is `top`; any other name is its own."""
    stem = re.sub(r"_uq\d+$", "", name)
    return stem if stem in assumed else name


for line in (out / f"{cell}.ext").read_text().splitlines():
    names = [plain(name) for name in re.findall(r'"([^"]*)"', line)]
    if line.startswith(("node ", "substrate ")) and names:
        find(names[0])
    elif line.startswith("equiv "):
        parent[find(names[1])] = find(names[0])

lost = sorted({label for label, *_ in labels if label not in parent})
if lost:
    raise SystemExit(f"labels Magic did not attach to any node: {lost}")

nets: dict[str, dict[str, list[str]]] = {}
nodes: dict[str, dict[str, list[str]]] = {}
for label, net, block, terminal in labels:
    node = find(label)
    nets.setdefault(net, {}).setdefault(node, []).append(f"{block}.{terminal}")
    nodes.setdefault(node, {}).setdefault(net, []).append(f"{block}.{terminal}")

shared = [n for n, m in nets.items() if sum(map(len, m.values())) > 1]
opens = sorted(n for n in shared if len(nets[n]) > 1)
shorts = [m for m in nodes.values() if len(m) > 1]
single = sorted(set(nets) - set(shared))
lines = [
    f"nets on two or more block terminals: {len(shared)}",
    f"  whole: {len(shared) - len(opens)}: " + " ".join(sorted(set(shared) - set(opens))),
    f"  OPEN:  {len(opens)}: " + " ".join(opens),
]
for net in opens:
    pieces = " | ".join(sorted(",".join(t) for t in nets[net].values()))
    lines.append(f"    {net}: {len(nets[net])} pieces: {pieces}")
lines.append(f"  SHORTS: {len(shorts)}")
for members in shorts:
    lines.append(
        "    " + " = ".join(f"{net} ({','.join(t)})" for net, t in sorted(members.items()))
    )
lines.append(f"nets with one block terminal, not checkable here: {' '.join(single)}")
(out / "nets.txt").write_text("\n".join(lines) + "\n")
(out / "verdict.txt").write_text(f"{len(opens)} {len(shorts)}\n")
PY

# 5. compare
(cd "${WORK:?}" && netgen -batch lvs "$OUT/$CELL.gds.spice $CELL" "$OUT/$CELL.sch.spice $CELL" \
    "$PDK_ROOT/$PDK/libs.tech/netgen/sky130A_setup.tcl" "$OUT/compare.out") \
    > "$OUT/netgen.log" 2>&1 || true
test -s "$OUT/compare.out" || { echo "   netgen wrote no report"; exit 1; }

sed 's/^/   /' "$OUT/nets.txt"
echo "   netgen, top level (layout | schematic):"
grep -E '^Number of (devices|nets)' "$OUT/compare.out" | tail -2 | sed 's/^/     /'

read -r opens shorts < "$OUT/verdict.txt"
fail=0
test "$opens" -eq 0 || fail=1
test "$shorts" -eq 0 || fail=1
grep -q "Final result: Circuits match uniquely" "$OUT/compare.out" || {
    echo "   NOT a unique match:"
    grep -E "Final result|Netlists do not match|failed pin matching" "$OUT/compare.out" \
        | sort | uniq -c | sed 's/^/     /'
    fail=1; }
if grep -qiE "property error|property failure" "$OUT/compare.out"; then
    echo "   property errors: $(grep -ciE 'property error|property failure' "$OUT/compare.out") line(s)"
    grep -iE -A2 "property error|property failure" "$OUT/compare.out" | head -20 | sed 's/^/     /'
    fail=1
else
    echo "   property errors: none reported"
fi
test "$fail" -eq 0 || { echo "== TILE LVS FAILED -- see $OUT/compare.out =="; exit 1; }
echo "== tile LVS clean: circuits match uniquely, no opens, shorts or property errors =="
