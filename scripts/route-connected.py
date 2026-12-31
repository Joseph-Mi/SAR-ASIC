"""Does each routed net end up as ONE conductor containing all its ports?

The merged-polygon count could not answer this. It went +39 when the routes
floated entirely, +12 once they landed, and stayed +12 when via stacks were
added -- because it is a total over 15,964 existing shapes, where a route that
joins three polygons into one subtracts two and a route that adds an isolated
stub adds one, and the two cancel invisibly. A sum of signed effects is not a
measurement of either.

So this asks per net: take the conductor containing the first port, and check
every other port of that net lies in it.

**Two defects made every figure this produced an upper bound**, and both are
fixed here. It unioned met2, met3, met4, via2 and via3 into ONE flat Region
and merged it, so two wires crossing on different layers with no via between
them became a single polygon and read as connected -- the conductor is built
layer by layer now, joined only where a cut overlaps both metals. And it
carried its own copy of the placement, which was stale for the phase
generator, the comparator and the top switch, so their ports were probed at
coordinates no block occupied; it reads `floorplan.PLACEMENT` now.

**And a third, which made its verdict an answer about the wrong file.** The
two artifacts were hardcoded, so `TILE=... route-connected.py` graded whatever
this script was written to grade and said nothing about the file named on the
command line. A grader that cannot be pointed at a file is a grader whose
answer you cannot attribute. Both paths are environment variables now.

**It answers two questions, and the second one is new.** "Whole" is an OPEN
check: the conductor holding a net's ports must hold all of them. It cannot
see a SHORT, because a conductor that has swallowed a second net still holds
every port of the first and still reads whole. DRC cannot see one either --
two nets that overlap are one legal polygon, which is DD-20 -- and
`scripts/tile-lvs.sh` drops `sar_top`, so for the fifteen nets whose far end
is the digital macro a short was, until this, seen by **nothing at all**.

So the same scan now also records WHICH conductor each port landed in, and a
conductor holding ports of two different nets is a short. It costs nothing:
the holder lookup was already being done per port and was being thrown away.

Its control is `tile-lvs.sh`, which reports shorts electrically for the 32
nets it does cover. This must find none of those -- if it does, the finding is
against this instrument and not against the tile.
"""

import os
import pathlib
import sys

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import crossing_nets  # noqa: E402
import floorplan  # noqa: E402
import sky130  # noqa: E402
import template  # noqa: E402

#: Read from the ledger, never copied. A second copy of a placement is a
#: second thing to forget to update, and this one was stale for three of the
#: six blocks.
_GDS_NAME = {"comparator": "strongarm"}
PLACE = {_GDS_NAME.get(name, name): (x, y) for name, (x, y, _) in floorplan.PLACEMENT.items()}

#: The hardened digital macro, placed the way the router places it.
#:
#: `floorplan.PLACEMENT` lists the blocks this project DRAWS, and the macro is
#: not one of them -- so it was absent from `PLACE`, and every net with one end
#: on it had fewer than two reachable ports and hit a `continue`. That dropped
#: the ten `dac_b` bits, both comparator outputs, `cmp_clk`, `sample` and
#: `force_hi` out of the DENOMINATOR: 32 of 47 graded, reported as "32 nets
#: whole", with the entire analog-to-digital interface -- the thing the tile
#: router exists to build -- in the fifteen nobody counted.
MACRO_GDS = template.macro_gds_if_built(ROOT)
PLACE[crossing_nets.MACRO] = (0.0, template.analog_strip()[1])
PLACE[crossing_nets.PADS] = (0.0, 0.0)
#: Every net the router draws, from the one definition of that. This was a
#: third copy and it listed **16**, so `vref`, `vdd` and `vss` were drawn by
#: the router and graded by nothing -- a net that is drawn and not graded is
#: a net nobody checked, which is the same shape as the array's linearity
#: gate: a suite of sound checks that leaves the actual question out.
SETTLED = list(crossing_nets.routed())

#: The artifact to grade, and the unrouted control it is graded against. Both
#: are settable because they were not: this script hardcoded them, so naming a
#: file on the command line changed nothing and the number it printed could
#: not be attributed to the file it was asked about.
TILE = pathlib.Path(os.environ.get("TILE", ROOT / "build/tile/sar_tile_routed.gds"))
DRAFT = pathlib.Path(os.environ.get("DRAFT", ROOT / "build/tile/sar_tile_draft.gds"))


#: Side of the bucket the piece index is filed under, in database units, and
#: how many buckets a piece may span before it is treated as being everywhere.
GRID_UM = 10_000
GRID_SPAN_MAX = 64

#: A port names its layer; the conductor index is built metal by metal in
#: this order, so the two have to agree.
LAYER_INDEX = {"met1": 0, "met2": 1, "met3": 2, "met4": 3}

