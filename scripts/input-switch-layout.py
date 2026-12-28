"""Draw the input switches: twenty-two devices, folded and packed in rows.

This is the first block in the project too wide for one row per flavour.
`drawn_fingers` folds each branch's `m` copies into fingers of one device,
which is what `switch_study` measured and chose, and at branch 9 that is
512 fingers in a cell 246.41 um wide and 2.01 um tall. Eleven of those in
a row is 498.59 um against a strip 334.88 um wide.

So each branch is split into parallel segments and the segments are packed
into rows -- `layout/input_switch_place.py` has the reasoning, the measured
cost, and why the finger width itself does not move. What this script does
is drive it: build the netlist the benches build, fold, measure every
distinct cell with Magic, pack, and emit the placement.

It deliberately sets no finger override. `comparator_layout.drawn_fingers`
already folds `m` into fingers, which is the unit width, and the unit width
is what the benches netlist -- so the drawn on-resistance is the one every
measurement in this repository was taken at. `switch_study` is the argument
and `sim/tests/test_switch_study.py` fails if an override ever appears here.
"""

import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import analog  # noqa: E402
import comparator_layout  # noqa: E402
import devices  # noqa: E402
import input_switch_place  # noqa: E402
import template  # noqa: E402

TOP = analog.INPUT_SWITCHES_NAME
OUT = pathlib.Path("build/layout") / f"{TOP}.gds"
WORK = pathlib.Path("build/insw")


def netlist() -> str:
    """The block as the benches build it, not a second statement of it."""
    scheme = analog.NonOverlap(devices=devices.Sky130("tt"))
    body = "\n".join(analog.input_switch_devices(scheme=scheme))
    ports = " ".join(analog.input_switch_terminals())
    return f".subckt {TOP} {ports}\n{body}\n.ends\n"


def drc(path: pathlib.Path, top: str) -> tuple[int, list[str]]:
    """Run Magic's DRC over a written GDS and return the count and the rules.

    Over the *written* file, deliberately. The placement run reports a count
    too, and it is taken before the metal1 pads are grown -- a number that
    describes a file which no longer exists by the time anyone reads it.
    Reporting it was this script's first version and it said "6141" about an
    artifact that is clean.
    """
    import os

    script = WORK / "drc.tcl"
    script.write_text(
        "\n".join(
            [
                f"gds read {path}",
                f"load {top}",
                "select top cell",
                "drc on",
                "drc euclidean on",
                # The style, and it is the whole check. Magic's default
                # style omits the connectivity-dependent rules, so it
                # reported 0 on a block carrying 1108 of them -- nwell.4
                # and the two latch-up rules, which are exactly the rules a
                # block without well taps breaks. `sak-drc.sh` uses the
                # full style and disagreed, which is how this was found and
                # is the standing lesson that one deck is never evidence.
                "drc style drc(full)",
                "drc check",
                "drc catchup",
                'puts "DRCTOTAL: [drc list count total]"',
                "set all [drc listall why]",
                'foreach {why boxes} $all { puts "DRCRULE: $why" }',
                "quit -noprompt",
            ]
        )
        + "\n"
    )
    pdk = pathlib.Path(os.environ["PDK_ROOT"]) / os.environ["PDK"]
    out = subprocess.run(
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
    ).stdout
    total = re.search(r"^DRCTOTAL: (\d+)$", out, re.M)
    rules = re.findall(r"^DRCRULE: (.*)$", out, re.M)
    if total is None:
        raise SystemExit("magic reported no DRC total; the check did not run")
    return int(total.group(1)), rules


#: The gates of a segment's fingers are one net, so the generator is asked
#: to join them. Without it the extraction reports one gate node per
#: finger and the block would need 2048 hand-drawn gate connections.
GENCELL_OPTIONS = "conn_gates 1"


