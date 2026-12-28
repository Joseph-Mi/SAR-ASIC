"""Render the tile so a person can SEE which routes landed.

Writes two PNGs: the whole tile, and the routes alone against block outlines.
The second is the one worth looking at -- in the full tile the blocks' own
tens of thousands of shapes drown out the 150-odd the router drew.

Blocks are drawn as outlines and routes as filled colour per layer, so a
route that stops short is visible as a gap rather than having to be counted.
"""

import pathlib
import sys

import klayout.db as db
import klayout.lay as lay

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import floorplan  # noqa: E402
import sky130  # noqa: E402
import template  # noqa: E402

GDS = ROOT / "build/tile/sar_tile_routed.gds"
OUT = ROOT / "build/tile"

#: met1 .. met4, warm to cool, plus the three cuts in white-ish.
COLOUR = {
    sky130.METAL1_GDS: 0xFF5555,
    sky130.METAL2_GDS: 0xFFAA33,
    sky130.METAL3_GDS: 0x55DD55,
    sky130.METAL4_GDS: 0x5599FF,
    sky130.VIA1_GDS: 0xFFFFFF,
    sky130.VIA2_GDS: 0xFFFFFF,
    sky130.VIA3_GDS: 0xFFFFFF,
}


def view(path, routes_only):
    v = lay.LayoutView()
    v.load_layout(str(path), 0)
    v.max_hier()
    W, H = template.die_area()
    v.zoom_box(db.DBox(-5, -5, W + 5, H + 5))
    for it in v.each_layer():
        spec = (it.source_layer, it.source_datatype)
        it.visible = spec in COLOUR
        if spec in COLOUR:
            it.fill_color = COLOUR[spec]
            it.frame_color = COLOUR[spec]
            it.width = 2 if routes_only else 1
            it.transparent = not routes_only
    v.update_content()
    return v


def main() -> int:
    if not GDS.exists():
        print(f"  no {GDS.relative_to(ROOT)} -- run `make route-tile` first")
        return 1
    W, H = template.die_area()
    strip_h = template.analog_strip()[1]
    print(f"  die {W} x {H} um;  analog strip up to y {strip_h},")
    print(f"  digital macro ABOVE that, y {strip_h} .. {H} -- the top band")
    print()
    for name, (_x, y, _) in sorted(floorplan.PLACEMENT.items(), key=lambda kv: -kv[1][1]):
        block = next(b for b in floorplan.drawn() if b.name == name)
        print(f"      {name:16s} y {y:7.2f} .. {y + block.drawn[1]:7.2f}")
    print()

    v = view(GDS, routes_only=False)
    whole = OUT / "tile.png"
    v.save_image(str(whole), 2400, 1620)
    print(f"  wrote {whole.relative_to(ROOT)}")

    # routes alone: read the router's cell out into its own layout
    src = db.Layout()
    src.read(str(GDS))
    rc = next((c for c in src.each_cell() if c.name == "inter_block_routes"), None)
    if rc is not None:
        only = db.Layout()
        only.dbu = src.dbu
        top = only.create_cell("routes_only")
        for li in src.layer_indexes():
            info = src.get_info(li)
            dst = only.layer(info.layer, info.datatype)
            for sh in rc.shapes(li).each():
                top.shapes(dst).insert(sh)
        # block outlines, so the gaps are readable
        frame = only.layer(81, 0)
        for name, (x, y, _) in floorplan.PLACEMENT.items():
            b = next(bb for bb in floorplan.drawn() if bb.name == name)
            top.shapes(frame).insert(
                db.DBox(x, y, x + b.drawn[0], y + b.drawn[1]).to_itype(only.dbu)
            )
        rp = OUT / "routes.gds"
        only.write(str(rp))
        v2 = view(rp, routes_only=True)
        for it in v2.each_layer():
            if (it.source_layer, it.source_datatype) == (81, 0):
                it.visible = True
                it.frame_color = 0x888888
                it.fill_color = 0x000000
                it.transparent = True
        v2.update_content()
        rpng = OUT / "routes.png"
        v2.save_image(str(rpng), 2400, 1620)
        print(f"  wrote {rpng.relative_to(ROOT)}  <- the one to look at")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
