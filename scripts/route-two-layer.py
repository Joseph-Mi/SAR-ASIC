"""Route on metal3 and metal4 together, with via3 between them.

`make route-draw` showed one layer carries six of sixteen nets. The missing
ingredient is not space -- it is that a single layer makes every route compete
for the same corridor in both directions at once. Two layers with a preferred
direction each fixes that: met4 runs vertically, met3 horizontally, and a turn
costs a via.

The search is the same breadth-first flood over a grid that is now three
dimensional -- (x, y, layer) -- with a move between layers allowed where both
layers are clear, which is what a via needs. Cost is uniform, so the flood
finds the fewest *steps* rather than the fewest vias; a via is charged as
several steps so the search prefers staying on a layer, which is what makes
the preferred directions mean anything.

Still not a signoff route: no antenna rule, no matched routing for the
comparator's pair, no width above the minimum, no check that a via fits the
enclosure rules. DRC decides that, and it is run on the output.
"""

import heapq
import importlib.util
import math
import os
import pathlib
import sys

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import crossing_nets  # noqa: E402
import floorplan  # noqa: E402
import power_stripes  # noqa: E402
import sky130  # noqa: E402
import stripe_lanes  # noqa: E402
import template  # noqa: E402

# A 1 um wire on a 1 um grid is coarse: with the obstacle map grown by half
# the wire plus the spacing, every route needs 0.8 um of clearance it mostly
# does not use, and the channels close. Minimum width on a half-micrometre
# grid asks for 0.45 instead, which is what the blocks were drawn to leave.
#: Wire width and grid step, overridable so the trade can be measured rather
#: than argued. Both points below are real, same tree, same decks:
#:
#:     WIRE  STEP   DRC   drawn   whole (of 16)
#:      1.0   1.0     7       5         6
#:      0.3   0.5    36      10        12
#:
#: "drawn" is what this reports and "whole" is what `make route-connected`
#: measures by extraction; they differ because a net can be joined by two
#: routes sharing a landing pad without this counting it, which is the
#: extraction being the authority and this being the bookkeeping.
#:
#: A wide wire on a coarse grid is nearly legal and routes little; minimum
#: width on a fine grid routes twice as much and is not. Neither is finished,
#: and the residue is NOT explained -- six hypotheses were tested and two
#: were right (the obstacle map must grow by half the wire; a pad must meet
#: the minimum-area rule). Isolated pads, unmerged shapes and crowded pads
#: were each measured and each exonerated.
#: Grid pitch. 0.28 um, which is met1's and met2's own track pitch --
#: minimum width plus minimum spacing, read from the process.
#:
#: It was 0.5, a round number matching NO layer's pitch: 1.79x too coarse
#: for met1/met2, so about 44% of their tracks had no address at all, and
#: 0.83x of met3/met4's 0.60 without aligning to it. At 0.28 every net
#: that can be routed between the placed blocks IS routed -- 16 of 16,
#: none failed, where 0.5 drew 7 to 15 and reported "no path" for the rest.
#:
#: Which settles what those failures were. A* is complete, so "no path"
#: cannot mean the search gave up; it means no path existed in the graph
#: the router built. With four layers at 28 to 70 per cent free, that was
#: never the die -- it was a grid that could not express the tracks the
#: die has. The search was telling the truth about a misdescribed die.
#:
#: Cost is 3.2x the cells, which the O(1) A* bound pays for.
STEP = float(os.environ.get("ROUTE_STEP", "0.28"))

#: Record every drawn rectangle with the site that drew it. See `emit`.
DUMP = os.environ.get("ROUTE_DUMP") == "1"
GRID = sky130.LAYOUT_GRID


def snap(um):
    """To the manufacturing grid. 422 of the first run's 702 violations were
    offgrid, because nothing did this: a port at an arbitrary coordinate plus
    half a wire width lands between grid points, and only the FEOL deck sees
    it (M7's lesson, which cost 46 shapes from two midpoint divisions)."""
    return round(um / GRID) * GRID


#: The routable area is the analog strip, not the die. This was the die, so
#: the grid let routes run up into the hardened digital macro's territory and
#: a landing pad reached x = -0.245, off the die entirely -- met3 spanned
#: (-0.245, 0.755) to (333.745, 158.745) against a strip that ends at 155.76.
#: LibreLane owns the macro's area and the edge is not ours to draw on.
W, H = template.die_area()
#: Where the hardened digital macro sits, and what it really blocks.
#:
#: The strip was the routable area until this, on the reasoning that
#: "LibreLane owns the macro's area" -- which is true of met1..met3 and false
#: of met4, and the eighteen digital-to-analog nets have to reach pins inside
#: that region, so the digital half was unroutable BY CONSTRUCTION rather
#: than by congestion.
#:
#: met1..met3 stay blanket-blocked: that is LibreLane's routing and standard
#: cells, and nothing at tile level belongs in it. met4 is blocked by its
#: REAL GEOMETRY grown by one met4 spacing, which is DRC-legal by
#: construction. Measured over the 334.88 x 65.00 um macro:
#:
#:     metal only              blocks    618.6 um2   leaves 97.2%
#:     metal + met4 spacing    blocks   1219.1 um2   leaves 94.4%  <- this
#:     LEF OBS (advisory)      blocks  17752.4 um2   leaves 18.4%
#:
#: The OBS is 28x the metal because it is a contract for a parent router that
#: cannot see inside the macro, and Magic's `lef write` emits the used core
#: area per layer rather than tracing shapes. We hold the macro's geometry
#: and DRC the merged tile ourselves, so the blindness it protects against is
#: not a condition this project is in. The macro's own 63 met4 pins are the
#: designed way in.
MACRO_Y = template.analog_strip()[1]
MACRO_GDS = template.macro_gds_if_built(ROOT)
MACRO_OPEN = "met4"
#: The die, which every drawn shape must stay inside.
DIE_W, DIE_H = template.die_area()

#: Keep a wire's own half-width inside the boundary, since the grid marks
#: centres and a route on the last cell would otherwise hang over the edge.
EDGE = 1.0
WIRE = float(os.environ.get("ROUTE_WIRE", sky130.METAL3_WIDTH_MIN))

#: How many grid cells a drawn route must keep clear of the next one, in
#: cells, derived rather than chosen. Two parallel wires need `WIRE` between
#: their edges, so their centrelines need `WIRE + spacing` -- 0.6 um here.
#: Hardcoding this at one cell was right at a 1.0 um step and wrong at 0.5,
#: where it allowed 0.5 um between centrelines and took DRC from 7 to 53.
#: Route-to-ROUTE, and it takes the same strictest-applicable clearance that
#: route-to-BLOCK takes. Deriving one and not the other is why the met1
#: violations went to zero in the same run that met3's went from 1 to 4: the
#: fix reached the obstacle maps and never reached the two constants that
#: decide how close two drawn routes may run.
SELF_MARGIN = math.ceil(
    (WIRE + max(sky130.METAL3_WIDE_SPACING, sky130.METAL4_WIDE_SPACING) + GRID) / STEP
)


#: Half-side of a landing pad. A pad at half the wire width is 0.3 x 0.3 =
#: 0.09 um2 against `m3.6`'s 0.240 minimum area, which is the six min-area
#: violations; and a via wants its enclosure besides. So the pad is the
#: largest of what the area rule, the via enclosure and the wire each ask.
PAD_HALF = max(
    math.sqrt(sky130.METAL3_MIN_AREA) / 2,
    sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL3_ENCLOSURE_CORNER,
    WIRE / 2,
)
#: Grid radius at which two ROUTES conflict.
#:
#: Sized by the widest object this router DRAWS, which is the landing pad and
#: not the wire. Two pads need `2 * PAD_HALF + METAL3_SPACING` = 0.790 um
#: between centres, so on a 0.500 um grid they conflict within two cells.
#:
#: Sizing it off the wire instead gives one cell -- 0.600 um, correct for two
#: bare wires and wrong for everything else this draws -- and was measured to
#: be worse: 11 nets whole at 118 violations against 13 at 38. The radius
#: that looked like an over-charge was carrying the pads, and the "fix"
#: removed a margin the drawn geometry needs.
#: Grid radius each path stamps so two paths cannot come closer than the
#: rule allows: `ceil(separation / STEP) - 1`.
#:
#: Not half the separation, which was the previous repair and is wrong for
#: the reason the original was wrong -- by arithmetic nobody checked.
#: `taken` and `contends` test a path's CENTRE against the other net's halo,
#: so a radius of R forces R + 1 cells between centres, not 2R. At STEP 0.5
#: the half-rule and this one both give 1 and the error is invisible; at
#: 0.25 the half-rule gives 2, which permits 0.75 um centres where the pads
#: need 0.79.
#:
#: This was the whole separation used as a radius, so two routes conflicted
#: at 4 cells -- 2.0 um -- against a process that wants 0.79 um pad to pad
#: and 0.6 um wire to wire. Harmless while the halo was only a PRICE; the
#: moment the hard rounds made it a wall it became a 2.5x-too-thick wall,
#: and it is why those rounds rejected 9 of 16 nets that the soft rounds
#: had routed. A conservative price costs a little wire; a conservative
#: wall costs the net.
CONTEST = max(
    1,
    math.ceil(
        (2 * PAD_HALF + max(sky130.METAL3_WIDE_SPACING, sky130.METAL4_WIDE_SPACING) + GRID) / STEP
    )
    - 1,
)
VIA_COST = 8  # steps; high enough that a turn is taken only when it pays

#: Negotiated-congestion schedule (PathFinder). `PRESSURE` is what sharing a
#: cell costs this round and it climbs each round, so early rounds let nets
#: take the short way and find out who collides, and later rounds make a
#: collision dearer than a detour. `HISTORY` is the permanent mark left on a
#: cell that has ever been contested, which is what stops two nets swapping
#: places round after round without either giving way.
ROUNDS = int(os.environ.get("ROUTE_ROUNDS", "14"))
PRESSURE = 2.0
#: Rounds at the end during which another net's metal is a wall, not a toll.
HARD_ROUNDS = int(os.environ.get("ROUTE_HARD", "3"))
#: Rounds of no real improvement that count as a plateau, and what counts
#: as real. Both measured rather than guessed: see the switch below.
#: 0 disables it, which is the DEFAULT, because it was measured and it
#: lost: switching on the plateau drew 11 nets against the fixed
#: schedule's 14 to 15, and then sat at 11 routed and 482 contested for
#: twenty consecutive hard rounds without moving.
#:
#: The argument for it was a misread. The hard rounds climbing 12, 13, 14
#: looked like improvement; they were RECOVERY toward what the soft rounds
#: had already reached (16 routed, overlaps included), and they never
#: exceeded it. A curve returning to a baseline and a curve rising past
#: one have the same sign, and only one of them is an argument for
#: spending more rounds.
PLATEAU = int(os.environ.get("ROUTE_PLATEAU", "0"))
PLATEAU_GAIN = 0.02
#: How many blocked nets may displace others in one hard round. One, so a
#: rip-up is a targeted intervention rather than a return to full rip-up --
#: the stability the hard rounds buy is worth keeping for everybody else.
RIP_PER_ROUND = int(os.environ.get("ROUTE_RIP", "1"))
HISTORY = 1.0

#: Where each block sits, read from the ledger rather than restated. This was
#: a hardcoded copy, and it agreed with `floorplan.PLACEMENT` right up until
#: the strip was re-placed -- after which the obstacle map came from the new
#: draft while every port offset was still the old position, so ports landed
#: inside other blocks and seven nets reported "no path" that were really
#: "no port". A second copy of a placement is not a duplication until the
#: placement moves, and then it is a silent one.
#:
#: Keyed by the ledger's names, so the comparator is `comparator` here; its
#: GDS is `strongarm.gds` and `floorplan.gds_stem` is what knows that.
PLACE = {name: (x, y) for name, (x, y, _) in floorplan.PLACEMENT.items()}
#: The hardened macro, placed by the split rather than by the ledger. Without
#: it every analog-to-digital net has one terminal, and a net with one
#: terminal is not attempted -- which reads identically to a net that was
#: attempted and lost. Sixteen crossings sat in that gap.
PLACE[crossing_nets.MACRO] = (0.0, MACRO_Y)
# The analog pads are already in tile coordinates -- they are the template's,
# not a block's -- so their pseudo-block sits at the origin and `PLACE` adds
# nothing. Same shape as the macro above, for the same reason.
PLACE[crossing_nets.PADS] = (0.0, 0.0)
PLACE[power_stripes.STRIPES] = (0.0, 0.0)


#: The block whose plates are the converter's weighting elements, and the
#: one the plate keep-out treats differently (see the per-net ban below).
#:
#: There used to be an `ARRAY_BOX` beside this -- the array's footprint,
#: which the plate region was clipped to. It is gone, and not because it was
#: wrong: it was derived from the ledger precisely because a hardcoded
#: `(0.0, 0.0, 199.17, 93.64)` had gone stale when the strip was re-placed,
#: banning a region the array had left and permitting the one it now
#: occupied. Reading the plates off each INSTANCE removes the quantity
#: instead of keeping it correct -- there is no placement left to go stale,
#: because the shapes arrive already transformed by the instance that holds
#: them. The stale copy in `scripts/route-draw.py` is the reason to prefer
#: deriving a fact to re-deriving it, and deleting it to both.
ARRAY_BLOCK = "cap_array"


#: The array's own floating top plate. DD-13's keep-out does not apply to
#: it, because that rule is about what may sit NEAR this node, not about
#: the node reaching its own comparator.
TOP_PLATE_NET = "top"
#: The nets this run draws, from the module that owns which nets exist.
#: Three scripts each carried their own copy of this and the third was
#: grading 16 of the 19 the router drew -- `vref`, `vdd` and `vss` have
#: never been checked for being one conductor, because the grader did not
#: know they were routed.
SETTLED = crossing_nets.SETTLED
CROSSINGS = crossing_nets.crossings()
ROUTED = crossing_nets.routed()


#: Routing layers, lowest first, with alternating preferred directions.
#:
#: met1 and met2 were excluded for no reason the technology or the floorplan
#: gives. Measured over the analog strip with every drawn block placed, the
#: free fraction per layer is met1 83.9%, met2 **92.8%**, met3 83.4%, met4
#: 92.4% -- so the two that were unused are as free as the two that were, and
#: met2 is the most free layer on the die. Four layers roughly doubles the
#: resource, and the blocks already publish met2 escape faces.
#:
#: What this does cost: met1 carries the most sheet resistance of the four and
#: the antenna rules below met3 are stricter. Neither binds for `dac_b`, which
#: is buffer-driven and only has to settle. `top` is the net to keep off met1,
#: being the floating node every decision is taken from.
#:
#: **"Neither binds for `dac_b`" is wrong, and the tile measured it.** All six
#: of the tile's antenna violations are `dac_b` gates, at met3, against the
#: bare limit of 400. The argument that failed is the one above: being
#: buffer-driven earns relief only if the buffer's junction is REACHABLE at
#: the plane being etched, and these reach theirs -- the macro's output driver
#: -- by climbing to met4. Magic's `model partial` gives plane met3 the metal
#: up to met3 only, so while met3 is etched the gate is attached to the whole
#: run with nowhere to send the charge. `make antenna-model` is that mechanism
#: on eight synthetic cases.
#:
#: **And neither is `top` kept off met1: there is no per-net layer ban here at
#: all.** That sentence reads as a statement of what the router does and is a
#: note of what someone intended; nothing implements it. Holding these nets to
#: met4 was tried for the antenna repair and does not route -- a single net
#: disciplined alone fails identically to all fourteen, so the met4-only path
#: does not exist rather than being contested. See the tile antenna baseline.
#: The clearance a route owes OTHER metal on each layer, strictest rule
#: first and a grid step of margin on top.
#:
#: Two things were missing and each cost real violations. met3 and met4 owe
#: `METAL*_WIDE_SPACING` (0.4) where metal is wide, and that rule was read
#: by `tech` and used by nobody -- the router charged 0.3. And the growth
#: was `spacing + WIRE / 2` exactly, so a route sitting just outside the
#: grown region was at PRECISELY the minimum from block metal, with nothing
#: left for the quantisation of a 0.25 um search grid onto a 0.005 um
#: layout grid. A clearance equal to the rule is not a margin against the
#: rule: it is a coin flip per route, which is why four scattered `m1.2`
#: hits appeared rather than a systematic failure.
#:
#: Measured, the blocks themselves are clean -- all six, Magic and four
#: KLayout decks, zero violations -- so every violation in the routed tile
#: is a route-to-block interaction and this is where they are fixed.
def _clearance(spacing, wide=None):
    return max(spacing, wide or 0.0) + GRID


LAYERS = (
    (sky130.METAL1_GDS, _clearance(sky130.METAL1_SPACING), (1, 0)),
    (sky130.METAL2_GDS, _clearance(sky130.METAL2_SPACING), (0, 1)),
    (sky130.METAL3_GDS, _clearance(sky130.METAL3_SPACING, sky130.METAL3_WIDE_SPACING), (1, 0)),
    (sky130.METAL4_GDS, _clearance(sky130.METAL4_SPACING, sky130.METAL4_WIDE_SPACING), (0, 1)),
)

#: The cut between LAYERS[i] and LAYERS[i + 1]: its mask, its side, and the
#: enclosure it owes the metal below and the metal above. The three differ --
#: via1 is 0.15 across and the other two 0.2 -- so no one cut's figures may
#: stand in for another's. Each enclosure is the "two adjacent edges" value,
#: applied to all four sides.
CUTS = (
    (
        sky130.VIA1_GDS,
        sky130.VIA1_SIDE,
        sky130.VIA1_METAL1_ENCLOSURE_ADJACENT,
        sky130.VIA1_METAL2_ENCLOSURE,
    ),
    (
        sky130.VIA2_GDS,
        sky130.VIA2_SIDE,
        sky130.VIA2_METAL2_ENCLOSURE_ADJACENT,
        sky130.VIA2_METAL3_ENCLOSURE_ADJACENT,
    ),
    (
        sky130.VIA3_GDS,
        sky130.VIA3_SIDE,
        sky130.VIA3_METAL3_ENCLOSURE_CORNER,
        sky130.VIA3_METAL4_ENCLOSURE,
    ),
)

