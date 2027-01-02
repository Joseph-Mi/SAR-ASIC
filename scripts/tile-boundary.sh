#!/bin/sh
# Does any tile route weld itself to the hardened macro?
#
# `tile-lvs.sh` drops `sar_top` by CELL SELECTION, so the macro's wires,
# the analog pads and the glue are ungraded -- and the thing that cannot
# be graded any other way is a route shorting to the macro's own metal.
# DRC cannot see it (merged metal is one legal polygon, DD-20), and that
# script's netgen half compares against `xschem/sar_analog.sch`, which
# has no macro on it.
#
# So this is a CONDUCTOR check and not a circuit comparison: the macro is
# stripped to interconnect, every pin of it is labelled from its own text,
# every analog block terminal is labelled as `tile-lvs.sh` labels them,
# and union-find over Magic's `.ext` says which of those share a node.
# Two labels of different nets on one node is a weld.
#
# No schematic is needed, which is the whole point -- the far side of the
# boundary has no netlist in this repository.
#
#   OUT=build/boundary/run GDS=build/tile/sar_tile_routed.gds \
#       sh scripts/tile-boundary.sh
#
# Runs Magic in a private scratch directory: eight of this repository's
# extraction scripts `rm -f ./*.mag ./*.ext` in the root, so two at once
# read each other's intermediates and neither says so.
set -eu

ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
OUT=${OUT:-build/boundary/run}
GDS=${GDS:-build/tile/sar_tile_routed.gds}
PYTHON=${PYTHON:-python3}
PATHS=$ROOT/tech:$ROOT/reference:$ROOT/model:$ROOT/sim:$ROOT/layout
CELL=tile_boundary

test -f "$GDS" || { echo "no layout at $GDS -- run 'make route-two-layer' first"; exit 1; }
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
for stale in nets.txt verdict.txt "$CELL.ext"; do : > "${OUT:?}/$stale"; done
WORK=$(mktemp -d "$OUT/wd.XXXXXX")
trap 'rm -rf "${WORK:?}"' EXIT
cp "$GDS" "$WORK/input.gds"
echo "== tile boundary: routes against the macro's own metal =="
echo "   input sha256: $(sha256sum "$WORK/input.gds" | cut -c1-16)"

# 1. black-box the macro, label both sides, flatten
PYTHONPATH=$PATHS $PYTHON - "$WORK" "$OUT" "$CELL" <<'PY'
import json
import pathlib
import sys

import klayout.db as db

import crossing_nets
import macro_blackbox

work, out, cell = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
layout = db.Layout()
layout.read(str(work / "input.gds"))
top = layout.top_cell()

cells, before, after, left = macro_blackbox.strip(layout)
print(f"   macro: {cells} cells, {before} shapes -> {after} interconnect, "
      f"{left} device-layer shape(s) left")
if left:
    raise SystemExit(f"the strip left {left} device-layer shapes: extraction would "
                     "build transistors and this is no longer a black box")

macro = layout.cell("sar_top")
inst = next(i for i in top.each_inst() if i.cell.name == "sar_top")

# Which macro pin carries which TILE net. The other pins are macro-only,
# and they are labelled under their own name rather than dropped: a route
# welding to `VGND` must collide with something, and the supplies are the
# largest target on the die.
import template

_macro = template.macro_gds(pathlib.Path("."))
carries = {port.terminal: port.net for port in crossing_nets.macro_ports(_macro)}
# And the power straps. They are the same TILE nets as the analog half's
# `vdd` and `vss` -- the macro just spells them the standard cells' way --
# so once they are joined, leaving them out would report the connection the
# tile exists to make as a weld. Which is what happened: the first routed
# tile to reach them came back with two welds reading
# `macro:VPWR = vdd` and `macro:VGND = vss`, each being the macro's rail on
# the same node as every analog block's terminal.
#
# This is a RENAMING and not a waiver, and the distinction is the whole
# point. A signal welded to a supply still collides with a name and is still
# reported; it now reports as `b3 = vdd` rather than `b3 = macro:VGND`,
# which is the same catch under the right name.
carries.update({port.terminal: port.net for port in crossing_nets.macro_supply_ports(_macro)})

labels = []
for li in layout.layer_indexes():
    for shape in macro.shapes(li).each():
        if not shape.is_text():
            continue
        name = shape.text.string
        net = carries.get(name, f"macro:{name}")
        where = inst.trans * db.Point(shape.text.x, shape.text.y)
        labels.append((li, where, f"mb_{len(labels)}", net, f"sar_top.{name}"))
macro_labels = len(labels)
# A label that did not survive the strip collides with nothing, so the
# weld it should have caught reports clean. Supplies are named because
# they are the largest target and the easiest to lose: they live on the
# label purpose and nowhere in `macro_ports`.
if not macro_labels:
    raise SystemExit("no macro pin labels survived: every weld would read clean")
# The supplies are the largest target on the die and the easiest to lose,
# so their labels are asserted to have survived the strip. Checked by the
# net they now carry rather than by a `macro:` prefix: they are tile nets
# since the straps were joined, and a check looking for the old spelling
# would have quietly stopped checking anything the moment that changed.
import interface

rails = {n for _, _, _, n, _ in labels if n in set(interface.MACRO_RAIL)}
if rails != set(interface.MACRO_RAIL):
    raise SystemExit(
        f"macro supply labels did not survive the strip: have {sorted(rails)}, "
        f"want {sorted(interface.MACRO_RAIL)} -- a route welded to the power "
        "grid would collide with nothing and this check would pass"
    )