def main() -> int:
    import os

    found = comparator_layout.devices_from(netlist())
    folded = input_switch_place.fold(found)
    before, after = input_switch_place.segment_junction(found, folded)
    print(f"  {len(found)} devices folded into {len(folded)} segments")
    print(f"  junction on vs: {before:.1f} -> {after:.1f} um2 ({after / before:.3f}x)")

    widths = {d.finger_width for d in found}
    if widths != {d.finger_width for d in folded}:
        raise SystemExit(
            "the fold moved a finger width, which is the axis switch_study decided "
            "the drawing on -- the segments are no longer the measured device"
        )

    WORK.mkdir(parents=True, exist_ok=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    sizes = comparator_layout.extents(folded, WORK, options=GENCELL_OPTIONS)
    placed, baseline = input_switch_place.pack(folded, sizes)
    width, height = input_switch_place.extent(placed, baseline, sizes)
    strip_w, strip_h = template.analog_strip()
    print(f"  {len(baseline)} rows, block {width:.2f} x {height:.2f} um")
    if width > strip_w or height > strip_h:
        raise SystemExit(
            f"the packed block is {width:.2f} x {height:.2f} um and the analog strip "
            f"is {strip_w:.2f} x {strip_h:.2f}: refusing to draw it"
        )

    script = WORK / "input_switches.tcl"
    script.write_text(
        comparator_layout.tcl(
            folded,
            placed,
            sizes,
            top=TOP,
            out=OUT,
            baseline=baseline,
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
    report = {}
    for key in ("BBOX", "DRCCOUNT"):
        match = re.search(rf"^{key}: (.*)$", result.stdout, re.M)
        report[key] = match.group(1).strip() if match else None
    arrived = comparator_layout.placements(result.stdout)
    missing = set(placed) - set(arrived)
    if missing:
        raise SystemExit(f"{len(missing)} segments did not reach the layout: {sorted(missing)[:6]}")
    import gdspy

    import comparator_route

    library = gdspy.GdsLibrary(infile=str(OUT))
    written = library.cells[TOP]
    if len(written.references) != len(placed):
        raise SystemExit(f"{len(placed)} segments asked for, {len(written.references)} instances")

    # The gencell pads every licon with 0.29 x 0.23 um of metal1, which is
    # 0.0667 um2 against `met1.6`'s 0.083 -- so every placed device breaks
    # the rule twice however it is wired, and the far pad has to grow even
    # though no net reaches it, because the rule is about the shape. The
    # comparator already solves this; nothing here is new but the caller.
    # The straps first: a gencell's `nf` fingers are `nf` devices in
    # SERIES until every even diffusion is tied together and every odd one
    # is. That is not a DRC error -- nothing overlaps wrongly -- so the
    # extraction is the only thing that can see it, which is why this lands
    # with LVS and not with the geometry.
    import array_bottom
    import device_strap

    strapped = {}
    for name, (_row, _x) in placed.items():
        strapped[name] = device_strap.strap_outside(
            written, library.cells[sizes[name][2]], arrived[name], array_bottom.rectangle
        )
    bars = sum(r["drain"]["bars"] + r["source"]["bars"] for r in strapped.values() if r)
    single = sorted(name for name, r in strapped.items() if not r)
    print(f"  straps: {len(strapped) - len(single)} segments, {bars} diffusion bars tied")
    print(f"  single-finger, nothing to parallel: {single}")

    # The rings: they are the body tie, and the unringed block breaks
    # nwell.4 and both latch-up rules 1108 times over.
    import input_switch_guard
    import input_switch_route

    tied = input_switch_guard.add_rings(
        written, placed, arrived, sizes, channel=input_switch_route.GATE_CHANNEL
    )
    print(f"  rings: {len(tied)} rows, {sum(v['taps'] for v in tied.values())} tap contacts")

    cells = {name: sizes[name][2] for name in placed}
    # The nets. `vs` first: it is the only one that needs no via, because
    # every source rail in a row is the same net at the same height.
    import input_switch_route
    import sky130

    left = written.get_bounding_box()[0][0]
    vs = input_switch_route.tie_sources(written, placed, strapped, left)
    print(f"  vs: {len(vs['rows'])} row bars joined by a spine at x={vs['spine_x']:.2f}")

    # The eleven branch nets. Each segment's drain rail climbs to its
    # net's metal4 lane on a metal3 riser of its own column.
    nets = {name: input_switch_route.branch_of(name) for name in placed}
    spans = input_switch_route.drain_spans(placed, strapped, nets)
    spans.update(input_switch_route.gate_spans(placed, tied))
    spans.update(input_switch_route.bulk_spans(placed, tied, stacked=True))
    columns = input_switch_route.assign_columns(spans)
    lanes = input_switch_route.bus_heights(
        set(nets.values())
        | set(input_switch_route.GATE_NETS.values())
        | set(input_switch_route.BULK_NETS.values()),
        written.get_bounding_box()[1][1],
        sky130.METAL4_SPACING,
    )
    runs = input_switch_route.route_drains(written, placed, strapped, nets, columns, lanes)
    print(
        f"  branches: {len(runs)} lanes, {sum(len(v) for v in runs.values())} risers, "
        f"{len(set(round(x, 4) for v in runs.values() for x in v))} columns"
    )

    # The two phase lines, each collected along its rows on metal1 and
    # taken out through the channel the ring reserved.
    phases = input_switch_route.tie_gates(written, placed, arrived, sizes, library, columns, lanes)
    print(f"  phases: {', '.join(f'{k} x{len(v)}' for k, v in sorted(phases.items()))}")

    # The twelve rings, which are the bodies, up to their two rails.
    bulk = input_switch_route.tie_bulk(written, placed, tied, columns, lanes, stacked=True)
    print(f"  bulk: {', '.join(f'{k} x{len(v)}' for k, v in sorted(bulk.items()))}")

    # The ports, in the order the netlist declares them. Every net but
    # `vs` ends on a metal4 lane, so that is where it is labelled; `vs`
    # is the metal2 spine and is labelled on it.
    import analog
    import port_fan

    met4 = (sky130.METAL4_PIN_GDS, sky130.METAL4_LABEL_GDS)
    half = input_switch_route.BUS_WIDTH / 2
    climbs = {net: xs for group in (runs, phases, bulk) for net, xs in group.items()}
    spans = {
        net: input_switch_route.grown_span(min(climbs[net]) - half, max(climbs[net]) + half)
        for net in sorted(climbs, key=lanes.get)
    }
    # A landing inside the block's present edges, so nothing can grow it.
    landing = port_fan.landing(sky130.METAL4_MIN_AREA)
    (x0, _), (x1, _) = written.get_bounding_box()
    # A router leaves a port up or down on metal3 as readily as along its
    # lane, and the risers are metal3. So a port also keeps a landing's
    # spacing from every other net's column, over the block's whole height.
    keep = landing / 2 + sky130.METAL3_SPACING
    metal3 = [
        (q[:, 0].min(), q[:, 0].max())
        for q in written.get_polygons(by_spec=True)[sky130.METAL3_GDS]
    ]
    blocked = {
        net: [
            (a - keep, b + keep)
            for a, b in metal3
            if not any(a - sky130.LAYOUT_GRID < x < b + sky130.LAYOUT_GRID for x in xs)
        ]
        for net, xs in climbs.items()
    }
    at = port_fan.fan(
        spans,
        {net: min(xs) for net, xs in climbs.items()},
        (x0 + landing / 2, x1 - landing / 2),
        half,
        landing / 2 + sky130.METAL4_SPACING,
        blocked,
    )
    added = 0.0
    for net, x in at.items():
        lo, hi = spans[net]
        for a, b in ((x - half, lo), (hi, x + half)):
            if b - a > sky130.LAYOUT_GRID / 2:
                array_bottom.rectangle(
                    written, (a, lanes[net] - half), (b, lanes[net] + half), sky130.METAL4_GDS
                )
                added += b - a
    print(f"  ports fanned along their lanes: {added:.2f} um of metal4 added")
    places = {net: (x, lanes[net], *met4) for net, x in at.items()}
    places["vs"] = (
        vs["spine_x"],
        vs["rows"][min(vs["rows"])][2],
        sky130.METAL2_PIN_GDS,
        sky130.METAL2_LABEL_GDS,
    )
    ports = input_switch_route.add_ports(written, analog.input_switch_terminals(), places)
    print(f"  ports: {len(ports)} -- {' '.join(ports)}")

    grown = comparator_route.pad_undersized(written, placed, arrived, library, cells, set())
    print(f"  metal1 pads grown for met1.6: {grown}")
    library.write_gds(str(OUT))

    (lo, hi) = written.get_bounding_box()
    print(
        f"  drawn: {hi[0] - lo[0]:.2f} x {hi[1] - lo[1]:.2f} um, "
        f"{len(written.references)} instances"
    )
    print(f"  wrote {OUT}")

    count, rules = drc(OUT, TOP)
    print(f"  drc on the written file: {count}")
    if count:
        for rule in dict.fromkeys(rules):
            print(f"    {rule}")
        raise SystemExit(f"{count} DRC errors in {OUT}")
    if report["DRCCOUNT"] not in (None, "0") and count == 0:
        print(f"  (the placement run said {report['DRCCOUNT']}, before the pads grew)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