#: `crossing_nets` names layers; `LAYERS` is indexed.
LAYER_SPEC = {
    "met1": sky130.METAL1_GDS,
    "met2": sky130.METAL2_GDS,
    "met3": sky130.METAL3_GDS,
    "met4": sky130.METAL4_GDS,
}

LAYER_INDEX = {"met1": 0, "met2": 1, "met3": 2, "met4": 3}


def inside_die(x0, y0, x1, y1):
    """Slide a box fully inside the die, keeping its size.

    A port that sits on a block edge where that edge IS the die edge gets a
    landing pad centred on it, and half the pad then hangs off the die -- 9
    polygons did, out to x = -0.245 and y = -0.150. Trimming the overhang is
    the wrong repair: a pad clipped to 0.300 x 0.490 is 0.147 um2 against
    `METAL3_MIN_AREA`'s 0.240, which is where this run's four `m3.1`
    violations come from. So the pad keeps its area and moves, which still
    covers the port because a pad is wider than the wire it lands.
    """
    w, h = x1 - x0, y1 - y0
    if x0 < 0.0:
        x0, x1 = 0.0, w
    if x1 > DIE_W:
        x0, x1 = DIE_W - w, DIE_W
    if y0 < 0.0:
        y0, y1 = 0.0, h
    if y1 > DIE_H:
        y0, y1 = DIE_H - h, DIE_H
    return x0, y0, x1, y1


def dbox(dbu, x0, y0, x1, y1):
    """A snapped box in database units."""
    x0, y0, x1, y1 = inside_die(x0, y0, x1, y1)
    return db.Box(
        int(round(snap(x0) / dbu)),
        int(round(snap(y0) / dbu)),
        int(round(snap(x1) / dbu)),
        int(round(snap(y1) / dbu)),
    )


def rasterise(layout, nx, ny, own=None, net=None):
    dbu = layout.dbu
    tops = [c for c in layout.top_cells() if c.name != "inter_block_routes"]
    assert len(tops) == 1, [c.name for c in tops]
    # The MiM plates keep unrelated metal further off than metal's own
    # spacing: `capm.2b_a` is 1.2 from the bottom plate and `capm.11` is 1.34
    # from the plate, the latter corroborated twice and so the one to trust.
    # Neither was in the obstacle map, which cost 55 `capm.2b_a` violations.
    capm = db.Region(tops[0].begin_shapes_rec(layout.layer(*sky130.MIM_GDS_PLATE)))
    # ON met3, AND ON NOTHING ELSE.
    #
    # Read back out of the running deck, `capm.11` is
    # `m3.not_interacting(capm).separation(capm, 0.5)` and `capm.2b_a` is
    # met3-bottom-plate to met3 -- both name **met3**, and the met4 rule
    # beside them is for `mimcap2`, a different device. This keep-away was
    # applied to all four layers, which walls a 1.34 um moat around the
    # array on met1, met2 and met4 against a rule that does not exist there.
    # `top` has to leave the array and its own met4 comb ends at x 186.22,
    # inside that invented moat: with the keep-out on every layer a flood
    # fill from its port never escapes the comb at all, and with it on met3
    # alone all three of its ports connect.
    capm_keep = capm.sized(int(sky130.MIM_METAL_SPACING / dbu)).merged()
    capm_layer = sky130.METAL3_GDS
    # WHAT THIS KEEP-OUT IS NOT. It is `capm.11`, a metal3 SPACING rule, and
    # it is the only plate keep-out this router has. DD-13's ban on routing
    # over the array and DD-19's on routing over the comparator's filter
    # capacitors are COUPLING rules on met4, which sits about 0.19 um above
    # `capm` with nothing in between -- and nothing here bars that. Two
    # different constraints sharing the word "keep-out", with only the DRC
    # one enforced.
    #
    # Measured on the committed tile: 1.178 um2 of `force_en` over the
    # comparator's plates, clean on five DRC decks, LVS, `route-connected`
    # and every other term of `route-quality`, because metal above a plate
    # breaks no width or spacing rule. `scripts/route-quality.py` grades it
    # now and `studies/output/plate_trespass_baseline.txt` records the one accepted
    # case.
    #
    # Why it is not simply added to met4 here: the paragraph above is the
    # reason. A blanket met4 ban traps `top` inside its own comb, so the ban
    # has to be PER NET -- barred for a net that does not terminate in the
    # block whose plates it crosses, allowed for one that does, which is the
    # exemption the grader applies. That is a change to the obstacle model
    # and a re-route, and the artifact it would replace passed DRC AND LVS
    # together, which DD-20 makes the thing a candidate is compared against.
    # The macro's own obstacles, in tile coordinates.
    macro = {}
    if MACRO_GDS is not None:
        ml = db.Layout()
        ml.read(str(MACRO_GDS))
        mt = ml.top_cell()
        shift = db.DTrans(0.0, MACRO_Y).to_itype(ml.dbu)
        for lname, lspec in LAYER_SPEC.items():
            if lname == MACRO_OPEN:
                # Real geometry, grown by its own spacing: DRC-legal to abut.
                #
                # SUBTRACT THE NET'S OWN PIN BEFORE GROWING, NOT AFTER.
                #
                # Growing and then subtracting is not the same operation as
                # subtracting and then growing, and the difference is a halo
                # of the net's own pin left standing as an obstacle to that
                # pin. `rasterise` subtracts `own` further down, after this
                # region has already been sized, so every macro pin was
                # walled in by itself: measured on `dac_b[0]`, a block 8
                # cells wide centred on the stub, every cell of it blocked
                # from y 160.16 upward INCLUDING the pin's own, with every
                # other cell at those heights free. met4 over the macro was
                # never the problem -- 79.7% of it is open.
                #
                # This is `docs/routing-lessons.md` row 1 at the macro
                # boundary: "a net cannot leave its own port -- the net's own
                # metal was an obstacle to itself". It cost 8 of 47 nets, and
                # it reported as "no path", which reads as congestion and is
                # a claim about the graph.
                #
                # The macro's OTHER metal still grows toward this pin, which
                # is a real spacing requirement between two different nets.
                # Only the net's own stub stops walling itself.
                r = db.Region(mt.begin_shapes_rec(ml.layer(*lspec)))
                r = r.transformed(shift)
                if own is not None:
                    r = r - own[lname]
                macro[lname] = r.sized(int(sky130.METAL4_SPACING / ml.dbu)).merged()
                continue
            else:
                # blanket: LibreLane's routing and cells, not ours to enter
                b = mt.dbbox()
                r = db.Region(db.DBox(b.left, b.bottom, b.right, b.top).to_itype(ml.dbu))
            macro[lname] = r.transformed(shift)
    else:
        # Without the macro's geometry the whole of it must be blocked, which
        # is what the strip-only grid did and is always safe.
        for lname in LAYER_SPEC:
            macro[lname] = db.Region(db.DBox(0.0, MACRO_Y, W, H).to_itype(dbu))

    out = []
    via_out = []
    for spec, keep, _ in LAYERS:
        region = db.Region(tops[0].begin_shapes_rec(layout.layer(*spec)))
        name_of = {v: k for k, v in LAYER_SPEC.items()}.get(spec)
        if name_of in macro:
            region = region + macro[name_of]
        # A NET IS NOT AN OBSTACLE TO ITSELF.
        #
        # Spacing rules hold BETWEEN nets; a net's own metal is something to
        # join, not to keep away from. One shared map made every port a wall
        # to its own net, and the hole punched for the label then leaked that
        # port to every other net -- which is both failure modes this router
        # has had, from one cause. Measured: of 6174 freed cells, 2461 put no
        # wire on the port's own metal at all and 1256 broke spacing to
        # another net's.
        if own is not None:
            region = region.merged() - own[name_of]
        # Grown by half the WIRE, not by `PAD_HALF`, and that is a
        # measured choice rather than the obvious one.
        #
        # The widest object drawn here IS the pad, 0.245 against the
        # wire's 0.150, and 32 of 40 violations were route-against-block
        # metal -- so growing by the pad looks like the fix and was
        # measured at **13 nets whole and 52 violations against 13 and
        # 38**. Worse.
        #
        # Because an obstacle controls REACHABILITY where a price only
        # discourages: widening obstacles does not move a route politely
        # aside, it seals the escape channel and forces a worse path that
        # then collides with something else. A price can be overpaid; a
        # wall cannot be passed. So `CONTEST` is sized off the pad (where
        # over-charging is free) and this is sized off the wire (where it
        # is not), and the two are deliberately different.
        # TWO maps, because a wire and a via are not the same width.
        #
        # The pad drawn at a via is 0.245 half-width against the wire's
        # 0.150, so a via placed at the wire's legal distance from block
        # metal is 0.095 too close -- which is what the remaining spacing
        # violations are. Growing the ONE map to the pad was measured three
        # times and lost every time (44 -> 48 KLayout, 257 -> 265 Magic, and
        # it pushed a route into the array's plates for a `capm.2b_a` that
        # had been clean), because an obstacle controls REACHABILITY: a
        # wider wall does not nudge a route aside, it seals the channel and
        # forces a worse path somewhere else.
        #
        # So the wire keeps its own clearance and the VIA gets a larger one,
        # applied only where a layer change is attempted. A via is refused
        # near block metal; a wire is not. That is the actual rule, and one
        # map could not express it.
        maps = []
        for is_via, clear in ((False, keep + WIRE / 2), (True, keep + PAD_HALF)):
            grown = region.sized(int(clear / dbu))
            if is_via:
                # A VIA OWES THE MiM ITS SPACING WHATEVER NET IT IS ON.
                #
                # `capm.8` (via2) and `capm.5` (via3) are spacing rules
                # between a cut and the capacitor. They are geometry, not
                # connectivity, so unlike a wire's clearance they are not
                # waived by the cut belonging to the plate's own net.
                #
                # Charging them is what the via map never did. The plates'
                # keep-away was added on the capm layer alone, and then the
                # own-metal subtraction below removed it exactly where the
                # bit nets' met3 bottom-plate ports sit -- which is where
                # 24 of the tile's 47 Magic violations were, at (46.6,
                # 27.4), (129.1, 84.4) and (283.1, 94.4), each a route
                # going UNDER the array on met1/met2, which is legal and
                # shielded, and then coming UP through a cut beside a
                # plate, which is not.
                grown = grown + capm.sized(int(sky130.MIM_VIA2_SPACING / dbu))
            if spec == capm_layer:
                # ALLOWED OVER THE PLATES IS NOT UNCONSTRAINED OVER THEM.
                #
                # DD-13's exemption lets the top plate's own net cross its
                # own plates -- metal carrying `top` couples to `top`. It
                # does not excuse the MiM's DRAWING rules, and the first
                # version of the exemption read it as if it did: it
                # subtracted the net's own met3, so `capm.2b_a` and
                # `capm.5` were free to fire, which they did, both at the
                # array's top edge where the new route exits.
                #
                # The subtraction is of the net's own metal ON THIS LAYER,
                # not met3 always -- `top`'s metal is met4 only, so a met3
                # subtraction removed nothing for the one net that needed
                # it -- and what is left still owes the keep-away.
                # THE WAIVER IS ERODED BY HALF THE DRAWN WIDTH, because
                # passability is tested at a cell CENTRE and the wire is
                # drawn as a WIDTH. A centre sitting just inside the net's
                # own metal draws 0.15 um of wire past that boundary --
                # into the keep-away of a plate the net has nothing to do
                # with, which is `capm.11` ("unrelated metal3 < 1.34um")
                # and was visible as a route descending at x 186 straight
                # past the plates it is not connected to.
                #
                # The waiver itself is necessary: the bit nets' ports are
                # met3 under the plates, so without it no net could reach
                # its own bottom plate at all. Eroded, a net may still
                # stand on its own metal and may no longer overhang it.
                #
                # General form, and this is the third instance tonight: an
                # exemption stated over a region has to be shrunk by half
                # of whatever the exempted thing is drawn as.
                waiver = own.get(name_of, db.Region()) if own else db.Region()
                if not waiver.is_empty():
                    waiver = waiver.sized(-int((WIRE / 2) / dbu))
                # THE KEEP-AWAY GROWS BY HALF OF WHAT IS DRAWN AGAINST IT,
                # exactly as the block metal above it already does.
                #
                # Block metal grows by `keep + WIRE/2` or `keep + PAD_HALF`
                # so that a legal CENTRE implies a legal SHAPE. `capm_keep`
                # was added raw, so the MiM's clearance was tested against a
                # centre while the metal extended past it. Measured: a via
                # pad centred clear of the 94.040 boundary reaches down to
                # 94.005, which is 1.305 um from a plate top at 92.700
                # against the 1.34 the rule asks -- short by 0.035 um, and
                # that one pad is `capm.11`.
                #
                # Same arithmetic as the eroded waiver, sign reversed: a
                # region a route must AVOID grows by the half-extent, a
                # region it may USE shrinks by it.
                reach = capm_keep.sized(int((PAD_HALF if is_via else WIRE / 2) / dbu))
                grown = grown + (reach if own is None or is_via else reach - waiver)
            grown = grown.merged()
            blocked = bytearray(nx * ny)
            # Rectangles, not each polygon's BOUNDING BOX.
            #
            # `poly.bbox()` of a merged polygon blocks everything inside its
            # extent, so a guard ring blocks the whole cell it surrounds and
            # an L-shaped block blocks its notch. Measured over the strip,
            # the free fraction this router could see against the true one:
            #
            #     met1  11.8%  against  40.2%
            #     met2  35.7%           51.2%
            #     met3  41.5%           51.5%
            #     met4  48.9%           53.8%
            #
            # On met1 it was being shown a quarter of the space that exists.
            # `decompose_trapezoids_to_region` splits each polygon into
            # rectangles covering it exactly: same geometry, no filled holes.
            #
            # Rounding stays OUTWARD -- floor the low edge, ceil the high --
            # so a partly covered cell is still blocked. The bbox version was
            # outward by accident; here it must be deliberate, because the
            # point is that fewer cells are blocked, and an off-by-one now
            # lets a route touch an obstacle rather than merely wasting room.
            for poly in grown.decompose_trapezoids_to_region().each():
                bb = poly.bbox().to_dtype(dbu)
                lo_y = math.ceil((bb.bottom + 0.0015) / STEP - 1e-6)
                hi_y = math.floor((bb.top - 0.0015) / STEP + 1e-6)
                lo_x = math.ceil((bb.left + 0.0015) / STEP - 1e-6)
                hi_x = math.floor((bb.right - 0.0015) / STEP + 1e-6)
                for gy in range(max(0, lo_y), min(ny, hi_y + 1)):
                    for gx in range(max(0, lo_x), min(nx, hi_x + 1)):
                        blocked[gy * nx + gx] = 1
            maps.append(blocked)
        out.append(maps[0])
        via_out.append(maps[1])
    _bar_the_supply_lane(out, via_out, nx, ny, net)
    return out, via_out


#: The widest half-extent a route puts down on met4, measured rather than
#: assumed: a via pad comes out 0.490 um across, so this is what keeps a
#: track's own metal out of the lane where `WIRE / 2` would not.
LANE_MARGIN = 0.245


def _bar_the_supply_lane(out, via_out, nx, ny, net=None):
    """Make the platform's met4 supply lane an obstacle, on every map.

    The platform paints two met4 stripes through the strip at
    `stripe_lanes.STRIPE_X`, and met4 drawn there merges with a stripe into
    ONE LEGAL POLYGON -- a short to a supply that breaks no width or spacing
    rule, so all five decks call it clean. `tests/test_stripe_lane.py`
    exists for that reason, and this has to be an obstacle rather than
    something checked afterwards: by the time a gate sees it the tile is
    drawn.

    Every route before this one missed the lane by luck. Nothing in this
    file mentioned a stripe, and the first net ever sent to an analog pad
    ran 90 um straight up the middle of it.

    **It lives in `rasterise` because the search does not use the map the
    caller holds.** Applied once to the grid `rasterise` returns at the top
    of `main`, the ban measured as doing nothing at all: every net rebuilds
    its own maps here with its own MiM waiver, so a ban written anywhere
    else is overwritten before a single net is searched. The route came out
    byte-identical, which is the tell -- a keep-out that changes no path is
    a keep-out that was not consulted.

    Only met4, because only met4 is painted. `stripe_lanes` cut the DAC's
    met4 lanes and carried them underneath on met3 and below, and that
    crossing stays open. Vias are barred too: a via3's met4 pad lands in the
    lane however the wire approaches it.
    """
    lo = stripe_lanes.STRIPE_X[0] - LANE_MARGIN
    hi = stripe_lanes.STRIPE_X[-1] + stripe_lanes.STRIPE_WIDTH + LANE_MARGIN
    al = LAYER_INDEX["met4"]
    for ax in range(max(0, int(math.floor(lo / STEP))), min(nx, int(math.ceil(hi / STEP)) + 1)):
        for ay in range(ny):
            out[al][ay * nx + ax] = 1
            via_out[al][ay * nx + ax] = 1
    _free_a_supply_its_own_stripe(out, via_out, nx, ny, net)


def _stripe_windows() -> dict:
    """Where each supply may land on its own stripe, keyed by analog net.

    One call site for the rectangle, used three times over: the terminal the
    router is given, the cells the lane ban gives back, and the shapes a
    route may stand on. The three disagreeing is exactly how a net gets a
    terminal it is not allowed to reach.
    """
    _width, strip_top = template.analog_strip()
    _die_w, die_h = template.die_area()
    return power_stripes.landing(die_h, strip_top)


