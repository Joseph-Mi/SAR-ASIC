"""Did placing the blocks together merge any of their nets?

**A short is not a DRC error.** Two nets' metal overlapping merges into one
legal polygon, so every deck calls it clean -- which is how the comparator
read 11 conductors against 14 while five decks passed it. DRC at tile scope
is therefore half a gate, and this is the other half: extract the placed tile
and compare its conductor count against the same blocks extracted one at a
time. Equal means nothing merged.

**Via3 over a capacitor is not a via to metal3**, and getting that wrong is
what the first version of this did. The MiM's own plate (`capm`, 89/44) sits
*over* metal3 (70/20), which is the capacitor's bottom plate, and the contact
up to metal4 (70/44) lands on `capm`. Connected by overlap, that contact
touches the metal3 underneath it too -- so every capacitor in the array
became a short and the array extracted as **2** conductors where LVS reports
13. `array_check.extract` avoids this by stopping at metal3 and says so in
one line: "without treating a capacitor as a short". Covering metal4, which
the DAC and the array's top-plate bus need, means handling it rather than
stopping short: the contact is split into the part over `capm` and the part
not, and only the latter reaches metal3.

So the array's 13 is this instrument's calibration, and the run reports it:
a comparison of two large numbers is worth nothing until one of them is known
independently.
"""

import pathlib
import sys

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / part) for part in ("tech", "reference", "model", "layout")]

import floorplan  # noqa: E402
import sky130  # noqa: E402
import template  # noqa: E402

TILE = ROOT / "build/tile/sar_tile_draft.gds"
#: Chosen by height, not by name. This was a literal naming the `committed`
#: run, which is **70 um** tall against a declared split of 65 -- so this
#: instrument was counting conductors on a macro 5 um taller than the tile
#: it reports about, and at y 160.76 that macro runs past the top of the die.
MACRO = template.macro_gds(ROOT)
BLOCKS = ROOT / "build/layout"

#: What `make lvs-array` reports for the array, independently of anything
#: here. The bar this instrument has to clear before its tile figure means
#: anything.
ARRAY_NETS = 13

#: The blocks the tile actually contains -- read from the ledger that places
#: them, not listed here.
#:
#: Globbing `build/layout/` was wrong because the directory also holds
#: `dac_switches2.gds` and `strongarm_capshort.gds`, a packing experiment and
#: a mutation artifact, and a sum over a directory is a sum over whatever is
#: in the directory. But the hand-written tuple that replaced it was wrong a
#: second way, and worse: `tech/floorplan.PLACEMENT` decides what the tile
#: contains, so a block added there and not here is placed into the tile and
#: left out of "the parts". That is what happened when the glue arrived --
#: the tile came out **+32 conductors** against its own parts, which the
#: script correctly called impossible ("placing a block cannot create a
#: conductor") without being able to say which block was missing.
#:
#: So the one list is the ledger's, and `gds_stem` is the ledger's own answer
#: to the comparator being drawn in `strongarm.gds`.
PLACED = tuple(floorplan.gds_stem(b) for b in floorplan.drawn())


def conductors(path, cell=None):
    """Count conductors over metal1..metal4, capacitors kept as capacitors."""
    layout = db.Layout()
    layout.read(str(path))
    top = layout.cell(cell) if cell else layout.top_cell()
    extractor = db.LayoutToNetlist(top.name, layout.dbu)

    def region(spec):
        return db.Region(top.begin_shapes_rec(layout.layer(*spec)))

    plate = region(sky130.MIM_GDS_PLATE)
    contact = region(sky130.VIA3_GDS)
    # The contact over the MiM plate climbs from `capm`, not from metal3.
    on_plate = contact & plate
    off_plate = contact - plate

    named = {
        "m1": region(sky130.METAL1_GDS),
        "v1": region(sky130.VIA1_GDS),
        "m2": region(sky130.METAL2_GDS),
        "v2": region(sky130.VIA2_GDS),
        "m3": region(sky130.METAL3_GDS),
        "capm": plate,
        "v3": off_plate,
        "v3cap": on_plate,
        "m4": region(sky130.METAL4_GDS),
    }
    for name, shapes in named.items():
        extractor.register(shapes, name)
        extractor.connect(shapes)
    for left, right in (
        ("m1", "v1"),
        ("v1", "m2"),
        ("m2", "v2"),
        ("v2", "m3"),
        ("m3", "v3"),
        ("v3", "m4"),
        # `capm` is a plate, not a wire: it reaches metal4 through its own
        # contact and never reaches the metal3 it sits on. That gap is the
        # capacitor.
        ("capm", "v3cap"),
        ("v3cap", "m4"),
    ):
        extractor.connect(named[left], named[right])
    extractor.extract_netlist()
    netlist = extractor.netlist()
    return sum(sum(1 for _ in circuit.each_net()) for circuit in netlist.each_circuit())


