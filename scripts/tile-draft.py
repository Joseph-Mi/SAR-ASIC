#!/usr/bin/env python3
"""Assemble the drawn blocks into one tile and report what the fit costs.

Placement only -- no inter-block routing -- because the question this
answers is whether the pieces can coexist at all, and that is settled by
geometry rather than by wires. `layout/tile_draft.py` says why this had to
be built before the DAC's reshape rather than after it.

The digital macro is included when a LibreLane run has produced one, because
"can we see the digital block in there" is a fair question and the answer is
yes: `build/lane2/runs/*/54-klayout-streamout/sar_top.klayout.gds`.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "layout")]

import gdspy  # noqa: E402

import floorplan  # noqa: E402
import power_stripes  # noqa: E402
import sky130  # noqa: E402
import template  # noqa: E402
import tile_draft  # noqa: E402
import tinytapeout as tt  # noqa: E402

OUT = ROOT / "build" / "tile"

#: Where each block sits in the tile and which way up: (x, y, orientation),
#: micrometres, where (x, y) is the lower-left corner of the block *as turned*.
#:
#: The analog strip is the bottom `template.analog_strip()` of the die and the
#: digital macro sits above it.
#:
#: These are a signal-flow study's result at the 70 um digital half: blocks are
#: turned so that connected ports face each other. Measured output, so do not
#: nudge a coordinate by hand -- re-run the study, or say that it no longer is
#: that result.
PLACE = floorplan.PLACEMENT

#: The wire saving that chose this is an estimate from port positions; nothing
#: between the blocks is routed. No supply stripe lane was part of the choice,
#: so `make tile-stripes` is a separate question about it.
#: Why this arrangement and not the better-wired one. A corner-point search
#: over all 46,080 arrangements of the six blocks -- every permutation, each
#: with and without a quarter turn -- places them legally at a 70, 65 and
#: 61 um digital half and fails at 75 and 80. Corner-point placement is exact
#: for rectangle packing, since any packing slides down and left until it
#: touches, so that is a search space rather than a heuristic.
#:
#: A signal-flow study then measured arrangements cutting estimated wire by
#: 36-39%, chiefly by turning blocks so their ports face each other, and its
#: best at 70 um drops the floating `top` net from 171 um to 19. **Those are
#: not taken, and the reason is measured**: the platform's supply stripes run
#: vertically through the strip on met4, and the lane they need survives in
#: the first-fit family alone. Over every arrangement the study produced --
#: A61, A65, A70, B61, B65, B70, B70up, Bu70 -- the widest met4-free window
#: is 1.35 to 1.38 um usable, where two stripes at the electromigration width
#: need 6.18. The first fit leaves 6.94, at x 190.70..198.24.
#:
#: The lane exists there by accident rather than by design: it is where the
#: array's met4 comb happens to end before the input switches begin, and
#: every signal-flow variant moves the array across it. So the two goals are
#: mutually exclusive in this arrangement set, and the wire is given up
#: because a tile that cannot be powered is not a tile. A placement that
#: optimises wire *subject to* a lane is the open question; the study could
#: not have found one, because it did not know the constraint existed.
PLACEMENT = "corner-point first fit; signal flow declined, see above"


#: Orientation name to gdspy's (rotation in degrees, x_reflection). gdspy
#: mirrors about the x axis first and rotates second, so MY is MX turned 180.
#: The names are KLayout's and DEF's: MX mirrors about the x axis.
ORIENTATIONS = {
    "R0": (0, False),
    "R90": (90, False),
    "R180": (180, False),
    "R270": (270, False),
    "MX": (0, True),
    "MY": (180, True),
}


def place(cell, x: float, y: float, orientation: str = "R0"):
    """A reference to `cell`, turned, with its lower-left corner at (x, y).

    The corner is the turned block's and not the generator's origin, so a
    declared coordinate means the same thing in every orientation.
    """
    rotation, x_reflection = ORIENTATIONS[orientation]
    turned = gdspy.CellReference(cell, rotation=rotation, x_reflection=x_reflection)
    (bx0, by0), _ = turned.get_bounding_box()
    return gdspy.CellReference(
        cell, origin=(x - bx0, y - by0), rotation=rotation, x_reflection=x_reflection
    )


#: Derived from the ledger's own `source`, so a block is named once.
SOURCES = {b.name: f"build/layout/{floorplan.gds_stem(b)}.gds" for b in floorplan.drawn()}


def digital() -> pathlib.Path | None:
    """The hardened macro whose height is the declared split, if one exists.

    Thirteen runs are on disk at heights from 60.96 to 80 um, so taking the
    newest takes whichever was explored last -- which is 80, ten micrometres
    taller than `template.DIGITAL_HEIGHT`. A tile drawn from that one would
    overlap the analog strip while looking entirely deliberate, which is the
    "a figure from the wrong layer" error this project keeps recording. The
    run matching the declared split is the only one that belongs in a tile,
    and a mismatch is reported rather than quietly accommodated.
    """
    try:
        return template.macro_gds(ROOT)
    except (FileNotFoundError, ValueError) as why:
        # A draft without the macro is still worth drawing, so this one
        # reports and carries on where `template.macro_gds` raises.
        print(f"  {why}")
        return None


def main() -> int:
    width, strip_h = template.analog_strip()
    die_w, die_h = template.die_area()
    lib = gdspy.GdsLibrary()
    tile = lib.new_cell("sar_tile_draft")

    print(f"die {die_w:.2f} x {die_h:.2f} um; analog strip {width:.2f} x {strip_h:.2f}")
    print(f"digital half above y {strip_h:.2f}, {template.DIGITAL_HEIGHT:.2f} um tall")
    print()

    placed, total = {}, 0.0
    outside: list[str] = []
    for name, (x, y, orientation) in PLACE.items():
        path = ROOT / SOURCES[name]
        if not path.exists():
            print(f"  {name:16} MISSING {SOURCES[name]}")
            continue
        src = gdspy.GdsLibrary(infile=str(path))
        cell = src.top_level()[0]
        for sub in src.cells.values():
            if sub.name not in lib.cells:
                lib.add(sub, overwrite_duplicate=True)
        ref = place(cell, x, y, orientation)
        tile.add(ref)
        (bx0, by0), (bx1, by1) = ref.get_bounding_box()
        w, h = bx1 - bx0, by1 - by0
        placed[name] = ((x, y), (x + w, y + h))
        total += w * h
        over = ""
        if y + h > strip_h + 1e-6 or x + w > width + 1e-6:
            outside.append(name)
        if y + h > strip_h + 1e-6:
            over = f"  OVER THE STRIP BY {y + h - strip_h:.2f} um"
        elif x + w > width + 1e-6:
            over = f"  OVER THE STRIP BY {x + w - width:.2f} um in x"
        print(f"  {name:16} at ({x:7.2f}, {y:7.2f}) {orientation:4}  {w:7.2f} x {h:6.2f}{over}")

    print()
    print(f"  analog device area {total:10.1f} um2 against a strip of {width * strip_h:.1f}")
    print(
        f"  occupancy {100 * total / (width * strip_h):.1f}%  -- over 100 means no packing exists"
    )

    dig = digital()
    if dig:
        src = gdspy.GdsLibrary(infile=str(dig))
        cell = src.top_level()[0]
        for sub in src.cells.values():
            if sub.name not in lib.cells:
                lib.add(sub, overwrite_duplicate=True)
        (bx0, by0), (bx1, by1) = cell.get_bounding_box()
        tile.add(gdspy.CellReference(cell, origin=(0 - bx0, strip_h - by0)))
        print(f"\n  digital {cell.name} from {dig.relative_to(ROOT)}")
        print(f"          {bx1 - bx0:.2f} x {by1 - by0:.2f} um at y {strip_h:.2f}")
    else:
        print("\n  no hardened digital macro found")

    print("\n  bounding-box overlaps between placed blocks:")
    names = sorted(placed)
    any_overlap = False
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            got = tile_draft.boxes_overlap(placed[a], placed[b])
            if got:
                any_overlap = True
                print(f"    {a} / {b}: {got[0]:.2f} x {got[1]:.2f} um")
    if not any_overlap:
        print("    none")

    # One verdict over what the two checks above already measured, because
    # neither is a headline. A block hanging out of the strip is flagged on
    # its own line in a list of six, and the occupancy printed above it is a
    # sum of areas that cannot see position at all -- so a reader scanning
    # for "98.5%" can come away with the opposite of what the run says. This
    # adds no measurement; it repeats the two it has where they can be read.
    if outside or any_overlap:
        print(
            "\n  THIS PLACEMENT IS NOT LEGAL: "
            + ", ".join(
                part
                for part in (
                    f"{len(outside)} block(s) outside the strip" if outside else "",
                    "blocks overlap" if any_overlap else "",
                )
                if part
            )
            + ".\n  The occupancy above is a lower bound on area and says "
            "nothing about whether an arrangement exists."
        )

    # The supply stripes are the project's own geometry, not something the
    # platform paints in later (`layout/power_stripes.py` has the reading that
    # corrected that). They go in the draft rather than after routing so the
    # router's existing metal4 ban over the lane is what keeps a route off
    # them, and so every gate downstream -- DRC, LVS, boundary, density,
    # antenna -- sees the tile that would be submitted.
    stripes = power_stripes.draw(tile, die_h)
    print("\n  supply stripes:")
    for net, (x0, y0, x1, y1) in sorted(stripes.items()):
        print(
            f"    {net:8} x {x0:7.3f} .. {x1:7.3f}  y {y0:6.3f} .. {y1:7.3f}"
            f"   {x1 - x0:.3f} um wide, {y1 - y0:.3f} um tall"
        )
    gap = power_stripes.spacing(die_h)
    print(
        f"    gap between them {gap:.3f} um against metal4's "
        f"{sky130.METAL4_SPACING:.3f} spacing rule"
    )
    print(
        f"    each stops {power_stripes.INSET:.3f} um from the die edge, "
        f"inside the platform's {tt.POWER_STRIPE_INSET_MAX:.3f} um bound"
    )

    # The via farm, drawn with the stripe rather than left to whatever single
    # cut the router happens to place. A cut is fixed in size, so current
    # between two layers is a count, and one cut under a stripe sized for
    # 20 mA carries 41.7x its limit and 160 mV -- over the whole budget.
    feet = power_stripes.draw_feet(tile, die_h)
    limit = sky130.via_current_limit("via3")
    print("\n  supply via farms:")
    for net, spec in sorted(feet.items()):
        x0, y0, x1, y1 = spec["pad"]
        cuts = len(spec["cuts"])
        worst = tt.I_PDN_DROP * 1e3 * spec["crowding"] / cuts
        print(
            f"    {net:8} {spec['rows']}x{spec['cols']} = {cuts} cuts at "
            f"x {x0:7.3f} .. {x1:7.3f}  y {y0:7.3f} .. {y1:7.3f}"
        )
        print(
            f"             crowding {spec['crowding']:.4f}, worst cut {worst:.4f} mA "
            f"of {limit:.2f}, {sky130.via_resistance('via3') / cuts * tt.I_PDN_DROP * 1e3:.3f} mV"
        )
    print("    drawn, not delivered: nothing is connected to them yet")

    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "sar_tile_draft.gds"
    lib.write_gds(str(path))
    print(f"\n  wrote {path.relative_to(ROOT)}")
    render(path)
    return 0


def render(path: pathlib.Path) -> None:
    """Draw the tile to a PNG, because the point is to look at it.

    Skipped without KLayout rather than failed: the GDS is the artifact and
    the picture is a convenience, so a bare runner should still get the
    measurement. Written beside the GDS under `build/` and not committed to
    `docs/img/`, whose figures are digest-checked against their inputs -- a
    picture that changes whenever any block is redrawn would stale that
    manifest on every run.
    """
    try:
        import pya
    except ImportError:
        print("  (no KLayout here, so no picture; the GDS is the artifact)")
        return

    view = pya.LayoutView()
    view.load_layout(str(path), 0)
    props = pathlib.Path("/foss/pdks/sky130A/libs.tech/klayout/tech/sky130A.lyp")
    if props.exists():
        view.load_layer_props(str(props))
    view.max_hier()
    view.zoom_fit()
    png = path.with_suffix(".png")
    view.save_image(str(png), 2400, 1700)
    print(f"  wrote {png.relative_to(ROOT)}")


if __name__ == "__main__":
    raise SystemExit(main())
