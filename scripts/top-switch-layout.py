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

import dataclasses
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import gdspy  # noqa: E402

import analog  # noqa: E402
import array_bottom  # noqa: E402
import comparator_guard  # noqa: E402
import comparator_layout  # noqa: E402
import comparator_route  # noqa: E402
import devices  # noqa: E402

TOP = analog.TOP_SWITCH_NAME
OUT = pathlib.Path("build/layout") / f"{TOP}.gds"
WORK = pathlib.Path("build/topsw")


def netlist() -> str:
    """The block as the benches build it, not a second statement of it."""
    scheme = analog.NonOverlap(devices=devices.Sky130("tt"))
    body = "\n".join(analog.top_switch_devices(scheme))
    ports = " ".join(analog.top_switch_terminals())
    return f".subckt {TOP} {ports}\n{body}\n.ends\n"


#: Drawn as a single 8 um finger rather than as the two 4 um copies the
#: netlist states. Three measurements say so and none of them is the
#: leakage figure the record warns against spending:
#:
#:   * on-resistance passing Vcm is 173 ohm against the split device's 181
#:     at tt and 330 against 344 at ss/125, where the budget is one pin's
#:     500 ohm -- and the same sweep has nf=8 at 419 ohm, 84% of budget
#:     before any wire, so fine fingering is what the budget rules out;
#:   * the model's L=0.15 cards bin width at 0.42/1/3/5/7/1010 um, so one
#:     8 um device is inside a card. `W_FINGER_MAX` is the netlister's own
#:     rule, not the model's, and it is why the netlist says m=2;
#:   * a fingered cell is several transistors until something straps its
#:     alternating diffusions, and one end diffusion has no port at all.
#:     nf=1 presents bare D/G/S and needs no strap.
#:
#: Area is the one axis against it -- 8.74 um2 against 7.38 -- which is
#: 1.4 um2 in a strip with thousands, and the junction it puts back on the
#: top plate is 1.88 fF on a 9467 fF array, 0.02% of the swing divider.
FINGERS = {"top": 1}


def main() -> int:
    text = netlist()
    found = tuple(
        dataclasses.replace(d, fingers=FINGERS.get(d.name))
        for d in comparator_layout.devices_from(text)
    )
    report = comparator_layout.write(text, out=OUT, workdir=WORK, top=TOP, devices=found)
    library = gdspy.GdsLibrary(infile=str(OUT))
    top = library.cells[TOP]
    comparator_guard.add_rings(top, report["arranged"], report["placed"], report["sizes"])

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

    # --- ports ---------------------------------------------------------
    # No trunks: a one-device block has no channel between rows to put them
    # in, and needs none -- each terminal is already a pad on a net of its
    # own. So each signal port is a pin and a label on its own pad, and the
    # supplies are labelled where they are, on the rail, exactly as
    # `label_block_ports` says of the comparator's.
    #
    # Both purposes, or the extraction declares no ports at all and LVS has
    # nowhere to begin: a shape on the *pin* purpose and the text on the
    # *label* purpose. A label on the drawing purpose is an annotation.
    import sky130

    written = []
    for port in analog.top_switch_terminals():
        if port in ("vdd", "vss"):
            continue
        hit = [
            (name, terminal)
            for name, ports in nets.items()
            for terminal in comparator_route.PORT_ORDER
            if ports.get(terminal) == port and (name, terminal) in vias
        ]
        if not hit:
            raise SystemExit(f"{port}: no access via carries this net")
        # `terminals` gives the ABSOLUTE position; `port_pads` is in the
        # device cell's own frame, and labelling from it put `top` and `vcm`
        # within a quarter of a micrometre of the origin, four micrometres
        # from the terminals they name. netgen caught it as pin matching
        # failing, which is the only gate that could have.
        cx, cy = terminals[hit[0]]
        cx, cy = comparator_guard.rings.snap(cx), comparator_guard.rings.snap(cy)
        half = sky130.METAL2_WIDTH_MIN / 2
        array_bottom.rectangle(
            top, (cx - half, cy - half), (cx + half, cy + half), sky130.METAL2_PIN_GDS
        )
        top.add(
            gdspy.Label(
                port,
                (cx, cy),
                layer=sky130.METAL2_LABEL_GDS[0],
                texttype=sky130.METAL2_LABEL_GDS[1],
            )
        )
        written.append(port)
    # vss reaches the block on the guard ring, which is the body tie, so it
    # is labelled on the ring's own metal1 rather than on a pad it has none of.
    flat = top.copy(f"flat_{TOP}", deep_copy=True).flatten()
    ring = [
        poly
        for poly in flat.get_polygons(by_spec=True).get(sky130.METAL1_GDS, [])
        if poly[:, 0].max() - poly[:, 0].min() > 2.0
    ]
    if not ring:
        raise SystemExit("no guard ring metal1 to label vss on")
    low = min(ring, key=lambda q: q[:, 1].min())
    rx = comparator_guard.rings.snap((low[:, 0].min() + low[:, 0].max()) / 2)
    ry = comparator_guard.rings.snap((low[:, 1].min() + low[:, 1].max()) / 2)
    half = sky130.METAL1_WIDTH_MIN / 2
    array_bottom.rectangle(
        top, (rx - half, ry - half), (rx + half, ry + half), sky130.METAL1_PIN_GDS
    )
    top.add(
        gdspy.Label(
            "vss",
            (rx, ry),
            layer=sky130.METAL1_LABEL_GDS[0],
            texttype=sky130.METAL1_LABEL_GDS[1],
        )
    )
    written.append("vss")

    (lo, hi) = top.get_bounding_box()
    print(f"  ports labelled: {written}")
    print(f"  {TOP}: {len(found)} device(s), {hi[0] - lo[0]:.2f} x {hi[1] - lo[1]:.2f} um")
    print(f"  rows present: {sorted(present)}   drc from magic: {report['drccount']}")
    print(f"  supplies tied: {len(tied)}   port vias: {len(vias)}")
    library.write_gds(str(OUT))
    print(f"  wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