def control():
    """Show the instrument can see a merge, by making one.

    An equality is only evidence if inequality was reachable. Two blocks are
    abutted legally and then overlapped by 1.5 um, which merges metal of
    different nets into single polygons -- and the count has to fall. Without
    this, a run reporting equality is indistinguishable from a run whose
    extraction silently returned the same number twice.
    """
    merged = {}
    for gap, label in ((sky130.METAL4_SPACING, "abutted legally"), (-1.5, "overlapped")):
        layout = db.Layout()
        layout.dbu = 0.001
        top = layout.create_cell("control")
        x = 0.0
        for name in ("cap_array", "input_switches"):
            src = db.Layout()
            src.read(str(BLOCKS / f"{name}.gds"))
            cell = layout.create_cell(f"{name}_c")
            cell.copy_tree(src.top_cell())
            box = src.top_cell().dbbox()
            top.insert(
                db.DCellInstArray(
                    cell.cell_index(),
                    db.DCplxTrans(1.0, 0.0, False, db.DVector(x - box.left, -box.bottom)),
                )
            )
            x += box.width() + gap
        out = ROOT / "build/tile" / f"control_{label.split()[0]}.gds"
        layout.write(str(out))
        # A merged file that holds no shapes is a real failure mode here: a
        # gdspy merge referencing cells read into other libraries wrote the
        # references and not the cells, and six DRC runs called the empty
        # result clean. The tell was a negative bounding box, unread.
        if top.bbox().empty():
            raise SystemExit(f"{out} holds no shapes; the control would run on nothing")
        merged[label] = conductors(out)
        print(f"  {label:18s} {merged[label]:6d} conductors")
    if merged["overlapped"] >= merged["abutted legally"]:
        raise SystemExit(
            "  the control did not merge anything, so this instrument has not "
            "been shown able to report a merge at all. A mutation that does "
            "not mutate tests nothing."
        )
    print(
        f"  the overlap merged {merged['abutted legally'] - merged['overlapped']} "
        f"conductors, so a merge is visible to this measurement\n"
    )


def main():
    if not TILE.exists():
        raise SystemExit(f"{TILE} is not built; run make tile-draft")

    array = conductors(BLOCKS / "cap_array.gds")
    print(
        f"calibration: the array extracts as {array} conductors, "
        f"against {ARRAY_NETS} from `make lvs-array`"
    )
    if array != ARRAY_NETS:
        raise SystemExit(
            "  the instrument does not reproduce the array's known net count, "
            "so its tile figure would be its own and not the layout's. "
            "Via3 over `capm` shorting the capacitors is the way this fails."
        )
    print("  it reproduces it, so the comparison below is of the layout\n")

    print("control: can this measurement report a merge?")
    control()

    total = 0
    print("  conductors, each extracted the same way:")
    for name in PLACED:
        path = BLOCKS / f"{name}.gds"
        if not path.exists():
            raise SystemExit(f"{path} is missing; the sum would omit a placed block")
        n = conductors(path)
        total += n
        print(f"  {name:18s} {n:6d}")

    # The macro is part of the tile too, and leaving it out turns this into
    # an inequality -- "more than the analog blocks" is satisfied by a tile
    # that merged three nets as readily as by one that merged none. Counting
    # it makes the comparison an equality, which is the only form that can
    # fail.
    if not MACRO.exists():
        raise SystemExit(f"{MACRO} is missing; without it this is an inequality")
    macro = conductors(MACRO)
    total += macro
    print(f"  {'sar_top (digital)':18s} {macro:6d}")
    print(f"  {'sum of the parts':18s} {total:6d}")

    tile = conductors(TILE)
    print(f"  {'the placed tile':18s} {tile:6d}")
    print(f"  {'difference':18s} {tile - total:+6d}\n")
    if tile == total:
        print("  equal: placing the blocks merged nothing")
    elif tile < total:
        print(
            f"  {total - tile} FEWER in the tile than in its parts. Placing them "
            f"merged that many nets, which no DRC deck can report."
        )
    else:
        print(
            f"  {tile - total} MORE in the tile than in its parts, which should "
            f"not happen: placing a block cannot create a conductor. Either a "
            f"block file is not what the tile placed, or something is counted "
            f"twice."
        )


if __name__ == "__main__":
    main()
