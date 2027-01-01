#!/usr/bin/env python3
"""How well a tile's inter-block routing is drawn, as numbers.

`make route-connected` answers whether each net is one conductor and the DRC
decks answer whether the tile is legal. Neither answers the question a reader
of the layout asks first -- is this drawn *well* -- and that question has
measurable parts:

  via cuts whole      every cut covered by the metal above AND below it, and
                      by how much on each side, because a cut covered on one
                      side only is legal and one process step from not being
  notches             pairs of edges on one layer closer than that layer's
                      own width rule. This is where the route is graded
                      hardest, and it is the one that found something: the
                      router works on a 0.28 um cell while every port sits
                      where its block put it, so a landing's edges and its
                      pad's edges are a few nanometres apart and their union
                      has hairline slivers of 0.025 to 0.130 um
  spacing             pairs of DIFFERENT nets closer than the rule
  off grid            anything not on the process's manufacturing grid
  landing offset      how far each landing's centreline sits from the centre
                      of the pad it lands on, which is what causes the
                      notches rather than being a second defect

**Measured on the route cell alone and on the merged tile, because the two
disagree and the difference is the point.** A notch inside the route's own
metal can be healed by a block's wider metal underneath it -- 43 of the
route's width violations become 8 once the tile is merged -- so the route
cell's number is the one that says how the route is drawn and the tile's is
the one that says whether it is legal. Quoting either alone was how this
measurement first read as clean.

    python3 scripts/route-quality.py [tile.gds]
"""

from __future__ import annotations

import collections
import os
import pathlib
import sys

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import sky130  # noqa: E402

#: The cell the router writes into, and the layers it is allowed to use.
ROUTE_CELL = "inter_block_routes"

#: Each wiring layer with the minimum width it is drawn to. Read from the
#: PDK rather than written here, for the reason `tech/sky130.py` exists.
WIRES = {
    "met1": ((68, 20), sky130.METAL1_WIDTH_MIN),
    "met2": ((69, 20), sky130.METAL2_WIDTH_MIN),
    "met3": ((70, 20), sky130.METAL3_WIDTH_MIN),
    "met4": ((71, 20), sky130.METAL4_WIDTH_MIN),
}

#: Each cut, and the wiring layer below and above it.
CUTS = {
    "via1": ((68, 44), "met1", "met2"),
    "via2": ((69, 44), "met2", "met3"),
    "via3": ((70, 44), "met3", "met4"),
}

#: The manufacturing grid, in database units once a layout states its own.
GRID_UM = sky130.LAYOUT_GRID


def regions(layout: db.Layout, cell: db.Cell) -> dict[str, db.Region]:
    """Every layer of interest in one cell, merged."""
    found = {}
    for name, (spec, _) in WIRES.items():
        r = db.Region(cell.begin_shapes_rec(layout.layer(*spec)))
        r.merge()
        found[name] = r
    for name, (spec, _, _) in CUTS.items():
        r = db.Region(cell.begin_shapes_rec(layout.layer(*spec)))
        r.merge()
        found[name] = r
    return found


def cuts_whole(found: dict[str, db.Region]) -> list[tuple]:
    """Each cut layer: how many cuts, and how many are not fully covered.

    Both sides, because a cut is a hole between two metals and either one
    can be the one that does not reach -- and `sak-drc.sh`'s decks grade
    enclosure as its own rule, so a cut that is covered but not enclosed is
    a different finding from one that is not covered at all.
    """
    rows = []
    for name, (_, below, above) in CUTS.items():
        cuts = found[name]
        if not cuts.count():
            continue
        rows.append(
            (
                name,
                cuts.count(),
                (cuts - found[below]).count(),
                (cuts - found[above]).count(),
            )
        )
    return rows


def via_layers(found: dict[str, db.Region]) -> list[tuple]:
    """Every cut, against the ONLY pair of metals it is allowed to join.

    A cut is a hole between two named layers and nothing else, so a via2 with
    met4 over it and no met3 is not a via to met4 -- it is an open circuit
    that looks like a connection, and no deck here calls it an error because
    each shape is legal on its own. Checked both ways: the cut has its own
    two metals, and the cut is not sitting under a layer that is not its pair
    while its own pair is missing, which is a route that changed layer
    without building the via to get there.
    """
    rows = []
    for name, (_, below, above) in CUTS.items():
        cuts = found[name]
        if not cuts.count():
            continue
        proper = cuts & found[below] & found[above]
        strayed = 0
        for other in WIRES:
            if other in (below, above):
                continue
            strayed += (cuts & found[other]).not_interacting(proper).count()
        rows.append((name, below, above, cuts.count(), proper.count(), strayed))
    return rows