#: Half-width of the probe used for a port that carries no extracted metal,
#: which is the hardened macro's label-only pins and nothing else.
PIN_PROBE = 0.2


def conductors(path):
    """Metal2 up, joined ONLY where a via overlaps both of its metals.

    The flat union this replaced merged every layer at once, so a met3 wire
    crossing a met4 wire with no via between them was one polygon and counted
    as a connection. Here each metal is merged on its own, then a cut unions
    the two pieces it actually touches, which is the question being asked.
    """
    layout = db.Layout()
    layout.read(str(path))
    top = [c for c in layout.top_cells()][0]

    def reg(spec):
        return db.Region(top.begin_shapes_rec(layout.layer(*spec))).merged()

    # met1 and via1 are in this list because the router now draws on them.
    # They were absent while it ran on two layers, which was harmless then and
    # is not now: a grader blind to a layer reports every net routed on it as
    # BROKEN, so the failure would have read as a routing failure and sent the
    # next day after a path that already existed. The same shape as every
    # other instrument defect on this branch -- a quantity the tool cannot see
    # reported as a property of the circuit.
    metals = [
        reg(sky130.METAL1_GDS),
        reg(sky130.METAL2_GDS),
        reg(sky130.METAL3_GDS),
        reg(sky130.METAL4_GDS),
    ]
    # via3 that lands on a MiM plate is NOT a met3-to-met4 cut.
    #
    # It is the capacitor's own top-plate contact, and in the array 1173 of
    # 1322 via3 shapes are of that kind. Counted as cuts they weld every
    # plate in the array into a single conductor, so **b0..b9, bd and `top`
    # all extract as one net** before a single route is drawn -- which means
    # this grader could call a bit net whole because some route happened to
    # touch any other array net, and a short between two bits was
    # indistinguishable from correct wiring.
    #
    # The subtraction is `interacting`, not an area difference: a cut that
    # touches a plate at all is a plate contact.
    plate = reg(sky130.MIM_GDS_PLATE)
    via3 = reg(sky130.VIA3_GDS)
    cuts = [reg(sky130.VIA1_GDS), reg(sky130.VIA2_GDS), via3 - via3.interacting(plate)]

    # every merged polygon of every metal is a piece; vias union the pieces
    pieces = []
    at = []
    for li, metal in enumerate(metals):
        for poly in metal.each():
            at.append(li)
            pieces.append(poly)

    parent = list(range(len(pieces)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        a, b = find(i), find(j)
        if a != b:
            parent[b] = a

    # Each piece as a Region ONCE, and a coarse grid over their bounding
    # boxes, so a cut is compared against the handful of pieces near it.
    #
    # The loop this replaces built a fresh `db.Region` for every (cut, piece)
    # PAIR. With tens of thousands of each that is billions of constructions,
    # and it did not finish the routed tile in ninety minutes -- which is why
    # this gate had never once been run on a routed artifact, and why the
    # macro-interface nets went ungraded for as long as they did. A check too
    # slow to run is a check that does not exist.
    #
    # Nothing about the question changes: a cut can only touch a piece whose
    # bounding box its own overlaps.
    pboxes = [poly.bbox() for poly in pieces]
    pregions = [db.Region(poly) for poly in pieces]
    grid = {}
    everywhere = []
    for i, b in enumerate(pboxes):
        cells = [
            (gx, gy)
            for gx in range(b.left // GRID_UM, b.right // GRID_UM + 1)
            for gy in range(b.bottom // GRID_UM, b.top // GRID_UM + 1)
        ]
        # A supply rail spans the die and would be filed under every cell;
        # those few are kept aside and always considered instead.
        if len(cells) > GRID_SPAN_MAX:
            everywhere.append(i)
            continue
        for cell in cells:
            grid.setdefault(cell, []).append(i)

    for ci, cut in enumerate(cuts):
        lo, hi = ci, ci + 1
        for via in cut.each():
            vb = via.bbox()
            near = set(everywhere)
            for gx in range(vb.left // GRID_UM, vb.right // GRID_UM + 1):
                for gy in range(vb.bottom // GRID_UM, vb.top // GRID_UM + 1):
                    near.update(grid.get((gx, gy), ()))
            vr = db.Region(via)
            # sorted, so the component representative does not depend on set
            # iteration order and two runs of this report the same thing
            touches = sorted(
                i
                for i in near
                if at[i] in (lo, hi)
                and pboxes[i].overlaps(vb)
                and not pregions[i].interacting(vr).is_empty()
            )
            for other in touches[1:]:
                union(touches[0], other)

    # A conductor is kept BY LAYER, not as one flat region.
    #
    # Flattened, a probe cannot tell met1 from met3: two shapes on different
    # layers share a 2D footprint wherever one runs over the other, and
    # `Region#interacting` is a 2D test. Measured on cap_array alone -- a
    # block whose own LVS is clean at 13 nets -- a flat probe put TWELVE of
    # its thirteen ports in the same conductor, because every branch's met3
    # trunk projects onto the vss metal beneath it. The union-find was right
    # all along and the probe was reading a shadow.
    groups = {}
    for i in range(len(pieces)):
        by_layer = groups.setdefault(find(i), {})
        by_layer.setdefault(at[i], db.Region()).insert(pieces[i])
    joined = list(groups.values())
    return layout, joined


def main():
    out = {}
    for tag, path in (("draft", DRAFT), ("routed", TILE)):
        if not path.exists():
            # NOT `continue`. An absent artifact used to print a line and
            # leave `out` without its key, and every verdict below is keyed
            # off that key -- so a missing tile exited 0 with "is not built"
            # in a log nobody reads, indistinguishable from 47 of 47 whole.
            # The draft is no more optional than the tile: it is this check's
            # positive control, the only thing establishing that the check can
            # tell a route from no route, and waiving it silently waives the
            # evidence that any other number here means anything.
            raise SystemExit(
                f"  {tag}: {path} is not built, so this check has nothing to "
                "say -- build it or point TILE/DRAFT at one that exists"
            )
        layout, joined = conductors(path)
        dbu = layout.dbu

        by_net = {}
        for block in PLACE:
            p = ROOT / "build/layout" / f"{block}.gds"
            if p.exists():
                for port in crossing_nets.ports(block, p):
                    if port.net in SETTLED:
                        by_net.setdefault(port.net, []).append(port)
        # The macro's pins come from its labels, not from an extraction --
        # `macro_ports` explains why -- so they carry no `reach` and the probe
        # below falls back to a box for them.
        if MACRO_GDS is not None:
            for port in crossing_nets.macro_ports(MACRO_GDS):
                if port.net in SETTLED:
                    by_net.setdefault(port.net, []).append(port)
        # The analog pads, for the same reason and read the same way. Left
        # out, `vin` has one reachable end and lands in `ungraded` -- which
        # is a FAILING verdict that names no cause, and reads nothing like
        # the open it is not. That is this file's own lesson about the
        # macro, one party along.
        for port in crossing_nets.pad_ports():
            if port.net in SETTLED:
                by_net.setdefault(port.net, []).append(port)
        else:
            # Said out loud, because the consequence is silent otherwise: the
            # fifteen analog-to-digital nets then have one reachable end each
            # and land in `ungraded`, which fails the verdict below. Without
            # this line a reader sees fifteen ungraded nets and no cause.
            print(
                "  note: no hardened macro is built here, so every net with "
                "one end on it is UNGRADED below rather than graded"
            )

        # A conductor's bounding box, computed ONCE. Without this the scan
        # asks `Region#interacting` of every conductor for every port, and on
        # the routed tile that did not finish in ninety minutes -- the macro
        # alone contributes tens of thousands of conductors, and all but a
        # handful are nowhere near any port. A bbox test rejects those for
        # nothing. It is a speedup and not a change of question: a conductor
        # whose bbox excludes the probe cannot interact with it.
        boxes = [{li: reg.bbox() for li, reg in by_layer.items()} for by_layer in joined]

        # `dbu`, `joined` and `boxes` are bound as defaults rather than closed
        # over: this is defined inside the per-artifact loop, so a late-binding
        # closure would grade the routed tile against the draft's conductors.
        def holder_of(port, dbu=dbu, joined=joined, boxes=boxes):
            """Which conductor holds this port, by INDEX.

            The index is half the point: the previous version kept the Region
            and threw the identity away, so two nets landing in the SAME
            conductor -- which is a short -- was not a thing this scan could
            notice, even though it had just looked the answer up twice.

            The probe is the other half, and it is the port's OWN METAL. It
            used to be a 0.2 um box around the port's label point, which is a
            guess, and the guess reached past the port onto whatever lay
            beside it -- a guard ring, a supply rail. Measured: that probe
            reported SIX shorts on the unrouted draft, a tile with no routing
            in it at all and therefore nothing that could bridge anything. A
            tolerance invented for a proxy became a property of the circuit,
            which is this repository's oldest mistake. All 100 ports carry
            their own metal, so there is nothing to guess with.
            """
            ox, oy = PLACE[port.block]
            probe = db.Region()
            if not port.reach:
                # A macro pin is a LABEL on met4, with no extracted conductor
                # behind it. A box is a guess, and here it is a safe one by
                # measurement rather than by assertion: the closest two macro
                # pins are 16.560 um apart (dac_b[8] / dac_b[9]), so a 0.4 um
                # box cannot reach a neighbouring pin by a factor of 41.
                # `test_the_probe_box_cannot_reach_a_neighbouring_macro_pin`
                # fails if a future macro ever pitches them closer.
                probe.insert(
                    db.Box(
                        int((port.x + ox - PIN_PROBE) / dbu),
                        int((port.y + oy - PIN_PROBE) / dbu),
                        int((port.x + ox + PIN_PROBE) / dbu),
                        int((port.y + oy + PIN_PROBE) / dbu),
                    )
                )
            for x0, y0, x1, y1 in port.reach:
                probe.insert(
                    db.Box(
                        int((x0 + ox) / dbu),
                        int((y0 + oy) / dbu),
                        int((x1 + ox) / dbu),
                        int((y1 + oy) / dbu),
                    )
                )
            pb = probe.bbox()
            li = LAYER_INDEX[port.layer]
            for i, by_layer in enumerate(joined):
                here = by_layer.get(li)
                if here is None or not boxes[i][li].overlaps(pb):
                    continue
                if not here.interacting(probe).is_empty():
                    return i
            return None

        whole = broken = 0
        detail = []
        #: conductor index -> the nets with a port in it. More than one is a
        #: short: two nets that are one piece of metal.
        nets_in = {}
        ungraded = []
        for net in SETTLED:
            ports = [p for p in by_net.get(net, []) if p.block in PLACE]
            if len(ports) < 2:
                # NOT `continue`. A net with fewer than two reachable ends
                # cannot be graded, and silently leaving it out is how fifteen
                # of these went unmeasured: it shrinks the denominator, so the
                # gate reports a smaller total rather than a failure, and a
                # smaller total reads exactly like a complete pass.
                ungraded.append(f"{net} ({len(ports)} reachable end(s))")
                continue
            where = [(holder_of(port), port.block) for port in ports]
            for idx, _block in where:
                if idx is not None:
                    nets_in.setdefault(idx, set()).add(net)
            first, first_block = where[0]
            if first is None:
                broken += 1
                detail.append(f"    {net}: no conductor at its {first_block} port")
                continue
            missing = [block for idx, block in where[1:] if idx != first]
            if missing:
                broken += 1
                detail.append(f"    {net}: {first_block} not joined to {', '.join(missing)}")
            else:
                whole += 1

        bridged = sorted((sorted(nets), idx) for idx, nets in nets_in.items() if len(nets) > 1)
        out[f"{tag}-shorts"] = bridged
        out[tag] = (whole, broken)
        out[f"{tag}-ungraded"] = ungraded
        print(
            f"{tag:7s} {whole:2d} nets whole, {broken:2d} broken, "
            f"{len(bridged):2d} shorted, {len(ungraded):2d} ungraded "
            f"(of {len(SETTLED)} settled)"
        )
        for line in detail[:8]:
            print(line)
        if len(detail) > 8:
            print(f"    ... and {len(detail) - 8} more")
        for line in ungraded[:8]:
            print(f"    UNGRADED: {line}")
        if len(ungraded) > 8:
            print(f"    ... and {len(ungraded) - 8} more ungraded")
        for nets, idx in bridged[:8]:
            b = db.Box()
            for reg in joined[idx].values():
                b += reg.bbox()
            print(
                f"    SHORT: {' + '.join(nets)} are one conductor "
                f"({b.left * dbu:.2f}, {b.bottom * dbu:.2f}).."
                f"({b.right * dbu:.2f}, {b.top * dbu:.2f})"
            )
        if len(bridged) > 8:
            print(f"    ... and {len(bridged) - 8} more shorts")

    if "draft" in out and "routed" in out:
        print(
            f"\n  control: the unrouted draft has {out['draft'][0]} whole, so a "
            f"whole net in the routed tile is the router's doing"
        )
        if out["draft"][0] >= out["routed"][0]:
            raise SystemExit(
                "  routing joined nothing: this check cannot tell a route "
                "from no route, so its verdict means nothing"
            )

    # A short fails the run. Reporting one and exiting 0 would make this a
    # report rather than a gate, and the whole reason the check exists is
    # that DRC cannot see a short: two nets welded together are one legal
    # polygon, so nothing else in the BEOL flow objects.
    if out.get("routed-shorts"):
        raise SystemExit(
            f"  {len(out['routed-shorts'])} short(s) in the routed tile: "
            "two nets that should be apart are one piece of metal"
        )
    if out.get("routed") and out["routed"][1]:
        raise SystemExit(f"  {out['routed'][1]} net(s) not whole in the routed tile")

    # A net this check could not grade fails it too. The alternative is the
    # defect it was written to remove: a shrinking denominator reported as a
    # pass. If a net legitimately has one end, it belongs outside `routed()`,
    # not inside it and uncounted.
    if out.get("routed-ungraded"):
        raise SystemExit(
            f"  {len(out['routed-ungraded'])} settled net(s) could not be graded "
            "at all, so this verdict covers less than it appears to"
        )


if __name__ == "__main__":
    main()
