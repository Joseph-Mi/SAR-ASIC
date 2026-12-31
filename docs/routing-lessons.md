# Routing and layout: what each failure turned out to be

Read the symptom column first. Every row was paid for with hours, and each
names the immediate fix, so the cost is not paid twice. Nothing here is
advice: every claim was measured, and the measurement is named.

The ordering rule for the whole file: **when a gate refuses, find out which
refusal it was before changing anything.** Three of the entries below were
diagnosed wrongly first, and in every case the wrong diagnosis was
confidently argued from a real measurement of the wrong quantity.

---

## The one-line index

| Symptom | It was |
|---|---|
| A net cannot leave its own port | The net's own metal was an obstacle to itself |
| One net is sealed in and no router setting helps | A keep-out applied to the net it exists to protect |
| A whole region is impassable on every layer | An obstacle tested without a layer |
| Routes refuse over a block that looks free | The block's *box* banned where only its *plates* are forbidden |
| `capm.8` / `capm.5` beside the array | A via owes the MiM its spacing whatever net it is on |
| Fixing spacing moves violations between layers | "Spacing" is three relationships, not one |
| Scattered, non-systematic spacing violations | The clearance equalled the rule, so there was no margin |
| Sub-minimum-width slivers (0.03-0.09 um) | Route metal and port metal meeting with unaligned edges |
| "No path" from a complete search | The graph was wrong, not the search |
| A diagnostic says everything is fine | The diagnostic did not model the test doing the refusing |
| A deck reports zero and the design is broken | That deck never ran |
| An x-ray of a violation shows clean layout | The marker is in the frame of the cell the run blamed, not the tile's |
| A violation table's distances are all far over the rule | The marker's bbox diagonal was read as the violating distance |
| A local re-check calls a site clean that the deck fails | `Region#space_check` is not the deck's `non_huge.space` on edges |
| Two cuts of a layer sit under their own spacing rule | The router's grid step is smaller than cut side + cut spacing |
| A repair clears every DRC deck and LVS loses a net | The collision guard counted what the patch touched as its own |
| A patch clears BEOL and draws FEOL errors nothing else sees | It inherited the deck's off-grid coordinates |
| A trim clears a spacing error and draws width errors | It cut along a grown outline instead of a straight line |
| A repair refuses a site and the site looks repairable | The refusal is right and the REPAIR was the wrong shape |
| One deck reports 8 errors and another reports 1 | Magic paints the shortfall outward from BOTH edges of one defect |
| A local check reports 0 where the deck reports 1 | The window filter was built from an edge's zero-width bbox |
| A connectivity grader reports shorts a clean LVS does not | Its conductors were flat, so a probe read metal passing overhead |
| A grader calls routed nets broken and LVS calls them whole | Same cause: a port found in the wrong conductor is not found in its own |
| A gate has never once been run on a real artifact | It was quadratic, so nobody waited for it, so nobody checked it |
| A gate reports "not built" and exits 0 | The verdicts were keyed off a dict entry the missing artifact never created |
| A quantity is measured, printed, and never gated | It was left out of the `return`, so the gate could only describe it |
| Metal sits over a MiM plate and every deck is clean | Coupling is not a DRC rule; no deck codes it on any layer |
| A keep-out is enforced and the thing it protects is not | "Keep-out" named two rules: `capm.11` spacing on met3, DD-13 coupling on met4 |
| A doc's hand-typed DRC command returns zero violations | It named the unrouted draft's top cell, so there were no routes to violate |

---

## Obstacles and keep-outs

**A net is not an obstacle to itself.** Spacing rules hold BETWEEN nets; a
net's own metal is something to join. One shared obstacle map said otherwise,
so every port was a wall to its own net -- and the hole punched to work
around that leaked each port to every other net. Both failure modes, opens
AND shorts, came out of that one object. *Fix:* rasterise per net, every
shape minus its own. Measured: 1 of 19 nets whole with 2 shorts, to 18 of 19
with 0.

**A keep-out does not apply to the net it protects.** DD-13 keeps foreign
nets off the array because the top plate is the floating node every decision
is taken from. Applied to that node's own net it protects it from itself:
`top`'s met4 comb was sealed inside itself, the search expanded exactly its
30,313 seeded cells and took not one step. Metal carrying `top` over the
array couples to `top`, which is what the array's own comb does already.
*Fix:* exempt the protected net from its own keep-out -- but see the next
row, because exempt is not unconstrained.

**Allowed over the plates is not unconstrained over them.** The exemption
waives the ROUTING policy, never the DRAWING rules. `capm.2b_a`, `capm.5`,
`capm.8` and `capm.11` still apply.

