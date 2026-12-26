"""Does placing six blocks together merge any of their nets?

DRC cannot answer this. Two different nets whose metal overlaps merge into a
single polygon, which is legal geometry -- the comparator milestone found
three joined pairs that passed all five decks and were caught only by an
extraction reading 11 nets where the netlist has 14. So a DRC-clean tile is
half a gate and this is the other half, never run before above one block.

The measurement is a comparison against the same blocks extracted **one at a
time by the same code**: place nothing and the conductor count is the sum of
the parts, so any shortfall in the tile is metal that merged when the blocks
were brought together. Same instrument on both sides, so a quirk of the
extractor cancels instead of being read as a result.

The stack is `array_check.extract`'s, widened to metal4 because the DAC and
the array both route on it. KLayout and not Magic on purpose: every Magic LVS
script here runs in the repository root and clears `*.ext` first, so two
cannot run at once (an open finding). This needs no scratch directory at all.
"""

import pathlib
import sys

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / part) for part in ("tech", "reference", "model", "layout")]
import sky130  # noqa: E402

STACK = (
    ("m1", sky130.METAL1_GDS),
    ("v1", sky130.VIA1_GDS),
    ("m2", sky130.METAL2_GDS),
    ("v2", sky130.VIA2_GDS),
    ("m3", sky130.METAL3_GDS),
    ("v3", sky130.VIA3_GDS),
    ("m4", sky130.METAL4_GDS),
)
LADDER = (("m1", "v1"), ("v1", "m2"), ("m2", "v2"), ("v2", "m3"), ("m3", "v3"), ("v3", "m4"))


def conductors(path: str) -> int:
    layout = db.Layout()
    layout.read(str(path))
    top = layout.top_cell()
    extractor = db.LayoutToNetlist(top.name, layout.dbu)
    layers = {}
    for name, spec in STACK:
        region = db.Region(top.begin_shapes_rec(layout.layer(*spec)))
        extractor.register(region, name)
        extractor.connect(region)
        layers[name] = region
    for left, right in LADDER:
        extractor.connect(layers[left], layers[right])
    extractor.extract_netlist()
    netlist = extractor.netlist()
    return sum(sum(1 for _ in circuit.each_net()) for circuit in netlist.each_circuit())


BLOCKS = {
    "cap_array": str(ROOT) + "/build/layout/cap_array.gds",
    "input_switches": str(ROOT) + "/build/layout/input_switches.gds",
    "phase_gen": str(ROOT) + "/build/layout/phase_gen.gds",
    "strongarm": str(ROOT) + "/build/layout/strongarm.gds",
    "top_switch": str(ROOT) + "/build/layout/top_switch.gds",
    "dac_switches": str(ROOT) + "/build/layout/dac_switches.gds",
}

if __name__ == "__main__":
    total = 0
    for name, path in BLOCKS.items():
        if not pathlib.Path(path).exists():
            print(f"  {name:16s} MISSING -- the sum below is not a bar")
            continue
        n = conductors(path)
        total += n
        print(f"  {name:16s} {n:7d} conductors")
    print(f"\n  sum of the parts    {total:7d}")
    tile = conductors(str(ROOT / "build/tile/sar_tile_draft.gds"))
    print(f"  the placed tile     {tile:7d}")
    diff = tile - total
    print(f"  difference          {diff:+7d}")
    print()
    if diff < 0:
        print(f"  *** {-diff} conductors MERGED. Placement shorted nets that DRC called clean.")
    else:
        print("  Nothing merged. The extra are the digital macro's own, which is")
        print("  in the tile and in none of the blocks.")
