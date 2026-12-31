#!/usr/bin/env python3
"""Repair the two defects a router leaves where its grid meets a block's port.

Both are the same mistake seen on two layers. The router lands on a grid of its
own and a block's port metal is wherever the block put it, so the two overlap
but do not line up:

  * on METAL the union of route and port staircases, and the inner corner of
    that step is narrower than the layer's own width or spacing rule. The route
    is already connected -- measured, every one of these sites OVERLAPS the
    port -- so the defect is a notch in one conductor and the repair is to fill
    it, which also widens the contact and therefore lowers its resistance.

  * on a CUT the router drops its own via beside one the block already has.
    The grid step is 0.28 um and two cuts of a layer need their own side plus
    0.17 um between them -- 0.32 for via1, 0.37 for via2 and via3 -- so two
    cuts on adjacent nodes break the rule by construction, and two on the same
    node merge into one non-rectangular shape. The repair is to slide the
    route's cut inside its own landing pad until the pitch is legal.

Both passes obey DD-20. A fill is bounded by the feature -- the bounding box of
the two edges the deck reported, never the shape they belong to -- and every
candidate is tested against every other conductor's metal grown by that layer's
spacing before it is drawn, so the worst case is a surviving violation rather
than a short. And each pass prints what it did, because a repair that silently
did nothing reports exactly the count of a run without it.

    python3 scripts/route-repair.py <in.gds> <out.gds>
"""

from __future__ import annotations

import os
import pathlib
import sys

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import sky130  # noqa: E402

ROUTE_CELL = "inter_block_routes"

#: The drawing layers `unify` may merge: metal, and deliberately not cuts.
METAL_LAYERS = {
    "met1": sky130.METAL1_GDS,
    "met2": sky130.METAL2_GDS,
    "met3": sky130.METAL3_GDS,
    "met4": sky130.METAL4_GDS,
}
DBU = 1000.0
GRID = int(sky130.LAYOUT_GRID * DBU)

#: layer -> (gds spec, min width um, min spacing um), as sky130A_mr.drc writes.
METAL = {
    "met1": ((68, 20), 0.14, 0.14),
    "met2": ((69, 20), 0.14, 0.14),
    "met3": ((70, 20), 0.30, 0.30),
    "met4": ((71, 20), 0.30, 0.30),
}

#: cut -> (gds spec, side um, cut-to-cut spacing um, metal below, metal above,
#: the enclosure each of those owes the cut). The legal centre pitch is side +
#: spacing, and it exceeds the router's 0.28 um step on every one of them.
#:
#: The enclosures are here because sliding a cut is not free: move it out from
#: under the metal that encloses it and the cut spacing is fixed at the cost of
#: three enclosure rules, which is a worse tile. The first version of this pass
#: slid a via2 by 0.180 um and traded one BEOL violation for fifteen in Magic.
CUTS = {
    "via1": (
        (68, 44),
        sky130.VIA1_SIDE,
        0.17,
        (68, 20),
        (69, 20),
        sky130.VIA1_METAL1_ENCLOSURE,
        sky130.VIA1_METAL2_ENCLOSURE_MIN,
    ),
    "via2": (
        (69, 44),
        sky130.VIA2_SIDE,
        0.17,
        (69, 20),
        (70, 20),
        sky130.VIA2_METAL2_ENCLOSURE,
        sky130.VIA2_METAL3_ENCLOSURE,
    ),
    "via3": (
        (70, 44),
        sky130.VIA3_SIDE,
        0.17,
        (70, 20),
        (71, 20),
        sky130.VIA3_METAL3_ENCLOSURE,
        sky130.VIA3_METAL4_ENCLOSURE,
    ),
}

#: How far a cut may be slid inside its own landing pad. The pad is
#: 2 * PAD_HALF across and a cut is its own side, so this is what is left over
#: after the enclosure the pad was sized to give.
SLIDE_MAX = float(os.environ.get("REPAIR_SLIDE", "0.20"))


def _flat(layout, spec):
    """Every shape of a layer in the tile, with the top-level cell it came from."""
    idx = layout.layer(*spec)
    top = layout.top_cells()[0]
    out = [(shape.polygon or db.Polygon(shape.box), top.name) for shape in top.shapes(idx).each()]
    for inst in top.each_inst():
        for shape in inst.cell.begin_shapes_rec(idx).each():
            poly = shape.shape().polygon or db.Polygon(shape.shape().box)
            out.append(
                (poly.transformed(db.ICplxTrans(inst.trans) * shape.trans()), inst.cell.name)
            )
    return out


