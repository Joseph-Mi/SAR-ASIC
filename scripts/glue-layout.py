"""Draw the forced-input glue: fifty-one gates in front of the DAC switches.

This is the block that stands between the two halves of the tile. The digital
macro drives `dac_b[9:0]` and the generator drives `phi_conv`; the DAC
switches read `bit_dac[9:0]` and `phi_dac`. Until this block exists those are
different names for nets nobody has drawn, so ten of the sixteen
digital-to-analog nets have no analog-side port to be routed to --
`crossing_nets.boundary()` carries the bus and `crossing_nets.wiring()` had
nowhere to land it.

Its circuit is `analog.force_glue_devices`, which is verified in simulation
and is what the benches build. Nothing here states the netlist a second time:
the devices, their widths and the port order are read from that function.

The machinery is the phase generator's, reused rather than copied -- a
column per gate, metal1 strap rails, a metal3 landing per gate, and metal4
lanes. The columns are folded into `glue_place.ROW_PAIRS` stacked row pairs so
the block fits beside the array, each pair with its own lanes, and
`layout/glue_route.py` joins the pairs and brings every terminal out on the
right face. What this block adds to the placing is `layout/glue_place.py`,
whose column rule merges a NOR's four devices into one column instead of two
(the DAC switches paid 37.5 um of width for not doing that) and whose gate
order is searched against three controls rather than asserted.

`conn_gates 1` is not optional. Without it the PDK's generator leaves every
finger's gate contact on its own net and the extraction reports one gate node
per finger.
"""

import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import glue_route  # noqa: E402

import analog  # noqa: E402
import comparator_layout  # noqa: E402
import devices  # noqa: E402
import glue_place  # noqa: E402
import input_switch_route  # noqa: E402
import rings  # noqa: E402
import sky130  # noqa: E402
import template  # noqa: E402

TOP = "glue"
OUT = pathlib.Path("build/layout") / f"{TOP}.gds"
WORK = pathlib.Path("build/glue")

#: Joins each cell's finger gates. See the module docstring.
GENCELL_OPTIONS = "conn_gates 1"

#: This block's gate gap. See `glue_place.GLUE_GAP` for why it is not the
#: constant the DAC switches place by, and for the sweep that chose it.
#: Overridable only so that sweep can be re-run; the committed value is the
#: module's.
GAP = float(os.environ.get("GLUE_GAP", glue_place.GLUE_GAP))

#: Row pairs, two device rows each. Overridable for the same reason.
PAIRS = int(os.environ.get("GLUE_PAIRS", glue_place.ROW_PAIRS))
CHANNEL = float(os.environ.get("GLUE_CHANNEL", glue_place.CHANNEL))


def scheme():
    return analog.NonOverlap(devices=devices.Sky130("tt"))


def lines() -> list:
    """The device lines alone, which is what the placer reads."""
    return [line for line in analog.force_glue_devices(scheme=scheme()) if line.strip()]


def netlist() -> str:
    """The block as the benches build it, not a second statement of it."""
    body = "\n".join(lines())
    ports = " ".join(analog.force_glue_terminals())
    return f".subckt {TOP} {ports}\n{body}\n.ends\n"


def drc(path: pathlib.Path, top: str) -> tuple[int, list]:
    """Magic's DRC over the *written* file, at the full style.

    Refusing to report on a file that is not there: this script deletes its
    output before building, and a crash in the router would otherwise leave
    nothing for a deck to call clean. An absent file answers zero.
    """
    if not path.exists():
        raise SystemExit(
            f"{path} does not exist, so there is nothing to check -- a deck "
            "asked about a missing file answers zero"
        )
    script = WORK / "drc.tcl"
    script.write_text(
        "\n".join(
            [
                f"gds read {path.resolve()}",
                f"load {top}",
                "select top cell",
                "drc style drc(full)",
                "drc check",
                "drc catchup",
                "drc count total",
                'foreach w [drc listall why] { puts "WHY: [lindex $w 0]" }',
                "quit -noprompt",
                "",
            ]
        )
    )
    pdk = pathlib.Path(os.environ["PDK_ROOT"]) / os.environ["PDK"]
    done = subprocess.run(
        [
            "magic",
            "-dnull",
            "-noconsole",
            "-rcfile",
            str(pdk / "libs.tech/magic/sky130A.magicrc"),
            # Absolute: Magic runs with `WORK` as its working directory, so
            # that the `.mag` and `.ext` files an extraction leaves behind
            # land in the scratch tree rather than in the repository root,
            # where eight LVS and PEX scripts delete them. A relative script
            # path reaches nothing from there, and Magic's complaint is
            # "neither a count nor a clean cell" -- which reads like a dirty
            # block rather than a file it never opened.
            str(script.resolve()),
        ],
        capture_output=True,
        text=True,
        cwd=WORK,
    )
    if re.search(r"^No errors found\.?$", done.stdout, re.M):
        return 0, []
    match = re.search(r"Total DRC errors found:\s*(\d+)", done.stdout)
    if match is None:
        raise SystemExit(f"Magic reported neither a count nor a clean cell:\n{done.stdout[-600:]}")
    return int(match.group(1)), re.findall(r"^WHY: (.*)$", done.stdout, re.M)