**An obstacle tested without a layer blocks every layer.** `banned` was
tested as `(ax, ay) in banned` -- a bare pair -- so one banned position
walled off all four metals at once. *Fix:* every obstacle test carries its
layer.

**Ban the plates, not the block's bounding box.** The box also holds the
ring, the trunks, and the channels the array was drawn to leave. This is the
"a free area is not a free rectangle" error inverted, and the project has
now made that family of mistake six times.

**met1 and met2 under the array are legal and shielded** by the met3 bottom
plate. met3 and met4 over the plates are not. Going UNDER the array is fine;
SURFACING there through a via is not -- which is a different rule, below.

---

## Design rules

**A via owes the MiM its spacing whatever net it is on.** `capm.8` (via2)
and `capm.5` (via3) are GEOMETRY rules between a cut and the capacitor, not
connectivity rules, so unlike a wire's clearance they are not waived by the
cut belonging to the plate's own net. Subtracting own metal from the via
map licensed 24 of the tile's 47 Magic violations. *Fix:* subtract own metal
from the wire map only; the via map always owes the full keep-away.

The general form, worth more than the instance: **a rule between a shape and
a DEVICE is not waived by connectivity; a rule between two WIRES is.** Ask
which kind a rule is before waiving it for a net.

**"Spacing" is three separate relationships**, each with its own constant:

| relationship | where it lives |
|---|---|
| route to block metal | the rasterised obstacle maps |
| route to route | `SELF_MARGIN`, `CONTEST` |
| cut to device | the MiM keep-away on the via map |

Fixing one and leaving the others on an old constant MOVES violations
between categories instead of removing them. Measured: met1 went 4 to 0 in
the same run that met3 went 1 to 4, and the total stayed at 11. **A
redistribution is invisible if you only watch the total** -- always read the
per-category table.

**A clearance equal to the rule is not a margin against the rule.** Growth
of `spacing + WIRE/2` exactly puts a route at PRECISELY the minimum, with
nothing left for quantising a 0.25 um search grid onto a 0.005 um layout
grid. That is a coin flip per route, which is why violations appeared
scattered rather than systematic. *Fix:* strictest applicable rule plus one
grid step. And note `METAL3_WIDE_SPACING` / `METAL4_WIDE_SPACING` (0.4)
exist, are read by `tech`, and were charged by nobody.

**Sub-minimum-width slivers are an alignment artifact, not a routing
decision.** Nothing draws a 0.035 um shape on purpose. Route metal and block
port metal live in different cells, so they only union in the flattened view
a deck reads; unaligned edges leave a thin tab.

*Not yet fixed, and the attempt is instructive.* A morphological close
(grow then shrink) was applied to the ROUTE cell alone and changed nothing:
Magic 20 before, 20 after, same four categories. Of course it did -- the
diagnosis says the tab forms where route metal meets BLOCK metal in another
cell, and a close on one of the two cells cannot reach that boundary. **The
remedy contradicted the diagnosis and was run anyway.** Worth more than the
violations: having correctly identified a boundary between two cells, the
repair has to span both.

*The untried fix was then tried, and it is also wrong.* Per net, union the
route's shapes with that net's own port shapes, close, subtract the ports,
insert the difference. It spans the boundary, it cannot bridge nets -- and
it changed nothing, because **a close fills an ENCLOSED notch and this is an
open STEP**. Rendering it is what showed that: the pad protrudes past the
route's edge with nothing above it, so the "gap" has no far side and no
radius reaches it. Right remedy, wrong SHAPE of defect.

**What the defect actually is, measured.** The grid is 0.25 and no pad edge
sits on it, so a route edge cannot land flush with a pad -- only partway
across:

    phase_gen pad   259.695..260.015   route left edge 259.850   ledge 0.155
    input_sw  pad   238.620..239.000   route left edge 238.850   ledge 0.230

The uncovered strip of pad dead-ends under the 0.30 minimum width. Same net,
same layer, and they MUST merge -- the overlap is the connection, and every
connectivity gate passes throughout. Only the merged polygon's shape is
wrong, so the repair is to land FLUSH: extend the route to the pad's edge
wherever its own edge falls strictly inside the pad.

**A NO-OP IS INDISTINGUISHABLE FROM A FIX THAT DID NOT HELP**, and that cost
three runs here, in three costumes:

| attempt | what it really was |
|---|---|
| close at 0.05 | too small to reach a 0.26 notch; fills 0.10 |
| per-net port close | a close aimed at a step rather than a notch |
| flush extension | never executed: read `sh.box` on a merged POLYGON, got None |

