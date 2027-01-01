"""Copy a GDS with a `prBoundary` rectangle over its top cell's extent.

`met_min_ca_density.lydrc` divides every layer's area by `input(235,4).area`,
so without that rectangle it divides by zero -- and the result is not an
error. Measured: klayout exits 0, the deck logs `-Infinity` for li1, metal1
and metal2 and `NaN` for metal3 upward, the three `-Infinity` rules do fire,
and the report carries **no items at all**, because each one draws its marker
onto an empty boundary. `sak-drc.sh` grades that deck by counting `<item>`,
so a density run with no boundary is indistinguishable from a clean one.

So the boundary is stamped rather than assumed, and the checker asserts the
densities it reads back are finite.

    python3 scripts/stamp-boundary.py <in.gds> <out.gds>
"""

import pathlib
import sys

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parent.parent / "tech")]

import klayout.db as db  # noqa: E402

#: The layer the density deck reads as the chip boundary. Not in
#: `tech/sky130.py`: no block of ours draws one, and this is a check's input
#: rather than a drawing rule.
PRBOUNDARY_GDS = (235, 4)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        raise SystemExit(__doc__)
    source, out = argv[1], argv[2]
    layout = db.Layout()
    layout.read(source)
    tops = layout.top_cells()
    if len(tops) != 1:
        raise SystemExit(f"{source} holds {len(tops)} top cells: {[c.name for c in tops]}")
    top = tops[0]
    box = top.dbbox()
    if box.empty() or box.width() <= 0 or box.height() <= 0:
        raise SystemExit(f"{source}: top cell {top.name} has no extent to bound")
    existing = db.Region(top.begin_shapes_rec(layout.layer(*PRBOUNDARY_GDS)))
    if not existing.is_empty():
        # A layout that already states its own boundary is the TILE, whose
        # boundary is the die and is the very rectangle this would draw. So it
        # passes through rather than being refused -- but only if it covers
        # what is being measured. A boundary smaller than the extent divides
        # by too little and reports densities above one, which is a wrong
        # number rather than a missing one and reads entirely plausible.
        have, want = existing.bbox(), top.bbox()
        if have.contains(want.p1) and have.contains(want.p2):
            print(
                f"{source} states its own {PRBOUNDARY_GDS} boundary "
                f"({have.width() / 1000:.2f} x {have.height() / 1000:.2f} um), kept"
            )
            layout.write(out)
            return 0
        # A boundary that does not cover what is being measured is WORSE than
        # none, because the deck divides by its area and returns a plausible
        # number instead of an infinity. The routed tile is the case: it has no
        # boundary of its own and inherits the macro's, 334.88 x 65.00 um of a
        # 334.88 x 225.76 um die, so every density would read about 3.5x high.
        #
        # Replaced rather than refused, because refusing blocks a measurement
        # that is perfectly well defined -- and announced rather than replaced
        # quietly, because which cell owned that boundary is worth knowing.
        owners = sorted(
            cell.name
            for cell in layout.each_cell()
            if cell.shapes(layout.layer(*PRBOUNDARY_GDS)).size()
        )
        print(
            f"{source}: its {PRBOUNDARY_GDS} boundary {have.to_s()} covers only "
            f"{100 * have.area() / want.area():.1f}% of the extent {want.to_s()} "
            f"-- drawn by {owners}, replaced with the extent"
        )
        for cell in layout.each_cell():
            cell.shapes(layout.layer(*PRBOUNDARY_GDS)).clear()
    top.shapes(layout.layer(*PRBOUNDARY_GDS)).insert(box.to_itype(layout.dbu))
    pathlib.Path(out).parent.mkdir(parents=True, exist_ok=True)
    layout.write(out)
    print(
        f"   boundary {PRBOUNDARY_GDS} over {top.name}: "
        f"{box.width():.3f} x {box.height():.3f} = {box.width() * box.height():.2f} um2"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
