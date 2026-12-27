# Dead ends

Things tried on this tile that did not work, with the measurement that killed
each one. **Read this before proposing a fix to routing, the floorplan or a
port escape.** Every row cost real time; several were tried twice because the
first attempt was recorded only in a commit message.

A dead end is recorded with the number that killed it, not with a verdict.
"Did not help" is not reusable; "13 whole, DRC 187 against 13 whole, DRC 136"
is.

---

## 1. Inter-block routing

The grader throughout is `make route-connected`, which extracts the written
GDS and counts nets *electrically whole*. The unrouted draft reads 0 whole,
so a whole net is the router's doing. **Always quote whole-count and DRC
together**: four of the rows below improve one and wreck the other.

| attempt | whole | DRC | why it failed |
|---|---|---|---|
| greedy, overlap forbidden | 15 | 702 | drawn geometry ignored the rules it was routed against |
| charge the keep-away halo in the negotiation | 13 | 136 | correct, and not the problem -- see below |
| forbid cell sharing on the final rounds | 12 | 144 | cost two nets, fixed nothing |
| draw the escape corridor rather than free it | 13 | 343 | `escapes` certifies one wire, not twelve beside each other |
| traverse the corridor rather than draw it | 8 | 134 | lost five nets, same violations |
| alternate escape layers through the stack | 13 | 187 | moved congestion instead of removing it; `m4.2` 67 -> 124 |
| **fan the array's ports out at the block** | 13 | **38** | **this is what worked** |

**The lesson, and it is the expensive one.** The first six all addressed
contention *between routes*. There was none: locating every violation showed
**all 132 were inside blocks and zero between them**. Five schemes moved the
count by at most 2 in either direction; one change at the block moved it by
98. The array's ports were on a 0.510 um pitch where two minimum-width wires
need `METAL3_WIDTH_MIN + METAL3_SPACING` = 0.600, so every escape was illegal
by construction and no router could have legalised it.

**Before tuning the router again, locate the violations first.** It is one
query -- read the coordinates out of the DRC XML and test them against each
block's placed bounding box. It overturned four rounds of work.

### Also dead, on the same subject

* **Routing `top` out on met4 to the right.** It crosses the supply stripe
  lane at x 190.8..198.14 and merges into a stripe -- a short that **no DRC
  deck reports**, because overlapping metal of two nets is one legal polygon.
* **A via3 from `top` down to met3 between plates.** Needs about 2.98 um
  against a 2.08 um row gap.
* **Trimming a landing pad to the die edge.** 0.300 x 0.490 is 0.147 um2
  against `METAL3_MIN_AREA`'s 0.240. Sliding the pad instead keeps the area
  and costs a `via3.4` and an `m4.3`, because the slide that preserves via
  enclosure is at most 0.055 um and the overhang needs 0.245. **A port whose
  centre is on the die edge cannot be contacted at all** -- its block has to
  inset it.

---

## 2. The floorplan

| attempt | result | why it failed |
|---|---|---|
| corner-point search over all 46,080 arrangements of six blocks | closes at 70, 65, 61 | sound, but see the caveat |
| the same search with the glue added, seven blocks | **nothing fits** at 70, 65 or 61 | weak negative -- the search cannot reach every arrangement |
| fold the glue from two rows to six | **1.60x worse**, 5,737 -> 9,167 um2 | folding adds a metal4 channel per row pair and a guard ring per supply |
| synthesise the glue into the digital macro | boundary 19 -> 17 nets | `phi_conv` is the analog generator's *self-timed* output; carrying it across the tile and back defeats DD-11 |
| uniform 0.380 clearance between every pair | nothing fits | 0.215 between array and input switches is **measured clean abutted**; it is the gap, not a floor |
| 1.200 (`capm.2b_a`) from every MiM-bearing block | nothing fits | that rule binds on geometry, not block identity; phase_gen to comparator runs at 0.170 |

**The corner-point caveat, which cost a wrong placement.** It places each
block at the lowest free corner, so a block sits high only if everything else
is placed below it. "DAC switches on top" is outside the class it enumerates
-- and that is the arrangement the tile actually uses, because it is 1.9 um
from the macro pins that drive ten of the sixteen boundary nets. Exact for
the packing it explores is **not** exact for the problem.

**And the error that keeps recurring: a free area is not a free rectangle.**
Six instances now -- the array's pitch in `docs/floorplan.md`, the capacitor
band in DD-19, the DAC switch block twice, the band above the comparator, and
"the glue fits 135.7 x 94 beside the array", which is where `input_switches`
and `phase_gen` already sit. **Always ask where the rectangles are.**

---

## 3. Instruments that reported themselves

Each of these produced a confident wrong number. The repository's own rule --
*a measurement has to be able to fail* -- is in CLAUDE.md with fourteen more.

* **A router whose congestion counter marked only the centreline.** Two
  routes one grid step apart share no cell, so nothing was ever reported as
  contended while they were drawn 0.5 um apart against a 0.6 um rule.
* **A DRC run on the previous run's GDS.** The router crashed on a variable
  shadowing a function, wrote nothing, and the next step measured its
  predecessor and reported 343 as a fix. **The tell was DRC identical to the
  digit after a substantial change.** The pipeline now deletes the GDS first
  and asserts it exists.