All three returned EXACTLY the count of a run without them, which reads as
"the fix did not help" and was twice "the fix did not run". The third is the
sharpest: the close replaces the route cell's boxes with merged polygons, so
a later loop over `sh.box` silently skips every shape -- an ordering
dependency between two repairs, invisible in the output.

So a repair prints what it did (`flush landings on met3: N`). This is the
file's own rule about measurements applied to FIXES: if a change cannot
report that it fired, a zero effect and a zero execution look the same.

Safe only while every net pair is further apart than the close diameter --
and LVS is what proves it did not bridge, never the argument that it cannot.

---

## Searches and instruments

**A* is complete: if no path is found, the GRAPH is wrong, not the search.**
With four metal layers and free vias there is almost always a path, so
"no path" should be read as an accusation against the obstacle model.

**A refusal must say WHICH refusal it is.** "No path" conflates no start
cell, no goal cell, and a genuine wall between two populated sets. Only the
third is congestion; the first two mean the graph is wrong, and they have
completely different fixes. *Instruments that now exist:* the refusal reports
free start and goal counts; `ROUTE_ONLY` routes one net on an otherwise
empty tile, which separates congestion from geometry in a single run; and
`ROUTE_FLOOD` reports what the search expanded and tallies every boundary
refusal BY THE TEST THAT MADE IT.

**A diagnostic has to model every refusal path, or it reports the ones it
knows and calls the rest geometry.** This cost three wrong diagnoses in a
row on one bug: a flood from the goal ignored `via_blocked` and reached the
whole tile, so the blocks were called walls and a placement fix was drafted;
modelling vias changed 529 cells of 2.67 million; a per-neighbour probe then
reported every neighbour FREE because it ignored `banned`. The repo's rule
is that a measurement has to be able to fail. The corollary: **a confident
wrong diagnosis reads exactly like a finding.**

**An admissible heuristic that is expensive to evaluate is not a speedup.**
Taking `min` over a goal set of 59,696 cells made the A* slower than the
Dijkstra it replaced. Distance to the goals' bounding box is O(1) and still
admissible. 40 minutes to 4.

**Once the wrong object is fixed, every workaround built on it becomes
harmful.** Escape corridors, the label patch and the `allow` set all existed
to tunnel through the shared obstacle map. Deleting all three IMPROVED the
result, after hours spent bridging, pricing and ordering them. When a root
cause falls, audit what was built to compensate for it.

---

## Gates

**DRC and LVS answer different questions and neither is evidence for the
other.** A short is NOT a DRC error: overlapping metal of two nets merges
into one legal polygon and every deck calls it clean. Connectivity is
extraction's to judge; geometry is DRC's. "19/19 LVS clean" and "DRC clean"
are two claims, and quoting one as though it were both is how a tile that is
not legal gets called done.

**A deck that did not run reports zero.** Magic refused the tile on a cell-
name mismatch (`all19.gds` holding `sar_tile_draft`) and only KLayout's four
decks ran, so 11 violations were quoted when the real figure was 47. *Fix:*
name the GDS after its top cell, and check that every deck produced a
report before believing any total.

**A control is one gate, two artifacts, one variable.** Running the same DRC
on the previous layout showed 24 BEOL violations against the current 9 --
so the family being blamed on the newest change predated it and was nearly
three times worse before. Without the control, the next change would have
"fixed" a class that was already improving and taken the credit.

**Blocks first, then blocks-without-routes.** Two controls, a minute each,
and between them they localise any tile violation before a line is changed:

| run | result | proves |
|---|---|---|
| each block alone | Magic 0, four KLayout decks 0 | nothing is internal to a block |
| blocks placed, routes deleted | Magic **0** | nothing is placement or abutment |
| blocks placed + routes | Magic 20 | every violation is route-induced |

Delete the routes instance from the tile GDS and re-run: that is the whole
control. It was run FOURTH, after three repairs aimed at the wrong half of
the geometry, and it would have redirected all three.

**A route is not only where it runs; it is also what it JOINS.** The
`capm.11` metal belongs to `cap_array`, whose own DRC is clean, and it
becomes a violation only once a route exists. When a route lands on a port
its metal unions with the block's into one polygon, and that polygon
inherits the block's proximity to a plate while changing what it is
connected to -- and `capm.11` is spacing to UNRELATED metal3, so
connectivity is half the rule. The route need never approach the plate.

Which is why three fixes in a row did nothing: a waiver, a clearance and a
keep-away all govern where a route may STAND. None of them can see what it
MERGES WITH. Before fixing a violation on metal, check which cell owns that
metal -- query the shapes per instance at the reported coordinates -- and if
the answer is a block whose own DRC is clean, the mechanism is merging or
connectivity, not clearance.

---

## Reading a deck's own report