#: The enclosure each cut's two metals owe it, per side, from the PDK.
#: A cut may legally sit with the minimum on one side and plenty on the
#: other; what that costs is contact area, so both the rule and the spread
#: are reported.
ENCLOSURE = {
    "via1": (sky130.VIA1_METAL1_ENCLOSURE, sky130.VIA1_METAL2_ENCLOSURE_MIN),
    "via2": (sky130.VIA2_METAL2_ENCLOSURE, sky130.VIA2_METAL3_ENCLOSURE),
    "via3": (sky130.VIA3_METAL3_ENCLOSURE, sky130.VIA3_METAL4_ENCLOSURE),
}

#: How far past the rule to look when grading a cut's enclosure, in um.
#: A cut centred in a landing pad has `PAD_HALF - VIA_SIDE/2` on every side,
#: about 0.15, so this reaches past the best case rather than stopping at it.
ENCLOSURE_PROBE = (0.0, 0.03, 0.06, 0.085, 0.12, 0.16, 0.20)


def enclosure(found: dict[str, db.Region]) -> list[tuple]:
    """For each cut layer, how much metal surrounds its cuts on every side.

    Measured by shrinking the metal and asking which cuts still fit inside
    it: a cut inside `metal.sized(-e)` has at least `e` of metal on all four
    sides. That is the quantity a via's resistance and its yield both turn
    on, and it is NOT what a DRC deck reports -- the deck asks only whether
    the rule is met, so a cut with the bare minimum on one side and 0.15 um
    on the other passes exactly as a centred one does, while carrying less
    contact and sitting one mask shift from an open.

    Returned per layer as the rule and the count of cuts at each probe
    depth, so a run says how many of its vias are comfortable rather than
    merely legal.
    """
    rows = []
    for name, (_, below, above) in CUTS.items():
        cuts = found[name]
        if not cuts.count():
            continue
        # Each metal by ITS OWN rule. This was `min(ENCLOSURE[name])`, one
        # number for both, which graded met3's via2 enclosure at 0.040 where
        # the rule is 0.065 and met4's via3 at 0.060 where it is 0.065. No
        # cut escaped -- every one measures 0.085 or better -- so the verdict
        # was right and its margin was not, and "0 cuts under their enclosure
        # rule" named a rule the deck does not have on three of six pairs.
        for rule, (side, layer) in zip(
            ENCLOSURE[name], ((below, found[below]), (above, found[above])), strict=True
        ):
            depths = []
            for probe in ENCLOSURE_PROBE:
                shrunk = layer.sized(-int(round(probe * 1000))) if probe else layer
                # `inside`, not `not_outside`: the first asks which cuts
                # lie wholly within the shrunk metal, which is the
                # question; the second asks which merely touch it, and
                # answered 61 of 61 at every depth out to 0.2 um -- a
                # perfectly flat column, which is this repository's own
                # tell for an instrument reporting itself.
                depths.append((probe, cuts.inside(shrunk).count()))
            rows.append((name, side, rule, cuts.count(), depths))
    return rows