* **Six clean DRC runs on a file holding zero shapes.** Cells were referenced
  across gdspy libraries, so the references were written and the cells were
  not. **The tell was free and unread: a negative bounding box.**
* **A density figure borrowed from another block.** 128.7 um2 of "device
  area" for the comparator appears in no test and no artifact; its real bare
  channel area is 10.500. A test written to hold the correction divided the
  footprint by the borrowed constant and asserted the quotient -- arithmetic
  on its own input, so it could not fail.
* **An off-die bounding box, printed and not read.** 335.12 x 225.91 against
  a 334.88 x 225.76 die sat in the same output as the shape count used to
  confirm the macro was present.
* **A raw `klayout -b -r sky130A_mr.drc` call.** Reports `feol: false
  beol: false` -- every rule section off -- and 0 violations on anything.
  Use `sak-drc.sh` and read the switch lines out of the log.

---

## 4. Things believed from prose and then measured false

* The digital macro is **not** absent from the merged tile. It has always
  been there via `tile_draft.digital()`, which reads
  `54-klayout-streamout`; the magic streamout path was checked instead.
  Verified: 168,549 polygons and 23,441 um2 above y 155.76.
* `template.DIE` does not exist. It is `template.die_area()`.
* `GATE_GAP` = 1.4 does not transfer between blocks. The glue needed 2.6 at
  two rows and 3.2 at six.
* The simulated-annealing gate order loses to plain netlist order on the
  glue by **1.65x** (376.10 um against 620.89). Parameters tuned on 26 gates
  miss at twice that. Second block where this happened.

---

## 5. Router parameters, four changes that did not beat 38

The best measured state is **13 of 16 nets whole at 38 violations**. Four
parameter changes were measured against it and none won. Recorded because
each looked correct when proposed, and two were derived from a diagnosis that
was itself right.

| change | whole | DRC | why it lost |
|---|---|---|---|
| contention radius sized off the wire (1 cell) | 11 | 118 | the router draws pads, not bare wires |
| obstacle growth sized off the pad | 13 | 52 | an obstacle seals a channel; a price only discourages |
| forbid cell sharing on the final rounds | 12 | 144 | cost two nets, fixed nothing |
| alternate escape layers through the stack | 13 | 187 | moved congestion; `m4.2` 67 -> 124 |

**The asymmetry is the reusable part.** `CONTEST` (route against route) is
sized off the **pad**, because over-charging a price is nearly free -- a route
pays more and still gets through. `clear` (route against obstacle) is sized
off the **wire**, because an over-grown obstacle is a wall: it removes the
escape channel entirely and the detour collides with something else. Sizing
both off the same dimension is wrong whichever dimension is chosen.

**And the diagnosis that produced two of these was correct.** Classifying
every violation by which shapes sit at it gives 32 route-against-block, 3
route-against-route, 4 unattributable (the blocks are clean alone and clean
placed together unrouted, so those are probe artefacts). That is a true
statement about where the violations are, and *neither* repair derived from
it worked. A correct diagnosis does not imply the obvious remedy.

### What this means for where to spend effort

The remaining violations are not a search problem and not a block problem.
Two structural items are known-good and neither has been done:

* **The digital crossing has no room.** The band between the DAC switches and
  the macro is **1.905 um** at a 70 um digital half, and a met4 wire plus
  clearance is about 0.9 um, so the sixteen boundary nets cannot physically
  cross it. At 65 um it is 6.905 um. `h65` is already hardened and verified
  clean -- all 72 steps, Magic DRC 0, KLayout DRC 0, LVS circuits match.
* **The glue must be distributed, not placed.** No digital split rescues a
  monolith: 99.0% of the strip at 65 um, 96.6% at 61. DD-13 already puts
  `dac_b` buffers at the array edge, and the glue is ten identical per-bit
  slices feeding exactly those drivers.

## Router pricing (all measured on `build/tile/sar_tile_routed.gds`)

| change | KLayout | Magic | verdict |
|---|---|---|---|
| price on use, `present` (committed) | 41 | 198 | the baseline |
| price on over-use, `max(0, present - 1)` | **64** | **341** | **worse, and it is the textbook form** |

PathFinder defines its congestion cost on occupancy *beyond* capacity, and a
cell's capacity here is one net, so `present - 1` is correct and `present` is
not. It loses anyway, by half again on one deck and 1.7x on the other.

**Because spacing is never hard-enforced in this router.** Nothing refuses to
draw two routes too close together -- the obstacle map holds routes off
*block* metal, and route-against-route is held apart only by the price. So
charging use rather than over-use was doing two jobs and the second was
load-bearing: making the congestion term correct deleted the spacing
constraint along with it.

The lesson is not about PathFinder. It is that **a term can be wrong on its
own axis and load-bearing on another**, and replacing it with the right one
removes a function nobody wrote down. Before taking the textbook term, make
spacing a hard constraint -- refuse a cell another net's halo occupies rather
than pricing it -- and then re-measure.

Not tried, and the natural next step: a hard spacing constraint in the final
round only, so the negotiation stays soft and the drawn result is legal.