**A marker is in the coordinate frame of the cell the run blamed.** A
hierarchical DRC run attributes each defect to a cell, and the coordinates
are that cell's, not the tile's. Three of this tile's twenty-two markers came
back against `cap_array`, `inter_block_routes` and `glue`, and `glue` sits at
(282.275, 135.070) -- so its marker, read as tile coordinates, pointed at
(7.80, 7.73), which is deep inside the capacitor array and perfectly clean. A
picture was taken there and reasoned about. `layout/drc_markers.placement_of`
is the translation; `read` applies it, and it says in its own docstring that
passing it is not optional.

**The bounding box of a marker is a locator, not the violating distance.**
The quantity the deck measured is between the two EDGES it reports. One m2.2
marker has a bbox diagonal of 0.7409 um and a gap of 0.0650 -- read as the
defect, the first says eleven times the second. A violation table built from
bbox diagonals says nothing about which defects are near misses.

**The separator between the two edges is the diagnosis.** KLayout writes `/`
for a spacing pair -- two edges on two different polygons -- and `|` for a
width pair, two edges of one polygon facing inward through the material. A
diagonal pinch at a jog and a pad stopping short of a port are
indistinguishable in a table of coordinates and need opposite repairs: the
first wants metal added BESIDE the neck, and filling the span between its
edges adds nothing at all, because that span is already solid.

**Magic's error count is not a defect count, and it says so.** It paints the
SHORTFALL outward from each of the two violating edges, so one spacing defect
comes back as two groups of rectangles. The surviving m2.2 here read as eight
Magic errors against KLayout's one, and the two agree exactly once the paint
is read: both groups are 0.0750 um wide, which is the rule's 0.140 minus the
measured 0.065 gap, and they face each other across that gap. The report's own
footer says "Should be divided by 3 or 4" and had been going unread for weeks
while the raw count was quoted as a number of problems. Before concluding that
two decks disagree, check whether one of them is drawing the same defect twice.

**A filter built from an edge's bounding box drops everything.** A vertical
edge's bbox has zero width, so `Region#interacting` against it returns nothing
and every defect is silently filtered out -- a local re-check of the one
surviving violation reported 0 where the deck reported 1, and the "0" looked
like the repair working. Filter by comparing coordinates, or filter the edge
pairs rather than regions built from them. This is the file's own rule again:
the instrument had no path from the quantity swept to the quantity reported.

**Ask the rule the way the deck asks it, or do not ask.** `m2.2` is not a
spacing check on a region; it is

    huge_m2     = m2.sized(-1.5).sized(1.5).snap(0.005) & m2
    non_huge_m2 = m2.edges - huge_m2
    non_huge_m2.space(0.14, euclidian)

-- a check on an EDGE collection with wide metal's edges removed. A local
rebuild using `Region#space_check` instead called a site clean that the deck
fails, so every "clean" verdict it gave was worth nothing. The fix is not a
better guess: reproduce the deck's own marker list first, site for site, and
only then build on it. `build/deckrule.py` does that and prints FAITHFUL or
NOT FAITHFUL.

---

## Repairing a route

**A router's grid step must clear cut side plus cut spacing, or two cuts on
adjacent nodes break the rule by construction.** `STEP` is 0.28 um; via1
needs 0.15 + 0.17 = 0.32 and via2 and via3 need 0.20 + 0.17 = 0.37. This is
arithmetic, not a tuning parameter, and it is why cut-spacing violations at
block boundaries are systematic rather than unlucky.

**An instrument that disagrees with direct measurement on TWO numbers at once
is not slightly wrong, it is measuring something else.** An offset sweep over
the surviving site reported the landing pad as touching 2 conductors with
0.0000 um2 of overlap, and both were false -- it touches 1, and overlaps it by
0.0833 um2. From those two wrong numbers it produced 65 "clean" offsets and a
recommended move, which was quoted as a result. A sweep's verdict is worth
nothing until its zero-offset row reproduces what a direct query of the same
geometry says; the zero row is free and it is the control.

**A repair's collision guard has to be able to refuse.** The first one here
asked whether a candidate patch could reach a "stranger", where a stranger
was anything the patch did not already touch. A patch spanning the gap
between two conductors touches both, so both counted as its own and the guard
passed -- exactly in the case it existed to refuse. It bridged two nets at
the glue port, all five DRC decks called the tile clean, and LVS went from
234 nets matching uniquely to 233 and a failed pin match. The guard is a
count now: a patch may join metal to ONE conductor of its own layer and no
more. Where that refuses a legal fill the cost is a surviving violation,
which is the failure DD-20 asks for.