blocks = set(crossing_nets.INSTANCES)
for block in sorted(blocks):
    binst = next((i for i in top.each_inst() if i.cell.name == block), None)
    if binst is None:
        raise SystemExit(f"block missing from the tile: {block}")
    nets = crossing_nets.terminals(block)
    seen = set()
    for li in layout.layer_indexes():
        for shape in binst.cell.shapes(li).each():
            if not shape.is_text() or shape.text.string not in nets:
                continue
            terminal = shape.text.string
            where = binst.trans * db.Point(shape.text.x, shape.text.y)
            labels.append((li, where, f"bl_{len(labels)}", nets[terminal],
                           f"{block}.{terminal}"))
            seen.add(terminal)
    if lost := set(nets) - seen:
        raise SystemExit(f"{block}: no label for terminals {sorted(lost)}")

print(f"   labels: {macro_labels} macro pin(s), {len(labels) - macro_labels} block terminal(s)")
top.name = cell
top.flatten(-1, True)
for li in layout.layer_indexes():
    for shape in [s for s in top.shapes(li).each() if s.is_text()]:
        shape.delete()
for li, where, tag, *_ in labels:
    top.shapes(li).insert(db.Text(tag, db.Trans(where.x, where.y)))
options = db.SaveLayoutOptions()
options.select_cell(top.cell_index())
layout.write(str(work / f"{cell}.gds"), options)
(out / "labels.json").write_text(
    json.dumps([[tag, net, where] for _, _, tag, net, where in labels])
)
PY

# 2. extract
cat > "$WORK/extract.tcl" <<TCL
gds read $WORK/$CELL.gds
load $CELL
select top cell
extract do local
extract all
quit -noprompt
TCL
(cd "$WORK" && magic -dnull -noconsole \
    -rcfile "$PDK_ROOT/$PDK/libs.tech/magic/sky130A.magicrc" extract.tcl) \
    > "$OUT/extract.log" 2>&1
test -s "$WORK/$CELL.ext" || { echo "   extraction produced nothing"; exit 1; }
cp "$WORK/$CELL.ext" "$OUT/$CELL.ext"

# 3. grade
PYTHONPATH=$PATHS $PYTHON - "$OUT" "$CELL" <<'PY'
import json
import pathlib
import sys

import ext_nodes

out, cell = pathlib.Path(sys.argv[1]), sys.argv[2]
labels = [tuple(r) for r in json.loads((out / "labels.json").read_text())]
nodes = ext_nodes.Nodes((out / f"{cell}.ext").read_text())

lost = sorted({w for t, _, w in labels if t not in nodes})
if lost:
    raise SystemExit(f"labels Magic attached to no node: {lost[:8]}")

nets, by_node, opens, shorts = ext_nodes.grade(labels, nodes)
crossing = [n for n, m in nets.items() if not n.startswith("macro:")]
lines = [
    f"nodes in the extraction: {len(nodes)}",
    f"labels graded: {len(labels)}  tile nets: {len(crossing)}",
    f"OPEN (one net on two nodes): {len(opens)}: " + " ".join(opens),
    f"WELDS (one node, two nets): {len(shorts)}",
]
for members in shorts:
    lines.append("    " + " = ".join(
        f"{net} ({','.join(w)})" for net, w in sorted(members.items())))
(out / "nets.txt").write_text("\n".join(lines) + "\n")
(out / "verdict.txt").write_text(f"{len(opens)} {len(shorts)}\n")
PY

sed 's/^/   /' "$OUT/nets.txt"

# 4. the two halves connectivity cannot reach, both of them geometry
PYTHONPATH=$PATHS $PYTHON - "$WORK" "$OUT" <<'GEO'
import pathlib
import sys

import macro_identity
import macro_trespass
import template

work, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
tile = work / "input.gds"

# (a) Is this the macro that was verified? LibreLane's own netgen matched
# `sar_top` against its netlist, and that verdict reaches this tile only
# if this tile holds that macro. Geometry says so or nothing does.
macro = template.macro_gds(pathlib.Path("."))
same, here, there, differing = macro_identity.compare(tile, macro)
verdict = "the same macro" if same else "DIFFERENT"
print(f"   macro identity: tile {here[:16]}  disk {there[:16]}  -> {verdict}")
if not same:
    print(f"     against {macro}")
    for key, mine, theirs in differing[:6]:
        print(f"     layer {key}: tile {mine} shapes, disk {theirs}")

# (b) Foreign metal on the macro's own metal away from its pins: a weld to
# an INTERNAL net, which has no label for the union-find above to collide
# with. The macro carries thousands of internal pieces to land on.
found = macro_trespass.trespasses(macro_identity.read(tile))
total = sum(area for _, area, _, _ in found)
print(f"   foreign metal on macro metal outside a pin: {total:.3f} um2")
for name, area, pieces, boxes in found:
    print(f"     {name}: {area:.3f} um2 in {pieces} piece(s) at {', '.join(boxes)}")

(out / "geometry.txt").write_text(f"{0 if same else 1} {len(found)}\n")
GEO

read -r opens welds < "$OUT/verdict.txt"
read -r wrong_macro trespass < "$OUT/geometry.txt"
fail=0
for count in "$opens" "$welds" "$wrong_macro" "$trespass"; do
    test "$count" -eq 0 || fail=1
done
test "$fail" -eq 0 || {
    echo "== TILE BOUNDARY FAILED -- see $OUT/nets.txt =="; exit 1; }
echo "== tile boundary clean: the verified macro, no weld to it, no net split across it =="
