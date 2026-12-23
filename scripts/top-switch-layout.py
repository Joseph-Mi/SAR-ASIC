"""Draw the top switch, the block DD-11 names first and DD-08 depends on.

One device, and it is deliberately its own block rather than a corner of a
bigger one: `xschem/top_switch.sch` is already that one device, its
terminal order is frozen in `analog.top_switch_terminals`, and the 8 um it
is wide was chosen against a measured R(W) curve to stay under one pin's
500 ohm at every corner. So the drawing has a netlist to be held to before
anything larger exists to hold it inside.

It is also where every generalisation the bigger blocks need gets found
cheaply. Two so far: the generator named its top cell `strongarm` whatever
it was drawing, and a block with devices of only one flavour has no p row
for the comparator's per-flavour loops to build a rail on.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import analog  # noqa: E402
import comparator_guard  # noqa: E402
import comparator_layout  # noqa: E402
import comparator_route  # noqa: E402
import devices  # noqa: E402
import gdspy  # noqa: E402

TOP = analog.TOP_SWITCH_NAME
OUT = pathlib.Path("build/layout") / f"{TOP}.gds"
WORK = pathlib.Path("build/topsw")


def netlist() -> str:
    """The block as the benches build it, not a second statement of it."""
    scheme = analog.NonOverlap(devices=devices.Sky130("tt"))
    body = "\n".join(analog.top_switch_devices(scheme))
    ports = " ".join(analog.top_switch_terminals())
    return f".subckt {TOP} {ports}\n{body}\n.ends\n"


def main() -> int:
    text = netlist()
    report = comparator_layout.write(text, out=OUT, workdir=WORK, top=TOP)
    library = gdspy.GdsLibrary(infile=str(OUT))
    top = library.cells[TOP]
    comparator_guard.add_rings(top, report["arranged"], report["placed"], report["sizes"])

    found = comparator_layout.devices_from(text)
    nets = {d.name: dict(zip(comparator_route.PORT_ORDER, d.nets, strict=False)) for d in found}
    cells = {name: value[2] for name, value in report["sizes"].items()}
    terminals = comparator_route.terminals(library, TOP, report["placed"], cells)
    flavours = {"n": comparator_guard.rings.PSUB, "p": comparator_guard.rings.NWELL}
    # Only the flavours this block actually has. The comparator has both and
    # could loop over the pair. `row_extent` refuses an absent row outright,
    # which is how this was found rather than drawn wrong.
    present = {d.kind for d in found}
    rails = {
        kind: comparator_route.rail_y(
            report["arranged"], report["placed"], report["sizes"], kind, flavour
        )
        for kind, flavour in flavours.items()
        if kind in present
    }
    pads = comparator_route.pad_extents(library, report["placed"], cells)
    # Whether there is anything to tie is a property of the block, so it is
    # computed and asserted rather than assumed either way. This one has
    # nothing: its four nets are top, phi_top, vcm and vss, and the only
    # supply among them sits on the *bulk*, which the psub ring is. The
    # comparator's every row has a rail terminal, so `tie_supplies` refusing
    # an empty result is the right guard there and must keep refusing --
    # hence the branch here instead of softening the function.
    supplies = {
        (name, port)
        for name, ports in nets.items()
        for port in comparator_route.TIED_PORTS
        if port in ports and ports[port] in ("vdd", "vss")
    }
    if supplies:
        tied = comparator_route.tie_supplies(
            top, report["arranged"], report["placed"], report["sizes"], terminals, nets, rails, pads
        )
    else:
        tied = ()
        print("  no supply on a device terminal: the ring is the body tie")
    portpads = comparator_route.port_pads(library, report["placed"], cells)
    vias = comparator_route.access(
        top, report["arranged"], report["placed"], nets, portpads, set(tied)
    )
    patched = {(name, portpads[(name, port)]) for name, port in vias}
    comparator_route.pad_undersized(
        top, report["arranged"], report["placed"], library, cells, patched
    )

    (lo, hi) = top.get_bounding_box()
    print(f"  {TOP}: {len(found)} device(s), {hi[0] - lo[0]:.2f} x {hi[1] - lo[1]:.2f} um")
    print(f"  rows present: {sorted(present)}   drc from magic: {report['drccount']}")
    print(f"  supplies tied: {len(tied)}   port vias: {len(vias)}")
    library.write_gds(str(OUT))
    print(f"  wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