**Patches inherit the deck's coordinates, and those are off-grid.** 152.487
and 142.431 are two the deck gave here. Off-grid metal is seen by the FEOL
deck *alone*: one version of this pass cleared eighteen BEOL violations and
drew twenty FEOL ones that four other decks passed. Snap every patch outward
to the grid.

**Sliding a cut is not free: it must stay inside its own enclosure.** A via2
slid 0.180 um to fix one BEOL violation drew fifteen in Magic -- metal2
overlap, metal3 overlap and via2 spacing. The legal centres are the two
metals intersected and shrunk by (half the cut + the enclosure each owes),
and that set is often empty.

**A trim is a straight cut, not the neighbour's outline grown by the rule.**
Those are the same shape a FILL is bounded by, and the wrong shape here: a
grown outline is rounded and follows every jog, so subtracting one gouges an L
or a sliver out of the route. At the glue port it cleared the 0.065 um spacing
defect and drew four m2.1 WIDTH defects in its place -- 0.1150 um twice and
0.0300 um twice -- so the pass correctly refused its own repair and reported
"1 candidate is a gap between two conductors and could not be trimmed". That
read as the geometry being unfixable, and it was not: the same site, cut
straight back to one spacing rule from the neighbour's edge, leaves the tile
with **no metal defect at all** and the route touching the same conductor with
the same 0.0833 um2 of overlap.

The general form is worth more than the fix. **When a repair refuses and the
site looks repairable, suspect the repair's SHAPE before the geometry.** A
refusal that is correct about its own candidate says nothing about whether a
different candidate exists, and a pass that reports only "refused" invites the
site to be written off. Three things were concluded from that one refusal --
that the gap was unfixable, that the tile would ship with one violation, and
that the remaining Magic errors were unavoidable -- and all three were wrong.

**Where no slide is legal, ask whether the cut is needed at all.** The router
drew a via2 onto a connection `strongarm` had already made at the same place.
Dropping it is correct and free -- but only once another cut is shown to join
the same two metal polygons, which is a measurement and not an assumption.

**A width defect cannot be repaired by filling between its edges.** Those two
edges face each other THROUGH the metal, so the span between them is already
drawn. A version of this pass filled it anyway, changed the merged area by
0.0000 um2, and reported seventeen successful repairs. Keep a candidate only
when the layer's own defect count near it actually falls.

---

## Process

**Redirect to a file; do not pipe.** `head`/`tail` report their own exit
status and buffer the verdict away. And a `print` to a redirected stdout is
block-buffered: a 26-minute run showed an empty log, indistinguishable from
a hang, until `flush=True`.

**String-patching a large source file breaks indentation.** It happened
twice in one session, both times loudly at import, producing no GDS. Use the
editing tools for structural changes.

**Extractions cannot run concurrently.** The committed LVS and PEX scripts
`cd` to the repo root and `rm -f ./*.mag ./*.ext`, so two at once silently
read each other's leftovers. Serialise them.


## Grading connectivity

**A conductor is metal on four layers, and `Region#interacting` is a 2D
test.** Kept as one flat region per conductor, a probe answers "yes, this
port is in that conductor" wherever *any* of its four layers runs overhead.
That is a shadow, not a connection, and the two are indistinguishable once
the layers are merged.

Measured on `cap_array`, whose own LVS is clean at 13 devices and 13 nets:
**twelve of its thirteen ports came back in the same conductor**, because
every branch's met3 trunk has `vss` metal beneath it. On the tile it read as
**five shorts the tile does not have**.

**And it corrupted the opposite answer at the same time**, which is the half
that is easy to miss. A port found in the wrong conductor is a port *not*
found in its own, so the same defect also reported **14 of 32 routed nets
broken** where `tile-lvs.sh` reports all 32 whole. One bug, two
contradictory-looking symptoms, and the open count is the one a reader
believes because a routing gate is expected to report routing failures.

The union-find was never wrong. It returns 13 conductors for a 13-net block
and always did; the probe was reading a projection of it. So:

| keep | ask |
|---|---|
| a conductor as metal **by layer** | the probe on the port's **own** layer |

`route-two-layer.certify` had met the same shadow and worked around it --
its comment records `vss` as "one conductor spanning the whole strip" and
takes the *intersection* of what a net's ports touch rather than the union.
The intersection is sound and the workaround is not the fix: the cause was
the flat probe, not the probe's 0.2 um radius.

**The reason it survived is that the gate was too slow to run.** The cut
loop built a fresh `db.Region` for every (cut, piece) **pair** -- tens of
thousands of each -- and did not finish the routed tile in ninety minutes.
So it had never been run on a routed artifact, and a check nobody runs is a
check nobody has validated. A bucket index over the piece bounding boxes
takes the same question to **32 seconds**, which is roughly a 170x speedup
and the difference between a gate and an intention.

