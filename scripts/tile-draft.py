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

import template  # noqa: E402
import tile_draft  # noqa: E402

OUT = ROOT / "build" / "tile"

#: Where each block sits in the tile, lower-left corner, micrometres.
#:
#: The analog strip is the bottom `template.analog_strip()` of the die and the
#: digital macro sits above it. These follow the arrangement the floorplan
#: findings reason about -- array bottom-left, input switches bottom-right,
#: phase generator above the input switches -- so that the draft measures the
#: scheme already argued for rather than a new one.
PLACE = {
    # The array is the anchor: a solid rectangle across 59% of the strip's
    # width, so everything else is placed around it rather than with it.
    "cap_array": (0.0, 0.0),
    # Beside it, which is what makes the two x-disjoint and forces the DAC
    # into the band above -- the first premise of the floorplan finding.
    "input_switches": (199.170, 0.0),
    # In the band. The phase generator is 162.56 um wide and the notch above
    # the input switches is 135.71, which is the finding's own measurement of
    # why it cannot go there.
    "strongarm": (0.0, 93.640),
    "top_switch": (26.500, 93.640),
    "phase_gen": (31.000, 93.640),
    # What is left for the DAC, and the draft is here to say whether it fits.
    "dac_switches": (0.0, 116.530),
}

SOURCES = {
    "cap_array": "build/layout/cap_array.gds",
    "input_switches": "build/layout/input_switches.gds",
    "phase_gen": "build/layout/phase_gen.gds",
    "strongarm": "build/layout/strongarm.gds",
    "top_switch": "build/layout/top_switch.gds",
    "dac_switches": "build/layout/dac_switches.gds",
}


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
    import gdspy as _gds

    want = template.DIGITAL_HEIGHT
    found = []
    for path in sorted(
        (ROOT / "build" / "lane2" / "runs").glob("*/54-klayout-streamout/sar_top.klayout.gds")
    ):
        (_x0, y0), (_x1, y1) = _gds.GdsLibrary(infile=str(path)).top_level()[0].get_bounding_box()
        found.append((abs((y1 - y0) - want), str(path), y1 - y0))
    if not found:
        return None
    found.sort()
    if found[0][0] > 1e-6:
        print(f"  no hardened macro at the declared {want:.2f} um; nearest {found[0][2]:.2f}")
        return None
    return pathlib.Path(found[0][1])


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
    for name, (x, y) in PLACE.items():
        path = ROOT / SOURCES[name]
        if not path.exists():
            print(f"  {name:16} MISSING {SOURCES[name]}")
            continue
        src = gdspy.GdsLibrary(infile=str(path))
        cell = src.top_level()[0]
        for sub in src.cells.values():
            if sub.name not in lib.cells:
                lib.add(sub, overwrite_duplicate=True)
        (bx0, by0), (bx1, by1) = cell.get_bounding_box()
        # Place by lower-left, so the declared coordinate means what it says
        # rather than meaning wherever the generator happened to put the origin.
        tile.add(gdspy.CellReference(cell, origin=(x - bx0, y - by0)))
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
        print(f"  {name:16} at ({x:7.2f}, {y:7.2f})  {w:7.2f} x {h:6.2f}{over}")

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
