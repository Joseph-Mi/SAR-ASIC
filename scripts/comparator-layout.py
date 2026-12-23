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
    portpads = comparator_route.port_pads(library, report["placed"], cells)
    vias = comparator_route.access(
        top, report["arranged"], report["placed"], nets, portpads, set(tied)
    )
    # The pads access() already grew are not candidates for the filler.
    patched = {(name, portpads[(name, port)]) for name, port in vias}
    grown = comparator_route.pad_undersized(
        top, report["arranged"], report["placed"], library, cells, patched
    )
    comparator_route.label_ports(top, rails, anchors)

    # --- trunks ------------------------------------------------------
    # The channel is the clear band between the two rows' devices. A
    # crossing net's trunk must sit strictly inside it for the ordering
    # guarantee to hold, so it is measured rather than assumed.
    n_top = comparator_guard.row_extent(report["arranged"], report["placed"], report["sizes"], "n")[
        3
    ]
    p_bottom = comparator_guard.row_extent(
        report["arranged"], report["placed"], report["sizes"], "p"
    )[1]
    margin = comparator_route.TRUNK_WIDTH / 2
    channel = (n_top + margin, p_bottom - margin)
    rows_lo = comparator_guard.row_extent(
        report["arranged"], report["placed"], report["sizes"], "n"
    )[1]
    rows_hi = comparator_guard.row_extent(
        report["arranged"], report["placed"], report["sizes"], "p"
    )[3]
    plan = comparator_route.trunk_plan(vias, nets, report["arranged"], (rows_lo, rows_hi), channel)
    columns = comparator_route.assign_columns(plan, vias, nets)
    clashes = comparator_route.stub_conflicts(columns)
    if clashes:
        for clash in clashes:
            print(
                f"  CONFLICT {clash['terminals'][0]} ({clash['nets'][0]})"
                f" vs {clash['terminals'][1]} ({clash['nets'][1]}):"
                f" x {clash['x'][0]} / {clash['x'][1]},"
                f" gap {clash['gap']}, y overlap {clash['y_overlap']}"
            )
        raise SystemExit(f"{len(clashes)} stub conflicts")
    signal_ports = tuple(t for t in strongarm.TERMINALS if t not in ("vdd", "vss"))
    laid, trunks = comparator_route.route_trunks(top, plan, columns)
    comparator_route.label_block_ports(top, trunks, signal_ports)
    print(f"  channel {channel[0]:.2f}..{channel[1]:.2f} um ({channel[1] - channel[0]:.2f} wide)")
    print(
        f"  access vias {len(vias)}, pads grown to m1.6 {grown}, "
        f"trunks {laid['trunks']}, stubs {laid['stubs']}, jogs {laid['jogs']}"
    )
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