**The three controls that make the number mean something**, all of which
must agree before any of them is quoted:

| artifact | whole | broken | shorted | why that is right |
|---|---|---|---|---|
| unrouted draft | 0 | 32 | **0** | nothing routed, so nothing joined and nothing bridged |
| routed tile | **32** | 0 | **0** | agrees with `tile-lvs.sh` net for net |
| tile with one bar drawn between two ports | 32 | 0 | **1** | names that pair and nothing else |

The draft is what makes a *whole* count a measurement, and the bar is what
makes a *zero* count one. Without the bar, "0 shorts" is equally consistent
with a detector that cannot see a short at all -- which is what the first
two versions of this one were, in opposite directions: one reported six
shorts on the unrouted draft, the next eight.

**A short also has to fail the run.** Printing one and exiting 0 makes this
a report rather than a gate, and the entire reason it exists is that DRC
cannot see a short -- two welded nets are one legal polygon, so no deck
objects. See DD-20.


## Coupling rules are not design rules, and nothing in the flow knows that

A MiM plate has metal above it. That breaks no width rule and no spacing
rule, so **all five decks pass it, LVS passes it, and the extraction passes
it** -- there is nothing illegal about it. What it breaks is DD-13, which
bans routing over the array, and DD-19, which declined a common-centroid
comparator layout rather than accept "coupling over the quietest node in the
block". Both are decisions this project made about *coupling*, and coupling
is not a quantity any deck in the PDK evaluates.

Measured on the committed tile, which was green on every gate it had:

| over the plates of | met4 route metal | the net | verdict |
|---|---|---|---|
| `cap_array` | 0.909 um2 | `top`, `b9`, `vss` | exempt -- they terminate there |
| `strongarm` | 1.178 um2 | `force_en` | foreign |

**The exemption is the rule, not a loophole**, and the check was wrong
without it. The top plate has to leave the array somehow and it leaves on
met4 over its own plates; coupling from a net onto itself is not coupling,
it is a little more capacitance on one node, and M3 Step 1 proved a
top-plate parasitic to a fixed potential moves no threshold. The first
version of this check banned met4 over plates outright and **failed on
correct layout**.

**Only met3 and met4 are asked about, and the asymmetry is physical.** The
MiM's bottom plate is met3 and `capm` sits just above it, so met1 and met2
run *beneath* the bottom plate and are shielded by it. This tile has
15.837 um2 of met1 and 6.955 um2 of met2 under plates and none of it is a
trespass.

**Why the router drew it.** Its only plate keep-out is `capm.11`'s, which is
a metal3 *spacing* rule. met4 -- the layer the coupling rule exists for,
about 0.19 um above `capm` with nothing between -- was barred by nothing.
Two different constraints sharing one word, with only the one a deck could
check enforced. And the obvious correction is wrong too: a blanket met4 ban
traps `top` inside its own comb, which the router's own comment records
discovering. The ban has to be *per net*.

**Size it from the PDK, not from a habit.** `sky130A.tech` renders via3
spanning z 3.6311..4.0211, so the met3-to-met4 gap is 0.390 um, and `capm`
is 0.200 um thick on met3 -- leaving 0.190 um. C = eps0*3.9*A/d = 34.53 aF
per (um2/um). That is an upper bound: it charges the whole overlap as
plate-to-plate and a 0.085 um sliver at a plate edge is mostly fringing.

**And the aggressor decides the severity, so name it before alarming.**
`force_en` is a mode pin a register writes once, so what it couples onto
xp/xn is a fixed offset while that mode is on, not a disturbance on any
decision -- and DD-13 exempts the DFT modes from accuracy claims. Had the
same metal belonged to a bit line it would move on every trial. The first
estimate here was quoted before the nets were identified and it was the
alarming reading of a benign fact.

## Two failures of the same shape, one level up from the geometry

Both were found by auditing the gates rather than the layout, and neither is
about routing at all:

* **A gate keyed on an artifact it did not require.** `route-connected`
  printed `routed: ... is not built` and **exited 0**, because every verdict
  read a dict entry that only exists once the file has been read. "Not
  built" and "47 of 47 whole" were the same exit status. Worse, the same
  `continue` could waive the unrouted *draft* -- the positive control, the
  only thing establishing that the check can tell a route from no route.
* **A quantity measured, printed, and left out of the `return`.**
  `route-quality` computed off-grid geometry and cut enclosure, printed
  both, and graded neither. Off-grid was seen by one deck of five on the
  comparator, and nothing in the Makefile DRC'd the tile, so a router
  emitting every segment on a 2.5 nm boundary would have passed here,
  passed four decks, and never been asked by the fifth. The one test
  covering it was also the one test in its file that discarded `report()`'s
  return value.