def _stripe_shapes():
    """What a route may land on at a stripe: its landing window.

    THE RECTANGLE AND NOT THE POINT, for the reason `pad_shapes` records --
    `terminals()` turns a port's shapes into grid cells and a point produces
    none, so a port without shapes fails with "no free metal near a port".
    """
    windows = _stripe_windows()

    def shapes(port):
        found = windows.get(port.terminal)
        return {} if found is None else {power_stripes.LAYER: [found]}

    return shapes


def _free_a_supply_its_own_stripe(out, via_out, nx, ny, net):
    """Give `vdd` and `vss` back the one stripe each is supposed to reach.

    **The ban above, applied to a supply, seals that supply away from its own
    pin.** It exists so a signal cannot merge with a stripe, and a supply
    merging with its own stripe is the connection the tile is for -- so
    without this the two nets that must land in the lane are the two that
    cannot. Which is the same mistake, in the same file, as DD-13 applied to
    the top plate: a rule protecting a net from everything else, turned on
    the net it protects.

    The waiver is that net's own landing window and nothing wider. Freeing
    the whole lane would let `vdd` run metal4 up it alongside `VGND`'s
    stripe, where a short is one spacing violation away and reads clean; and
    freeing the window above the analog strip would let a via3 land on the
    part of the stripe that crosses the hardened macro. `power_stripes.
    landing` is the rectangle and is the same one the port is built from, so
    the terminal a route is given and the cells it is allowed to use cannot
    disagree.
    """
    if net is None:
        return
    window = _stripe_windows().get(net)
    if window is None:
        return
    x0, y0, x1, y1 = window
    al = LAYER_INDEX[power_stripes.LAYER]
    for ax in range(max(0, int(math.ceil(x0 / STEP))), min(nx, int(math.floor(x1 / STEP)))):
        for ay in range(max(0, int(math.ceil(y0 / STEP))), min(ny, int(math.floor(y1 / STEP)))):
            out[al][ay * nx + ax] = 0
            via_out[al][ay * nx + ax] = 0


def _terminal_runs(paths, px, py, layers, reach=6.0):
    """Each path end near this port, with the straight run it finishes on.

    Yields `(cells, layer, across)`, where `across` is the index of the
    TRANSVERSE axis -- 0 when the run travels in y and its x must move, 1
    when the reverse. The caller redraws those cells at the port's own
    coordinate on that axis.

    Walks back while the transverse index holds and the layer does not
    change, so a run stops at the first corner and at a via. That is what
    makes moving it safe without a collision search of its own: **a corner
    absorbs the offset by changing its LENGTH rather than its width**, and a
    via's pad is 0.490 um against a 0.300 um wire, so it swallows the shift.
    The move itself is bounded by half a track, 0.140 um.

    Two guards, because this draws metal somewhere the search did not put
    it. The end must be within `reach` of the port along the travel axis,
    so a path that merely happens to end on this layer is not dragged; and
    it must already be within one STEP across, so what moves is a run that
    was aiming at this port and missed by the grid, never one aimed
    elsewhere.
    """
    for path in paths:
        if len(path) < 2:
            continue
        for end in (0, -1):
            cell = path[end]
            if cell[2] not in layers:
                continue
            nxt = path[1] if end == 0 else path[-2]
            if nxt[2] != cell[2]:
                continue
            if nxt[0] == cell[0] and nxt[1] != cell[1]:
                across, want, have = 0, px, cell[0] * STEP
                along = abs(cell[1] * STEP - py)
            elif nxt[1] == cell[1] and nxt[0] != cell[0]:
                across, want, have = 1, py, cell[1] * STEP
                along = abs(cell[0] * STEP - px)
            else:
                continue
            if along > reach or abs(want - have) > STEP or abs(want - have) < 1e-9:
                continue
            order = path if end == -1 else list(reversed(path))
            run = []
            for step in reversed(order):
                # Stops at the first CORNER and not at the first via. A via
                # sits on one cell, so it passes the transverse test, and
                # carrying the run through it is what keeps the cut centred
                # in the wire: move the metal and leave the via where the
                # grid put it and the via is off the centreline by the whole
                # shift, which is what a reader sees first.
                if step[across] != cell[across]:
                    break
                run.append((step[0], step[1], step[2]))
            if len(run) > 1:
                yield tuple(run), across


