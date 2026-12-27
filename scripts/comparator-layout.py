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

import comparator_caps  # noqa: E402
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
    comparator_route.label_ports(
        top,
        rails,
        anchors,
        tuple(t for t in strongarm.TERMINALS if t in ("vdd", "vss")),
    )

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
    signal_ports = tuple(t for t in strongarm.TERMINALS if t not in ("vdd", "vss"))
    plan = comparator_route.trunk_plan(
        vias, nets, report["arranged"], (rows_lo, rows_hi), channel, signal_ports
    )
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
    laid, trunks = comparator_route.route_trunks(top, plan, columns)
    print(f"  channel {channel[0]:.2f}..{channel[1]:.2f} um ({channel[1] - channel[0]:.2f} wide)")
    print(
        f"  access vias {len(vias)}, pads grown to m1.6 {grown}, "
        f"trunks {laid['trunks']}, stubs {laid['stubs']}, jogs {laid['jogs']}"
    )
    print(f"  terminals {len(terminals)}, supply ties {len(tied)}")

    # --- the block's own filter capacitance ---------------------------
    # Not a load model: `c_node` is the latch's noise budget (see
    # `comparator_caps`), so a layout without these plates does not meet the
    # specification the block was signed off against. The targets come from
    # the same `DESIGNED` the netlist above was emitted from, so the drawn
    # value and the simulated one cannot drift apart.
    targets = {
        "xp": strongarm.DESIGNED.c_node,
        "xn": strongarm.DESIGNED.c_node,
        "bias": strongarm.DESIGNED.bias.c_bias,
    }
    plan = comparator_caps.geometry(targets)
    (blo, bhi) = top.get_bounding_box()
    band_top = comparator_guard.rings.snap(blo[1] - comparator_caps.CLEARANCE)
    origin = (
        comparator_caps.band_origin_x(plan, trunks, blo[0]),
        comparator_guard.rings.snap(band_top - plan["height"]),
    )
    band = comparator_caps.place(top, plan, origin)
    joined = comparator_caps.connect(top, band["exits"], trunks, band_top)
    # The bottom plate is vss for all five, so it stitches to the nearest
    # metal1 the rail already owns -- the lower guard ring, read out of the
    # layout rather than recomputed.
    flat = top.copy("flat", deep_copy=True).flatten()
    ring_m1 = [
        poly
        for poly in flat.get_polygons(by_spec=True).get(
            comparator_guard.rings.sky130.METAL1_GDS, []
        )
        if poly[:, 1].min() < blo[1] + 1.0 and poly[:, 0].max() - poly[:, 0].min() > 5.0
    ]
    if not ring_m1:
        raise SystemExit("no lower guard ring metal1 found to tie the bottom plate to")
    lowest = min(ring_m1, key=lambda q: q[:, 1].min())
    rail = (lowest[:, 1].min() + lowest[:, 1].max()) / 2
    span = (max(lowest[:, 0].min(), origin[0]), min(lowest[:, 0].max(), origin[0] + plan["width"]))
    ties = comparator_caps.tie_bottom_plate(top, plan, origin, rail, (span[0] + 1.0, span[1] - 1.0))
    print(
        f"  caps {len(plan['plates'])} plates of {plan['side']:.3f} um: "
        + ", ".join(f"{net} {plan['farads'][net] * 1e15:.1f} fF" for net in comparator_caps.ORDER)
    )
    print(
        f"  band {plan['width']:.2f} x {plan['height']:.2f} um at "
        f"({origin[0]:.2f}, {origin[1]:.2f}), {len(joined)} met4 straps, {ties} bottom-plate ties"
    )

    # Last, so the edges a port may be fanned out to are the finished block's.
    at = comparator_route.fan_channel_ports(top, trunks, signal_ports, channel)
    comparator_route.label_block_ports(top, trunks, signal_ports, at)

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
