"""Generate the comparator's layout: place the devices, then ring the rows.

Lives in `scripts/` and not in either layer because it is the one thing that
needs both. `sim` owns the netlist the comparator was sized on and `layout`
owns the geometry, and `tests/test_layers.py` forbids either importing the
other -- rightly, since a generator that could import a bench could come to
depend on one. So the netlist crosses as a string, here.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import gdspy  # noqa: E402

import comparator_guard  # noqa: E402
import comparator_layout  # noqa: E402
import devices  # noqa: E402
import strongarm  # noqa: E402


def main() -> int:
    netlist = strongarm.subckt(strongarm.DESIGNED, devices.Sky130("tt"))
    report = comparator_layout.write(netlist)
    library = gdspy.GdsLibrary(infile=str(comparator_layout.OUT))
    top = library.cells[comparator_layout.TOP]
    rings = comparator_guard.add_rings(top, report["arranged"], report["placed"], report["sizes"])
    library.write_gds(str(comparator_layout.OUT))
    (lo, hi) = top.get_bounding_box()
    print(
        f"{comparator_layout.OUT}: {report['devices']} devices, "
        f"{hi[0] - lo[0]:.2f} x {hi[1] - lo[1]:.2f} um, "
        f"ring contacts n={rings['n']} p={rings['p']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