def search(
    blocked,
    nx,
    ny,
    starts,
    goals,
    banned,
    price=None,
    via_blocked=None,
    allow=None,
    taken=None,
):
    """Cheapest (x, y, layer) path, charging VIA_COST for a layer change.

    `price` is the negotiated congestion cost per cell, two lists of floats
    indexed as the obstacle map is. A cell another net is sitting on is not
    forbidden -- it is expensive, and gets more expensive each round that two
    nets both want it. That is what lets a net which routed first be pushed
    aside by one that has no other way through, which a first-come-first-
    served router cannot do however good its ordering.

    `taken` turns that off: supplied, every cell inside another net's
    keep-away halo is REFUSED rather than priced. Negotiation needs the soft
    form to escape a bad start, and a legal result needs the hard one, so the
    caller runs soft rounds first and hard rounds last. Priced-only is why
    this router drew shorts: a toll can always be paid, and whatever the last
    round produced was emitted.
    """
    allow = allow or frozenset()
    goalset = {(g[0], g[1], g[2]) if len(g) > 2 else (g[0], g[1], None) for g in goals}
    goal_any = {(g[0], g[1]) for g in goalset if g[2] is None}
    goal_on = {(g[0], g[1], g[2]) for g in goalset if g[2] is not None}
    # Distance to the goals' BOUNDING BOX, which is O(1) and still a lower
    # bound on the distance to any goal, so the heuristic stays admissible
    # and the paths stay optimal.
    #
    # The first version took `min` over every target, which is correct and
    # unusable: since a port offers its whole metal as a goal, a goal set
    # here reaches 59,696 cells, so every heap push cost sixty thousand
    # operations and the A* ran SLOWER than the Dijkstra it replaced. An
    # admissible heuristic that is expensive to evaluate is not a speedup --
    # the bound has to be cheaper than the search it saves.
    _gxs = [g[0] for g in goalset]
    _gys = [g[1] for g in goalset]
    _bx0, _bx1 = (min(_gxs), max(_gxs)) if _gxs else (0, 0)
    _by0, _by1 = (min(_gys), max(_gys)) if _gys else (0, 0)
    _have = bool(_gxs)

    def hcost(cell):
        if not _have:
            return 0
        x, y = cell[0], cell[1]
        dx = _bx0 - x if x < _bx0 else (x - _bx1 if x > _bx1 else 0)
        dy = _by0 - y if y < _by0 else (y - _by1 if y > _by1 else 0)
        return dx + dy

    dist = {}
    heap = []
    for cell in starts:
        layers = (cell[2],) if len(cell) > 2 else range(len(LAYERS))
        for layer in layers:
            key = (cell[0], cell[1], layer)
            # `allow` HERE TOO, which is where it was missing.
            #
            # The seeding tested `blocked` alone. That was harmless while
            # `terminals()` punched the port's cells out of the shared map --
            # and the moment that hole-punching was removed (it was leaking
            # every port to every later net, and caused the fourteen-net
            # short) a port's own metal became an obstacle TO ITS OWN NET.
            # b0..b9 kept 1 or 2 of their 16 to 26 start cells, and every one
            # of b0..b8 then reported "no path to input_switches" -- at the
            # 0.5 um grid and, identically, at 0.25, which is how it was
            # mistaken for a pitch problem.
            if key in allow or not blocked[layer][cell[1] * nx + cell[0]]:
                dist[key] = 0
                heapq.heappush(heap, (hcost(key), 0, key, None))
    prev = {}
    # A goal carries its LAYER, and a path that arrives on another layer has
    # not arrived.
    #
    # This dropped the layer -- `{(g[0], g[1]) for g in goals}` -- so a route
    # ending anywhere above or below a port counted as reaching it. Measured
    # consequence: all eleven of the array's bit ports are met3 with the
    # route's met4 sitting directly over them and **no cut between**, zero
    # overlap and zero connection, while the router reported every net drawn.
    # 0 of 16 nets were whole.
    #
    # The repair is not to drop a via stack on each port, which was the first
    # instinct and would be worse: the eleven cap ports all sit at x 198.99
    # and their met4 corridors merge, so adding cuts shorts the array's bits
    # to each other. Requiring the path to END on the port's metal is the
    # same requirement stated where it can be satisfied -- the search then
    # pays VIA_COST to get down to met3 and lands on the pad, which is what
    # a connection is.
    # (`goalset`, `goal_any`, `goal_on` are built at the top of this
    # function, because the A* heuristic below needs them before the heap is
    # seeded.)

    # A*, and the heuristic is ADMISSIBLE so the paths do not change.
    #
    # This was Dijkstra -- the heap was keyed on `d` alone -- which expands
    # every cell cheaper than the answer in every direction. The cheapest
    # possible step here costs 1, so Manhattan distance to the nearest goal
    # can never overestimate what remains, and an A* on it returns the same
    # optimal path while expanding a small fraction of the grid. That is what
    # pays for a finer grid: an access measurement puts 7 of 19 nets
    # connectable at 0.5 um against 18 of 19 at 0.25, which is four times the
    # cells and would be unaffordable under Dijkstra.
    #
    # Ties are broken on `d` so the heap never compares two cell tuples, and
    # a cell with no goal (an empty goal set is caught above) falls back to
    # zero, which is admissible by definition.

    while heap:
        _f, d, key, parent = heapq.heappop(heap)
        if key in prev:
            continue
        prev[key] = parent
        gx, gy, layer = key
        if (gx, gy) in goal_any or (gx, gy, layer) in goal_on:
            out = []
            while key is not None:
                out.append(key)
                key = prev[key]
            return out[::-1]
        dx, dy = LAYERS[layer][2]
        moves = [
            ((gx + dx, gy + dy, layer), 1),
            ((gx - dx, gy - dy, layer), 1),
            # the non-preferred direction is allowed but charged
            ((gx + dy, gy + dx, layer), 3),
            ((gx - dy, gy - dx, layer), 3),
            *[((gx, gy, layer + d), VIA_COST) for d in (-1, 1) if 0 <= layer + d < len(LAYERS)],
        ]
        for nxt, cost in moves:
            ax, ay, al = nxt
            if not (0 <= ax < nx and 0 <= ay < ny) or nxt in prev:
                continue
            if (ax, ay) in banned:
                continue
            # `allow` is THIS NET'S OWN port metal, passable for this search
            # and for no other.
            #
            # It used to be a hole punched straight into `blocked`, which is
            # shared and was never restored -- so every port freed by every
            # net stayed free for every net routed after it. At nine cells a
            # port that was survivable; once a port freed its whole extent
            # (up to 59,696 cells) the map was riddled, and routes drove
            # through other nets' port metal. That is the fourteen-net short:
            # the access fix and the short were one change.
            if blocked[al][ay * nx + ax] and nxt not in allow:
                continue
            # `taken` is every cell inside ANOTHER net's keep-away halo, and
            # when it is supplied it is a wall rather than a price. The net
            # being routed has been ripped up first, so what is left in it
            # belongs to somebody else. This is what makes a short
            # impossible rather than expensive.
            if taken is not None and taken[al][ay * nx + ax] and nxt not in allow:
                continue
            if al != layer:
                if blocked[layer][ay * nx + ax] and (ax, ay, layer) not in allow:
                    continue  # a via needs both of its own layers clear
                # and it needs the PAD's clearance on both, not the wire's
                if (
                    via_blocked is not None
                    and nxt not in allow
                    and (ax, ay, layer) not in allow
                    and (via_blocked[al][ay * nx + ax] or via_blocked[layer][ay * nx + ax])
                ):
                    continue
            step = cost + (price[al][ay * nx + ax] if price else 0.0)
            if dist.get(nxt, 1e30) > d + step:
                dist[nxt] = d + step
                heapq.heappush(heap, (d + step + hcost(nxt), d + step, nxt, key))
    if os.environ.get("ROUTE_FLOOD"):
        # Ask ONE seeded cell why each of its neighbours was refused. A
        # search that expands exactly its seed count has been refused at
        # every step, and the aggregate cannot say by which test.
        # Tally the BOUNDARY: every refusal at a cell that has a neighbour
        # outside the expanded set. The interior tells you nothing -- its
        # neighbours are seeds, already at distance zero.
        tally: dict[str, int] = {}
        for k in prev:
            gx, gy, layer = k
            dxl, dyl = LAYERS[layer][2]
            for (ax, ay, al), tag in (
                ((gx + dxl, gy + dyl, layer), "same"),
                ((gx - dxl, gy - dyl, layer), "same"),
                ((gx + dyl, gy + dxl, layer), "same"),
                ((gx - dyl, gy - dxl, layer), "same"),
                *[((gx, gy, layer + dd), "via") for dd in (-1, 1) if 0 <= layer + dd < len(LAYERS)],
            ):
                if (ax, ay, al) in prev or not (0 <= ax < nx and 0 <= ay < ny):
                    continue
                if blocked[al][ay * nx + ax]:
                    key = f"{tag}:blocked"
                elif al != layer and blocked[layer][ay * nx + ax]:
                    key = "via:ownlayer"
                elif (
                    al != layer
                    and via_blocked is not None
                    and (via_blocked[al][ay * nx + ax] or via_blocked[layer][ay * nx + ax])
                ):
                    key = "via:pad"
                elif taken is not None and taken[al][ay * nx + ax]:
                    key = f"{tag}:taken"
                else:
                    key = f"{tag}:FREE-NOT-PUSHED"
                tally[key] = tally.get(key, 0) + 1
        print(f"    boundary refusals: {dict(sorted(tally.items()))}", flush=True)
        probe = sorted(k for k in prev)[len(prev) // 2] if prev else None
        if probe is not None:
            gx, gy, layer = probe
            dxl, dyl = LAYERS[layer][2]
            cand = [
                ((gx + dxl, gy + dyl, layer), "fwd"),
                ((gx - dxl, gy - dyl, layer), "back"),
                ((gx + dyl, gy + dxl, layer), "perp+"),
                ((gx - dyl, gy - dxl, layer), "perp-"),
                *[
                    ((gx, gy, layer + dd), f"via{layer + dd}")
                    for dd in (-1, 1)
                    if 0 <= layer + dd < len(LAYERS)
                ],
            ]
            bits = []
            for (ax, ay, al), tag in cand:
                if not (0 <= ax < nx and 0 <= ay < ny):
                    bits.append(f"{tag}=edge")
                elif blocked[al][ay * nx + ax]:
                    bits.append(f"{tag}=BLOCKED")
                elif al != layer and blocked[layer][ay * nx + ax]:
                    bits.append(f"{tag}=viaown")
                elif (
                    al != layer
                    and via_blocked is not None
                    and (via_blocked[al][ay * nx + ax] or via_blocked[layer][ay * nx + ax])
                ):
                    bits.append(f"{tag}=viapad")
                elif taken is not None and taken[al][ay * nx + ax]:
                    bits.append(f"{tag}=taken")
                else:
                    bits.append(f"{tag}=FREE")
            print(f"    probe {probe}: " + " ".join(bits), flush=True)
        xs = [k[0] for k in prev] or [0]
        ys = [k[1] for k in prev] or [0]
        print(
            f"    search expanded {len(prev)} cells,"
            f" x {min(xs) * STEP:.1f}..{max(xs) * STEP:.1f}"
            f" y {min(ys) * STEP:.1f}..{max(ys) * STEP:.1f}"
            f" layers {sorted({k[2] for k in prev})}"
            f" | goal_on {len(goal_on)} goal_any {len(goal_any)}"
            f" | overlap {len([k for k in prev if k in goal_on])}",
            flush=True,
        )
    return None


ALL_PORTS: list = []


def _corridor_fouls(port, face, al, px, py, edge) -> bool:
    """Does this port's corridor crowd another net's port on this layer?

    The corridor runs straight from `(px, py)` to `edge`. Another net's
    port is crowded if the corridor's perpendicular offset from it is
    under the pad-to-pad separation and the corridor's span reaches it.
    """
    need = 2 * PAD_HALF + sky130.METAL3_SPACING
    tx, ty = edge
    for other in ALL_PORTS:
        if other.net == port.net or other.block != port.block:
            continue
        if LAYER_INDEX.get(other.layer) != al:
            continue
        if face in ("left", "right"):
            if abs(other.y - py) >= need:
                continue
            lo, hi = sorted((px, tx))
            if lo - need <= other.x <= hi + need:
                return True
        else:
            if abs(other.x - px) >= need:
                continue
            lo, hi = sorted((py, ty))
            if lo - need <= other.y <= hi + need:
                return True
    return False


def self_check(path, jobs):
    """Which nets the EMITTED GEOMETRY fails to connect.

    Reads the file that is about to become the output and asks, of the
    shapes, the question everything else here asks of the paths: do this
    net's ports land in one conductor? Every open this router has produced
    lived in the gap between those two questions and was found twenty
    minutes later by LVS -- a met2 corridor over a met3 port, a via stack
    never emitted, a corridor drawn from a point it had not been certified
    at. A path existed, geometry was written, the metal did not touch, and
    the run printed "nets drawn".

    **The extraction is `route-connected.conductors`, not a second copy of
    it.** The first version of this function was its own union-find over its
    own merged layers -- a reimplementation of a routine that already exists
    here and is covered by tests, with the UNVALIDATED copy serving as the
    gate. That is this project's catalogued defect wearing a new hat, so the
    validated one is imported instead and this function is only the probing.

    It cannot see shorts, which need the netlist to say which pieces ought to
    be apart. The hard rounds are what make those impossible by construction
    and `make tile-lvs` is what proves it.
    """
    spec = importlib.util.spec_from_file_location(
        "route_connected", ROOT / "scripts/route-connected.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    layout, joined = mod.conductors(path)
    dbu = layout.dbu

    bad = []
    for name, ports in jobs:
        shared, lost, first = None, [], True
        for prt in ports:
            ox, oy = PLACE[prt.block]
            x, y = prt.x + ox, prt.y + oy
            probe = db.Region(db.DBox(x - 0.2, y - 0.2, x + 0.2, y + 0.2).to_itype(dbu))
            # on the port's OWN layer: a conductor is kept metal by metal, so
            # metal merely passing overhead is no longer a hit at all. That
            # is what the note below was working around rather than fixing --
            # the `vss` conductor it describes was being picked up because
            # the probe was flat, not because the box was wide.
            li = mod.LAYER_INDEX[prt.layer]
            hit = {
                k
                for k, by_layer in enumerate(joined)
                if li in by_layer and not by_layer[li].interacting(probe).is_empty()
            }
            if not hit:
                lost.append(f"{prt.block}.{prt.terminal}")
            # A NET IS CONNECTED IF ITS PORTS SHARE A CONDUCTOR -- the
            # INTERSECTION of what they touch, never the union.
            #
            # The probe is a 0.4 um box on the port's point, so it grazes
            # whatever else is within 0.2 um of it, and it is the UNION of
            # those that this counted. At an array port the neighbour is
            # `vss`, one conductor spanning the whole strip
            # (0.0,0.1)..(334.5,153.5), so every bottom-plate net picked up
            # a second "piece" by being correctly routed next to a guard
            # ring. Measured on the forced artifact: 35 nets reported in 2
            # to 4 pieces, 34 of them with a conductor common to every
            # port, i.e. connected. The union counted the probe's radius;
            # the intersection counts the net.
            #
            # It does not weaken the gate. A net really in two pieces has
            # each port on its own conductor and no conductor in common, so
            # the intersection is empty and it still fails -- which is how
            # `dac_b[8]`, the one net that genuinely never routed, was the
            # single survivor of the 35.
            shared = hit if first else (shared & hit)
            first = False
        if lost:
            bad.append(f"{name}: no conductor at {', '.join(lost)}")
        elif not shared:
            bad.append(f"{name}: ports share no conductor")
    return bad


def main():
    layout = db.Layout()
    layout.read(str(ROOT / "build/tile/sar_tile_draft.gds"))
    dbu = layout.dbu
    nx, ny = int((W - EDGE) / STEP), int((H - EDGE) / STEP)
    blocked, via_blocked = rasterise(layout, nx, ny)

    for i, (_, _, _) in enumerate(LAYERS):
        free = nx * ny - sum(blocked[i])
        name = {v: k for k, v in LAYER_INDEX.items()}.get(i, f"layer{i}")
        print(f"  {name}: {100 * free / (nx * ny):.1f}% free")

    by_net = {}
    for block in floorplan.drawn():
        if block.name not in PLACE:
            continue
        p = ROOT / "build/layout" / f"{floorplan.gds_stem(block)}.gds"
        if not p.exists():
            continue
        # `crossing_nets` keys its wiring by the netlist's name for the
        # block, which for the comparator is `strongarm`; the ledger and the
        # placement call it `comparator`. Ports are relabelled to the
        # placement's name so one table does the offsets.
        for port in crossing_nets.ports(floorplan.gds_stem(block), p):
            by_net.setdefault(port.net, []).append(
                port.__class__(**{**port.__dict__, "block": block.name})
                if port.block != block.name
                else port
            )

    # The macro's pins, read rather than extracted -- see `macro_ports`.
    if MACRO_GDS is not None:
        for port in crossing_nets.macro_ports(MACRO_GDS):
            by_net.setdefault(port.net, []).append(port)
        # And its power straps, which are a closed island otherwise: the
        # macro was hardened standalone, so nothing ties its grid to the
        # tile's supplies. See `macro_supply_ports`.
        for port in crossing_nets.macro_supply_ports(MACRO_GDS):
            by_net.setdefault(port.net, []).append(port)

    # The tile's own analog pads, read from the vendored DEF. Without these
    # `vin` has one endpoint and is skipped, which is why the routed tile
    # carried no `vin` net at all while reporting 47 of 47 drawn.
    for port in crossing_nets.pad_ports():
        by_net.setdefault(port.net, []).append(port)

    # The tile's own supply stripes. `vdd` and `vss` were already routed and
    # already read whole, so these are a THIRD terminal on a net that had
    # two -- which is the point: whole among the analog blocks and connected
    # to nothing outside them is what the tile measured before this.
    #
    # Why the router and not a drawn spur: the nearest metal4 on those nets
    # sits 41.725 um and 62.935 um east of where it has to get to, behind 56
    # metal4 routes that all stop dead at the lane's edge. Drawing that by
    # hand is a collision search, which is what the router already is -- and
    # DD-20 exists because three hand-drawn repairs shorted ten bit lines to
    # a trunk while reading COUNT 0 on five decks.
    for net, window in sorted(_stripe_windows().items()):
        x0, y0, x1, y1 = window
        by_net.setdefault(net, []).append(
            crossing_nets.Port(
                block=power_stripes.STRIPES,
                terminal=net,
                net=net,
                layer=power_stripes.LAYER,
                x=(x0 + x1) / 2,
                y=(y0 + y1) / 2,
                size=(x1 - x0, y1 - y0),
                to_face={},
                escapes={},
            )
        )

    # One extraction per block, reused for every port in it. `net_shapes`
    # runs KLayout's netlist extractor, which is seconds a block, so doing
    # it per port would be minutes of the run.
    shaped = {}
    for block in floorplan.drawn():
        if block.name not in PLACE:
            continue
        gds = ROOT / "build/layout" / f"{floorplan.gds_stem(block)}.gds"
        if gds.exists():
            shaped[block.name] = crossing_nets.net_shapes(floorplan.gds_stem(block), gds)

    if MACRO_GDS is not None:
        shaped[crossing_nets.MACRO] = crossing_nets.macro_shapes(MACRO_GDS)
    shaped[crossing_nets.PADS] = crossing_nets.pad_shapes()
    shaped[power_stripes.STRIPES] = _stripe_shapes()

    def SHAPES(port):
        fn = shaped.get(port.block)
        return fn(port) if fn else {}

    # Every port, so a corridor can be tested against its neighbours. A
    # module-level list because `_corridor_fouls` is called from inside the
    # terminal walk, which has no other way to see the rest of the block.
    global ALL_PORTS
    ALL_PORTS = [q for ps in by_net.values() for q in ps]

    routes = layout.create_cell("inter_block_routes")
    lay = [layout.layer(*spec) for spec, _, _ in LAYERS]
    #: A port's own layer is not always one this router runs on. Fourteen of
    #: the array's bottom plates come out on met2 and two of the
    #: comparator's on met3, so a met3/met4 landing pad over a met2 pad is
    #: two layers of nothing -- which is what the +12 on the merged
    #: conductor count was saying.

    escape_at: dict[tuple, tuple] = {}

    #: Cells where a route may not LAND, because the port metal there is
    #: itself inside the MiM keep-away. Landing is the one operation that
    #: joins route metal to block metal, so it is the one the merging
    #: mechanism travels through. met3 only: the keep-away is `capm.11`'s,
    #: which is a metal3 rule, and the plates' own layer.
    keepout_cells: set = set()
    # NOT `layout.top_cell()`: the routes cell is a top cell too until it is
    # instanced, so that call raises on a layout with more than one.
    _top = next(c for c in layout.top_cells() if c.cell_index() != routes.cell_index())
    _plates = db.Region(_top.begin_shapes_rec(layout.layer(*sky130.MIM_GDS_PLATE))).merged()
    if not _plates.is_empty():
        _al = LAYER_INDEX["met3"]
        for _p in _plates.sized(int(sky130.MIM_METAL_SPACING / layout.dbu)).merged().each():
            _b = _p.bbox()
            for _gx in range(
                max(0, int(_b.left * layout.dbu / STEP)),
                min(nx - 1, int(_b.right * layout.dbu / STEP)) + 1,
            ):
                for _gy in range(
                    max(0, int(_b.bottom * layout.dbu / STEP)),
                    min(ny - 1, int(_b.top * layout.dbu / STEP)) + 1,
                ):
                    keepout_cells.add((_gx, _gy, _al))

    def terminals(port):
        """The port's own cells, freed so the route can land ON the pad.

        Returning the nearest *free* cell instead was the first version, and
        it connected nothing: a port sits under its own metal, which is an
        obstacle, so every route started in the gap beside the pad. The tell
        was that the merged conductor count went *up* by 39 -- wire that
        bridges two polygons reduces the count, wire that floats adds to it.

        So the patch is the port's own footprint, unblocked on both layers,
        which is sound because that metal belongs to this net.
        """
        ox, oy = PLACE[port.block]
        px, py = port.x + ox, port.y + oy
        gx, gy = int(px / STEP), int(py / STEP)
        cells = []
        # The port's OWN metal, not a patch at its label.
        #
        # A port is a shape. Measured over all 74 here, the median spans 10
        # grid cells and the largest 59,696, while this used to offer nine
        # wherever the label happened to sit: `dac_switches.b9` is a 172 um
        # met4 bar and `vref` 276 um of met2, and a route may legally join
        # either anywhere along its length. Landing only at the label makes
        # nets fail for want of access that exists microns away, and makes
        # the ones that succeed detour to an arbitrary point rather than the
        # nearest one. `crossing_nets` measures the extent (`Port.reach`);
        # the 3x3 patch stays as the floor for a port whose metal is smaller
        # than a cell.
        spots = set()
        for rx0, ry0, rx1, ry1 in getattr(port, "reach", ()) or ():
            for ax in range(int((rx0 + ox) / STEP), int((rx1 + ox) / STEP) + 1):
                for ay in range(int((ry0 + oy) / STEP), int((ry1 + oy) / STEP) + 1):
                    spots.add((ax, ay))
        for dx in range(-1, 2):
            for dy in range(-1, 2):
                spots.add((gx + dx, gy + dy))
        # THE LABEL PATCH IS DROPPED once whole-net landing is in: a 3x3
        # of cells around the label is not metal, so it offers the search
        # places to stand that the block never drew. Measured over the
        # placed blocks, 2461 of 6174 such cells put no wire on the port's
        # own conductor at all and 1256 broke spacing to another net's --
        # so it was manufacturing both of this router's failure modes.
        for ax, ay in ():
            if True:
                if 0 <= ax < nx and 0 <= ay < ny:
                    # Every routing layer, not `[0]` and `[1]`. Those two
                    # indices meant "both layers" when there were two; with
                    # four they mean met1 and met2, so a port whose escape
                    # is on met3 or met4 -- which is most of them -- stayed
                    # walled in by its own block while this read as freeing
                    # it. A constant that silently changes meaning when the
                    # thing it indexes grows.
                    # NOT `blocked[al][...] = 0`: see `allow` in search().
                    # Carries the PORT'S OWN layer. A route that ends over
                    # the pad on another layer does not touch it, which is
                    # how eleven met3 ports came to have met4 above them and
                    # nothing joining the two.
                    own = LAYER_INDEX.get(port.layer)
                    cells.append((ax, ay) if own is None else (ax, ay, own))

        # A patch at the port is not enough, and the array proves it: its
        # `top` port sits **4.5 um inside the block's own metal**, so freeing
        # a half-micrometre around it gives the search a place to start and
        # nowhere to step, and the net reports "no path" through a tile whose
        # channels are empty. The band above the comparator, 27 x 27 um, is
        # 0.0% occupied on both layers and `top` still could not be routed.
        #
        # Which face a minimum-width wire can actually leave on is not a
        # thing to guess: `crossing_nets` measures it per port and per layer
        # against every other shape in the block, and that is `escapes`. So
        # the corridor from the port to each escaping face is freed, on the
        # layers that port escapes on -- the block's own measurement of where
        # its metal lets a wire out, rather than this router's rasterisation
        # of it, which grows every shape by a keep-away and closes the gaps
        # the block was drawn to leave.
        # LAND ON THE WHOLE CONDUCTOR, not on the label's rectangle.
        #
        # A port is whatever metal the block drew for that net, on every
        # layer it reaches. Offering only the label's own rectangle (or a
        # patch around the label) throws the rest away: measured over the
        # placed blocks, 3 of 19 nets are reachable that way against 19 of
        # 19 from the whole conductor. `crossing_nets.net_shapes` extracts
        # it with the connectivity the LVS gate uses, so what a route may
        # land on is what the block actually joins.
        for lname, rects in SHAPES(port).items():
            if lname not in LAYER_INDEX:
                continue
            for rx0, ry0, rx1, ry1 in rects:
                x_lo = max(0, math.ceil((rx0 + ox) / STEP - 1e-6))
                x_hi = min(nx - 1, math.floor((rx1 + ox) / STEP + 1e-6))
                y_lo = max(0, math.ceil((ry0 + oy) / STEP - 1e-6))
                y_hi = min(ny - 1, math.floor((ry1 + oy) / STEP + 1e-6))
                for ax in range(x_lo, x_hi + 1):
                    for ay in range(y_lo, y_hi + 1):
                        # DO NOT LAND ON PORT METAL THAT IS ITSELF INSIDE
                        # THE MiM KEEP-AWAY.
                        #
                        # A route is not only where it runs, it is what it
                        # JOINS: landing here unions the route's metal with
                        # the block's into one polygon, and that polygon
                        # inherits the block's proximity to a plate while
                        # changing what it is connected to. `capm.11` is
                        # spacing to UNRELATED metal3, so connectivity is
                        # half the rule and the route need never approach a
                        # plate itself. Three clearance-side fixes could not
                        # reach this, because a waiver, a clearance and a
                        # keep-away all govern where a route may STAND.
                        #
                        # The port keeps every other cell of its conductor,
                        # which is usually most of it -- the whole-conductor
                        # landing above is what makes that affordable.
                        if (ax, ay, LAYER_INDEX[lname]) in keepout_cells:
                            continue
                        cells.append((ax, ay, LAYER_INDEX[lname]))
        ledger = next((b for b in floorplan.drawn() if b.name == port.block), None)
        if ledger is None:
            return cells
        bw, bh = ledger.drawn
        edges = {
            "left": (ox, py),
            "right": (ox + bw, py),
            "bottom": (px, oy),
            "top": (px, oy + bh),
        }
        # Only the cell AT the face is offered to the search, not the whole
        # corridor. Freeing the corridor let a path start anywhere along it,
        # and the leg from there back to the port then had to be drawn
        # blind -- 343 DRC violations, because `escapes` certifies the run
        # from the port to the face and says nothing about any other line.
        # Starting the route at the face makes the drawn corridor exactly
        # the geometry the block measured, and leaves everything beyond it
        # to the obstacle map.
        # NO ESCAPE CORRIDORS.
        #
        # They existed because a port sat inside its own block's metal,
        # which the shared obstacle map made a wall -- so a route had to be
        # handed a pre-drawn run out to a block face. With per-net maps and
        # whole-net landing the search reaches the conductor directly, and
        # the corridors are not merely unnecessary: measured, REMOVING them
        # improved the result, because each was up to 129 um of wire drawn
        # blind, outside the search and (until today) outside occupancy.
        # Hours went into bridging them, pricing them and ordering their
        # faces; the fix was to delete the thing they worked around.
        for face, layers in {}.items():
            als = [LAYER_INDEX[nm] for nm in layers if nm in LAYER_INDEX]
            if not als or face not in edges:
                continue
            tx, ty = edges[face]
            ax, ay = int(tx / STEP), int(ty / STEP)
            # REFUSED, not clamped.
            #
            # These two lines used to slide an off-grid face cell to the
            # nearest legal one, which moves a port's escape somewhere the
            # port is not and reports nothing -- 27 face cells were being
            # relocated that way, and silent relocation is exactly how a net
            # comes to be "drawn" and not connected. The grid stops at
            # `W - EDGE` = 333.0 while the input switches' right face is at
            # 334.88, so the clamp was load-bearing and wrong.
            if not (0 <= ax < nx and 0 <= ay < ny):
                continue
            for al in als:
                # REFUSE A FACE WHOSE CORRIDOR RUNS DOWN ANOTHER NET'S NECK.
                #
                # `escapes` certifies the run from the port to the face
                # against the BLOCK's own shapes, which is what it is for --
                # and it says nothing about another net's corridor, because
                # at the time it is measured no corridor exists. So three
                # ports of `top_switch` within 0.44 um of each other on met2
                # (`top` at x 1.500, `phi_top` at 1.720, `vcm` at 1.940) each
                # had a legal escape and the three together welded into one
                # conductor: `phi_top = top = vcm`, the short that has
                # outlived four fixes.
                #
                # The faces available are enough to separate them -- `top`
                # left, `vcm` right, `phi_top` up -- and nothing chose them
                # that way because each port was offered its faces alone.
                # A corridor is a straight run, so the test is just its
                # perpendicular distance to another net's port with the
                # spans overlapping.
                if _corridor_fouls(port, face, al, px, py, edges[face]):
                    continue
                cells.append((ax, ay, al))
                # Keyed by face as well, because this was overwritten once
                # per face in face order and the corridor was then drawn to
                # whichever face happened to be last -- not the face the
                # path actually used.
                escape_at[(port.block, port.terminal, al, face)] = (tx, ty, face, ax, ay)
        return cells

    # ---- negotiated congestion ------------------------------------------
    # A first-come-first-served router gives the channel to whichever net is
    # asked for first, and the nets that come later fail -- which is what was
    # happening: 19 of 19 nets have a path in isolation and only 12 of 16
    # survived together. Routing them all at once with overlap *allowed* and
    # then pricing the overlap is what lets an early net be pushed aside by a
    # later one that has nowhere else to go.
    jobs = []
    #: Route only these nets, comma separated. An instrument, not a knob:
    #: a refusal reported as "no path" cannot say whether a wall is other
    #: nets or the blocks themselves, and those have different fixes --
    #: ordering and pressure for the first, placement for the second. Routing
    #: one net on an otherwise empty tile separates them in one run, because
    #: whatever blocks it then is geometry by construction.
    only = {n for n in os.environ.get("ROUTE_ONLY", "").split(",") if n}
    dropped = []
    for name in ROUTED:
        if only and name not in only:
            continue
        ports = [p for p in by_net.get(name, []) if p.block in PLACE]
        if len(ports) >= 2:
            jobs.append((name, ports))
        else:
            dropped.append((name, len(ports)))
    # A net asked for and not attempted is reported. Silence here is how a
    # net comes to sit in the open column having never been tried.
    if dropped:
        print(f"  not attempted, fewer than two ports found: {dropped}")
    print(f"  {len(jobs)} nets to route ({len(SETTLED)} settled + {len(CROSSINGS)} crossings)")

    history = [[0.0] * (nx * ny) for _ in LAYERS]
    present = [[0] * (nx * ny) for _ in LAYERS]
    routed: dict[str, list] = {}
    reason: dict[str, str] = {}

    def corridors_of(name, paths):
        """The cells a net's escape corridors cover, as pseudo-paths.

        Derived the same way the writer derives them -- the escape whose
        face cell the path actually visited -- so what is priced and what
        is drawn cannot disagree. Deriving it twice from one rule is the
        point; the writer used to key its corridor by face alone and drew
        south from ports whose route went north.
        """
        mine = [q for q in by_net.get(name, []) if q.block in PLACE]
        if not mine:
            return []
        own = {(q.block, q.terminal): q for q in mine}
        visited = {(c[0], c[1], c[2]) for pth in paths for c in pth}
        out = []
        for (blk, term, kal, _face), v in escape_at.items():
            port = own.get((blk, term))
            if port is None:
                continue
            if (v[3], v[4], kal) not in visited:
                continue
            ox, oy = PLACE[port.block]
            px, py = port.x + ox, port.y + oy
            gx, gy = int(round(px / STEP)), int(round(py / STEP))
            ax, ay = v[3], v[4]
            run = []
            if ax == gx:
                lo, hi = sorted((gy, ay))
                run = [(gx, yy, kal) for yy in range(lo, hi + 1)]
            elif ay == gy:
                lo, hi = sorted((gx, ax))
                run = [(xx, gy, kal) for xx in range(lo, hi + 1)]
            else:
                lo, hi = sorted((gy, ay))
                run = [(gx, yy, kal) for yy in range(lo, hi + 1)]
                lo2, hi2 = sorted((gx, ax))
                run += [(xx, ay, kal) for xx in range(lo2, hi2 + 1)]
            run = [c for c in run if 0 <= c[0] < nx and 0 <= c[1] < ny]
            if run:
                out.append(run)
        return out

    def occupy(paths, delta):
        """Count the keep-away halo, not just the centreline.

        Counting only the cells a path sits on makes the negotiation see
        overlap and miss adjacency: two routes one grid step apart share no
        cell, so `present` never exceeds one and nothing is ever reported as
        contended, while they are drawn 0.5 um apart against a 0.6 um rule.
        `CONTEST` is that clearance in cells -- not `SELF_MARGIN`, which
        this docstring named for months while the code used `CONTEST` and
        nothing read `SELF_MARGIN` at all. Charging it here is what makes
        "too close" and "on top of" the same event to the price.
        """
        # Each cell is charged ONCE for this net, however many of the net's
        # own path cells put a halo on it.
        #
        # Without the set, consecutive cells of one path overlap -- at
        # CONTEST 2 the halo is 5x5 and two adjacent cells share 20 of
        # them -- so **a net contests itself**. Measured: one straight
        # 40-cell route, alone on the die, leaves 210 cells reading
        # `present > 1`, peaking at 5. Three consequences, all of which
        # were live:
        #
        #   * "cells contested" measured nothing. The run that prompted
        #     this printed 6397 climbing to 14127 across eight rounds with
        #     all 16 nets routed every round -- that is a count of how
        #     much wire exists, not of how much of it conflicts.
        #   * the convergence exit `if not shared` could never fire once
        #     anything was routed, so every run went the full eight rounds
        #     whether or not it had settled.
        #   * `history` is a permanent mark, so each round every net was
        #     charged for keeping its own previous path -- PathFinder's
        #     mechanism for breaking a deadlock, turned on a net that was
        #     in no deadlock.
        #
        # So the negotiation this router is built around has been reading
        # its own wire as congestion for as long as it has existed, which
        # is the likeliest reason four parameter changes all moved the
        # result by less than two violations.
        halo = set()
        for path in paths:
            for gx, gy, al in path:
                for i in range(-CONTEST, CONTEST + 1):
                    for j in range(-CONTEST, CONTEST + 1):
                        ax, ay = gx + i, gy + j
                        if 0 <= ax < nx and 0 <= ay < ny:
                            halo.add((al, ay * nx + ax))
        for al, idx in halo:
            present[al][idx] += delta
            # Keep `price` in step INCREMENTALLY.
            #
            # Rebuilding it per net is what the negotiation needs and costs
            # 4 * nx * ny floats a time -- 1.2 million here, 266 times a
            # run, and four times that again at the finer grid the access
            # measurement asks for. The price is affine in `present`, so a
            # cell whose occupancy moves by `delta` moves by
            # `delta * pressure` and nothing else does. O(halo) a net
            # instead of O(grid).
            if price_now:
                price_now[al][idx] += delta * pressure_now[0]

    #: `occupy` keeps these in step; `pressure_now` is a one-slot box so the
    #: round's pressure is visible to it without rebuilding anything.
    price_now: list = []
    pressure_now = [PRESSURE]

    def contends(paths):
        """Does this net's own metal share a cell with anyone else's?"""
        for path in paths:
            for gx, gy, al in path:
                if present[al][gy * nx + gx] > 1:
                    return True
        return False

    # ONE OBSTACLE MAP PER NET, each being every shape MINUS that net's own.
    #
    # This is the fix the whole night was circling. Spacing rules hold
    # between different nets, so a net's own metal is something to join and
    # never something to avoid -- and one shared map made every port a wall
    # to its own net, which the `allow` hole then unwalled for everyone at
    # once. Both of this router's failure modes came from that single
    # object: the opens, because a port could not be reached, and the
    # shorts, because the hole that reached it was shared.
    #
    # Ablation, measured: without per-net maps the same router gets 17 of 19
    # with a seven-net short; with them, 19 of 19 and none.
    #
    # The MiM keep-away is subtracted the same way -- a net's own met3 under
    # the plates is its own contact, not an intruder.
    # The plates themselves, grown by met3/met4 spacing, as grid cells --
    # PER BLOCK, because the exemption is per block and a single region
    # cannot express it.
    #
    # This was one region clipped to `ARRAY_BOX`, and the clip is what let
    # `force_en` cross the comparator. Two blocks carry `capm` and the clip
    # kept only the first: measured on the committed tile, `cap_array` has
    # 1173 plates over 4692.000 um2 and `strongarm` has DD-19's five over
    # 240.125 um2 at (282.095, 94.16)..(304.565, 108.86). So met4 over the
    # comparator's filter capacitors was barred by nothing at all, which is
    # the open finding: 1.178 um2 of a foreign net, clean on five decks, LVS
    # and every other term of `route-quality`, because metal over a plate
    # breaks no width or spacing rule.
    top_cell = [c for c in layout.top_cells() if c.name != "inter_block_routes"][0]
    plate_layer = layout.layer(*sky130.MIM_GDS_PLATE)
    plate_by_block: dict[str, set] = {}
    for inst in top_cell.each_inst():
        held = db.Region(inst.cell.begin_shapes_rec(plate_layer))
        if held.is_empty():
            continue
        cells = plate_by_block.setdefault(inst.cell.name, set())
        for poly in (
            held.transformed(inst.trans)
            .sized(int(sky130.METAL3_SPACING / dbu))
            .merged()
            .decompose_trapezoids_to_region()
            .each()
        ):
            bb = poly.bbox().to_dtype(dbu)
            for gx in range(math.ceil(bb.left / STEP), math.floor(bb.right / STEP) + 1):
                for gy in range(math.ceil(bb.bottom / STEP), math.floor(bb.top / STEP) + 1):
                    cells.add((gx, gy))
    if not plate_by_block:
        raise SystemExit("  no MiM plates found: the plate keep-out would bar nothing")
    #: Which blocks each net terminates in -- the grader's own exemption
    #: predicate (`route-quality.terminating_nets`), read from the one module
    #: that owns it rather than restated here.
    _nets = crossing_nets.crossing_nets()
    print(
        "  plate keep-out covers "
        + ", ".join(f"{b} ({len(c)} cells)" for b, c in sorted(plate_by_block.items()))
    )

    per_net = {}
    for name, ports in jobs:
        own_region = {layer: db.Region() for layer in LAYER_INDEX}
        own_cells: dict[str, list] = {}
        for port in ports:
            ox, oy = PLACE[port.block]
            for lname, rects in SHAPES(port).items():
                if lname not in own_region:
                    continue
                for r in rects:
                    own_region[lname].insert(
                        db.DBox(r[0] + ox, r[1] + oy, r[2] + ox, r[3] + oy).to_itype(dbu)
                    )
                    own_cells.setdefault(lname, []).append(
                        (
                            math.floor((r[0] + ox) / STEP),
                            math.floor((r[1] + oy) / STEP),
                            math.ceil((r[2] + ox) / STEP),
                            math.ceil((r[3] + oy) / STEP),
                        )
                    )
        maps = rasterise(layout, nx, ny, {k: v.merged() for k, v in own_region.items()}, net=name)
        # DD-13 keeps OTHER nets off the array. It cannot keep the top
        # plate off the array: the plate's own met4 comb runs across it by
        # construction, so banning those cells for `top` blocked the very
        # metal `top` has to land on -- and with the seeding now requiring
        # an unblocked cell, that net had nowhere to start. It was the one
        # net still open, and it was open because the rule meant to protect
        # it was being applied against it.
        # DD-13 IS A RULE ABOUT FOREIGN NETS, and the top plate is not one.
        # Keeping other nets off the array protects the floating node every
        # decision is taken from; applied to that node's own net it protects
        # it from itself, and what it actually did was seal it in. Measured:
        # the search expanded exactly its 30313 seeded cells, all on met4,
        # and took not one step -- the array's comb spans x 4.0..186.0 and
        # the plates span x 1.2..190.7, so every neighbour was banned and so
        # was the via down. Metal carrying `top` over the array couples to
        # the top plate, which IS `top`, which is what the comb does already.
        # DD-13 AND DD-19, per block and per net.
        #
        # The grader's rule is "foreign unless the net terminates in the
        # block whose plates it crosses", and that is applied here for every
        # plated block BUT the array, which keeps the stricter rule it
        # already had. The asymmetry is deliberate and it is not the grader
        # and the router disagreeing about the same question:
        #
        #   * The grader asks whose metal this IS, so that a trespass can be
        #     attributed. A net that terminates in the block is not an
        #     intruder, and that is true of both blocks.
        #   * The router decides what MAY be drawn, and over the array that
        #     is a linearity question the grader is not asking. Metal over
        #     plate k couples into branch k's weight whether or not the
        #     crossing net terminates in the block, and DD-17 is the
        #     decision that `p_k` must scale with `2^k`. `b0..b9` each have
        #     three terminals -- `cap_array`, `dac_switches` (above it) and
        #     `input_switches` (to its right) -- so exempting them would open
        #     a path straight across the array between the other two, for an
        #     unbounded amount of metal. Nothing needs that: the array's ban
        #     is failing no net today.
        #
        # So `top` stays the array's only exemption, and every net still
        # gets its own port cells back through `mine` below, which is what
        # the recorded 0.909 um2 over `cap_array` is and why that baseline
        # row still reproduces after this change.
        owners = set(_nets[name].blocks) if name in _nets else set()
        net_plates: set = set()
        for block, cells in plate_by_block.items():
            if block == ARRAY_BLOCK:
                if name != TOP_PLATE_NET:
                    net_plates |= cells
            elif block not in owners:
                net_plates |= cells
        mine = set()
        for layer in ("met3", "met4"):
            for gx0, gy0, gx1, gy1 in own_cells.get(layer, ()):
                for gx in range(gx0, gx1 + 1):
                    for gy in range(gy0, gy1 + 1):
                        mine.add((gx, gy))
        for al in (LAYER_INDEX["met3"], LAYER_INDEX["met4"]):
            for gx, gy in net_plates - mine:
                if 0 <= gx < nx and 0 <= gy < ny:
                    maps[0][al][gy * nx + gx] = 1
        per_net[name] = maps
        print(f"  obstacle map for {name}", flush=True)

    #: How many rounds each net has failed or been contested in. The hard
    #: rounds take the worst first, because that is when the order is what
    #: decides who gets the channel.
    trouble: dict[str, int] = {}
    hard = False
    history_shared: list[int] = []
    #: Kept nets a blocked net is allowed to displace, decided at the end of
    #: the previous round. Empty while the soft rounds run, because there
    #: every net is ripped up anyway.
    rip_for: set[str] = set()
    for rnd in range(ROUNDS):
        pressure = PRESSURE * (rnd + 1)

        # The congestion term is charged on USE, `present`, and not on
        # over-use -- which is NOT what PathFinder says, and is kept because
        # the correct form was measured and lost badly.
        #
        # `present` counts how many nets' keep-away halos cover a cell, so
        # **1 is the uncontended case** -- one net is there and nobody is too
        # close to it. Charging `present * pressure` therefore put a price on
        # every cell within the halo of every wire already drawn, whether or
        # not anything conflicted. A net was pushed away from all existing
        # wire rather than away from wire it was actually too close to, which
        # lands it in a fresh conflict somewhere else, which is priced next
        # round, and so on: the signature is contention CLIMBING across
        # rounds -- measured at 3030 to 6154 -- where a converging
        # negotiation falls.
        #
        # PathFinder's cost is defined on occupancy beyond capacity, and a
        # cell's capacity here is one net, so `max(0, present - 1)` is the
        # textbook term. Measured, it is **64 KLayout and 341 Magic against
        # 41 and 198** -- half again as bad on one deck and 1.7x on the
        # other -- and contention did not converge either way.
        #
        # Why the correct form loses: **spacing is never hard-enforced in
        # this router.** Nothing refuses to draw two routes too close
        # together; the price is the only thing holding them apart. So
        # charging use rather than over-use was doing two jobs, and the
        # second one was load-bearing. Removing the over-charge made the
        # congestion term right and deleted the spacing constraint with it.
        #
        # So this stays until spacing is a HARD constraint -- a route
        # refused where another net's halo already sits, rather than priced
        # -- at which point the textbook term becomes available and should
        # be re-measured. Until then the over-charge is a spacing rule
        # wearing a congestion term's clothes, and that is written down
        # rather than silently relied on.
        def make_price(pressure=pressure):
            """The congestion price AS IT STANDS, for the net about to route.

            Built once per round, this charged every net for its own
            previous path -- which is ripped up moments later -- and showed
            it none of the nets rerouted earlier in the same round, so the
            first round was free for everybody. Measured over fourteen
            rounds, net order made no difference at all (reversing it gave
            bit-identical output), which is the tell: a negotiation whose
            participants cannot see each other is not negotiating.

            Rebuilt after each rip-up it is 70 truly conflicting cells
            against 3,847, and with the halo and raster fixes beside it, 17
            cells over 6 net pairs.
            """
            return [
                [
                    (history[al][i] * HISTORY + present[al][i] * pressure)
                    if present[al][i] or history[al][i]
                    else 0.0
                    for i in range(nx * ny)
                ]
                for al in range(len(LAYERS))
            ]

        pressure_now[0] = pressure
        price = make_price()
        price_now.clear()
        price_now.extend(price)
        # ORDER, and what makes it not matter.
        #
        # Within a round this routes one net at a time, so a first-come
        # first-served scheme would be decided entirely by the order -- the
        # first net takes the best channel and a later one is walled out,
        # and nobody knows the right order in advance.
        #
        # `history` is what dissolves that. A cell two nets ever fought over
        # stays expensive permanently, so over rounds the net that HAS an
        # alternative drifts off it while the net with no alternative keeps
        # it. The net with the fewest options wins, decided by the cost and
        # not by the sequence. That is why the soft rounds are deliberately
        # order-independent and why no clever ordering is applied to them.
        #
        # Order does matter once metal is a wall, so the hard rounds take
        # the nets that have given the most trouble first, while they still
        # have the whole die to choose from.
        order = list(jobs)
        if hard:
            order.sort(key=lambda j: (j[0] in routed, -trouble.get(j[0], 0)))
        #: THE BLOCKERS ARE RELEASED BEFORE THE STUCK NET SEARCHES, NOT AS
        #: THE LOOP REACHES THEM.
        #:
        #: `rip_for` is computed so that a net which failed last round may
        #: displace whatever is in its way, and the sort above puts that net
        #: FIRST so it picks from the whole die. Those two were in direct
        #: contradiction: the release below used to happen inside the loop,
        #: one net at a time, so the stuck net -- being first -- searched a
        #: grid on which every blocker was still standing. The rip-up ran,
        #: and it helped every net except the one it was computed for.
        #:
        #: Measured on dac_b[8], the only net the tile could not close: it
        #: routes ALONE in one round, 116 um and 2 vias with nothing
        #: contested, so its wall is other nets' metal and not geometry.
        #: Rounds 1-12 (soft) routed all 47; only the hard rounds lost it,
        #: and contested churned 18150 -> 19830 while it stayed stuck --
        #: movement without benefit, which is the signature of a rip-up
        #: that frees the grid for everyone but the net that needed it.
        #:
        #: Releasing up front makes this a real rip-up-and-reroute: the
        #: blockers come out, the victim searches a grid it can solve, and
        #: the blockers then negotiate around the path it took.
        for other in list(rip_for):
            if other in routed:
                occupy(routed.pop(other), -1)
        for name, ports in order:
            # COMMIT: a net that is already routed and contends with nobody
            # is left alone in the hard rounds.
            #
            # Its metal is in `present`, and `present` is a wall now, so
            # leaving it in place IS the commitment -- every net routed
            # afterwards goes around it. This is the incremental
            # legalisation the soft rounds cannot do: negotiation finds a
            # good arrangement, and then it is frozen one net at a time
            # rather than re-litigated every round.
            # KEPT, UNLESS SOMEBODY IS BLOCKED BY IT.
            #
            # A* is complete: if a path exists in the graph it searches, it
            # finds one. So "no path" never means the search gave up -- it
            # means no path exists in the graph THIS ROUTER BUILT, and with
            # four layers at 28 to 70 per cent free that is never a property
            # of the die. It is a property of what was walled off.
            #
            # In a hard round every kept net's halo is impassable, and this
            # rule kept any net that contends with nobody -- forever. A
            # blocked net therefore re-searched a maze built by nets that
            # could not move, and since the same nets were kept every round
            # the maze was REBUILT IDENTICALLY: twenty consecutive rounds at
            # 11 routed and 482 contested, not converging but deterministic.
            #
            # Which is first-come-first-served, the exact thing negotiated
            # congestion exists to abolish, reintroduced by the rule meant
            # to stabilise it. So a net that failed last round may now rip
            # up what is in its way: `blocking` are the kept nets whose halo
            # sits on the cells it needs, and they are released for this
            # round so the search sees a graph it can actually solve.
            if hard and name in routed and not contends(routed[name]):
                if name not in rip_for:
                    continue
            if name in routed:
                occupy(routed.pop(name), -1)
            # `price` is `price_now`, which `occupy` has just updated for the
            # rip-up: the net about to route sees the grid as it stands,
            # including every net rerouted earlier this round, and no longer
            # pays for its own path.
            price = price_now
            # DD-13: nothing is routed over the array, INCLUDING the nets
            # that terminate on it.
            #
            # This read `set() if any(p.block == "cap_array" ...)`, which
            # lifts the ban entirely for exactly the twelve nets most likely
            # to cross -- the eleven bits and `top`. Measured on the routed
            # tile: **88.3 um2 of route metal over the array**, which is a
            # hard constraint violated, not a cost.
            #
            # The ban cannot be absolute either, because those nets have to
            # reach ports that are inside the block's own footprint. What is
            # exempted is the port's own cells and its certified escape
            # corridor -- geometry `crossing_nets` has already measured to
            # be clear -- and nothing else. So a net may leave the array at
            # its own port and may not travel across it.
            own = set()
            for prt in ports:
                if prt.block != "cap_array":
                    continue
                for cell in terminals(prt):
                    own.add((cell[0], cell[1]))
            # EMPTY, and the per-layer plate ban in the net's own obstacle
            # map is what enforces DD-13 now.
            #
            # This was `array - own`: the whole array FOOTPRINT, tested as
            # `(ax, ay) in banned` with no layer, so one banned position
            # walled off all four metals at once. Two things wrong with it.
            # It banned the array's BOX where DD-13 bans its PLATES -- the
            # box also holds the ring, the trunks and the channels the array
            # was drawn to leave -- and it banned met1 and met2, which run
            # UNDER the met3 bottom plate that shields them and are the one
            # place DD-13 has no quarrel with.
            #
            # What it cost: `top` was sealed inside its own comb. The search
            # expanded exactly its 30313 seeded cells, all met4, and took no
            # step -- 31044 boundary neighbours free on their own layer and
            # every one of them refused here, on a test the per-neighbour
            # diagnostic did not model either, which is why this took three
            # wrong diagnoses (placement, vias, the plate ban) to find.
            banned = set()
            anchor = terminals(ports[0])
            # Every cell of every port OF THIS NET, passable for this net's
            # searches alone. The net's own metal is not an obstacle to it,
            # and is still an obstacle to everyone else.
            allow = set()
            for prt in ports:
                for cell in terminals(prt):
                    if len(cell) > 2:
                        allow.add(cell)
                    else:
                        for al in range(len(LAYERS)):
                            allow.add((cell[0], cell[1], al))
            allow = frozenset(allow)
            paths, ok, why = [], True, ""
            for other in ports[1:]:
                goal = terminals(other)
                if not anchor or not goal:
                    ok, why = False, "no free metal near a port"
                    break
                path = search(
                    per_net[name][0],
                    nx,
                    ny,
                    anchor,
                    goal,
                    banned,
                    price,
                    per_net[name][1],
                    # EMPTY. `allow` existed to punch the net's own metal
                    # out of a SHARED map; the per-net map has already done
                    # that properly. Left non-empty it still overrides
                    # `taken`, so it can only reintroduce the shorts.
                    frozenset(),
                    present if hard else None,
                )
                if path is None:
                    # A SEARCH THAT REFUSES MUST SAY WHETHER IT HAD ANYWHERE
                    # TO STAND. "No path" conflates three different states:
                    # no start cell, no goal cell, and a genuine wall between
                    # two populated sets. Only the third is about congestion;
                    # the first two mean the GRAPH is wrong, and A* being
                    # complete is what makes that inference sound. Reported
                    # as one string, they are indistinguishable -- and two
                    # wrong repairs were attempted here before it was asked
                    # which of the three this was.
                    bl = per_net[name][0]
                    free = sum(
                        1 for c in anchor if not bl[c[2]][c[1] * nx + c[0]] and c not in banned
                    )
                    gfree = sum(
                        1 for c in goal if not bl[c[2]][c[1] * nx + c[0]] and c not in banned
                    )
                    if os.environ.get("ROUTE_FLOOD"):
                        # Flood from the goal through the SAME graph the
                        # search uses, and report the box it fills. Where a
                        # flood stops is where the wall is -- which a refusal
                        # cannot say and a reader cannot guess.
                        vb = per_net[name][1]
                        seen, stack = set(goal), list(goal)
                        while stack:
                            c = stack.pop()
                            gx, gy, layer = c
                            dxl, dyl = LAYERS[layer][2]
                            nbs = [
                                (gx + dxl, gy + dyl, layer),
                                (gx - dxl, gy - dyl, layer),
                                (gx + dyl, gy + dxl, layer),
                                (gx - dyl, gy - dxl, layer),
                                *[
                                    (gx, gy, layer + d)
                                    for d in (-1, 1)
                                    if 0 <= layer + d < len(LAYERS)
                                    and not (
                                        vb is not None and vb[min(layer, layer + d)][gy * nx + gx]
                                    )
                                ],
                            ]
                            for nb in nbs:
                                if not (0 <= nb[0] < nx and 0 <= nb[1] < ny):
                                    continue
                                if nb in seen or nb in banned:
                                    continue
                                if bl[nb[2]][nb[1] * nx + nb[0]]:
                                    continue
                                seen.add(nb)
                                stack.append(nb)
                        hit = [c for c in anchor if c in seen]
                        print(
                            f"    anchor in flood: {len(hit)}/{len(anchor)}"
                            f"  goal layers {sorted({g[2] for g in goal})}"
                            f"  anchor layers {sorted({a[2] for a in anchor})}",
                            flush=True,
                        )
                        xs = [c[0] for c in seen]
                        ys = [c[1] for c in seen]
                        print(
                            f"    flood from goal: {len(seen)} cells,"
                            f" x {min(xs) * STEP:.1f}..{max(xs) * STEP:.1f}"
                            f" y {min(ys) * STEP:.1f}..{max(ys) * STEP:.1f}"
                            f" layers {sorted({c[2] for c in seen})}",
                            flush=True,
                        )
                    ok, why = (
                        False,
                        (
                            f"no path to {other.block}"
                            f" (start {free}/{len(anchor)} free,"
                            f" goal {gfree}/{len(goal)} free)"
                        ),
                    )
                    break
                paths.append(path)
                # Keeps the LAYER. Dropped, a net's second leg could start
                # on a layer its first leg never occupied, so the two legs
                # were two conductors and the net read broken however well
                # each leg was routed.
                anchor = anchor + [(c[0], c[1], c[2]) for c in path]
            if ok:
                # The CORRIDORS COUNT AS THE NET'S OWN METAL.
                #
                # An escape corridor is real wire -- up to 129 um of it --
                # drawn from the port to the block's face, and nothing ever
                # entered it into `present`. So the negotiation priced only
                # the searched path, the hard rounds refused overlap only
                # against the searched path, and every corridor was free to
                # cross anything. Eleven bit nets and `vss` welded into one
                # conductor is that blindness at full scale; the
                # `top`/`vcm` pads were the same defect in miniature.
                #
                # Appending them to `paths` rather than stamping them
                # separately is what makes them count EVERYWHERE at once --
                # `occupy`, `contends` and the writer all read `paths`, so
                # a corridor is now priced, refused and drawn as one thing.
                paths = paths + corridors_of(name, paths)
                routed[name] = paths
                occupy(paths, 1)
            else:
                reason[name] = why
                trouble[name] = trouble.get(name, 0) + 1
        shared = sum(1 for al in range(len(LAYERS)) for i in range(nx * ny) if present[al][i] > 1)
        history_shared.append(shared)
        # `flush`, because stdout redirected to a file is block-buffered and
        # a long run then shows NOTHING until it ends -- 26 minutes of an
        # empty log reads exactly like a hang, and the only way to tell them
        # apart was to wait. The same shape as this project's note about
        # pipes hiding a verdict.
        print(
            f"  round {rnd + 1:2d}: {len(routed):2d} routed, {shared:5d} cells"
            f" contested{'  [hard]' if hard else ''}",
            flush=True,
        )
        if not shared and len(routed) == len(jobs):
            break
        # The last rounds make another net's metal a WALL rather than a toll.
        #
        # This router priced route-against-route and blocked route-against-
        # silicon, and that asymmetry is where its shorts come from: a wall
        # cannot be passed, a toll can always be paid, and after the last
        # round whatever the search produced was DRAWN -- overlap included.
        # PathFinder's own contract is that negotiation runs until no cell is
        # over-used and only then is the result legal; stopping at a round
        # count and emitting anyway is not that algorithm.
        #
        # Soft first, because that is what lets an early net be pushed aside
        # instead of walling off a channel it happened to take, then hard, so
        # what is emitted is legal by construction rather than by hope.
        # SWITCH ON THE PLATEAU, not on a round number.
        #
        # Measured, in two runs: the hard rounds were still climbing when
        # they ran out -- 14 then 15 in one, 12 then 13 then 14 in the
        # other, monotonically -- while the soft rounds had stopped paying
        # much earlier (flat at ~1100 from round 7 in the first, and in the
        # second actually DIVERGING, 1659 to 2332, as the pressure kept
        # rising past the point of use). So the fixed schedule spent its
        # budget the wrong way round at both ends.
        #
        # A soft round earns its place only while the contention it is
        # negotiating is still falling. Once three rounds pass without a
        # 2% improvement on the best seen, negotiation has found what it
        # is going to find, and every remaining round goes to legality --
        # where each one is still buying a net.
        if PLATEAU and not hard and len(history_shared) >= PLATEAU + 1:
            best = min(history_shared[:-PLATEAU])
            recent = min(history_shared[-PLATEAU:])
            if recent >= best * (1.0 - PLATEAU_GAIN):
                hard = True
                print(
                    f"  negotiation plateaued at {recent} cells"
                    f" (best {best}); the rest of the budget goes to legality",
                    flush=True,
                )
        if rnd >= ROUNDS - HARD_ROUNDS:
            hard = True
        # Whoever failed last round gets to displace somebody this round.
        # Without this a failure is permanent by construction, however many
        # rounds are spent on it.
        rip_for = set()
        if hard and reason:
            stuck = sorted(reason, key=lambda n: -trouble.get(n, 0))
            for victim in stuck[:RIP_PER_ROUND]:
                for other in routed:
                    if other != victim:
                        rip_for.add(other)
                break
        for al in range(len(LAYERS)):
            for i in range(nx * ny):
                if present[al][i] > 1:
                    history[al][i] += 1.0

    drawn = failed = vias = 0
    crowded_pads: list[str] = []
    total = 0.0
    print(f"\n{'net':10s} {'len':>7s} {'vias':>5s}  verdict")
    #: Which net each drawn shape belongs to. The flush-landing pass below
    #: needs it: extending a route to ANY pad it overlaps extends it to
    #: other nets' pads too, which welded b0 b1 b2 b4 b6 b8 b9 and phi_bot
    #: into one net and phi_bot_n into vdd. DRC went to zero and LVS
    #: reported 2 shorts -- a repair that trades a rule for a short is not
    #: a repair, and only the second gate could say so.
    drawn_by_net: dict = {}
    #: Every port bridge's grid residual, so the span below can report itself.
    bridged: list[float] = []
    #: Cells whose DRAWN coordinate is the port's rather than the track's.
    #: Keyed by the path cell, valued by the real micrometre point to draw
    #: it at, so the terminal run of a landing comes out as one rectangle of
    #: constant width centred on the thing it lands on.
    moved: dict[tuple[int, int, int], tuple[float, float]] = {}
    #: `(straightened, refused)`, because a pass that did not run and a pass
    #: with nothing to do print the same nothing.
    straight = [0, 0]
    #: `(px, py, layer)` of each landing whose run now arrives on the
    #: port's axis, so the bridge there has nothing left to reconcile.
    straightened_at: set = set()

    #: Every rectangle this run drew, with the net and the call site that
    #: drew it, when ROUTE_DUMP=1. The slivers this router leaves are two
    #: shapes whose edges miss by nanometres, and no merged layout can say
    #: WHICH two -- so the only way to name the site is to record it as the
    #: shape is inserted. Off by default: it is a few megabytes a run.
    dump = []

    def emit(ai, shp, nm):
        routes.shapes(lay[ai]).insert(shp)
        drawn_by_net.setdefault(nm, []).append((ai, shp))
        if DUMP:
            b = shp if isinstance(shp, db.Box) else shp.bbox()
            # The CALLER'S line, read from the frame rather than passed in,
            # so every one of this function's call sites is labelled and
            # none can be forgotten -- which is the whole point, since the
            # site that draws a sliver is the one nobody suspected.
            dump.append(
                f"{nm}\t{ai}\t{sys._getframe(1).f_lineno}\t{b.left}\t{b.bottom}\t{b.right}\t{b.top}"
            )

    for name, ports in jobs:
        paths = routed.get(name)
        if paths is None:
            failed += 1
            print(f"{name:10s} {'':7s} {'':5s}  FAILED: {reason.get(name, '?')}")
            continue
        length = nv = 0
        # Which layers a route actually touches at each port. Padding both
        # unconditionally left 27 isolated 1x1 um pads -- half of them on the
        # layer the route does not use -- and they are pure DRC liability:
        # they carry no current, nothing merges with them, and they account
        # for most of the 28 remaining metal-spacing violations. A pad is
        # drawn only where a path ends.
        touched: dict[tuple[float, float], set[int]] = {}
        for path in paths:
            for end in (path[0], path[-1]):
                touched.setdefault((end[0], end[1]), set()).add(end[2])

        for port in ports:
            ox, oy = PLACE[port.block]
            px, py = port.x + ox, port.y + oy

            def box(half, px=px, py=py):
                return dbox(dbu, px - half, py - half, px + half, py + half)

            # Every layer any of this net's paths ends on, at any
            # distance. A 2 um window round the port was right when a route
            # had to reach the port itself; with escape corridors it does
            # not, so the window matched nothing and the port went unwired.
            here = set()
            for layers in touched.values():
                here |= layers

            # STRAIGHTEN THE TERMINAL RUN ONTO THE PORT'S AXIS.
            #
            # The search runs on `STEP` tracks and a port sits wherever its
            # block put it: measured over this tile, 197 of 200 port axes are
            # off-track, by up to STEP/2. Reconciled afterwards -- by the
            # bridge below, or by `route-repair.flush_landings` -- the wire
            # ends up 0.360 um wide where WIRE is 0.300, centred on neither
            # axis, for as far as the repair reaches. On `force_en` that
            # bulge is 3.8 um long.
            #
            # There is no grid to snap to instead. Only the 0.005 um
            # manufacturing grid catches all 200 axes, a 3-billion-cell
            # search against today's 0.96 million; half the step buys two
            # ports of two hundred. So the coarse grid stays for the SEARCH
            # and the final approach gets its exact geometry: the terminal
            # straight run is DRAWN at the port's own axis, end to end, one
            # rectangle of constant width concentric with the port.
            #
            # **Above the ledger check on purpose.** That check skips every
            # port of the hardened macro, because the macro is placed by the
            # split rather than by the ledger and is not in
            # `floorplan.drawn()` -- so the first version of this sat inside
            # the corridor loop below and reported `0 straightened, 0 left`,
            # which is what a pass that never runs reports.
            for run, across in _terminal_runs(paths, px, py, here):
                for cx, cy, cl in run:
                    moved[(cx, cy, cl)] = (
                        px if across == 0 else cx * STEP,
                        py if across == 1 else cy * STEP,
                    )
                    straightened_at.add((px, py, cl))
                straight[0] += 1

            # The escape corridor has to be DRAWN, not merely freed. Freeing
            # it let the search begin anywhere along it, so a path could join
            # two points in freed space 139 um from the ports they stood for
            # -- which reported **16 of 16 nets drawn, 0 whole**, at 567 um
            # against the previous run's 6596 and exactly one via a net. A
            # cell the search may stand on is not a wire. Only a drawn shape
            # is, and the connectivity extraction is what noticed, because it
            # reads metal rather than the router's own bookkeeping.
            #
            # So each port is wired to the nearest endpoint of its own net's
            # paths with an L along its escape axis. `crossing_nets` has
            # already measured that a minimum-width wire runs from this port
            # to that face clear of every other shape in the block, which is
            # exactly the geometry drawn here.
            # Draw exactly the corridor the block certified: port to the
            # face it escapes on, straight, minimum width. Nothing else is
            # drawn blind -- beyond the face the route is the search's, and
            # the search consults the obstacle map.
            half = WIRE / 2
            ledger = next((b for b in floorplan.drawn() if b.name == port.block), None)
            if ledger is None:
                continue
            bw, bh = ledger.drawn
            # Draw the corridor to the face the PATH ACTUALLY USED, which
            # means asking the path rather than the face order.
            #
            # The entry was keyed `(block, terminal, al)` and written once
            # per face, so the last face in the iteration order -- left,
            # right, bottom, top -- won, and the corridor was drawn to it
            # whichever face the route had left by. Five of the dangling
            # stubs in the first render are that: a corridor drawn south to
            # y = 0 from a port whose route went north.
            visited = {(c[0], c[1], c[2]) for pth in (paths or []) for c in pth}
            spots = []
            for al in sorted(here):
                for (blk, term, kal, _face), v in escape_at.items():
                    if (blk, term, kal) != (port.block, port.terminal, al):
                        continue
                    if (v[3], v[4], kal) in visited:
                        spots.append((al, v))
            for al, spot in spots:
                tx, ty, face = spot[0], spot[1], spot[2]
                straightened = (px, py, al) in straightened_at
                # THE BRIDGE SPANS BOTH GRIDS, which is what keeps its edges
                # collinear with the wire it joins.
                #
                # A pad is centred on its PORT, wherever the block put it; a
                # route runs on this router's `STEP` TRACK. Drawn at the
                # port's own axis the bridge's side lands a grid residual
                # away from the wire's -- measured, 5 to 45 nm -- and the
                # union of the two has a hairline spur that is under the
                # layer's minimum width. That is 43 of the committed route's
                # width defects, and `scripts/route-xray.py` shows one: a
                # pad edge at 30.655 against a wire edge at 30.650.
                #
                # Spanning `min(px, tx) - half` to `max(px, tx) + half`
                # makes one rectangle that contains both, so each side is a
                # single straight edge and no residual survives. The growth
                # is bounded by half a track, 0.14 um a side, and it is
                # bounded by the FEATURE rather than by the shape it joins
                # -- DD-20's rule, whose three failures all ran a fill to
                # the far end of a trunk.
                # Where the run was straightened the bridge has nothing to
                # reconcile -- the wire already arrives on the port's axis --
                # so it is drawn at that axis too, which makes it a
                # continuation of the same rectangle rather than a wider box
                # laid over the end of it.
                ax_x = px if (straightened and face in ("bottom", "top")) else tx
                ax_y = py if (straightened and face in ("left", "right")) else ty
                if face in ("left", "right"):
                    run = (
                        min(px, tx),
                        min(py, ax_y) - half,
                        max(px, tx),
                        max(py, ax_y) + half,
                    )
                    residual = abs(py - ax_y)
                else:
                    run = (
                        min(px, ax_x) - half,
                        min(py, ty),
                        max(px, ax_x) + half,
                        max(py, ty),
                    )
                    residual = abs(px - ax_x)
                # SAY WHAT THE SPAN WAS WORTH, because a patch that did not
                # run and a patch that had nothing to do print the same
                # nothing. The residual is the distance between the port's
                # axis and the track's; summed, it is the metal this span
                # added and the sliver it removed.
                bridged.append(residual)
                emit(al, dbox(dbu, *run), name)
                # A PAD ONLY WHERE A VIA IS ACTUALLY BUILT.
                #
                # `PAD_HALF` is a via's metal enclosure, so on a port
                # leaving on its OWN layer the pad encloses nothing and is
                # pure liability: it is 0.49 um wide, and `top_switch`'s
                # `top` and `vcm` ports sit 0.44 um apart, so two such pads
                # overlap and weld the nets whatever the router does. That
                # is the `phi_top = top = vcm` short, and no amount of
                # negotiation could have avoided it -- the shapes were
                # drawn before any path was chosen.
                if al != LAYER_INDEX[port.layer]:
                    emit(
                        al,
                        dbox(
                            dbu,
                            px - PAD_HALF,
                            py - PAD_HALF,
                            px + PAD_HALF,
                            py + PAD_HALF,
                        ),
                        name,
                    )
                # BRIDGE the corridor to where the route actually starts.
                #
                # A corridor is drawn at the port's EXACT (px, py); the
                # search runs on grid centres, so the path's first cell is
                # at `int(px / STEP) * STEP` -- up to a whole STEP away. With
                # a 0.245 pad and a 0.150 half-wire the two miss by about
                # 0.1 um: the net reports "drawn", the metal does not touch,
                # and the near-miss shows up as a spacing violation instead
                # of as the open it is. Six of seven drawn nets were in two
                # or three pieces for this reason.
                #
                # Drawn as a bar from the port to that cell rather than by
                # enlarging the pad, because the pads are already the
                # tightest things in the layout -- `top` and `vcm` sit
                # 0.44 um apart and a wider pad shorts them.
                sx = (int(px / STEP) + 0.5) * STEP if False else int(px / STEP) * STEP
                sy = int(py / STEP) * STEP
                emit(
                    al,
                    dbox(
                        dbu,
                        min(px, sx) - WIRE / 2,
                        min(py, sy) - WIRE / 2,
                        max(px, sx) + WIRE / 2,
                        max(py, sy) + WIRE / 2,
                    ),
                    name,
                )
            if port.layer not in LAYER_INDEX:
                raise SystemExit(
                    f"{name} leaves {port.block} on {port.layer}, which this "
                    f"router does not run on -- it runs on {sorted(LAYER_INDEX)}"
                )
            # A corridor drawn on a layer the port is not on has to be
            # STACKED DOWN to the port, or it connects nothing.
            #
            # This is the defect that left 11 of 17 nets open. `crossing_nets`
            # reports that b0 may escape "right:met3; bottom:met2/met3;
            # top:met2", so the search is free to target a met2 escape and the
            # corridor is drawn on met2 -- over a port that is on **met3**.
            # Measured on the routed tile: every one of b0..b9 had route met2
            # sitting on its port and no cut anywhere near it.
            #
            # The old code did build a stack, from a table that only knew
            # `met2 -> met3`. The four-layer change replaced that table with
            # an empty one, on the reasoning that every layer is directly
            # reachable now -- which is true of the SEARCH and false of the
            # PORT: the port's own metal is on one layer and does not move.
            # So the stack is derived here from the two layers in hand rather
            # than looked up, and it spans whatever gap exists in either
            # direction.
            own = LAYER_INDEX[port.layer]
            for al, _spot in spots:
                lo, hi = min(own, al), max(own, al)
                for ci in range(lo, hi):
                    cut, side, enc_lo, enc_hi = CUTS[ci]
                    routes.shapes(layout.layer(*cut)).insert(box(side / 2))
                    emit(ci, box(max(side / 2 + enc_lo, PAD_HALF)), name)
                    emit(ci + 1, box(max(side / 2 + enc_hi, PAD_HALF)), name)
        for path in paths:
            for i in range(len(path) - 1):
                ax, ay, al = path[i]
                bx, by, bl = path[i + 1]
                if al != bl:
                    nv += 1
                    # Two defects lived in the four lines this replaces.
                    # `int()` TRUNCATES, and 81.1 / 0.001 is 81099.99999 in
                    # binary, so the edge landed on 81.099 and 197 shapes
                    # read offgrid -- the snapping helper existed and this
                    # call was not using it. And a via is not a bare square:
                    # it wants metal on both layers enclosing it by the rule,
                    # which is the other 128.
                    # The cut and BOTH its pads ride with the run. A
                    # perpendicular partner on the far layer ends on this
                    # same cell, so it is in `moved` too and absorbs the
                    # shift by changing its LENGTH -- the corner rule, which
                    # is what makes this safe to do without a search.
                    cx, cy = moved.get(
                        (ax, ay, al), moved.get((bx, by, bl), (ax * STEP, ay * STEP))
                    )
                    # The cut between two layers is CUTS[lower], with its own
                    # size and enclosures: drawn on the wrong mask it is legal
                    # where it lands and no deck reports the missing
                    # connection.
                    spec, side, below, above = CUTS[min(al, bl)]
                    h = side / 2
                    # Move the whole via off the die edge, not each box of
                    # it: `inside_die` slides every box on its own, which
                    # leaves a cut on the edge flush with its pad's edge.
                    reach = max(h + below, h + above, PAD_HALF)
                    cx = min(max(cx, reach), DIE_W - reach)
                    cy = min(max(cy, reach), DIE_H - reach)
                    cut = layout.layer(*spec)
                    routes.shapes(cut).insert(dbox(dbu, cx - h, cy - h, cx + h, cy + h))
                    for metal, enc in (
                        (lay[min(al, bl)], below),
                        (lay[max(al, bl)], above),
                    ):
                        e = max(h + enc, PAD_HALF)
                        routes.shapes(metal).insert(dbox(dbu, cx - e, cy - e, cx + e, cy + e))
                    continue
                # A straightened cell is drawn at its port's axis; every
                # other cell is drawn at its track, which is the default.
                fax, fay = moved.get((ax, ay, al), (ax * STEP, ay * STEP))
                fbx, fby = moved.get((bx, by, bl), (bx * STEP, by * STEP))
                px0, px1 = sorted((fax, fbx))
                py0, py1 = sorted((fay, fby))
                emit(
                    al,
                    dbox(dbu, px0 - WIRE / 2, py0 - WIRE / 2, px1 + WIRE / 2, py1 + WIRE / 2),
                    name,
                )
                length += STEP
                # Mark the whole segment plus a cell of keep-away, not just
                # its endpoint. Marking the endpoint alone let two routes
                # pass within the spacing rule and cost 56 m3.2/m4.2
                # violations: a wire is a line, and only its last point was
                # ever an obstacle to the next net.
                for cx in range(min(ax, bx) - SELF_MARGIN, max(ax, bx) + SELF_MARGIN + 1):
                    for cy in range(min(ay, by) - SELF_MARGIN, max(ay, by) + SELF_MARGIN + 1):
                        if 0 <= cx < nx and 0 <= cy < ny:
                            blocked[al][cy * nx + cx] = 1
        drawn += 1
        vias += nv
        total += length
        print(f"{name:10s} {length:6.0f}u {nv:5d}  drawn")
    print(f"\n  {drawn} nets drawn, {failed} failed, {total:.0f} um, {vias} vias")
    print(
        f"  terminal runs on their port's axis: {straight[0]} straightened, "
        f"{straight[1]} left on the track"
    )
    if crowded_pads:
        print(
            f"  {len(crowded_pads)} landing pads had no legal room and were "
            f"not drawn: {', '.join(sorted(set(crowded_pads))[:6])}"
        )
    # Merge each layer's shapes before writing. The route is drawn as one box
    # per grid step, so a run of them overlaps into a wire -- but as separate
    # polygons a short stub is 0.3 x 0.5 = 0.15 um2 against `m3.6`, the
    # minimum area, which it meets once merged with its neighbours. Merging
    # is also what makes a legal wire out of a staircase.
    #: Morphological close radius. Grow then shrink: notches narrower than
    #: twice this fill in, and nothing else moves.
    #:
    #: The last violations were not clearances but SLIVERS -- 0.135 x 0.065
    #: and 0.150 x 0.090 of `met3.1` width, and a 1.560 x 0.035 `capm.11`.
    #: Nothing draws a 0.035 um shape on purpose; that is two rectangles
    #: overlapping with a small offset, which is what a route landing on a
    #: port pad does when their edges do not coincide. They live in
    #: different cells, so the merge above cannot see them -- they only
    #: union in the flattened view a DRC deck reads.
    #:
    #: Safe because a close cannot bridge two nets that are further apart
    #: than its diameter, and `_clearance` now holds every pair at 0.405 um
    #: or more against this 0.10. LVS is what proves it rather than this
    #: sentence: a bridge would show as a short, and the gate reports them.
    #: THE PORT LEDGE: A RIGHT ANGLE AT THE CORNER, BOUNDED, AND CHECKED.
    #:
    #: The grid is 0.25 and no pad edge sits on it, so a route edge lands
    #: PARTWAY ACROSS a pad -- 259.695..260.015 with the edge at 259.850 --
    #: and the uncovered strip of pad is under the 0.30 minimum width.
    #:
    #: Three earlier repairs each went DRC-perfect with 2 shorts, and all
    #: three made the same mistake: they ran the fill to the ROUTE SHAPE'S
    #: far end. That shape is a trunk tens of micrometres long, so the fill
    #: came out a bar -- 52 um, then 47, then 182 -- lying across the ends
    #: of b0..b9, which the router had deliberately stopped short of the
    #: trunk. Measured against the clean artifact: 80 then 142 um2 of added
    #: metal where a corner wants 0.126.
    #:
    #: So the fill is bounded by `LEDGE_FILL` -- one minimum width past the
    #: pad's own face, never the route's extent -- which is a right angle
    #: at the corner and nothing more.
    #:
    #: AND EVERY CANDIDATE IS COLLISION-CHECKED before it is drawn, against
    #: every other net's metal grown by this layer's spacing. All three
    #: earlier versions inserted blind; none of them tested anything. A bar
    #: is now refused rather than drawn, so the worst case is that a sliver
    #: survives -- which is the trade this file already takes.
    #:
    #: It runs BEFORE the close: the close turns these boxes into merged
    #: polygons and `sh.box` is None for a polygon, which silently skipped
    #: every shape once and reported the count of a run without it.
    LEDGE_FILL = max(sky130.METAL3_WIDTH_MIN, sky130.METAL4_WIDTH_MIN)
    #: ROUTE_LEDGE=0 skips this pass, to ask the decks whether it earns its
    #: place. It is a REPAIR, and DD-20's whole subject is that a repair
    #: which adds metal can cost more than it fixes -- so the question has
    #: to be askable without deleting the code.
    skip_ledge = os.environ.get("ROUTE_LEDGE") == "0"
    lname_of = {v: k for k, v in LAYER_SPEC.items()}
    for al, (spec, clear, _) in enumerate(LAYERS):
        if spec not in (sky130.METAL3_GDS, sky130.METAL4_GDS):
            continue
        if skip_ledge:
            print(f"    ledge corners on {lname_of.get(spec)}: SKIPPED (ROUTE_LEDGE=0)", flush=True)
            continue
        lname = lname_of.get(spec)
        blk = next(c for c in layout.top_cells() if c.cell_index() != routes.cell_index())
        every = db.Region(blk.begin_shapes_rec(layout.layer(*spec)))
        every.insert(db.Region(routes.shapes(lay[al])))
        every = every.merged()
        fired = refused = hairline = 0
        for nm, items in drawn_by_net.items():
            pads = []
            for port in by_net.get(nm, ()):
                if port.block not in PLACE:
                    continue
                ox, oy = PLACE[port.block]
                for rx0, ry0, rx1, ry1 in SHAPES(port).get(lname, ()) or ():
                    pads.append((rx0 + ox, ry0 + oy, rx1 + ox, ry1 + oy))
            if not pads:
                continue
            mine = db.Region()
            for q in pads:
                mine.insert(db.DBox(*q).to_itype(dbu))
            for ai, shp in items:
                if ai == al:
                    mine.insert(shp if isinstance(shp, db.Box) else shp.bbox())
            others = (every - mine.merged()).merged()
            for ai, shp in items:
                if ai != al:
                    continue
                b = shp if isinstance(shp, db.Box) else shp.bbox()
                r = (b.left * dbu, b.bottom * dbu, b.right * dbu, b.top * dbu)
                for q in pads:
                    if r[0] >= q[2] or r[2] <= q[0] or r[1] >= q[3] or r[3] <= q[1]:
                        continue
                    cs = []
                    # A route edge inside the pad horizontally: square off
                    # above and below the pad's own face, one width deep.
                    for edge, lo, hi in ((r[0], q[0], r[0]), (r[2], r[2], q[2])):
                        if not q[0] < edge < q[2] or hi - lo <= 0:
                            continue
                        if r[3] > q[3]:
                            cs.append((lo, q[3], hi, min(r[3], q[3] + LEDGE_FILL)))
                        if r[1] < q[1]:
                            cs.append((lo, max(r[1], q[1] - LEDGE_FILL), hi, q[1]))
                    for edge, lo, hi in ((r[1], q[1], r[1]), (r[3], r[3], q[3])):
                        if not q[1] < edge < q[3] or hi - lo <= 0:
                            continue
                        if r[2] > q[2]:
                            cs.append((q[2], lo, min(r[2], q[2] + LEDGE_FILL), hi))
                        if r[0] < q[0]:
                            cs.append((max(r[0], q[0] - LEDGE_FILL), lo, q[0], hi))
                    for c in cs:
                        if c[2] - c[0] <= 0 or c[3] - c[1] <= 0:
                            continue
                        # A FILL THINNER THAN THE RULE IS THE DEFECT, NOT
                        # THE REPAIR.
                        #
                        # A candidate spans from the PAD's edge to the
                        # ROUTE's edge, and those sit on different grids --
                        # a pad is centred on its port, wherever the block
                        # put it, while a route runs on this router's
                        # `STEP` track. Where the two are nearly collinear
                        # the span between them is nanometres, so this pass
                        # was drawing 5, 15, 35 and 45 nm wide rectangles:
                        # measured, its own edge set holds 30.650 beside
                        # 30.655 and 30.950 beside 30.985, which are two of
                        # the committed route's width violations by name.
                        #
                        # Such a step is not a notch. A staircase between
                        # two offset rectangles breaks no width rule --
                        # checked, since the inner edge is interior to the
                        # merged polygon and no rule applies to it -- so
                        # the fill accomplishes nothing and is itself the
                        # only illegal shape there. Refusing it is strictly
                        # a removal, which is why it needs no collision
                        # check of its own.
                        if min(c[2] - c[0], c[3] - c[1]) < LEDGE_FILL:
                            # DROPPED, not widened, and that is a measured
                            # choice rather than the obvious one.
                            #
                            # Widening the candidate to the rule is the
                            # repair that keeps the corner, and it was
                            # built and run: rounded outward onto the grid
                            # it draws 113 legal fills and takes `m4.1` to
                            # zero. It also puts three new `m3.2` into the
                            # BEOL deck and seventeen more into Magic --
                            # a thin fill grown to 0.30 um now stands too
                            # close to a NEIGHBOUR, which is the three-
                            # relationships trap in docs/routing-lessons.md:
                            # the collision check it passes is route-to-
                            # route, and what it then breaks is route-to-
                            # block. Graded on the pair of decks the
                            # dropping rule wins, 22 BEOL and 85 Magic
                            # against 23 and 102.
                            #
                            # What dropping costs is two `m3.1` where the
                            # array's met3 port meets the route's, and
                            # those are named in the findings rather than
                            # papered over. Fixing them wants the port and
                            # the route to share an axis, which is a
                            # change to where the route lands and not to
                            # what is drawn afterwards.
                            hairline += 1
                            continue
                        cand = db.Region(db.DBox(*c).to_itype(dbu))
                        if not (cand.sized(int(clear / dbu)) & others).is_empty():
                            refused += 1
                            continue
                        routes.shapes(lay[al]).insert(db.DBox(*c).to_itype(dbu))
                        if DUMP:
                            bb = db.DBox(*c).to_itype(dbu)
                            dump.append(
                                f"LEDGE:{nm}\t{al}\t{sys._getframe().f_lineno}"
                                f"\t{bb.left}\t{bb.bottom}\t{bb.right}\t{bb.top}"
                            )
                        fired += 1
        # SAY WHAT IT DID. A no-op and a fix that did not help read the
        # same in a DRC count, and that cost three runs here.
        print(
            f"    ledge corners on {lname}: {fired} drawn, {refused} refused,"
            f" {hairline} thinner than the rule and dropped",
            flush=True,
        )

    #: CLOSE THE GAP TO THE NET'S OWN PORT, rather than stopping short of it.
    #:
    #: The router subtracts a net's own metal from its obstacle map, because
    #: a port that is an obstacle to itself is unroutable -- that is the
    #: first row of `docs/routing-lessons.md`. The side effect was never
    #: priced: with nothing repelling it, a route may stop ANYWHERE near its
    #: own port, including a few hundredths of a micrometre short of it. Two
    #: shapes of one net that do not touch are two polygons, and a spacing
    #: rule does not ask whose net they are on, so the deck flags them.
    #:
    #: Measured on this tile, that is most of what is left: of the thirteen
    #: spacing violations, eleven have a 0.490 um landing pad -- `2 *
    #: PAD_HALF` -- sitting 0.040 to 0.225 um from block metal, and the
    #: unrouted assembly is clean on all five decks, so every one of them is
    #: the router's own.
    #:
    #: Closing the gap fixes it in the direction that also makes the part
    #: better: the pad and the port become one polygon, so the rule no
    #: longer applies AND the contact area grows, which is resistance off
    #: the path. The bridge is bounded by the FEATURE -- the overlap of the
    #: two shapes along the shared axis, and the gap itself, never more --
    #: which is DD-20's rule, and it is collision-checked against every
    #: other net before it is drawn.
    #: AND IT LOSES, WHICH IS WHY IT IS OFF. Built, measured, and kept
    #: only as an instrument: closing 49 gaps costs one met3 spacing item
    #: and eight Magic items, against the same tile without it.
    #:
    #:     drop thin fills        BEOL 22  Magic 85
    #:     + close own gaps       BEOL 23  Magic 93
    #:
    #: DD-20's rule is that a candidate improving one deck and regressing
    #: the other is a worse tile; this one regresses both. The reasoning
    #: that motivated it still looks right -- a pad that stops a few
    #: hundredths short of its own port is a spacing item AND lost contact
    #: area -- so what the measurement actually says is that CLOSING the
    #: gap after the fact is the wrong half to fix. The pad should not
    #: have been placed there, which is the obstacle map's business and
    #: not a repair's. Left reachable by ROUTE_CLOSE=1 so the next person
    #: can re-measure rather than re-derive.
    closed = blocked = 0
    if os.environ.get("ROUTE_CLOSE") == "1":
        for al, (spec, clear, _) in enumerate(LAYERS):
            lname = lname_of.get(spec)
            blk = next(c for c in layout.top_cells() if c.cell_index() != routes.cell_index())
            every = db.Region(blk.begin_shapes_rec(layout.layer(*spec)))
            every.insert(db.Region(routes.shapes(lay[al])))
            every = every.merged()
            reach = max(sky130.METAL3_SPACING, sky130.METAL4_SPACING)
            for nm, items in drawn_by_net.items():
                pads = []
                for port in by_net.get(nm, ()):
                    if port.block not in PLACE:
                        continue
                    ox, oy = PLACE[port.block]
                    for rx0, ry0, rx1, ry1 in SHAPES(port).get(lname, ()) or ():
                        pads.append((rx0 + ox, ry0 + oy, rx1 + ox, ry1 + oy))
                if not pads:
                    continue
                seedr = db.Region()
                for q in pads:
                    seedr.insert(db.DBox(*q).to_itype(dbu))
                # THE PORT'S WHOLE CONDUCTOR, not the rectangles that
                # declare it. A port's `reach` is where a route may LAND;
                # the metal it belongs to runs on from there -- the array's
                # bottom-plate trunks are tens of micrometres long -- and
                # it is that metal a pad ends up beside. Keyed on the
                # declared reach and nothing else, this pass closed 147
                # gaps and moved the decks by one, because the gaps it
                # could see were not the gaps being flagged.
                blockm = db.Region(blk.begin_shapes_rec(layout.layer(*spec)))
                owned = blockm.interacting(seedr).merged()
                mine = seedr + owned
                for ai, shp in items:
                    if ai == al:
                        mine.insert(shp if isinstance(shp, db.Box) else shp.bbox())
                others = (every - mine.merged()).merged()
                near = [
                    (
                        q.bbox().left * dbu,
                        q.bbox().bottom * dbu,
                        q.bbox().right * dbu,
                        q.bbox().top * dbu,
                    )
                    for q in owned.each()
                ] + pads
                for ai, shp in items:
                    if ai != al:
                        continue
                    b = shp if isinstance(shp, db.Box) else shp.bbox()
                    r = (b.left * dbu, b.bottom * dbu, b.right * dbu, b.top * dbu)
                    for q in near:
                        # Overlapping on one axis and separated on the other
                        # is a gap this can close with a rectangle. A purely
                        # diagonal neighbour is a corner, and is left alone:
                        # bridging it would add metal on two axes at once,
                        # which is how the ledge pass came to draw bars.
                        lo_y, hi_y = max(r[1], q[1]), min(r[3], q[3])
                        lo_x, hi_x = max(r[0], q[0]), min(r[2], q[2])
                        cand = None
                        #: The bridge's extent ALONG the shared edge. The
                        #: other dimension is the gap itself, which is
                        #: under the width rule by definition -- it is what
                        #: makes this a gap -- and is not a defect, because
                        #: once drawn the bridge merges with metal on both
                        #: sides and no edge of it remains. Guarding on
                        #: `min(width, height)` instead refused all 271
                        #: candidates and drew nothing, which read in the
                        #: log exactly like a pass with nothing to do.
                        extent = 0.0
                        if hi_y - lo_y > 0:
                            if 0 < q[0] - r[2] < reach:
                                cand = (r[2], lo_y, q[0], hi_y)
                            elif 0 < r[0] - q[2] < reach:
                                cand = (q[2], lo_y, r[0], hi_y)
                            extent = hi_y - lo_y
                        if cand is None and hi_x - lo_x > 0:
                            if 0 < q[1] - r[3] < reach:
                                cand = (lo_x, r[3], hi_x, q[1])
                            elif 0 < r[1] - q[3] < reach:
                                cand = (lo_x, q[3], hi_x, r[1])
                            extent = hi_x - lo_x
                        if cand is None:
                            continue
                        # The same minimum-width discipline the ledge pass
                        # learned: a bridge whose overlap extent is under
                        # the rule is a sliver, and drawing it trades a
                        # spacing item for a width one. Nine appeared the
                        # first time this ran without the guard.
                        if extent < LEDGE_FILL:
                            blocked += 1
                            continue
                        box = db.Region(db.DBox(*cand).to_itype(dbu))
                        if not (box.sized(int(clear / dbu)) & others).is_empty():
                            blocked += 1
                            continue
                        routes.shapes(lay[al]).insert(db.DBox(*cand).to_itype(dbu))
                        closed += 1
        print(f"    gaps to own ports closed: {closed} drawn, {blocked} refused", flush=True)
    else:
        print("    gaps to own ports: pass OFF (ROUTE_CLOSE=1 enables it)", flush=True)

    #: THE CLOSE IS SIZED BY THE RULE IT HAS TO SATISFY, PER LAYER.
    #:
    #: It was 0.05, which fills a notch of 0.10 and no more, against
    #: measured notches of 0.20 to 0.26 -- so it could not reach the defect
    #: it was written for, and a run with it on reported exactly the count
    #: of a run with it off. A remedy smaller than the thing it remedies is
    #: indistinguishable from no remedy, and reads as one having been tried.
    #:
    #: WHERE THE NOTCHES COME FROM, which is arithmetic and not bad luck:
    #: the grid is FINER than the met3/met4 spacing rule.
    #:
    #:   STEP 0.25, WIRE 0.30, met3 spacing 0.30
    #:     1 track apart: centres 0.25 -> shapes OVERLAP 0.05, merge, legal
    #:     2 tracks     : centres 0.50 -> GAP 0.20, under 0.30, VIOLATION
    #:     3 tracks     : centres 0.75 -> gap 0.45, legal
    #:
    #: `SELF_MARGIN` and `CONTEST` are both 3 tracks, so DIFFERENT nets are
    #: never in that window. A net's OWN two segments are, and Magic's
    #: spacing rule fires on a same-net notch, which is why the gate that
    #: proves there is no short says nothing about this.
    #:
    #: Bounded both ways. To fill a gap `g` needs a radius over `g/2`; to
    #: bridge two nets needs a diameter over their separation, which
    #: `SELF_MARGIN` holds at 3 tracks, 0.45 um of gap. So met3/met4 take
    #: 0.155, filling to 0.310 and bridging nothing under 0.450, and
    #: met1/met2 take 0.075 for their 0.14 rule. LVS is still what proves
    #: it: a bridge is a short and the gate reports shorts.
    CLOSE = {
        sky130.METAL1_GDS: (sky130.METAL1_SPACING + 2 * GRID) / 2,
        sky130.METAL2_GDS: (sky130.METAL2_SPACING + 2 * GRID) / 2,
        sky130.METAL3_GDS: (sky130.METAL3_SPACING + 2 * GRID) / 2,
        sky130.METAL4_GDS: (sky130.METAL4_SPACING + 2 * GRID) / 2,
    }
    for al, (spec, _, _) in enumerate(LAYERS):
        merged = db.Region(routes.shapes(lay[al])).merged()
        grow = int(CLOSE[spec] / layout.dbu)
        merged = merged.sized(grow).sized(-grow).merged()
        routes.shapes(lay[al]).clear()
        routes.shapes(lay[al]).insert(merged)

    tops = [c for c in layout.top_cells() if c.cell_index() != routes.cell_index()]
    tops[0].insert(db.CellInstArray(routes.cell_index(), db.Trans()))

    #: HAIRLINE HOLES, FILLED -- AND ONLY REACHABLE FROM HERE.
    #:
    #: Where a route lands on a macro pin, the route's metal, the macro's
    #: 0.300 stub and the macro's own via cell (0.330) leave a slot 0.015
    #: wide and 6.585 tall between their edges, closed at both ends. That
    #: is 0.0988 um2 against m4.7's 0.2 minimum, and its two long edges are
    #: sub-width, so ONE slot raises m4.1, m4.2 and m4.7 together. Measured
    #: on the tile: 15 landings, 45 of 69 KLayout BEOL violations and 55 of
    #: 144 Magic ones, removed in full by filling them.
    #:
    #: The close pass above cannot see this and no tuning of it could: it
    #: merges the ROUTES CELL, and the slot does not exist there. It is
    #: formed BETWEEN the router's metal and the macro's, so it appears
    #: only in the union -- which is why this sits after the instantiation
    #: and not with the other geometry passes.
    #:
    #: Safe by construction, and checked anyway. A hole in a MERGED polygon
    #: is enclosed entirely by that one polygon, so metal placed inside it
    #: is adjacent to that polygon and to nothing else, and can short
    #: nothing that is not already one net. DD-20 says a repair that adds
    #: metal is collision-checked before it is drawn rather than argued
    #: safe, so each candidate is tested against every shape outside its
    #: own enclosing polygon, and it reports what it did -- a repair that
    #: silently did not run reports the count of no repair at all.
    MIN_HOLE_AREA = 0.2  # m4.7, um2; the strictest hole rule in the stack
    filled = refused = 0
    for al, (_spec, _, _) in enumerate(LAYERS):
        li = lay[al]
        whole = db.Region(tops[0].begin_shapes_rec(li)).merged()
        for poly in whole.each():
            for h in range(poly.holes()):
                hole = db.Polygon(list(poly.each_point_hole(h)))
                if hole.area() * layout.dbu * layout.dbu >= MIN_HOLE_AREA:
                    continue
                others = (whole - db.Region(poly)).merged()
                if not (db.Region(hole).sized(1) & others).is_empty():
                    refused += 1
                    continue
                # the routes cell is instantiated at identity, just above,
                # so a tile-coordinate polygon needs no back-transform
                routes.shapes(li).insert(hole)
                filled += 1
    print(f"    hairline holes: {filled} filled, {refused} refused", flush=True)
    if DUMP:
        out = pathlib.Path("build/route_shapes.txt")
        out.write_text("\n".join(dump) + "\n")
        print(f"    dumped {len(dump)} drawn shapes to {out}", flush=True)
    if bridged:
        over = [r for r in bridged if r > 0]
        print(
            f"    port bridges spanning both grids: {len(bridged)}, "
            f"{len(over)} off-track by up to {max(bridged):.3f} um "
            f"(sum {sum(bridged):.3f})",
            flush=True,
        )

    # What was DRAWN, checked against what was INTENDED, before it is
    # allowed to exist.
    #
    # Everything above this reasons about PATHS; a GDS is made of SHAPES,
    # and until now nothing compared the two. Every open this router has
    # produced lived in that gap and was found twenty minutes later by LVS:
    # a met2 corridor drawn over a met3 port, a via stack that was never
    # emitted, a corridor drawn from a point it had not been certified at.
    # In each case a path existed, geometry was written, and the metal did
    # not touch. A router that cannot report its own failure is this
    # project's own catalogued defect at the level of the tool.
    # Written where it cannot be mistaken for the output, checked, and
    # promoted only if it passes.
    out = ROOT / "build/tile/sar_tile_routed.gds"
    draft = ROOT / "build/tile/.candidate.gds"
    draft.parent.mkdir(parents=True, exist_ok=True)
    # THE TOP CELL IS NAMED AFTER THE FILE, because the DRC gate requires it.
    #
    # The layout is read from `sar_tile_draft.gds`, so without this its top
    # cell keeps the draft's name and the routed artifact claims to be the
    # unrouted one. `sak-drc.sh` takes a CELLNAME and derives the file from
    # it, so a mismatch is not cosmetic: it refuses outright --
    #
    #   [ERROR] GDS top cell does not match <sar_tile_routed>!
    #   [ERROR] GDS top cell(s) found: <(UNNAMED) sar_tile_draft>
    #
    # -- which is the whole tile going ungraded by five decks, reported as
    # a naming complaint. Renaming is safe: nothing reads this cell by
    # name, checked across every script and the Makefile.
    layout.top_cell().name = out.stem
    layout.write(str(draft))
    # SKIPPABLE, LOUDLY, because the check costs about an hour -- it tests
    # every via cut against every polygon, some 1.66e8 tests -- and that is
    # the whole of this router's iteration time. `ROUTE_SELFCHECK=0` is for
    # exploring; it says so on the way past, and the artifact it leaves is
    # explicitly unchecked rather than quietly so.
    #
    # The variable did not exist until now, which is worse than it sounds:
    # every run tonight was launched WITH it, so every run paid the hour
    # while I believed it had been skipped. An option that is read by
    # nothing silently does the opposite of what the command line says.
    if os.environ.get("ROUTE_SELFCHECK") == "0":
        print("\n  SELF-CHECK SKIPPED (ROUTE_SELFCHECK=0): this layout is")
        print("  NOT certified connected. Do not quote a figure from it.")
        draft.replace(out)
        print(f"  wrote {out}")
        return 0
    bad = self_check(draft, jobs)
    if bad and os.environ.get("ROUTE_FORCE") != "1":
        print(f"\n  REFUSING TO WRITE: {len(bad)} net(s) drawn but not connected")
        for line in bad[:12]:
            print(f"    {line}")
        print("    (ROUTE_FORCE=1 writes it anyway, for inspection)")
        return 1
    if bad:
        print(f"\n  {len(bad)} net(s) drawn but not connected -- forced")
    draft.replace(out)
    print(f"  wrote {out}")


if __name__ == "__main__":
    # `sys.exit`, because `main()` signals a REFUSED WRITE by returning 1 --
    # and a bare call discards it, so the one thing this script does to stop
    # a bad layout reaching the next stage exited 0 and reported success.
    # A gate whose failure path reports a pass is the defect this project
    # keeps a list of; it does not stop being one because the gate is mine.
    sys.exit(main())
