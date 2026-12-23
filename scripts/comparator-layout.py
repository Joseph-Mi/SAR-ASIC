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
import comparator_route  # noqa: E402
import devices  # noqa: E402
import strongarm  # noqa: E402


def main() -> int:
    netlist = strongarm.subckt(strongarm.DESIGNED, devices.Sky130("tt"))
    report = comparator_layout.write(netlist)
    library = gdspy.GdsLibrary(infile=str(comparator_layout.OUT))
    top = library.cells[comparator_layout.TOP]
    rings = comparator_guard.add_rings(top, report["arranged"], report["placed"], report["sizes"])

    # --- wiring -------------------------------------------------------
    found = comparator_layout.devices_from(netlist)
    segmented = comparator_layout.segments(found)
    nets = {d.name: dict(zip(comparator_route.PORT_ORDER, d.nets, strict=False)) for d in segmented}
    cells = {name: value[2] for name, value in report["sizes"].items()}
    terminals = comparator_route.terminals(library, comparator_layout.TOP, report["placed"], cells)
    flavours = {"n": comparator_guard.rings.PSUB, "p": comparator_guard.rings.NWELL}
    rails = {
        kind: comparator_route.rail_y(
            report["arranged"], report["placed"], report["sizes"], kind, flavour
        )
        for kind, flavour in flavours.items()
    }
    pads = comparator_route.pad_extents(library, report["placed"], cells)
    tied = comparator_route.tie_supplies(
        top,
        report["arranged"],
        report["placed"],
        report["sizes"],
        terminals,
        nets,
        rails,
        pads,
    )
    # Anchor each rail's port on a terminal that is actually on it, so the
    # pin sits on metal the rail owns rather than on an empty coordinate.
    anchors = {
        kind: terminals[next(k for k in tied if report["arranged"][k[0]][0] == kind)][0]
        for kind in ("n", "p")
    }
    comparator_route.label_ports(top, rails, anchors)
    print(f"  terminals {len(terminals)}, supply ties {len(tied)}")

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