The rule both answer to is this file's oldest: **a measurement has to be
able to fail.** A gate that cannot fail on a missing input reports the
instrument, and a gate that prints a number it does not grade is a
description wearing a verdict's clothes.

## The via pads were already centred, and three instruments said otherwise

Asked to make the routes "a little nicer so the contacts have less
resistance", because several views show a trace entering a via pad
off-centre and a step where the pad is wider than the wire. Both are real on
the screen. Neither is a defect, and establishing that took three wrong
measurements in a row -- all of them mine, all of them the shape this file
keeps recording.

**What the layout actually is.** Measured per polygon, on the transverse
axis only: **357 of 358** cut-in-its-own-pad measurements are centred to the
database unit, and the single exception is one via2 in met2 at 0.0375 um.
Every one of the 180 cuts is fully covered above and below, and every one
carries at least 0.120 um of enclosure against a 0.040 to 0.065 rule, which
is 1.8x of margin on the one quantity here that two different masks share.

**The three instruments, worst first.**

* **A bounding box across a thin band is not a width.** The first probe took
  the band's bbox and so swept in every unrelated conductor it crossed,
  reporting a met2 "pad" 2.355 um wide where the polygon holding the cut is
  0.490. It produced "22 sites off-centre by 0.0475 um", a number with no
  referent, and two passes were written against it.
* **The span along a trunk is not an offset.** The second probe measured
  both axes, so a cut sitting anywhere in a 3.245 um run reported 1.3775 um
  of "offset". Only the axis ACROSS the wire means anything.
* **A pass can be right about a quantity nobody is looking at.** The first
  repair squared each pad about its CUT, reported ten repairs, and moved the
  measured quantity not at all -- the pads it squared were already centred on
  their cuts. Retargeted at the wire centreline it drew twelve and made
  things WORSE, 357 of 358 centred down to 356, introducing a 0.0700 um
  offset that was not there and a 0.1928 um2 trim that `fill_notches` had to
  take back. Reverted.

**What is genuinely off-centre is the 16 macro landings**, by up to 0.140 um
-- which is `STEP`/2 exactly, so it is grid quantisation and nothing else.
And it costs nothing, for a reason worth stating because it is not obvious
from a picture: **a same-layer landing is one mask.** The route's met4 and
the macro's pin stub are both GDS (71, 20), so they merge into a single
polygon -- there is no contact, no contact resistance, and no misalignment
possible between them. The merged cross-section is 0.300 um, the route's own
wire, and it occurs BELOW the junction. Centring all sixteen is worth
**0.45 ohm** at 0.056 ohm/sq, against nets of tens of ohms behind a 500 ohm
pin: 0.05% of `dac_b[0]`'s trunk.

**So the lever for resistance is wire width and not pad geometry.** 0.300 um
is exactly `METAL3_WIDTH_MIN`; 0.36 would take 17% off every trunk, which is
three hundred times what squaring every pad in the tile can buy. It is held
at 0.300 until antenna is measured, because antenna ratios are a function of
metal area and that gate does not exist yet.

The general form, and it is the oldest rule here pointed at a new target: a
cosmetic complaint is still a measurement problem, and "make it look right"
needs a metric that can fail before it needs a pass that can draw.

## A landing is ragged when its port is off the router's grid, and only then

**The symptom** is visible before it is measurable, which is why it outlived
every gate: at a block or macro landing the outline steps twice -- the route
hanging off one side of the port stub, the stub off the other. Nothing in
DRC, LVS, the connectivity extraction or `route-quality` has an opinion
about it, because it is legal, connected metal.

**The cause is two coordinate systems, and the question that found it was
"why are most of them flush?"** The router lands on a `ROUTE_STEP` = 0.28 um
grid; a block's port is wherever that block's generator put it, on no grid at
all. So a route-to-route junction is flush BY CONSTRUCTION -- both sides came
off the same grid -- and only a route-to-PORT junction can be ragged.
Counted on the committed tile:

```
  port centre ON  the 0.28 grid    11 junctions   10 flush
  port centre OFF the 0.28 grid   119 junctions    1 flush
```

The worst residual is 0.140 um, which is `ROUTE_STEP`/2 exactly -- the most a
grid and a non-grid can disagree by. Nothing was wrong with the router.

**What can and cannot be done about it without a re-route.** The riser cannot
be MOVED: its position is the search's, and translating it drags the via cut
out from under its enclosure. So the repair can only add, and what it adds is
width -- the landing run grows until it spans the union of itself and its
stub, which makes ONE edge a single straight line and leaves the other
stepped by the same residual. Half the defect, no re-route. The other half is
a router change: land the final segment on the port's axis rather than the
nearest track.