def clear_output() -> None:
    """Delete the GDS before building, so a crash cannot leave a stale one."""
    if OUT.exists():
        OUT.unlink()


def main() -> int:
    body = lines()
    clear_output()
    found = comparator_layout.devices_from(netlist())
    held = glue_place.columns(body)
    print(f"  {len(body)} devices in {len(held)} columns")

    WORK.mkdir(parents=True, exist_ok=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    sizes = comparator_layout.extents(found, WORK, options=GENCELL_OPTIONS)

    real = glue_place.widths_of(body, sizes, GAP)
    order, table = glue_place.best_order(body, real)
    chosen = min(table, key=table.get)
    print("  gate order, micrometres of wire:")
    for name in sorted(table, key=table.get):
        mark = "  <- taken" if name == chosen else ""
        print(f"    {name:13} {table[name]:9.2f}{mark}")

    placed, baselines = glue_place.pack(body, order, sizes, GAP, PAIRS, CHANNEL)
    width = max(x + w for _, x, w, _, _ in placed.values())
    height = max(baselines[r] + h for r, _, _, h, _ in placed.values())
    strip_w, strip_h = template.analog_strip()
    print(f"  {2 * PAIRS} rows, devices {width:.2f} x {height:.2f} um")
    if width > strip_w or height > strip_h:
        raise SystemExit(
            f"the packed block is {width:.2f} x {height:.2f} um and the analog strip "
            f"is {strip_w:.2f} x {strip_h:.2f}: refusing to draw it"
        )

    arranged = {name: (row, x) for name, (row, x, _, _, _) in placed.items()}
    script = WORK / f"{TOP}.tcl"
    script.write_text(
        comparator_layout.tcl(
            found,
            arranged,
            sizes,
            top=TOP,
            out=OUT,
            baseline=baselines,
            options=GENCELL_OPTIONS,
        )
    )
    for stale in WORK.glob("*.mag"):
        stale.unlink()
    pdk = pathlib.Path(os.environ["PDK_ROOT"]) / os.environ["PDK"]
    result = subprocess.run(
        [
            "magic",
            "-dnull",
            "-noconsole",
            "-rcfile",
            str(pdk / "libs.tech/magic/sky130A.magicrc"),
            str(script),
        ],
        capture_output=True,
        text=True,
        cwd=pathlib.Path.cwd(),
    )
    arrived = comparator_layout.placements(result.stdout)
    missing = set(arranged) - set(arrived)
    if missing:
        raise SystemExit(f"{len(missing)} devices did not reach the layout: {sorted(missing)[:6]}")
    match = re.search(r"^BBOX: (.*)$", result.stdout, re.M)
    print(f"  placed {len(arrived)} devices, bbox {match.group(1).strip() if match else '?'}")

    import gdspy

    import array_bottom
    import device_strap
    import input_switch_guard
    import phase_gen_route

    library = gdspy.GdsLibrary(infile=str(OUT))
    written = library.cells[TOP]
    if len(written.references) != len(arranged):
        raise SystemExit(f"{len(arranged)} devices asked for, {len(written.references)} instances")

    strapped = {}
    for name in arranged:
        strapped[name] = device_strap.strap_outside(
            written, library.cells[sizes[name][2]], arrived[name], array_bottom.rectangle
        )
    bars = sum(r["drain"]["bars"] + r["source"]["bars"] for r in strapped.values() if r)
    single = [name for name, r in strapped.items() if not r]
    print(
        f"  straps: {len(strapped) - len(single)} devices paralleled, "
        f"{bars} diffusion bars tied; {len(single)} single-finger"
    )

    rung = input_switch_guard.add_rings(written, arranged, arrived, sizes, channel=0.0)
    taps = sum(v["taps"] for v in rung.values())
    print(f"  rings: {len(rung)} rows, {taps} tap contacts")

    gated = phase_gen_route.reach_gates(
        written,
        placed,
        arrived,
        sizes,
        library,
        strapped,
        GAP,
        array_bottom.rectangle,
        limits={
            row: ring["centre"][1][0] - rings.PSUB.strap_width / 2 - sky130.METAL1_SPACING
            for row, ring in rung.items()
        },
    )
    print(f"  gates: {len(gated)} brought out to metal3")

    carried = phase_gen_route.supply_rails(body, placed)
    tied = phase_gen_route.tie_supplies(
        written, placed, strapped, rung, carried, array_bottom.rectangle
    )
    print(f"  supplies: {len(tied)} rails dropped onto a ring")

    rail_of_row: dict[str, str] = {}
    for (device, _which), (net, _x, _edge) in tied.items():
        row = placed[device][0]
        if rail_of_row.setdefault(row, net) != net:
            raise SystemExit(
                f"row {row} ties to {net} and {rail_of_row[row]}: a row carries one "
                "rail, so either the placement or the netlist disagrees with itself"
            )
    straps = phase_gen_route.strap_rings(written, rung, rail_of_row, array_bottom.rectangle)
    print(f"  rails: {' '.join(sorted(straps))} strapped across their rings")

    signals = phase_gen_route.signal_rails(body, placed)
    risen = phase_gen_route.reach_rails(written, placed, strapped, signals, array_bottom.rectangle)
    print(f"  signals: {len(risen)} rails raised to metal3")

    boxes = phase_gen_route.pad_boxes(gated, risen, body)
    declared = set(analog.force_glue_terminals())
    signal_places, routed = glue_route.join_by_pair(
        written, boxes, rung, declared, array_bottom.rectangle
    )
    print(
        f"  nets: {routed['lanes']} lanes on metal4, {routed['landings']} via3 landings; "
        f"{len(routed['cross'])} cross pairs on spines: {' '.join(routed['cross'])}"
    )
    print("  channel used above each pair, um: " + " ".join(f"{h:.2f}" for h in routed["heights"]))

    pad1 = (sky130.VIA1_SIDE + 2 * sky130.VIA1_METAL1_ENCLOSURE_ADJACENT) / 2
    anchors = [
        (net, "METAL1_GDS", (x - pad1, x + pad1, edge - pad1, edge + pad1))
        for (net, x, edge) in tied.values()
    ]
    places = {
        net: (x, y, sky130.METAL4_PIN_GDS, sky130.METAL4_LABEL_GDS)
        for net, (x, y) in signal_places.items()
    }
    for row, rail in sorted(rail_of_row.items()):
        (x0, edge), (x1, _top) = rung[row]["centre"]
        places[rail] = ((x0 + x1) / 2, edge, sky130.METAL1_PIN_GDS, sky130.METAL1_LABEL_GDS)
    ports = input_switch_route.add_ports(written, analog.force_glue_terminals(), places)
    print(f"  ports: {len(ports)} -- {' '.join(ports)}")

    merged = phase_gen_route.shorts(written, boxes, anchors)
    if merged:
        for group in merged:
            print(f"  SHORT: {sorted(group)}")
        raise SystemExit(
            f"{len(merged)} group(s) of nets are electrically one. No DRC deck "
            "reports a short, so this is checked here, before the file is "
            "written and before a deck can call it clean."
        )
    print("  shorts: none")
    broken = phase_gen_route.opens(written, boxes, anchors)
    if broken:
        raise SystemExit(f"nets left in pieces, which no DRC deck reports: {broken}")
    print("  opens: none")

    library.write_gds(str(OUT))
    (lower, upper) = written.get_bounding_box()
    shapes = sum(len(polys) for polys in written.get_polygons(by_spec=True).values())
    print(
        f"  wrote {OUT}: {shapes} shapes, bbox "
        f"{upper[0] - lower[0]:.3f} x {upper[1] - lower[1]:.3f} um"
    )

    count, rules = drc(OUT, TOP)
    print(f"  drc on the written file: {count}")
    for rule in rules[:6]:
        print(f"    {rule}")
    return 1 if count else 0


if __name__ == "__main__":
    raise SystemExit(main())