def notches(found: dict[str, db.Region]) -> dict[str, list[float]]:
    """Per layer, every pair of edges closer than that layer's width rule.

    The distances, not a count, because what they are is the finding: a
    uniform 0.03 is unaligned edges and a lone 0.20 is a route one cell too
    narrow, and a count cannot tell those apart.
    """
    found_by_layer = {}
    for name, (_, rule) in WIRES.items():
        region = found[name]
        # NOT `< 2`. A width rule is about one polygon's own two edges, so a
        # layer that merges to a SINGLE shape is where a spur most often
        # lives -- and the first version of this skipped exactly that case,
        # which is how it passed the test written to make it fail.
        if not region.count():
            continue
        # EUCLIDIAN, because that is what the deck asks and because a
        # projection cannot see a diagonal. `m4.1` is written
        # `m4.width(0.3, euclidian)`, and the difference is not academic:
        # on the committed tile projection reported 0 and euclidian
        # reported met3 2 and met4 2 -- exactly the deck's `m3.1` and
        # `m4.1`. Both are inner corners of a 90 degree jog, where a route
        # steps sideways by less than its own width:
        #
        #   met3  0.2830 um across a 0.240 x 0.150 step
        #   met4  0.2740 um across a 0.170 x 0.215 step
        #
        # Two edges that face each other squarely are the case projection
        # was chosen for, and it is the case that does not occur here.
        bad = region.width_check(int(round(rule * 1000)), False, db.Region.Euclidian, 90)
        gaps = sorted(round(e.distance() / 1000, 4) for e in bad)
        if gaps:
            found_by_layer[name] = gaps
    return found_by_layer


def off_grid(found: dict[str, db.Region]) -> dict[str, int]:
    """Shapes with a vertex off the manufacturing grid, per layer.

    Only the FEOL deck saw this class on the comparator -- 46 shapes from
    two midpoint divisions, while Magic and the BEOL deck passed them -- so
    it is cheap to check here and expensive to find later.
    """
    step = int(round(GRID_UM * 1000))
    counted = {}
    for name in list(WIRES) + list(CUTS):
        n = 0
        for poly in found[name].each():
            if any(pt.x % step or pt.y % step for pt in poly.each_point_hull()):
                n += 1
        if n:
            counted[name] = n
    return counted


#: Trespasses that are known, measured and accepted. The gate passes exactly
#: these and fails anything else -- including a row here that no longer
#: reproduces, which means it was fixed and the file is stale.
TRESPASS_BASELINE = ROOT / "studies/output/plate_trespass_baseline.txt"


def accepted_trespass() -> dict[tuple[str, str, str], float]:
    """(block, layer, net) -> the area recorded for it, in um2."""
    out = {}
    if not TRESPASS_BASELINE.exists():
        raise SystemExit(
            f"  {TRESPASS_BASELINE} is missing: nothing says which trespasses are known"
        )
    for line in TRESPASS_BASELINE.read_text().splitlines():
        body = line.split("#", 1)[0].strip()
        if not body:
            continue
        block, layer, area, _aF, net = body.split()[:5]
        out[(block, layer, net)] = float(area)
    return out


