#!/usr/bin/env python3
"""Draw the DAC switches: a binary ladder and the logic that drives it.

The last undrawn block of the analog half. It is the first that is two blocks
at once -- `layout/dac_switch_place.py` has the measurement that settled why
it needs both placers -- and this script is the flow around that seam.

It follows `scripts/phase-gen-layout.py` step for step, because the lessons
that script carries are not about the phase generator:

  * straps before rings, since a ring is sized from a row's extent and the
    strap rails are part of that extent;
  * a gencell's `nf` fingers share diffusion, which puts them in SERIES, so
    every device is strapped or the extraction reads one long device of the
    unit width -- and no DRC deck can see that, only the net count can;
  * one ring per row and never per flavour group, because a group ring
    satisfies `nwell.4` and still leaves a mid-row device 50 um from the
    nearest tap against `LU.2`;
  * the output GDS is deleted before building, because a crash leaves a valid
    file with the metal missing and DRC reports it clean;
  * `drc style drc(full)`, because the default style omits connectivity rules
    and once reported 0 on a block carrying 1108 of them.

What is particular to this block is the seam. The logic's rows are
gate-gapped and the ladder's are not, so a router that assumes one spacing is
wrong about half the block. The gate nets are where that bites: the input
switches tie a whole row to one phase line with a single bar, and here every
branch's switch gate is a different net driven by that branch's own taper --
21 nets over 21 devices, measured from the netlist.

**The ladder's rows are not abutted, which this said for three runs and is
worth correcting rather than quietly fixing.** `input_switch_place.pack`
spaces its segments at the device pitch, and for a pfet row that pitch is
`nwell.2a`'s 1.27 um, because each gencell carries its own n-well. So the
pfet half of the ladder could always hold a riser and only the nfet rows,
at 0.27 um, could not. The fix is therefore an escape at each *gate-net*
boundary rather than a third packing scheme -- segments of one branch share
a gate and need nothing -- and it costs no width and no row, because the
widest ladder row is a pfet row that pays nothing. The guard in `main`
is what holds that, since it is a claim about these rows and not about the
arithmetic.
"""

from __future__ import annotations

import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import analog  # noqa: E402
import comparator_layout  # noqa: E402
import dac_switch_place  # noqa: E402
import devices  # noqa: E402
import input_switch_place  # noqa: E402
import template  # noqa: E402

TOP = analog.DAC_SWITCHES_NAME
OUT = pathlib.Path("build/layout") / f"{TOP}.gds"
WORK = pathlib.Path("build/dacsw")

#: Join each segment's finger gates on li and metal1. Without it the
#: extraction reports one gate node per finger and the block would need
#: thousands of hand-drawn gate connections.
GENCELL_OPTIONS = "conn_gates 1"


#: Divide each branch's DAC switch unit count, as `MosSwitches` does.
#:
#: An experiment knob read from the environment, `1:1` for the committed
#: block. It is read here rather than passed because the Makefile target
#: takes no arguments, and it prints what it read: a layout drawn at a
#: sizing nobody can see in the output would be the worst of the options.
#:
#: Paired with `threshold_study --switch-divisor`, which measures what the
#: same change costs in linearity. Neither is the block until both agree.
SWITCH_DIVISOR = os.environ.get("SAR_DAC_DIVISOR", "1:1")


def netlist() -> str:
    """The block, from the same function the benches build it with."""
    n, _, pdiv = SWITCH_DIVISOR.partition(":")
    switches = analog.MosSwitches(dac_divisor_n=int(n), dac_divisor_p=int(pdiv))
    scheme = analog.NonOverlap(devices=devices.Sky130("tt"), switches=switches)
    body = "\n".join(analog.dac_switch_devices(scheme=scheme))
    ports = " ".join(analog.dac_switch_terminals())
    return f".subckt {TOP} {ports}\n{body}\n.ends\n"