**What it measured**, on 62 widened runs, at met1-met4 `max`-corner sheet
resistance:

```
  series resistance of the landing runs   53.294 -> 40.338 ohm   (24.3% less)
  metal added                             15.688 um2
  route-quality notches                   19 -> 16
```

All four gates re-pass. The 13 ohm is worth keeping in proportion: the whole
`dac_b[0]` trunk is 52.8 ohm, and these are SAME-LAYER landings, so route and
stub are one mask -- they merge into one polygon and there is no contact, no
contact resistance and no misalignment between them. The extra metal buys
cross-section on a short run. It is not a contact fix, and the lever for
resistance is still wire width.

**How much of it is flush, counted edge by edge -- and only where flushness
is DEFINED.** A junction has a flush question only if the route and the port
run the SAME direction, so they share a transverse axis and their edges could
be collinear at all. Of 133 route-to-port junctions, 53 cross at a right
angle and 24 cannot be probed or have no run clear of their own overlap,
which leaves 56 gradeable and 112 edges (`build/rq2/census2.py`):

```
                                      stepped edges   both edges   median
  before any widening                     108 / 112        52       0.070
  after flush_landings                     52 / 112         5       0.100
  after both conductors vote on axis       49 / 112         2       0.075
```

By mechanism, which is what says whether a lever exists at all:

```
                               before widening    now
  port wider than the route           34            1
  equal width, merely offset          16            0
  route wider than its port            6           46
```

**The first version of this table was wrong, and the way it was wrong is the
fourth instance of this file's oldest trap.** It graded all 133 junctions,
perpendicular ones included, and so reported the two largest "defects" on the
tile at 0.555 and 0.475 um -- both of them a bar correctly overhanging the
riser it lands on. The rule had already been written here once: the
transverse axis is the one the ROUTE is narrow on. What it missed is that
**BOTH conductors get a vote**. Where they disagree the junction is a right
angle, there is no shared axis, and the port's extent along the route's
narrow axis is an end overhang rather than a width.

That was not only in the probe. `flush_landings` chose its axis the same way,
so it had WIDENED six landings to match a bar's overhang, and the only thing
holding back the rest was `FLUSH_MAX` -- a bound aimed at grid offsets, which
was catching right angles by accident. Checking the axis directly removed
1.29 um2 of metal the repair had no reason to add, and freed the bound to be
the one DD-20 asks for.

**What is left is a width difference between two cells, and no router change
reaches it.** All 46 remaining stepped junctions are the route being wider
than its port: a landing pad meeting a narrower pin stub, worst 0.425 um
where a 0.745 um landing meets a 0.320 um stub in `glue`. Adding metal cannot
close it, because the route is already the larger shape.

**Two router changes were written for it and both measured flat**, which is
worth more than either would have been. The port bridge spans the union of
the port-centred wire and the track-centred one, and so does the corridor bar
from the port to the first grid cell; both were redrawn on the port's own
axis with the residual pushed to a route-to-route jog. The census moved 52 ->
53. The landing actually carrying the step is a **via pad centred on the
track** -- 0.490 um wide at 282.555..283.045 against a 0.300 um stub at
282.750..283.050 -- which neither path draws, and which centring would not
make flush either, since a 0.490 pad on a 0.300 stub steps whatever you do.
Both were reverted. **Confirming a mechanism is not confirming it is the
mechanism running**: the arithmetic reproduced the measured 0.400 um exactly
and was still the wrong emitter, because two code paths had the same shape.

The lever that would reach it is widening the blocks' pin stubs, which is a
change to block generators rather than to the router, and is its own piece of
work.

**Three probes failed before one worked, all the same way.** Each reported a
property of the instrument as a property of the layout:

| probe | what it reported | why |
|---|---|---|
| bounding box of a thin band | a met2 pad "2.355 um wide" | the box swept in every conductor the band crossed; the polygon holding the cut is 0.490 |
| span chosen by the junction's aspect | a riser's 2.6 um of LENGTH as its width | the transverse axis is the one the ROUTE is narrow on, not the one the overlap is narrow on |
| width read at the junction centre | "0 landing runs widened", after 63 were | inside the overlap the port supplies the metal, so no repair can show there -- it has to be sampled OUTSIDE |

The third is the sharpest, because it ran AFTER the fix worked and said the
fix had done nothing. A measurement taken where the quantity cannot vary
reports zero and looks like a result. `_run` refuses when its extent
saturates the probe window, for the first of these; the other two are a
comment at the axis choice and at the sample point.