def _grader():
    """route-connected's conductor extraction, imported and not copied.

    Attributing metal to a net needs connectivity, and there is exactly one
    validated extraction here. Re-deriving it would be the defect this
    project catalogues -- an unvalidated copy serving as the gate.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "route_connected", ROOT / "scripts/route-connected.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ports_by_net(mod):
    import crossing_nets

    out = {}
    for block in mod.PLACE:
        gds = ROOT / "build/layout" / f"{block}.gds"
        if gds.exists():
            for prt in crossing_nets.ports(block, gds):
                out.setdefault(prt.net, []).append(prt)
    if mod.MACRO_GDS is not None:
        for prt in crossing_nets.macro_ports(mod.MACRO_GDS):
            out.setdefault(prt.net, []).append(prt)
    return out


def terminating_nets(mod, by_net, block: str) -> set[str]:
    """Nets with a port in this block -- the ones exempt from its plates."""
    return {net for net, prts in by_net.items() if any(p.block == block for p in prts)}


def nets_over(mod, by_net, path: pathlib.Path, over: db.Region) -> set[str]:
    """Which nets own the metal in `over`, by the conductor it belongs to."""
    layout, joined = mod.conductors(path)
    dbu = layout.dbu
    boxes = [{li: r.bbox() for li, r in bl.items()} for bl in joined]
    hit = {
        i
        for i, bl in enumerate(joined)
        for li in (mod.LAYER_INDEX["met3"], mod.LAYER_INDEX["met4"])
        if li in bl
        and boxes[i][li].overlaps(over.bbox())
        and not bl[li].interacting(over).is_empty()
    }
    named = set()
    for net, prts in by_net.items():
        for prt in prts:
            ox, oy = mod.PLACE[prt.block]
            probe = db.Region()
            if not prt.reach:
                probe.insert(
                    db.Box(
                        int((prt.x + ox - mod.PIN_PROBE) / dbu),
                        int((prt.y + oy - mod.PIN_PROBE) / dbu),
                        int((prt.x + ox + mod.PIN_PROBE) / dbu),
                        int((prt.y + oy + mod.PIN_PROBE) / dbu),
                    )
                )
            for x0, y0, x1, y1 in prt.reach:
                probe.insert(
                    db.Box(
                        int((x0 + ox) / dbu),
                        int((y0 + oy) / dbu),
                        int((x1 + ox) / dbu),
                        int((y1 + oy) / dbu),
                    )
                )
            li = mod.LAYER_INDEX[prt.layer]
            for i in hit:
                here = joined[i].get(li)
                if here is not None and not here.interacting(probe).is_empty():
                    named.add(net)
                    break
    return named


def over_plates(layout: db.Layout, route: dict[str, db.Region]) -> list[tuple]:
    """Route metal lying above another block's MiM plates, per block.

    DD-13's ban on routing over the array is a COUPLING rule, and the only
    keep-out the router carries is `capm.11`'s, which is a SPACING rule on
    met3. Two different constraints sharing the word "keep-out", and only the
    DRC one was enforced -- so met4 over a plate, the case the coupling rule
    exists for, was never barred by anything. Measured: 0.909 um2 over the
    array and 1.178 um2 over the comparator's filter capacitors, with five
    DRC decks, LVS, `route-connected` and the rest of this script all clean.

    **met4 and met3 only, and the asymmetry is physical.** The MiM's bottom
    plate is met3 and its top plate is `capm` just above it, so met1 and
    met2 run BENEATH the bottom plate and are shielded by it -- which is why
    `docs/routing-lessons.md` records met1/met2 under the array as legal.
    met4 sits about 0.19 um above `capm` with nothing in between.

    **A net that terminates in the block is exempt**, which is not a
    loophole but the whole rule: the top plate has to leave the array
    somehow, and it leaves on met4 over its own plates. Coupling from a net
    onto itself is not coupling, it is a little more capacitance on one
    node -- and Step 1 proved a top-plate parasitic to a fixed potential
    moves no threshold. Without this exemption the check fails on correct
    layout, which is how it was first written.
    """
    pl = layout.layer(*sky130.MIM_GDS_PLATE)
    top = layout.top_cells()[0]
    out = []
    for inst in top.each_inst():
        plates = db.Region(inst.cell.begin_shapes_rec(pl)).transformed(inst.trans).merged()
        if plates.is_empty():
            continue
        for name in ("met3", "met4"):
            over = route[name] & plates
            if over.is_empty():
                continue
            out.append((inst.cell.name, name, over.area() / 1e6, over))
    return out


def report(path: pathlib.Path) -> int:
    layout = db.Layout()
    layout.read(str(path))
    names = {c.name for c in layout.each_cell()}
    if ROUTE_CELL not in names:
        print(f"  {path}: no {ROUTE_CELL} cell -- nothing routed here")
        return 1

    route = regions(layout, layout.cell(ROUTE_CELL))
    tile = regions(layout, layout.top_cells()[0])

    wires = sum(route[n].count() for n in WIRES)
    cuts = sum(route[n].count() for n in CUTS)
    print(f"== {path}")
    print(f"   {wires} wire polygons, {cuts} via cuts in {ROUTE_CELL}\n")

    print("   via cuts, and whether each is whole")
    naked = 0
    for name, total, below, above in cuts_whole(route):
        naked += below + above
        print(f"     {name:5s} {total:4d} cuts | uncovered below {below:3d} | above {above:3d}")

    print("\n   each cut between the two metals it is allowed to join")
    wrong = 0
    for name, below, above, total, proper, strayed in via_layers(route):
        wrong += (total - proper) + strayed
        print(
            f"     {name:5s} {below}->{above} | {proper:4d}/{total} properly sandwiched"
            f" | under a foreign layer {strayed:3d}"
        )

    print("\n   metal around each cut, by depth (cuts with at least this on all sides)")
    tight = 0
    for name, side, rule, total, depths in enclosure(route):
        cells = "  ".join(f"{p:.3f}:{n:3d}" for p, n in depths)
        at_rule = next(n for p, n in depths if p >= rule - 1e-9)
        tight += total - at_rule
        print(f"     {name:5s} in {side:5s} rule {rule:.3f} | {cells}")

    print("\n   notches: edges closer than the layer's own width rule")
    route_notches = notches(route)
    tile_notches = notches(tile)
    for name in WIRES:
        mine, theirs = route_notches.get(name, []), tile_notches.get(name, [])
        if not mine and not theirs:
            continue
        spread = collections.Counter(mine)
        worst = ", ".join(f"{v:.3f}x{n}" for v, n in sorted(spread.items())[:4])
        print(f"     {name:5s} route cell {len(mine):4d} | merged tile {len(theirs):4d} | {worst}")
    if not route_notches and not tile_notches:
        print("     none on any layer")

    stray = off_grid(route)
    print(
        f"\n   off the {GRID_UM * 1000:.0f} nm grid: "
        + (", ".join(f"{k} {v}" for k, v in stray.items()) if stray else "nothing")
    )

    # DD-13: route metal over another block's MiM plates
    print("\n   route metal over a block's MiM plates (DD-13)")
    trespass = 0
    sites = over_plates(layout, route)
    if not sites:
        print("     nothing")
    else:
        mod = _grader()
        by_net = _ports_by_net(mod)
        known = accepted_trespass()
        seen = set()
        for block, lname, area, over in sites:
            owners = terminating_nets(mod, by_net, block)
            here = nets_over(mod, by_net, path, over)
            foreign = sorted(here - owners)
            if not foreign:
                verdict = (
                    f"exempt, terminates here: {', '.join(sorted(here))}"
                    if here
                    else "UNATTRIBUTED -- cannot say whose metal this is"
                )
                if not here:
                    trespass += 1
            else:
                bad = []
                for net in foreign:
                    key = (block, lname, net)
                    was = known.get(key)
                    if was is None:
                        bad.append(f"{net} NEW")
                    # compared at the precision the baseline STATES. Asking
                    # for more than the file records turns every run into a
                    # "GREW 1.178->1.178", which is a gate failing on its own
                    # formatting.
                    elif round(area, 3) > was:
                        bad.append(f"{net} GREW {was:.3f}->{area:.3f}")
                    else:
                        seen.add(key)
                verdict = (
                    f"known: {', '.join(foreign)}" if not bad else f"FOREIGN: {'; '.join(bad)}"
                )
                trespass += len(bad)
            print(f"     {block:<16} {lname}  {area:6.3f} um2  {verdict}")
        # A recorded trespass that no longer happens means the baseline is a
        # memory of a layout that no longer exists -- the same failure the
        # antenna baseline is graded for.
        for key in sorted(set(known) - seen):
            print(f"     STALE baseline row, no longer reproduces: {key}")
            trespass += 1

    worst_tile = sum(len(v) for v in tile_notches.values())
    print(
        f"\n   VERDICT  {naked} cuts not whole, {wrong} on the wrong layers,"
        f" {sum(len(v) for v in route_notches.values())} notches in the route,"
        f" {worst_tile} surviving the merge,"
        f" {tight} cut(s) under their enclosure rule,"
        f" {sum(stray.values())} shape(s) off grid,"
        f" {trespass} foreign net(s) over MiM plates"
    )
    # `tight` and `stray` were MEASURED, PRINTED and then dropped from the
    # verdict, which is the shape this repository keeps a list of: the gate
    # reported the quantity and could not fail on it. Off-grid geometry was
    # seen by one deck of five on the comparator (46 shapes from two midpoint
    # divisions) and the tile is not DRC'd by anything in the Makefile, so a
    # router emitting every segment on a 2.5 nm boundary would have passed
    # here, passed four decks, and never been asked by the fifth.
    return (
        0
        if naked == 0
        and wrong == 0
        and worst_tile == 0
        and tight == 0
        and not sum(stray.values())
        and trespass == 0
        else 1
    )


if __name__ == "__main__":
    fallback = os.environ.get("TILE", "build/tile/sar_tile_routed.gds")
    target = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else fallback)
    if not target.exists():
        raise SystemExit(f"no layout at {target} -- run 'make route-two-layer' first")
    raise SystemExit(report(target))
