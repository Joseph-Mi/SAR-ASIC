"""Draw the phase generator: twenty-six gates of logic, ordered by measurement.

This is the first block here that is *logic* rather than an array of one
thing. The array is 1024 copies of a plate, the comparator is a latch
drawn for symmetry, and the input switches are a binary ladder of one
switch -- in each, where a device goes follows from what it is. Here
fifty-four devices form twenty-six gates with twenty-eight nets between
them, and nothing about a NOR says where it belongs.

So the placement is chosen by minimising wire rather than by argument,
and `layout/phase_gen_place.py` carries the measurement: an anneal over
half-perimeter wire length, 1.88x better than the netlist's own order
and 2.00x better than the signal order that was the obvious heuristic.

Two rows, nfets below and pfets above, each gate a column, because a
gate's two halves share their input net -- which makes it a vertical
stub instead of a journey. That is the standard-cell arrangement and it
is taken for the reason standard cells take it.

`conn_gates 1` is not optional. Without it the PDK's generator leaves
every finger's gate contact on its own net and the extraction reports
one gate node per finger: ninety-eight here, against twenty-six.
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
import input_switch_route  # noqa: E402
import phase_gen_place  # noqa: E402
import rings  # noqa: E402
import sky130  # noqa: E402
import template  # noqa: E402

TOP = "phase_gen"
OUT = pathlib.Path("build/layout") / f"{TOP}.gds"
WORK = pathlib.Path("build/phasegen")

#: Joins each cell's finger gates. See the module docstring.
GENCELL_OPTIONS = "conn_gates 1"

#: This block's gate gap. Narrower than `phase_gen_place.GATE_GAP`, which the
#: DAC switches also place by, so it is passed in and the constant is left alone.
PHASE_GAP = 1.4


def netlist() -> str:
    """The block as the benches build it, not a second statement of it."""
    scheme = analog.NonOverlap(devices=devices.Sky130("tt"))
    body = "\n".join(analog.generator_devices(scheme=scheme))
    ports = " ".join(analog.generator_terminals())
    return f".subckt {TOP} {ports}\n{body}\n.ends\n"


def lines() -> list:
    """The device lines alone, which is what the placer reads."""
    scheme = analog.NonOverlap(devices=devices.Sky130("tt"))
    return [line for line in analog.generator_devices(scheme=scheme) if line.strip()]


def drc(path: pathlib.Path, top: str) -> tuple[int, list]:
    """Count Magic's DRC errors, refusing to report on a file that is not there.

    **The absent file reports clean, and that is not a joke.** This
    script deletes its output before building, so that a crash cannot
    leave a half-written GDS for a deck to call clean -- and the first
    run after that change crashed in the router, leaving no file at
    all, whereupon every deck reported zero errors on nothing. The
    stale file and the missing file are the same failure wearing
    different clothes: a verdict about a file nobody checked was
    written.
    """
    if not path.exists():
        raise SystemExit(
            f"{path} does not exist, so there is nothing to check -- a deck "
            "asked about a missing file answers zero"
        )
    """Magic's DRC over the *written* file, at the full style.

    The full style and not the default, which omits the connectivity
    rules: on the input switches the default reported zero where there
    were 1108, every one of them `nwell.4`, `LU.2` or `LU.3`. A deck
    that cannot see the rules a body tie exists to satisfy cannot say a
    body tie is present.

    Over the written file because the placement run reports a count too,
    taken before the rings are drawn -- a number about a file that no
    longer exists by the time anyone reads it.
    """
    import os

    script = WORK / "drc.tcl"
    script.write_text(
        "\n".join(
            [
                f"gds read {path}",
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
            str(script),
        ],
        capture_output=True,
        text=True,
        cwd=pathlib.Path.cwd(),
    )
    # `drc count total`, not `drc list count`. The latter returns a
    # *list* -- rule names and their error coordinates -- so on a dirty
    # cell it prints thousands of brace-wrapped numbers and a count
    # parsed out of it finds nothing, which this reported as "Magic
    # never got as far as counting". It had; the instrument could not
    # read the answer. `count total` prints one line with one number,
    # and says "no errors" rather than printing a zero.
    if re.search(r"^No errors found\.?$", done.stdout, re.M):
        return 0, []
    match = re.search(r"Total DRC errors found:\s*(\d+)", done.stdout)
    if match is None:
        raise SystemExit(f"Magic reported neither a count nor a clean cell:\n{done.stdout[-600:]}")
    found = re.findall(r"^WHY: (.*)$", done.stdout, re.M)
    return int(match.group(1)), found


def clear_output() -> None:
    """Delete the GDS before building, so a crash cannot leave a stale one.

    **Measured, twice, in one session.** Magic writes the placed
    devices to this same path, and the Python half reads it back, adds
    the straps, rings, landings and routing, and writes it again. A
    crash in between leaves a *valid* GDS with the metal missing -- and
    DRC reports it **clean**, because less geometry breaks fewer rules.
    It read "beol:0" on a block whose router had raised an exception.
    An earlier measurement of free routing columns died with a KeyError
    on metal3 for the same reason, which is the only way anyone
    noticed.

    A deck's verdict is only about the file it was handed, and nothing
    in a clean verdict says that file is the one the generator meant to
    write.
    """
    if OUT.exists():
        OUT.unlink()


def main() -> int:
    import os

    body = lines()
    clear_output()
    found = comparator_layout.devices_from(netlist())
    print(f"  {len(body)} devices in {len(phase_gen_place.gates(body))} gates")

    WORK.mkdir(parents=True, exist_ok=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    sizes = comparator_layout.extents(found, WORK, options=GENCELL_OPTIONS)

    # The order is annealed against the width Magic reports, not against
    # the finger count that stood in for it while no cells existed. That
    # swap is the point of taking the width as a parameter.
    proxy = phase_gen_place.finger_widths(body)
    real = phase_gen_place.measured_widths(body, sizes, PHASE_GAP)
    order, cost = phase_gen_place.annealed_order(body, real)
    touching = phase_gen_place.nets(body)
    print(
        f"  gate order annealed: {cost:.2f} um of wire, against "
        f"{phase_gen_place.span_of(sorted(phase_gen_place.gates(body)), real, touching):.2f} "
        "alphabetical"
    )
    on_proxy, _ = phase_gen_place.annealed_order(body, proxy)
    print(
        f"  measured widths move {sum(a != b for a, b in zip(order, on_proxy, strict=True))}"
        f" of {len(order)} gates against the finger-count proxy"
    )

    placed, baselines = phase_gen_place.pack_columns(body, order, sizes, PHASE_GAP)
    width = max(x + w for _, x, w, _, _ in placed.values())
    height = baselines["p"] + max(h for r, _, _, h, _ in placed.values() if r == "p")
    strip_w, strip_h = template.analog_strip()
    print(f"  two rows, block {width:.2f} x {height:.2f} um")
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

    import input_switch_guard

    library = gdspy.GdsLibrary(infile=str(OUT))
    written = library.cells[TOP]
    if len(written.references) != len(arranged):
        raise SystemExit(f"{len(arranged)} devices asked for, {len(written.references)} instances")

    # The straps first, before the rings, because a ring drawn around a
    # row and then straps drawn into it is the same geometry in a worse
    # order -- the rings are sized from the row's extent and the strap
    # rails are part of that extent.
    #
    # A gencell's `nf` fingers share diffusion, which puts them in
    # SERIES, not in parallel: the extraction reads one long device of
    # the unit width. Nothing overlaps wrongly, so no DRC deck can see
    # it -- only the net count can, which is why this is checked against
    # the extraction and not against geometry. Here it bites the two
    # 64 um buffers (13 fingers each) and the two 32 um ones (7), and
    # leaves the single-finger logic alone.
    import array_bottom
    import device_strap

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

    # One ring per row, which is the body tie and not a shield: at
    # Magic's full style an unringed block reports `nwell.4`, `LU.2` and
    # `LU.3` in the hundreds. It is also what makes the pfet row legal at
    # all -- each gencell carries its own n-well 0.27 um from its
    # neighbour's against `nwell.2a`'s 1.27, and the ring's own well
    # covers the row and merges them. Measured: 23 FEOL errors before,
    # zero after.
    #
    # `input_switch_guard` is reused rather than copied. Its rule -- one
    # ring per row and never per flavour group, because a group ring
    # satisfies `nwell.4` and leaves a mid-row device 50 um from the
    # nearest tap against `LU.2` -- is a property of rows and not of
    # switches. No channel is reserved: that exists so a row's shared
    # gate line can leave, and this block's gate nets are internal.
    rung = input_switch_guard.add_rings(written, arranged, arrived, sizes, channel=0.0)
    taps = sum(v["taps"] for v in rung.values())
    print(f"  rings: {len(rung)} rows, {taps} tap contacts")

    # Every gate out to its own metal3 landing, in the gap beside its
    # cell -- the rails overhang the gate strap at both ends, so there
    # is nowhere inside a cell to land on it. `GATE_GAP` is sized for
    # exactly this and for nothing else.
    import phase_gen_route

    gated = phase_gen_route.reach_gates(
        written,
        placed,
        arrived,
        sizes,
        library,
        strapped,
        PHASE_GAP,
        array_bottom.rectangle,
        # Where each row's guard ring starts, so a landing at the end
        # of a row is bounded by the ring instead of by empty space the
        # ring is standing in.
        limits={
            row: ring["centre"][1][0] - rings.PSUB.strap_width / 2 - sky130.METAL1_SPACING
            for row, ring in rung.items()
        },
    )
    print(f"  gates: {len(gated)} brought out to metal3")

    # The 50 terminals that go to vdd or vss reach their row's ring
    # here; the 112 signal terminals are the router's problem.
    carried = phase_gen_route.supply_rails(body, placed)
    tied = phase_gen_route.tie_supplies(
        written, placed, strapped, rung, carried, array_bottom.rectangle
    )
    print(f"  supplies: {len(tied)} rails dropped onto a ring")

    # The 58 signal rails come up to metal3 too, so every terminal of
    # every net is on one layer before anything tries to join them.
    signals = phase_gen_route.signal_rails(body, placed)
    risen = phase_gen_route.reach_rails(written, placed, strapped, signals, array_bottom.rectangle)
    print(f"  signals: {len(risen)} rails raised to metal3")

    # Join the local nets on metal3. The global ones want lanes above
    # the block and are the next step; these reach their neighbour
    # without leaving the row band.
    boxes = phase_gen_route.pad_boxes(gated, risen, body)
    joined = phase_gen_route.join_on_lanes(
        written,
        boxes,
        array_bottom.rectangle,
        ceiling=written.get_bounding_box()[1][1],
        ports=set(analog.generator_terminals()),
    )
    print(
        f"  nets: {len(joined)} joined on metal4, "
        f"{sum(row[1] for row in joined.values())} via3 landings"
    )

    # The supplies are named too, or the check cannot see the one
    # short it exists to catch: `boxes` is signal pads only.
    pad1 = (sky130.VIA1_SIDE + 2 * sky130.VIA1_METAL1_ENCLOSURE_ADJACENT) / 2
    anchors = [
        (net, "METAL1_GDS", (x - pad1, x + pad1, edge - pad1, edge + pad1))
        for (net, x, edge) in tied.values()
    ]
    # The ports, in the order the netlist declares them -- the order is
    # the whole point and the set is not. Each signal is labelled on
    # its own metal4 lane, at the first via column, which is inside the
    # lane because the lane is drawn half a lane-width past it. The
    # supplies are labelled on their guard rings, which is the only
    # metal either of them has.
    met4 = (sky130.METAL4_PIN_GDS, sky130.METAL4_LABEL_GDS)
    met1 = (sky130.METAL1_PIN_GDS, sky130.METAL1_LABEL_GDS)
    # The terminals only. The other 23 lanes carry internal nodes --
    # `bbotn_s1` and its kind -- which are nets the block has and
    # not pins it offers, and labelling one would publish an
    # interface the netlist does not declare.
    declared = set(analog.generator_terminals())
    places = {
        net: (first, lane_y, *met4)
        for net, (lane_y, _n, first, _last) in joined.items()
        if net in declared
    }
    # Which rail a row carries is read out of the ties that were
    # actually drawn, not declared here. A second declaration could be
    # written to agree with a mistake; the ties are what the extraction
    # already checks, and a row whose devices tie to both rails is a
    # defect this makes loud rather than silent.
    rail_of_row: dict[str, set[str]] = {}
    for (device, _which), (net, _x, _edge) in tied.items():
        rail_of_row.setdefault(placed[device][0], set()).add(net)
    for row, rails in sorted(rail_of_row.items()):
        if len(rails) != 1:
            raise SystemExit(
                f"row {row} ties to {sorted(rails)}: a row carries one rail, "
                "so either the placement or the netlist disagrees with itself"
            )
        (x0, edge), (x1, _top) = rung[row]["centre"]
        places[next(iter(rails))] = ((x0 + x1) / 2, edge, *met1)
    ports = input_switch_route.add_ports(written, analog.generator_terminals(), places)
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

    library.write_gds(str(OUT))
    print(f"  wrote {OUT}")

    count, rules = drc(OUT, TOP)
    print(f"  drc on the written file: {count}")
    for rule in rules[:4]:
        print(f"    {rule}")
    return 1 if count else 0


if __name__ == "__main__":
    raise SystemExit(main())