def _magic(script: pathlib.Path) -> str:
    import os

    pdk = pathlib.Path(os.environ["PDK_ROOT"]) / os.environ["PDK"]
    return subprocess.run(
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


def drc(path: pathlib.Path, top: str) -> tuple[int, list[str]]:
    """Magic's own DRC on the written file, at the full style.

    `drc style drc(full)` is load-bearing: the default omits connectivity
    rules. And `drc list count` is not used -- on a dirty cell it returns a
    list and the count parse finds nothing.
    """
    script = WORK / "drc.tcl"
    script.write_text(
        "\n".join(
            [
                f"gds read {path}",
                f"load {top}",
                "select top cell",
                "drc on",
                "drc euclidean on",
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
    out = _magic(script)
    total = re.search(r"^DRCTOTAL: (\d+)$", out, re.M)
    rules = re.findall(r"^DRCRULE: (.*)$", out, re.M)
    if total is None:
        raise SystemExit("magic reported no DRC total; the check did not run")
    return int(total.group(1)), rules


def clear_output() -> None:
    """Delete the GDS before building.

    A crash partway leaves a valid file with the metal missing, and every DRC
    deck calls that clean. Deleting it first means a failed run has no output
    rather than a passing one.
    """
    if OUT.exists():
        OUT.unlink()


#: Which ladder row flavours share a guard ring with the row above them.
#:
#: The gap a shared ring reclaims is also a routing channel, so this is a
#: trade and not a free saving. Measured on this block: sharing both pairs
#: takes the ladder's three channels from 6, 6, 8 metal4 tracks to 2, 6, 2,
#: and 13 nets want one, so the router refuses it. The pfet pair alone is
#: the better single choice -- it saves 3.950 um against the nfet pair's
#: 2.700, because `nwell.2a` makes its row gap 1.630 -- and it costs one
#: channel rather than two.
SHARED_RING_FLAVOURS = ("p",)


def main() -> int:

    import gdspy

    import array_bottom
    import device_strap
    import input_switch_guard
    import input_switch_route

    found = comparator_layout.devices_from(netlist())
    switches, logic = dac_switch_place.split(found)
    print(f"  {len(found)} devices: {len(switches)} switches, {len(logic)} logic")

    needed = dac_switch_place.for_sizing(found)
    WORK.mkdir(parents=True, exist_ok=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    clear_output()

    sizes = comparator_layout.extents(needed, WORK, options=GENCELL_OPTIONS)
    print(f"  measured {len(sizes)} device cells")

    placed, baseline = dac_switch_place.place(found, sizes, share_rings=SHARED_RING_FLAVOURS)
    width, height = dac_switch_place.extent(placed, baseline, sizes)
    strip_w, strip_h = template.analog_strip()
    print(f"  {len(baseline)} rows, block {width:.2f} x {height:.2f} um")

    # The strip's bounding box is NOT the test, and using it was a check that
    # could not fail: the five drawn blocks already occupy 32,266.8 um2 of it,
    # so a block that clears 334.88 x 155.76 can still have nowhere to go. The
    # honest figure is what the strip has left, and this block does not fit
    # it -- which is a floorplan decision and not this script's to take, so it
    # is reported rather than enforced.
    import floorplan

    free = floorplan.strip_area() - floorplan.drawn_area()
    print(f"  packed {width * height:,.1f} um2 against {free:,.1f} um2 left in the strip")
    if width > strip_w or height > strip_h:
        raise SystemExit(
            f"the packed block is {width:.2f} x {height:.2f} um and the analog strip "
            f"is {strip_w:.2f} x {strip_h:.2f}: it does not fit in any orientation"
        )
    if width * height > free:
        print(
            f"  OVER BUDGET by {width * height - free:,.1f} um2 "
            f"({width * height / free:.2f}x what is left). Drawing it anyway: a measured "
            "size is what the floorplan needs, and the ledger's estimate was extrapolated."
        )

    # The ladder must not be what sets the block's width. The block is as wide
    # as the widest row either group produces, so a ladder capped below the
    # logic's own width pays guard-ringed row pairs for width it is not using
    # -- measured at 3,814.5 um2 between a 250 um ladder and a 280 um one,
    # with the width identical at 312.66 either way. A ladder allowed the full
    # width is worse again, because the packer fills greedily to its cap and
    # then sets the width itself.
    #
    # Checked here and not in `layout/tests/` because it is a statement about
    # this block's real proportions: on a fabricated fixture the logic spans
    # 37 um against 92 gates' 312, so the assertion would hold or fail on the
    # fixture's shape rather than the block's.
    starved, starved_base = dac_switch_place.place(found, sizes, ladder_width=1.0)
    logic_width, _ = dac_switch_place.extent(starved, starved_base, sizes)
    # The guard used to refuse any block whose width the *ladder* sets, on the
    # grounds that `LADDER_ROW_WIDTH` was then buying rows at the cost of
    # width. That was the right check while the logic was the wider half. It
    # is not any more: merging each NOR's two halves into one column -- they
    # were split by `gate_of` dropping a character from each end, so `Xgn0n0`
    # and `Xgn0p0` became two "gates" each with an empty row -- took the logic
    # to 264.41 um, under the ladder's 274.85.
    #
    # So the question the guard should ask is not which half is wider, it is
    # whether the block fits where it has to go. Width buys height here, and
    # height is what binds: the band above the comparator is the strip's width
    # less the comparator's, and a block inside it may legitimately be as wide
    # as the ladder wants.
    import floorplan as _fp

    comparator = next(b for b in _fp.BLOCKS if b.name == "comparator")
    band_width = template.analog_strip()[0] - comparator.drawn[0]
    if width > band_width + 1e-6:
        raise SystemExit(
            f"the block is {width:.2f} um wide against the {band_width:.2f} um "
            "the band above the comparator clears -- so LADDER_ROW_WIDTH "
            f"({dac_switch_place.LADDER_ROW_WIDTH}) or LOGIC_ROW_WIDTH "
            f"({dac_switch_place.LOGIC_ROW_WIDTH}) is buying rows at the cost "
            "of a width the floorplan does not have"
        )
    setter = "ladder" if width > logic_width + 1e-6 else "logic"
    print(f"  the {setter} sets the width, {width:.2f} um, inside the band's {band_width:.2f}")

    # The ladder's gate escapes must not cost a ROW, and must leave the
    # ladder inside the width the logic already sets. Not "must not cost
    # width", which is what this asserted first and is the wrong quantity:
    # the escape does widen the ladder, 268.93 to 274.85 um, and the block is
    # 312.66 either way because the logic sets it. A guard that forbids the
    # ladder any width at all forbids the escape for no gain -- the check
    # above already refuses a ladder that reaches past the logic.
    switches, _ = dac_switch_place.split(found)
    folded = input_switch_place.fold(switches)
    plain, plain_base = input_switch_place.pack(
        folded, sizes, row_width=dac_switch_place.LADDER_ROW_WIDTH
    )
    escaped, escaped_base = input_switch_place.pack(
        folded,
        sizes,
        row_width=dac_switch_place.LADDER_ROW_WIDTH,
        escape=dac_switch_place.gate_escape(),
        gate_net=dac_switch_place.gate_nets(switches, folded),
    )
    bare = max(x + sizes[n][0] for n, (_, x) in plain.items())
    with_escape = max(x + sizes[n][0] for n, (_, x) in escaped.items())
    if len(escaped_base) != len(plain_base):
        raise SystemExit(
            f"the ladder's gate escapes cost a row: {len(escaped_base)} rows "
            f"against {len(plain_base)} without them, at a "
            f"{dac_switch_place.gate_escape():.3f} um escape. Three pitches of "
            "riser freedom costs a row here and two does not -- re-derive it "
            "rather than paying a guard-ringed pair for one more column"
        )
    # Graded against the band rather than against the logic, for the reason
    # the width guard above records: since each NOR's halves share a column
    # the logic is the narrower half, so "wider than the logic" no longer
    # means "too wide". What the escape must not do is push the block past
    # the room it has.
    if with_escape > band_width + 1e-6:
        raise SystemExit(
            f"the ladder's gate escapes take it past the band: {with_escape:.2f} "
            f"um against the {band_width:.2f} um above the comparator, so the "
            f"{dac_switch_place.gate_escape():.3f} um escape is buying riser "
            "freedom at the cost of a width the floorplan does not have"
        )
    print(
        f"  ladder gate escapes: {bare:.2f} -> {with_escape:.2f} um in "
        f"{len(escaped_base)} rows, inside the band's {band_width:.2f}"
    )

    script = WORK / f"{TOP}.tcl"
    script.write_text(
        comparator_layout.tcl(
            needed,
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
    log = _magic(script)

    arrived = comparator_layout.placements(log)
    absent = set(placed) - set(arrived)
    if absent:
        raise SystemExit(f"{len(absent)} devices did not reach the layout: {sorted(absent)[:6]}")
    print(f"  placed {len(arrived)} devices")

    library = gdspy.GdsLibrary(infile=str(OUT))
    written = library.cells[TOP]
    if len(written.references) != len(placed):
        raise SystemExit(f"{len(placed)} devices asked for, {len(written.references)} instances")

    strapped = {}
    for name in placed:
        strapped[name] = device_strap.strap_outside(
            written, library.cells[sizes[name][2]], arrived[name], array_bottom.rectangle
        )
    bars = sum(r["drain"]["bars"] + r["source"]["bars"] for r in strapped.values() if r)
    print(f"  straps: {len(strapped)} devices, {bars} diffusion bars tied")

    # The ring reserves a channel past each row's right edge, which is where
    # the last branch of a ladder row puts its gate riser. Zero was right while
    # nothing was routed and is not now: `ladder_gate_spans` gives branch `j`
    # the gap before its successor and the last branch the channel, which is a
    # bijection only if the channel exists.
    # Stacked same-flavour rows share one ring, and `place` above left the
    # room for exactly that: a shared pair is spaced rail to rail rather
    # than ring-gap-ring. The two have to agree about which rows pair, so
    # the grouping is derived from the baseline `place` produced rather
    # than restated -- a ring drawn around a spacing nobody left room for
    # lands on its own devices.
    groups = input_switch_guard.pair_rows(
        sorted({key for key, _ in placed.values()}),
        baseline,
        flavours=SHARED_RING_FLAVOURS,
    )
    rung = input_switch_guard.add_rings(
        written,
        placed,
        arrived,
        sizes,
        channel=input_switch_route.GATE_CHANNEL,
        groups=groups,
    )
    taps = sum(v["taps"] for v in rung.values())
    shared = [g for g in groups if len(g) > 1]
    print(
        f"  rings: {len(groups)} over {len(rung)} rows, "
        f"{len(shared)} shared ({', '.join('+'.join(g) for g in shared) or 'none'}), "
        f"{taps} tap contacts"
    )

    # --- the logic's pads --------------------------------------------------
    #
    # The other half of the block is a logic sheet, so it is routed the way the
    # phase generator's is: every gate out to its own metal3 landing in the gap
    # beside its cell, every supply terminal dropped onto its row's ring, every
    # signal rail raised to metal3, and then the nets joined -- local ones in
    # place, global ones on a lane. Measured on this block, 66 of its nets join
    # in place and 37 want a lane.
    #
    # **Its pads are drawn before the ladder's risers and not after, because
    # the pad has no freedom and the riser has all of it.** A pad sits beside
    # the device whose gate or rail it carries, so its x is the placement's;
    # a ladder riser may take any column in its window. Resolved the other way
    # round -- which is the order this script ran in until the two halves were
    # measured against each other -- the ladder put 60 risers *on* a logic pad
    # and 50 more inside `met3.2`, and the 60 are shorts that no deck reports.
    # So the pads go down first, and the ladder's risers are seated against
    # them -- but only the risers that actually pass them, which is what
    # `dac_switch_route.gate_columns` is for and what the first version of
    # this got wrong by charging every riser for every pad.
    import json as _json

    import dac_switch_route
    import input_switch_route
    import phase_gen_place
    import phase_gen_route
    import sky130

    logic_cells = dac_switch_route.logic_placed(placed)
    logic_lines = dac_switch_place.logic_lines(found)
    columns5 = dac_switch_route.as_columns(logic_cells, sizes)

    logic_gates = phase_gen_route.reach_gates(
        written,
        columns5,
        arrived,
        sizes,
        library,
        strapped,
        phase_gen_place.GATE_GAP,
        array_bottom.rectangle,
        limits=dac_switch_route.ring_limits(
            rung, logic_cells and {v[0] for v in logic_cells.values()}
        ),
    )
    print(f"  logic gates: {len(logic_gates)} brought out to metal3")

    carried = phase_gen_route.supply_rails(logic_lines, logic_cells)
    tied = phase_gen_route.tie_supplies(
        written, logic_cells, strapped, rung, carried, array_bottom.rectangle
    )
    print(f"  logic supplies: {len(tied)} rails dropped onto a ring")

    signals = phase_gen_route.signal_rails(logic_lines, logic_cells)
    risen = phase_gen_route.reach_rails(
        written, logic_cells, strapped, signals, array_bottom.rectangle
    )
    print(f"  logic signals: {len(risen)} rails raised to metal3")

    boxes = phase_gen_route.pad_boxes(logic_gates, risen, logic_lines)
    (WORK / "boxes.json").write_text(_json.dumps([list(b) for b in boxes]))
    print(f"  logic pads: {len(boxes)} metal3, their columns reserved against the seam")

    # --- the ladder's nets -------------------------------------------------
    #
    # The ladder is the half whose router already exists: a row of one flavour
    # at one finger width presents its rails at one height, which is the fact
    # `input_switch_route` is built on and the fact the logic's rows do not
    # have.
    ladder_cells = dac_switch_route.ladder_placed(placed)
    switches, _ = dac_switch_place.split(found)
    folded = input_switch_place.fold(switches)
    sources = dac_switch_route.source_nets(folded)

    left = written.get_bounding_box()[0][0]
    spines = dac_switch_route.tie_ladder_sources(written, ladder_cells, strapped, sources, left)
    print(
        "  ladder sources: "
        + ", ".join(
            f"{net} x{len(v['rows'])} at x={v['spine_x']:.2f}" for net, v in sorted(spines.items())
        )
    )

    # --- the supplies ------------------------------------------------------
    #
    # Two nets this block declares were drawn in pieces, and neither is a
    # short nor anything a deck reports -- an open is an absence, and the
    # only instrument that can see one is the extraction's net count. Both
    # predate the routing.
    #
    # `vss` is the source rail of every nfet switch *and* the net the
    # substrate is tied to, and the spine above carried the first while the
    # rings carried the second. The bar already crosses the ring on its way
    # in, so the join is a via and no wire.
    #
    # `vdd` is the body tie of four rows and nothing joined a ring of one row
    # to a ring of another: `tie_bulk` below takes the ladder's two up to one
    # metal4 lane, and the logic's two have no riser that could reach it
    # without crossing every logic band. So they are joined outside the rows,
    # on the layer the rings themselves are.
    vias = dac_switch_route.tie_sources_to_rings(written, rung, spines, array_bottom.rectangle)
    print(
        "  source-to-ring vias: "
        + ", ".join(f"{net} on {row}" for net, row in sorted(vias))
        + f" ({len(spines) * 2 - len(vias)} spine rows left alone, "
        "where the source and the ring are different nets)"
    )
    supply_x = dac_switch_route.ring_spine_x(rung)
    ringed_supply = dac_switch_route.tie_rings_to_spine(
        written, rung, "vdd", supply_x, array_bottom.rectangle
    )
    print(
        f"  vdd ring spine: metal1 at x={supply_x:.3f}, "
        f"{len(ringed_supply)} rings joined ({' '.join(sorted(ringed_supply))})"
    )

    # The bands and their channels, settled here and not after the ladder is
    # routed, because the ladder's own lanes go in them. The bands are the
    # whole block's, ladder included, because a channel index has to mean the
    # same thing to both halves; the ceiling is the one channel whose height
    # is drawn rather than found, and `CEILING_TRACKS` says what it costs.
    bands = dac_switch_route.row_bands(placed, arrived, sizes)
    ceiling = dac_switch_route.ceiling_for(bands)
    rails = dac_switch_route.channels(bands, ceiling)
    #: The gap between the ladder's top band and the logic's bottom one: the
    #: highest channel the ladder may keep to itself, and the lowest a logic
    #: pad can reach.
    seam = sum(1 for row, _lo, _hi in bands if dac_switch_route.is_ladder_row(row)) - 1
    print(
        f"  channels: {len(bands)} bands, "
        + ", ".join(f"{dac_switch_route.channel_capacity(c)}" for c in rails)
        + f" metal4 tracks (channels 0-{seam - 1} the ladder's, the last above the "
        + f"top row up to y {ceiling:.2f})"
    )

    # The eleven branch nets. `branch_of` already names them: a `dn7_0` and a
    # `dp7_0` both answer `b7`, because the pair shares a bottom plate -- the
    # same reason it was right for the input switches, reused and not copied.
    drains = {name: input_switch_route.branch_of(name) for name in ladder_cells}
    gates = dac_switch_place.gate_nets(switches, folded)
    spans = input_switch_route.drain_spans(ladder_cells, strapped, drains)
    spans.update(input_switch_route.bulk_spans(ladder_cells, rung))
    gate_spans = dac_switch_route.ladder_gate_spans(ladder_cells, sizes, gates, rung)
    # Dumped before the assignment because a failure here is a conflict
    # between windows, and the one that cannot be placed is rarely the one at
    # fault -- the spans are what say which windows were competing.
    (WORK / "spans.json").write_text(
        _json.dumps(
            {"|".join(map(str, k)): v for k, v in {**spans, **gate_spans}.items()},
            indent=1,
        )
    )

    # The ladder's lanes, before any column, because nothing about which
    # channel a net's lane goes in depends on where its risers stand -- the
    # lane is chosen from the heights they leave *from*. Having it first is
    # what lets the gate risers be seated against the few branch risers that
    # have no alternative, below.
    feeds = {}
    for name, net in drains.items():
        feeds.setdefault(net, []).append(strapped[name]["drain"]["y"])
    for row in sorted(input_switch_route.rows_of(ladder_cells)):
        (_x0, y0), (_x1, y1) = rung[row]["centre"]
        feeds.setdefault(dac_switch_route.BULK_NETS[row[0]], []).append((y0 + y1) / 2)
    # Each net's lane has to reach from its leftmost riser window to its
    # rightmost, so the span is the union over its own segments and its bulk
    # tie. Passed in so `ladder_lanes` can share a track between nets whose
    # lanes do not overlap: a binary ladder's branches are contiguous runs in
    # x, so thirteen nets need three tracks rather than thirteen. It matters
    # only when the ladder is short of channels, which is what happens when
    # the switches are small enough to fold into two rows.
    lane_spans: dict[str, tuple[float, float]] = {}
    for key, window in {**spans, **input_switch_route.bulk_spans(ladder_cells, rung)}.items():
        net = window[2]
        low, high = lane_spans.get(net, (window[0], window[1]))
        lane_spans[net] = (min(low, window[0]), max(high, window[1]))
        del key
    lanes = dac_switch_route.ladder_lanes(rails, feeds, seam, spans=lane_spans)
    floor = min(low for row, low, _high in bands if not dac_switch_route.is_ladder_row(row))
    if max(lanes.values()) >= floor:
        raise SystemExit(
            f"a ladder lane sits at y {max(lanes.values()):.3f}, at or above the "
            f"logic's lowest band at {floor:.3f}: its risers would cross the logic "
            "and they were seated against none of its pads"
        )

    # --- the seam ----------------------------------------------------------
    #
    # The twenty-one gate nets are the only metal3 in this block that has to
    # cross the logic, and they have to because the net is a switch gate at
    # the bottom and a driver drain in the middle. Each riser is charged the
    # pads its own climb passes and no others (`gate_columns`), climbs to
    # whichever channel that column reaches (`gate_reach`), and is met there
    # by the lane the logic gives the same net -- a via3 on a passing riser,
    # which `gate_anchors` says is the cheapest thing a seam can be.
    #
    # **The gates are seated before the branch and bulk risers, which is the
    # other half of "the pad has no freedom and the riser has all of it".**
    # Against the logic the ladder's gate riser is the one with the freedom;
    # against the ladder's own rails it is the one without, because a rail
    # gives a riser its whole width to stand in and a gate has one escape gap.
    # Resolved the other way round -- rails first -- a `b7` riser took 79.08,
    # inside `gate_p6`'s 1.36 um window, and the gate then had nothing.
    #
    # What the gates *are* charged of the ladder is the rails with no
    # alternative at all: a single-finger device's drain rail is one column
    # wide, so `bd` can only ever stand at 254.125 and a gate riser that took
    # it would leave that branch undrawable. Three of the forty-seven.
    targets = dac_switch_route.seam_targets(boxes, set(gates.values()), bands)
    bars = dac_switch_route.gate_bar_heights(ladder_cells, arrived, sizes, library)
    half = input_switch_route.RISER_WIDTH / 2
    pinned = []
    for key, (lo, hi, net) in sorted(spans.items(), key=lambda kv: str(kv[0])):
        if hi - lo > sky130.LAYOUT_GRID:
            continue
        rail = strapped[key]["drain"]["y"] if key in strapped else lanes[net]
        low, high = sorted((rail, lanes[net]))
        pinned.append((net, lo - half, hi + half, low - half, high + half))
    gate_cols = dac_switch_route.gate_columns(gate_spans, bars, boxes, pinned, rails, targets)
    reach = dac_switch_route.gate_reach(
        {net: gate_cols[("gate", row, net)] for _t, row, net in gate_spans},
        boxes,
        rails,
        seam,
        min(bars.values()) - half,
    )
    # How high each seam riser *could* be met, which is what it had to reach
    # back when the lane was not yet chosen.
    ceilings = {net: dac_switch_route.riser_top(rails[channel]) for net, channel in reach.items()}
    # And how high it is *actually* met, which is the same plan run early.
    # The difference was 14 to 29 um of dead metal3 on every one of the
    # twenty-one, holding a column through the full height of the block --
    # the scarce resource here -- and carrying parasitic capacitance into the
    # extraction. Five DRC decks, LVS and the shorts check all passed it,
    # because none of them is a question about metal that goes nowhere.
    planned = dac_switch_route.planned_lanes(
        boxes,
        bands,
        dac_switch_route.gate_anchors(
            {
                net: [(gate_cols[("gate", row, net)], bars[row], ceilings[net])]
                for _t, row, net in gate_spans
            },
            reach,
        ),
        ceiling,
    )
    tops = dict(ceilings)
    tops.update(
        dac_switch_route.met_riser_tops(
            planned,
            dac_switch_route.gate_anchors(
                {
                    net: [(gate_cols[("gate", row, net)], bars[row], ceilings[net])]
                    for _t, row, net in gate_spans
                },
                reach,
            ),
        )
    )
    saved = sum(ceilings[net] - tops[net] for net in tops)
    short = sorted(net for net, channel in reach.items() if channel < targets[net])
    print(
        f"  ladder gates: {len(gate_cols)} risers, "
        + ", ".join(
            f"channel {c} x{sum(1 for v in reach.values() if v == c)}"
            for c in sorted(set(reach.values()))
        )
        + (f"; {len(short)} short of their own floor: {short}" if short else "")
        + f" ({len(pinned)} rails with no column to spare reserved against them)"
    )
    print(
        f"  seam risers trimmed to the lane each is actually met at: "
        f"{saved:.2f} um of metal3 not drawn, worst "
        f"{max((ceilings[n] - tops[n]) for n in tops):.2f} um on one riser"
    )

    # Now the rails, which adapt around the columns the gates took. Seated
    # against nothing of the logic's, because they never go near it: a riser
    # runs from a rail in the ladder's bands to a lane in the ladder's own
    # channels, and the whole of it is below the logic's lowest pad, which is
    # the `floor` check above rather than an argument here.
    columns = input_switch_route.assign_columns(
        spans, reserved=[(x, gate_spans[key][2]) for key, x in gate_cols.items()]
    )
    columns.update(gate_cols)
    runs = input_switch_route.route_drains(written, ladder_cells, strapped, drains, columns, lanes)
    print(
        f"  branches: {len(runs)} lanes, {sum(len(v) for v in runs.values())} risers, "
        f"{len(set(round(x, 4) for v in runs.values() for x in v))} columns"
    )

    bulk = input_switch_route.tie_bulk(written, ladder_cells, rung, columns, lanes)
    print(f"  ladder bulk: {', '.join(f'{k} x{len(v)}' for k, v in sorted(bulk.items()))}")

    gated = dac_switch_route.reach_ladder_gates(
        written, ladder_cells, arrived, sizes, library, gates, columns, tops
    )
    anchors = dac_switch_route.gate_anchors(gated, reach)
    print(f"  ladder gate bars: {len(gated)} nets, {sum(len(v) for v in gated.values())} risers")

    # `join_on_lanes` is what the phase generator uses and it cannot route
    # this: every lane goes above the block, so every riser crosses every
    # row, and on four rows and 388 pads the 0.68 um column grid saturates
    # -- `cnv_n` had no column at all. The lanes go in the channels between
    # the rows instead; `dac_switch_route.join_in_channels` says why that
    # costs nothing and what it buys.
    #
    # The ladder's own metal3 is passed in as an obstacle: a logic via3
    # landing on one of those risers joins a branch to a logic net -- a short
    # that no deck reports, since the two shapes never touch.
    foreign = dac_switch_route.foreign_metal3(written, boxes, anchors)
    # Dumped beside the pads for the same reason `spans.json` is: a column
    # search that fails is a *global* conflict, and the shape that took the
    # column is rarely the one the message names. The ladder's risers are
    # half of what is in the way here and they are not in `boxes.json`.
    (WORK / "foreign.json").write_text(_json.dumps([[b[0], *b[1:]] for b in foreign]))
    (WORK / "anchors.json").write_text(_json.dumps({k: list(v) for k, v in anchors.items()}))
    print(
        f"  {len(foreign)} metal3 shapes already drawn to clear, "
        f"{len(anchors)} of them the seam's own"
    )
    joined = dac_switch_route.join_in_channels(
        written, boxes, bands, foreign, anchors, ceiling, array_bottom.rectangle
    )
    pairs, shorts = dac_switch_route.join_in_channels.checked
    print(f"  shorts: {shorts} metal3 pairs of different nets too close, out of {pairs} shapes")
    per_channel = {}
    for (_net, channel), row in sorted(joined.items()):
        per_channel.setdefault(channel, set()).add(round(row[0], 4))
    print(
        f"  logic nets: {len({key[0] for key in joined})} joined on "
        f"{len(joined)} metal4 lanes, "
        f"{sum(row[1] for row in joined.values())} via3 landings, "
        + ", ".join(
            f"channel {c}: {len(t)} of {dac_switch_route.channel_capacity(rails[c])}"
            for c, t in sorted(per_channel.items())
        )
    )

    # --- the ports ---------------------------------------------------------
    #
    # Twenty-five labels, in the order `analog.dac_switch_terminals()`
    # declares them. The order is the whole point and the set is not: netgen
    # matches a top cell's pins by name and is blind to their order, while a
    # SPICE instance wires by **position** -- and on this block a
    # transposition is invisible in a way it is not elsewhere, since every
    # branch has the same shape, so a sheet with two bits swapped converts,
    # and converts wrong. `add_ports` walks the netlist rather than anything
    # kept here, and refuses a terminal it was given nowhere to draw.
    #
    # Which metal each one lands on follows the input switches: a net with a
    # metal4 lane is labelled on its lane, and the one net with no lane
    # anywhere is labelled on the metal it does have. Here that is `vref`,
    # the pfet switches' source, which lives on its own metal2 spine --
    # `vdd` and `vss` are rails `tie_bulk` takes up to a lane, so they are
    # labelled there rather than on a spine or a ring. `port_places` has the
    # argument that every point is inside its own shape and not at the end
    # of one, which until this block had pins at all was a question the pin
    # deck was answering about nothing.
    places = dac_switch_route.port_places(
        analog.dac_switch_terminals(), lanes, (runs, bulk), joined, spines
    )

    # --- the supply stripes' lanes ------------------------------------------
    #
    # Last, on the finished routing, and before the labels: the platform's
    # vertical metal4 stripes would short whatever metal4 they cross, so each
    # crossing lane is carried under them on a lower layer.
    import stripe_lanes

    before = stripe_lanes.lanes(written)
    keepouts = stripe_lanes.windows(written.get_bounding_box()[0][0])
    for window, tally in zip(
        keepouts, stripe_lanes.open_lanes(written, keepouts, array_bottom.rectangle), strict=True
    ):
        print(
            f"  stripe lane x {window[0]:.3f}..{window[1]:.3f}: {tally['lanes']} metal4 "
            f"lanes crossed, bridged on met3 {tally['met3']}, met2 {tally['met2']}, "
            f"met1 {tally['met1']}"
        )
    places = stripe_lanes.relabel(written, places, before, keepouts)
    ports = input_switch_route.add_ports(written, analog.dac_switch_terminals(), places)
    print(f"  ports: {len(ports)} -- {' '.join(ports)}")

    library.write_gds(str(OUT))
    (lo, hi) = written.get_bounding_box()
    print(f"  drawn bbox {hi[0] - lo[0]:.2f} x {hi[1] - lo[1]:.2f} um")
    print(f"  wrote {OUT}")

    count, rules = drc(OUT, TOP)
    print(f"  drc on the written file: {count}")
    for rule in list(dict.fromkeys(rules))[:6]:
        print(f"    {rule}")
    return 1 if count else 0


if __name__ == "__main__":
    raise SystemExit(main())