def _defects(region, wmin, smin):
    """The layer's width and spacing defects, asked the way the deck asks them.

    The spacing half is `non_huge.space` on an EDGE collection and not
    `Region#space_check`; the two are different questions and the second one
    reported a site clean that the deck fails.
    """
    region = region.merged()
    out = list(region.width_check(int(wmin * DBU), False, db.Region.Euclidian, 90).each())
    huge = region.sized(-1500).sized(1500)
    huge.snap(GRID, GRID)
    huge = huge & region
    non_huge = region.edges().outside_part(huge)
    out += list(
        non_huge.space_check(int(smin * DBU), False, db.Region.Euclidian, 90, None, None).each()
    )
    return out


#: The largest a patch may grow past the edges the deck reported. The feature
#: bounds the fill (DD-20); this bounds how far "the feature" may be stretched
#: while looking for a shape that works, so a patch stays a corner and cannot
#: become the bar that three earlier repairs drew.
GROW_MAX = float(os.environ.get("REPAIR_GROW", "0.15"))

#: Defects are counted inside this radius of a candidate, and the region they
#: are counted on is clipped a good deal wider, so the clip's own cut edges
#: cannot be mistaken for geometry.
COUNT_R = 1.0
CLIP_R = 3.0


def _on_grid(box):
    """A box snapped OUTWARD to the layout grid.

    A patch built from a deck's reported edges inherits the deck's own
    coordinates, and those are not on the 5 nm grid -- 152.487 and 142.431 are
    two it gave here. Off-grid metal is seen by the FEOL deck alone, which is
    how an earlier version of this pass cleared eighteen BEOL violations and
    drew twenty FEOL ones that no other deck mentioned. Outward, so the snapped
    patch still covers what the unsnapped one did.
    """

    def down(v):
        return (v // GRID) * GRID

    def up(v):
        return -((-v) // GRID) * GRID

    return db.Box(down(box.left), down(box.bottom), up(box.right), up(box.top))


def _local(whole, cx, cy, radius):
    """Clip to a window about a point. Every argument is in DATABASE UNITS.

    Stated because the first version took the radius in micrometres and the
    centre in database units, which put every window about two millimetres off
    the layout; the clip came back empty, every defect counted zero before the
    repair, and the pass reported "0 drawn, 0 refused" -- which reads exactly
    like a layout with nothing to fix.
    """
    r = int(radius * DBU)
    return whole & db.Region(db.Box(int(cx) - r, int(cy) - r, int(cx) + r, int(cy) + r))


def _count_near(region, cx, cy, wmin, smin):
    """Defects of a clipped region within COUNT_R of a point."""
    n = 0
    for ep in _defects(region, wmin, smin):
        bb = ep.bbox()
        px, py = (bb.left + bb.right) / 2, (bb.bottom + bb.top) / 2
        if abs(px - cx) <= COUNT_R * DBU and abs(py - cy) <= COUNT_R * DBU:
            n += 1
    return n


def _straight_cut(box, mine, others, smin):
    """The half-plane that pulls the route back behind the spacing rule.

    A spacing defect's box spans the gap, so its two opposite sides ARE the
    edges the deck measured between. The cut is therefore a straight line
    parallel to them, set one spacing rule back from the OTHER conductor's
    edge -- which is what a person would draw.

    The first version subtracted the other conductor's outline GROWN by the
    rule, which is the same shape a fill is bounded by and the wrong shape
    here: grown outlines are rounded and follow every jog, so subtracting one
    gouges an L or a sliver out of the route and trades a spacing error for a
    width error. It did exactly that at the glue port -- four new m2.1 width
    defects, 0.1150 um twice and 0.0300 um twice -- and the pass correctly
    refused its own repair, which read as the geometry being unfixable. A
    straight cut at the same site leaves the tile with no metal defect at all.

    Returns None when the route's side cannot be told, rather than guessing.
    """
    span = mine.bbox()
    if span.empty():
        return None
    along_x = box.width() <= box.height()
    back = int(smin * DBU)
    if along_x:
        probe = db.Box(box.left - GRID, box.bottom, box.left, box.top)
        lo, hi = span.bottom - GRID, span.top + GRID
        if mine.interacting(db.Region(probe)).count():
            keep = _down(box.right - back)  # route is on the left
            return db.Region(db.Box(keep, lo, box.right + GRID, hi))
        if others.interacting(db.Region(probe)).count():
            keep = _up(box.left + back)  # route is on the right
            return db.Region(db.Box(box.left - GRID, lo, keep, hi))
        return None
    probe = db.Box(box.left, box.bottom - GRID, box.right, box.bottom)
    lo, hi = span.left - GRID, span.right + GRID
    if mine.interacting(db.Region(probe)).count():
        keep = _down(box.top - back)
        return db.Region(db.Box(lo, keep, hi, box.top + GRID))
    if others.interacting(db.Region(probe)).count():
        keep = _up(box.bottom + back)
        return db.Region(db.Box(lo, box.bottom - GRID, hi, keep))
    return None


def _down(v):
    """Snap a keep-line toward MORE trimming, so the rule is never shaved."""
    return (int(v) // GRID) * GRID


def _up(v):
    return -((-int(v)) // GRID) * GRID


def _covers_its_cuts(layout, spec, survivor, box):
    """Does the trimmed metal still enclose every via cut it carries?

    A trim that slides a cut out of its own enclosure is the failure the
    declash pass already paid for in the other direction -- one BEOL
    violation fixed, fifteen drawn in Magic.
    """
    for _name, (cspec, _side, _sp, below, above, enc_b, enc_a) in CUTS.items():
        if spec not in (below, above):
            continue
        enc = enc_b if spec == below else enc_a
        here = db.Region()
        for poly, _c in _flat(layout, cspec):
            here.insert(poly)
        cuts = here.interacting(db.Region(box.enlarged(GRID * 4, GRID * 4)))
        for poly in cuts.each():
            need = db.Region(poly).sized(int(enc * DBU))
            if need.interacting(survivor).count() and (need - survivor).count():
                return False
    return True


def _trim(layout, spec, box, whole, smin, cx, cy, wmin):
    """Pull the route back from a neighbour it owes spacing to.

    Used where the two sides of a defect are DIFFERENT conductors, so filling
    would short them. What is removed is exactly the route metal lying within
    the spacing rule of the other conductor, inside the defect's own window --
    bounded by the feature, like a fill. The trim is kept only if it clears
    the defect and the route still touches what it touched before, so a
    spacing error cannot be traded for an open.
    """
    route_cell = layout.cell(ROUTE_CELL)
    idx = layout.layer(*spec)
    pieces = whole.interacting(db.Region(box))
    hits = [p for p in pieces.each()]
    if len(hits) < 2:
        return False
    # Enlarged by one grid step, because the defect's box is bounded BY the
    # two edges and the route's own edge is therefore exactly on it --
    # `Box#overlaps` wants a non-zero area, so an un-enlarged search found no
    # shape to trim at the one site that needed trimming and reported the
    # refusal as if the geometry had been unreachable.
    reach = box.enlarged(GRID, GRID)
    victims = [
        shape
        for shape in route_cell.shapes(idx).each()
        if (shape.polygon or db.Polygon(shape.box)).bbox().overlaps(reach)
    ]
    if not victims:
        return False
    mine = db.Region()
    for shape in victims:
        mine.insert(shape.polygon or db.Polygon(shape.box))
    others = (whole - mine.merged()).merged()
    cut = _straight_cut(box, mine.merged(), others, smin)
    if cut is None:
        return False
    survivor = (mine.merged() - cut).merged()
    if survivor.is_empty():
        return False
    if not _covers_its_cuts(layout, spec, survivor, box):
        return False
    # It must still reach what it reached: the conductor it overlapped before.
    was = others.interacting(mine.merged()).count()
    now = others.interacting(survivor).count()
    if now < was and os.environ.get("REPAIR_TRIM_FORCE") != "1":
        # The trim would stop touching something it touched. That reads as an
        # open, but same-layer touching is a PROXY for connectivity and a net
        # can be joined through a via instead -- so the refusal is the default
        # and REPAIR_TRIM_FORCE=1 asks LVS, which is the instrument that knows.
        return False
    trial = ((whole - mine.merged()).merged() + survivor).merged()
    if _count_near(_local(trial, cx, cy, CLIP_R), cx, cy, wmin, smin) != 0:
        return False
    for shape in victims:
        shape.delete()
    for poly in survivor.each():
        route_cell.shapes(idx).insert(poly)
    bb = box
    print(
        f"    trimmed route metal back from ({bb.left / DBU:.3f}, {bb.bottom / DBU:.3f}): "
        f"{(mine.merged().area() - survivor.area()) / 1e6:.4f} um2 removed"
    )
    return True


#: How far a landing run may be widened to reach its port's far edge.
#:
#: It was 0.20, on the argument that the worst grid residual is 0.140 um =
#: `ROUTE_STEP`/2 exactly, so 0.20 covers a grid artefact and refuses
#: anything else. That reasoning describes an OFFSET, and a landing can be
#: ragged for a second reason the argument never considered: a port
#: genuinely WIDER than the wire, where what has to be closed is a width
#: difference and not a misalignment. Six landings were refused for that --
#: including the two worst real ones on the tile -- while the quantity that
#: actually needed bounding, a port crossing the route at a right angle,
#: was being caught only as a side effect of the same number.
#:
#: The right-angle case has its own check now (see `flush_landings`), so
#: this is relaxed to the bound DD-20 actually asks for: the FEATURE. The
#: fill never goes past the port, `FLUSH_PORT_MAX` says the port is a stub
#: and not a plane, and this is the per-side backstop at the same value --
#: so the port alone decides, and no second, tighter number quietly
#: overrides it.
FLUSH_MAX = float(os.environ.get("REPAIR_FLUSH", "0.60"))

#: A port wider than the wire by more than this is a PLANE, not a stub.
#: Landing part-way onto a bus is correct, and widening a 0.300 um wire to
#: the 6.1 um bus beneath it is not a repair. Measured: of 130 junctions,
#: 40 land on something this wide.
FLUSH_PORT_MAX = float(os.environ.get("REPAIR_FLUSH_PORT", "0.60"))

#: How far along a landing run the widening may travel. The run is bounded
#: by its own straight extent first; this is the backstop that keeps a
#: probe which failed to find an end from widening a trunk end to end --
#: DD-20's three bad repairs were each a fill run to the far end of a
#: shape tens of micrometres long.
FLUSH_REACH = float(os.environ.get("REPAIR_FLUSH_REACH", "4.0"))


def _run(region, x, y, horizontal, reach):
    """The contiguous extent of `region` through a point, along one axis.

    A band one grid step thick, so what comes back is the LOCAL extent and
    not the bounding box of whatever the shape is attached to. That
    distinction is the whole reliability of this pass: three earlier probes
    reported a trunk's LENGTH as a pad's WIDTH, once as "a met2 pad 2.355 um
    wide" where the polygon holding the cut is 0.490, and acted on it.

    Returns None when the extent saturates the window, because a figure
    equal to the probe is the probe's and not the layout's.
    """
    r = int(reach * DBU)
    half = max(GRID // 2, 1)
    box = (
        db.Box(x - r, y - half, x + r, y + half)
        if horizontal
        else db.Box(x - half, y - r, x + half, y + r)
    )
    hit = (region & db.Region(box)).merged()
    if hit.is_empty():
        return None
    for poly in hit.each():
        bb = poly.bbox()
        if bb.left <= x <= bb.right and bb.bottom <= y <= bb.top:
            lo, hi = (bb.left, bb.right) if horizontal else (bb.bottom, bb.top)
            return None if (hi - lo) >= 2 * r - GRID else (lo, hi)
    return None


def flush_landings(layout):
    """Widen a landing run until its edge is collinear with its port's.

    THE DEFECT IS VISIBLE BEFORE IT IS MEASURABLE, which is why it survived
    every gate. The router lands on a `ROUTE_STEP` = 0.28 um grid; a block's
    port is wherever that block's generator put it, on no grid at all. So a
    riser meets its stub up to half a step off centre and the junction's
    outline steps twice -- the route hanging off one side, the stub off the
    other. Measured at one macro landing: riser x 9.650..9.950, stub x
    9.510..9.810. Two wires of identical 0.300 um width, 0.140 um apart.

    WHY MOST JUNCTIONS ARE ALREADY FLUSH, which is the question that found
    this: route-to-route junctions are flush BY CONSTRUCTION, because both
    sides came off the same grid. Only route-to-port junctions can be
    ragged, and they are ragged exactly when the port's centre is not a
    multiple of the step. Counted on the committed tile: of the 11
    junctions whose port centre is on the grid, 10 are flush; of the 119
    whose port centre is not, 1 is. Nothing is wrong with the router. Two
    coordinate systems meet here and only one of them is its.

    WHAT THIS PASS CAN AND CANNOT DO, stated because the difference is the
    whole reason it is shaped this way. It CANNOT centre the riser on the
    stub: that is a translation, the riser's position is the search's, and
    moving it would drag the via cut out from under its enclosure. It can
    only ADD, so it widens the run until it spans the union of the two --
    which makes ONE edge a single straight line instead of two steps, and
    leaves the other edge stepped by the same residual as before. Half the
    defect, for no re-route. The other half is a router change: land the
    final segment on the port's axis rather than the nearest track.

    It is bounded three ways, which is DD-20's rule and the reason that
    rule exists: by the PORT (the union, never further), by `FLUSH_MAX` (a
    landing off by more than a grid artefact is refused, not chased), and
    by the run's own straight extent with `FLUSH_REACH` as a backstop. The
    three unbounded repairs that preceded that rule each ran a fill to the
    far end of a trunk -- 52, 47 and 182 um -- and one of them was a bar
    across ten bit lines that read as DRC-perfect.

    AND IT IS NOT A CONTACT FIX. These are SAME-LAYER landings: route and
    stub are one mask, they merge into one polygon, and there is no contact
    and no misalignment between them. What the extra metal buys is a wider
    cross-section on a short run -- real, and small against trunks of tens
    of ohms. The resistance lever is wire width, not this.
    """
    route_cell = layout.cell(ROUTE_CELL)
    if route_cell is None:
        sys.exit(f"no {ROUTE_CELL} cell -- this is not a routed tile")
    drawn = refused = plane = big = flush = skew = 0
    added = 0.0
    for _lname, (spec, wmin, smin) in METAL.items():
        route, other = db.Region(), db.Region()
        for poly, cell in _flat(layout, spec):
            (route if cell == ROUTE_CELL else other).insert(poly)
        route, other = route.merged(), other.merged()
        if route.is_empty() or other.is_empty():
            continue
        whole = (route + other).merged()
        idx = layout.layer(*spec)
        for piece in (route & other).merged().each():
            jb = piece.bbox()
            cx, cy = (jb.left + jb.right) // 2, (jb.bottom + jb.top) // 2
            rx = _run(route, cx, cy, True, FLUSH_REACH)
            ry = _run(route, cx, cy, False, FLUSH_REACH)
            qx = _run(other, cx, cy, True, FLUSH_REACH)
            qy = _run(other, cx, cy, False, FLUSH_REACH)
            if rx is None or ry is None or qx is None or qy is None:
                continue
            # BOTH CONDUCTORS GET A VOTE ON THE AXIS, and the first version
            # of this pass only let the route vote. Each conductor's
            # transverse axis is the one IT is narrow on; when they disagree
            # the two cross at a right angle -- a riser meeting a bar -- and
            # there is no shared axis for an edge to be collinear ON. The
            # port's extent along the route's narrow axis is then the bar's
            # END OVERHANG, which is deliberate layout, and a pass that reads
            # it as a width reports the largest "defects" on the tile: 0.555
            # and 0.475 um, both of them a bar correctly overhanging a riser.
            # Only `FLUSH_MAX` kept those from being chased, and it was doing
            # it by accident -- which is why it can be relaxed to the port
            # bound now and could not be before.
            horizontal = (rx[1] - rx[0]) < (ry[1] - ry[0])
            if horizontal != ((qx[1] - qx[0]) < (qy[1] - qy[0])):
                skew += 1
                continue
            best = (horizontal, *((rx, qx) if horizontal else (ry, qy)))
            # The TRANSVERSE axis is the one the route is NARROW on. Picking
            # it by the junction's own aspect instead reported a riser's
            # 2.6 um of length as its width and sorted the whole table by a
            # quantity that does not exist.
            horizontal, (r0, r1), (p0, p1) = best
            if (p1 - p0) - (r1 - r0) > FLUSH_PORT_MAX * DBU:
                plane += 1
                continue
            lo, hi = min(r0, p0), max(r1, p1)
            if (r0 - lo) > FLUSH_MAX * DBU or (hi - r1) > FLUSH_MAX * DBU:
                big += 1
                continue
            if lo == r0 and hi == r1:
                flush += 1
                continue
            # Along the run: its own straight extent, measured the same way
            # and on the other axis.
            span = _run(route, cx, cy, not horizontal, FLUSH_REACH)
            if span is None:
                big += 1
                continue
            want = (
                db.Box(lo, span[0], hi, span[1]) if horizontal else db.Box(span[0], lo, span[1], hi)
            )
            cand = (db.Region(_on_grid(want)) - route - other).merged()
            if cand.is_empty():
                continue
            local = _local(whole, cx, cy, CLIP_R)
            before = _count_near(local, cx, cy, wmin, smin)
            if _count_near((local + cand).merged(), cx, cy, wmin, smin) > before:
                refused += 1
                continue
            # DD-20's short guard. The junction already merges the route
            # with its own port, so TWO is this pass's legal count; three
            # would be a bridge to a stranger. The weaker version of this
            # guard is what welded eight nets into one on five clean decks.
            if whole.interacting(cand).count() > 2:
                refused += 1
                continue
            for poly in cand.each():
                route_cell.shapes(idx).insert(poly.bbox())
                added += poly.bbox().area() / (DBU * DBU)
            route = (route + cand).merged()
            whole = (whole + cand).merged()
            drawn += 1
    print(
        f"  flush landings: {drawn} widened ({added:.3f} um2), {refused} refused, "
        f"{flush} already flush, {plane} onto a plane, {skew} crossing at a right "
        f"angle, {big} past {FLUSH_MAX} um"
    )
    return drawn, refused, flush, plane, big, skew


def fill_notches(layout):
    """Patch every defect the deck reports, by SEARCHING for a patch that works.

    The first version of this assumed one shape repairs both kinds, and filled
    the bounding box of the two reported edges. That is the void for a SPACING
    pair and it is solid metal for a WIDTH pair -- a diagonal pinch at a step
    is measured THROUGH the material -- so on the width defects it drew a
    rectangle inside existing metal, changed the merged area by 0.0000 um2,
    and reported itself as seventeen successful repairs.

    So a candidate is now kept only if the layer's own defect count near it
    actually falls. The patch starts at the reported edges and grows on the
    layout grid until it works or until GROW_MAX, whichever comes first.
    """
    route_cell = layout.cell(ROUTE_CELL)
    if route_cell is None:
        sys.exit(f"no {ROUTE_CELL} cell -- this is not a routed tile")
    drawn = refused = trimmed = 0
    reasons = {}
    for lname, (spec, wmin, smin) in METAL.items():
        shapes = _flat(layout, spec)
        whole = db.Region()
        route = db.Region()
        for poly, cell in shapes:
            whole.insert(poly)
            if cell == ROUTE_CELL:
                route.insert(poly)
        whole, route = whole.merged(), route.merged()
        made = db.Region()
        todo = [_on_grid(ep.bbox()) for ep in _defects(whole, wmin, smin)]
        for box in todo:
            cx, cy = (box.left + box.right) / 2, (box.bottom + box.top) / 2
            clip = _local(whole, cx, cy, CLIP_R)
            before = _count_near(clip, cx, cy, wmin, smin)
            if before == 0:
                continue  # already repaired by a patch drawn for a neighbour
            if not db.Region(box).interacting(route).count():
                refused += 1
                reasons["is not the route's"] = reasons.get("is not the route's", 0) + 1
                continue
            kept = None
            joins = False
            for k in range(0, int(GROW_MAX * DBU / GRID) + 1):
                cand = db.Region(_on_grid(box.enlarged(k * GRID, k * GRID)))
                # DD-20, and the guard that replaced the one that could not
                # refuse. The first version asked whether the patch could reach
                # a "stranger", where a stranger was anything the patch did NOT
                # already touch -- so a patch spanning the gap between two
                # conductors counted BOTH as its own and passed, which is
                # exactly the case the guard exists to refuse. It drew one such
                # patch, at the glue port, and LVS went from 234 nets matching
                # uniquely to 233 and a failed pin match while all five DRC
                # decks called the tile clean.
                #
                # So the test is now a count, and a count can fail: a patch may
                # join metal to ONE conductor of its own layer and no more.
                # Two conductors on one layer may still be one net through
                # another layer, in which case this refuses a legal fill -- and
                # a surviving violation is the failure DD-20 asks for, where a
                # short is the one it forbids.
                touched = whole.interacting(cand).count()
                if touched > 1:
                    joins = True
                    break
                after = _count_near((clip + cand).merged(), cx, cy, wmin, smin)
                if after < before:
                    kept = (cand, before, after)
                    break
            if kept is None:
                if joins:
                    # The two sides are different conductors, so this is a real
                    # gap and not a notch: the route must be pulled BACK to the
                    # spacing it owes, never bridged across.
                    if _trim(layout, spec, box, whole, smin, cx, cy, wmin):
                        trimmed += 1
                        continue
                    reasons["is a gap between two conductors and could not be trimmed"] = (
                        reasons.get("is a gap between two conductors and could not be trimmed", 0)
                        + 1
                    )
                else:
                    why = f"never cleared the rule within {GROW_MAX:.2f} um"
                    reasons[why] = reasons.get(why, 0) + 1
                refused += 1
                continue
            cand, before, after = kept
            whole = (whole + cand).merged()
            made += cand
            drawn += 1
        made = made.merged()
        if not made.is_empty():
            idx = layout.layer(*spec)
            for poly in made.each():
                route_cell.shapes(idx).insert(poly)
        area = made.area() / 1e6
        biggest = max(
            (p.bbox().width() * p.bbox().height() / 1e6 for p in made.each()), default=0.0
        )
        print(
            f"    {lname}: {made.count()} patch(es), {area:.4f} um2 added, "
            f"largest {biggest:.4f} um2"
        )
    print(f"  notch fill: {drawn} drawn, {trimmed} trimmed back, {refused} refused")
    for why, n in sorted(reasons.items()):
        print(f"      {n} candidate(s) {why}")
    return drawn, trimmed, refused


def declash_cuts(layout):
    """Slide a route's cut off a neighbour, WITHOUT leaving its own enclosure.

    The legal places for a cut's centre are where both the metal below and the
    metal above still cover it by the enclosure each owes -- that is the two
    metals intersected and shrunk by (half the cut + its enclosure). A slide
    outside that region fixes the cut spacing by breaking three enclosure
    rules, which is how the first version of this traded one BEOL violation
    for fifteen in Magic.
    """
    route_cell = layout.cell(ROUTE_CELL)
    moved = refused = dropped = 0
    for cname, (spec, side, space, below, above, enc_b, enc_a) in CUTS.items():
        need = side + space
        shapes = _flat(layout, spec)
        others = db.Region()
        mine = []
        for poly, cell in shapes:
            if cell == ROUTE_CELL:
                mine.append(poly)
            else:
                others.insert(poly)
        others = others.merged()

        # Where a centre may legally sit, measured rather than assumed.
        def _metal(sp):
            r = db.Region()
            for poly, _c in _flat(layout, sp):
                r.insert(poly)
            return r.merged()

        room = _metal(below).sized(-int((side / 2 + enc_b) * DBU)) & _metal(above).sized(
            -int((side / 2 + enc_a) * DBU)
        )
        idx = layout.layer(*spec)
        clashing = []
        for poly in mine:
            bb = poly.bbox()
            cx, cy = (bb.left + bb.right) / 2, (bb.bottom + bb.top) / 2
            near = db.Region(
                db.Box(
                    int(cx - need * DBU),
                    int(cy - need * DBU),
                    int(cx + need * DBU),
                    int(cy + need * DBU),
                )
            )
            hit = others.interacting(near)
            tight = []
            for o in hit.each():
                ob = o.bbox()
                ocx, ocy = (ob.left + ob.right) / 2, (ob.bottom + ob.top) / 2
                if max(abs(ocx - cx), abs(ocy - cy)) < need * DBU - 1e-9:
                    tight.append((ocx, ocy))
            if tight:
                clashing.append((poly, bb, cx, cy, tight))
        for poly, bb, cx, cy, tight in clashing:
            step = GRID
            reach = int(SLIDE_MAX * DBU)
            best = None
            for dx in range(-reach, reach + 1, step):
                for dy in range(-reach, reach + 1, step):
                    nx, ny = cx + dx, cy + dy
                    if any(
                        max(abs(ocx - nx), abs(ocy - ny)) < need * DBU - 1e-9 for ocx, ocy in tight
                    ):
                        continue
                    if (
                        not room.inside(
                            db.Region(db.Box(int(nx), int(ny), int(nx) + 1, int(ny) + 1))
                        ).count()
                        and not db.Region(
                            db.Box(int(nx) - 1, int(ny) - 1, int(nx) + 1, int(ny) + 1)
                        )
                        .inside(room)
                        .count()
                    ):
                        continue
                    cost = abs(dx) + abs(dy)
                    if best is None or cost < best[0]:
                        best = (cost, dx, dy)
            if best is None:
                # No legal slide. Before giving up, ask whether the cut is
                # needed at all: if another cut of this layer already joins the
                # SAME two metal polygons, the router drew a second via onto a
                # connection the block had already made, and the repair is to
                # not draw it. Checked rather than assumed -- the surviving cut
                # must join the same conductor on both sides.
                here = db.Region(poly)
                conductor_b = _metal(below).interacting(here).merged()
                conductor_a = _metal(above).interacting(here).merged()
                spare = others.interacting(conductor_b).interacting(conductor_a)
                if spare.count():
                    for shape in route_cell.shapes(idx).each():
                        if (shape.polygon or db.Polygon(shape.box)).bbox() == bb:
                            shape.delete()
                            break
                    dropped += 1
                    print(
                        f"    {cname} at ({cx / DBU:.3f}, {cy / DBU:.3f}): dropped -- "
                        f"{spare.count()} cut(s) already join the same two metals here"
                    )
                    continue
                refused += 1
                print(
                    f"    {cname} at ({cx / DBU:.3f}, {cy / DBU:.3f}): no slide within "
                    f"{SLIDE_MAX} um both clears its neighbours and keeps its "
                    f"enclosure, and nothing else joins these metals -- left alone"
                )
                continue
            _, dx, dy = best
            # Replace the cut: delete the old shape, draw the slid one.
            for shape in route_cell.shapes(idx).each():
                sb = (shape.polygon or db.Polygon(shape.box)).bbox()
                if sb == bb:
                    shape.delete()
                    break
            route_cell.shapes(idx).insert(bb.moved(db.Vector(dx, dy)))
            moved += 1
            print(
                f"    {cname} at ({cx / DBU:.3f}, {cy / DBU:.3f}): slid "
                f"({dx / DBU:+.3f}, {dy / DBU:+.3f}) to clear {len(tight)} neighbour(s)"
            )
    print(f"  cut declash: {moved} moved, {dropped} dropped as redundant, {refused} refused")
    return moved, dropped, refused


def unify(layout) -> None:
    """Store each route conductor as ONE polygon instead of overlapping boxes.

    Purely how the geometry is written down: the union is identical, so no
    deck, no extraction and no net sees a difference. What changes is that
    the route cell stops holding a wire as a stack of boxes -- the path's
    own segments, the bridge that spans the port's axis and the track's, and
    whatever `flush_landings` widened -- each of which a viewer outlines
    separately. Opened in KLayout that reads as two or three wires laid over
    each other, which is what it looks like and is not what it is.

    **Merging a whole layer is safe here only because the tile has no
    shorts, and that is an ordering claim rather than a property of this
    function.** Two shapes merge when they touch, so on a layer carrying a
    short this would fuse two nets into one polygon and hide it from the
    eye -- the exact failure DD-20 exists for, since the extraction would
    still report it and the picture would not. `make tile-signoff` runs LVS
    on the written artifact, so the shorts check reads this output rather
    than its input; a short introduced here fails that gate.
    """
    cell = layout.cell(ROUTE_CELL)
    if cell is None:
        return
    before = after = 0
    for name, gds in METAL_LAYERS.items():
        # METAL ONLY, NEVER A CUT LAYER. A via cut is a fixed size the deck
        # checks; two cuts that touch would merge into one oversized polygon
        # and the merge, not the layout, would be the violation.
        index = layout.layer(*gds)
        shapes = cell.shapes(index)
        if shapes.is_empty():
            continue
        region = db.Region(shapes).merged()
        # KEEP THE LABELS. `db.Region` ignores texts, so clearing the shape
        # list and inserting the region would silently drop every net name
        # in the route cell -- and a net name is what LVS matches on, so the
        # tile would extract as unlabelled metal and the gate would blame
        # the routing.
        texts = [sh.text for sh in shapes.each() if sh.is_text()]
        before += shapes.size()
        shapes.clear()
        shapes.insert(region)
        for text in texts:
            shapes.insert(text)
        after += shapes.size()
        del name
    print(f"  unified: {before} shapes -> {after} polygons and labels in {ROUTE_CELL}")


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    layout = db.Layout()
    layout.read(src)
    print(f"  repairing {src}")
    declash_cuts(layout)
    flush_landings(layout)
    fill_notches(layout)
    unify(layout)
    layout.write(dst)
    print(f"  wrote {dst}")
