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
    if not db.Region(top.begin_shapes_rec(layout.layer(*PRBOUNDARY_GDS))).is_empty():
        raise SystemExit(f"{source} already carries a {PRBOUNDARY_GDS} boundary")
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
