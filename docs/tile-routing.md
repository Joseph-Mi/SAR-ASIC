# Inter-block routing on the analog tile

What `scripts/route-two-layer.py` draws, how it is graded, and what every
past failure turned out to be. When a route refuses or a deck complains,
read `routing-lessons.md` first -- it is the symptom-to-cause table. This
document is the contract.

## What it draws

Nineteen nets between the six analog blocks, on metal1 through metal4 with
vias between neighbours. The result is a cell, `inter_block_routes`,
instanced into the tile beside the blocks; the tile holds no flat geometry
of its own, so **every violation it has is an interaction between two
cells**, and that is worth knowing before suspecting a block.

```
  19 nets   b0..b9 bd phi_bot phi_bot_n phi_top top vcm vdd vref vss
  1479 um of route, 74 vias
```

The remaining sixteen nets -- `dac_b[0..9]`, `cmp_clk`, `cmp_out`,
`cmp_out_n`, `force_hi`, `sample`, `vin` -- have one analog terminal each
because the other end is the digital macro, and `tile-lvs` lists them as
"not checkable here". That list is read out of its own run rather than
recalled: this paragraph said eighteen and named `bit_dac[0..9]`,
`force_en`, `phi_conv` and `phi_dac`, none of which the script prints.

**They are checkable, and `make tile-boundary` checks them.** Not as a
circuit -- the far side of that boundary has no netlist in this
repository -- but as CONDUCTORS: the macro is stripped to interconnect,
its 60 pin labels are graded beside the blocks' 100 terminals, and
union-find over Magic's `.ext` says which share a node. Two labels of
different nets on one node is a weld, which is the one defect that hides
there, since DRC cannot see a short and `tile-lvs` compares against
`xschem/sar_analog.sch`, which has no macro on it.

So "not checkable here" is a statement about that script's scope. It was
also a hole until this gate existed, and two narrower ones remain: a weld
to a macro net reaching no pin has no label to collide with, and a tile
built against the wrong macro is self-consistent. `make tile-lvs-flat` is
the stub for both.

## How a candidate is graded

**DRC and LVS together, never one.** This is DD-20 and it was paid for
three times in one session: three repairs each read Magic COUNT 0 on five
decks -- a perfect score -- while LVS reported seven bit lines and `vdd`
welded together. A short is legal geometry, because two overlapping wires
merge into one polygon and one polygon breaks no rule.

```
  sh scripts/tile-lvs.sh          GDS=<gds> OUT=<dir>
  sh scripts/tile-boundary.sh     GDS=<gds> OUT=<dir>
  sak-drc.sh -b -w <dir> <gds>
```

Two cheap controls localise any violation before a line is changed:

| run | what it proves |
|---|---|
| each block alone | nothing is internal to a block |
| blocks placed, `inter_block_routes` erased | nothing is placement or abutment |

Both read zero today, so anything that appears is the router's.

**The GDS filename must match its top cell.** Magic skips the file
otherwise -- `[ERROR] GDS top cell does not match` -- and the summary still
prints, so four decks get quoted as five. The top cell is
`sar_tile_routed`, which is why `route-two-layer.py` renames the top cell
to the output file's stem before writing it.

**Magic's `COUNT` is not a violation count.** The report prints
`Should be divided by 3 or 4` on the next line. A count of 20 is about five
violations. Every figure quoted from it in this repository's history was
inflated fourfold until that line was read.

## The current state

```
  19 nets drawn, 0 failed, 1479 um, 74 vias
  whole 19, OPEN 0, SHORTS 0, circuits match uniquely
  Magic COUNT 0
  KLayout beol 0, feol 0, pincheck 0, zeroarea 0
```

**That block does not say which run produced it**, and it is now a memory
rather than a measurement: `docs/tile-routing.md` was last written at #112
and the router was changed at #113, after the figures were taken, so the
length and the via count belong to an artifact the tree no longer produces.
Recording a state without the input it was measured on is the
committed-artifact defect `.claude/CLAUDE.md` keeps a list of, and DD-17's
`block_baseline.txt` carries a digest of its inputs for exactly this reason.
Re-measure before quoting these two numbers.

Not run on the tile, and therefore not claimed: **PEX, antenna, ERC,
density, extraction**. Routing, DRC and LVS being clean is three gates of
about six.

All four run **per block** now -- `make pex-*`, `make antenna`, `make erc`,
`make density`, each with a layout built to fail beside it -- and that is
not the same claim. The comparator's three joined net pairs were clean on
five decks at block scope and only an extraction's net count disagreed; a
tile is where blocks meet, so it is exactly the scope a per-block pass
cannot speak for. `docs/glue-layout.md` has what each of the three newer
checks turned out to be, which is less than the names suggest in two cases
and more in one.

Each gate asks something no deck in this project's DRC flow asks, and each
reports a clean layout by printing nothing -- which is why each has a
control that must fail first:

| gate | command | what no deck here asks |
|---|---|---|
| antenna | `make antenna` | Magic's ten rules, reached by `antennacheck`, which the DRC flow never issues |
| floating metal | `make erc` | `m1.x`..`m5.x`, behind `-rd floating_met=true`, which the deck defaults to false |
| extraction | `make extract-check` | `extract warn` and `labelcheck` -- a duplicate node is an OPEN that LVS sees only where the net reaches the schematic |
| density | `make density` | the PDK's deck, which `sak-drc.sh` runs only at `-l regular` and every call here takes `macro` |
| PEX | `make pex-tile` | the inter-block wire, the one parasitic no block extraction can see |

Neither of the first two is ERC, and nothing here is: sky130 ships **no ERC
deck at all** -- five DRC decks and one LVS deck, none stating an electrical
rule, `erc` in magic returns "invalid command name", and the nineteen
matches for "erc" in `sky130A.tech` are the word "interconnect".

Three cautions, each of which cost a measurement. **`antennacheck`'s
feedback is the outline of each violating region, one box an edge** --
counting entries there reports 34 where `antennacheck debug` reports 2.
**The density deck does not clip its numerator to its denominator**: it
divides metal summed over the whole layout by the area of layer 235/4,
which in this tile belongs to the imported digital macro, so it answers with
the analog strip's metal over the digital half's area. And **the cell Magic
loads is not the file's name** -- `load` on a name the GDS does not carry
creates an EMPTY cell and the run reports nothing to extract, which is
indistinguishable from a clean block, so `extract-check.sh` and
`comparator-pex.sh` read the top cell out of the file.

## Geometry the router has to respect, and why each is not obvious

**Clearances are per layer, and "spacing" is three different
relationships.** Route-to-block is an obstacle map, route-to-route is
`SELF_MARGIN` and `CONTEST`, and cut-to-device is the MiM keep-away on the
via map. Fixing one *redistributes* violations rather than reducing them:
one change took m1.2 from 4 to 0 and m3.2 from 1 to 4, with the total
unmoved. Watch the categories, never the total.

**A rule between a shape and a device is not waived by connectivity; a rule
between two wires is.** So a via owes the MiM its spacing whatever net it
sits on, while two wires of one net may touch.

**An exemption stated over a region must be eroded by half the drawn
width**, because passability is tested at a cell centre and metal is drawn
as a width. The same arithmetic, sign reversed, says a region a route must
AVOID grows by that half-width: the MiM keep-away was added raw against a
0.49 um via pad, and a pad whose centre cleared the boundary reached
0.035 um inside it.

**The grid is finer than the met3/met4 spacing rule**, and that is a
same-net defect no connectivity gate can see:

```
  STEP 0.25, WIRE 0.30, met3 spacing 0.30
    1 track apart: centres 0.25 -> overlap 0.05, merge, legal
    2 tracks     : centres 0.50 -> GAP 0.20, under 0.30, VIOLATION
    3 tracks     : centres 0.75 -> gap 0.45, legal
```

`SELF_MARGIN` and `CONTEST` are both 3 tracks, so different nets are never
in that window. A net's own two segments are. The close at the end of the
writer fills those notches, sized per layer by the rule it must satisfy --
0.155 for met3/met4, 0.075 for met1/met2 -- bounded above by the 0.45 that
`SELF_MARGIN` guarantees, so it can fill a notch and cannot bridge a net.

**The grid is not aligned to port geometry either**, so a route edge lands
partway across a pad -- pads sit at 259.695 and 238.620 -- and the
uncovered strip is under minimum width. The fix is a right angle at the
corner, `LEDGE_FILL` deep, collision-checked against every other net's
metal before it is drawn. It refused 8 candidates on the run that closed
the tile, and those 8 are the bars that welded the bit lines in three
earlier attempts.

## Rules for changing any of this

**Bound a fill by the feature, not by the shape it attaches to.** A ledge
wants a right angle one minimum width deep. Running the fill to the route
shape's far end gives a bar, because that shape is a trunk tens of
micrometres long: 52, then 47, then 182 um, where a corner needs
0.126 um2.

**Measure what a repair ADDED, largest piece first**, against the last
artifact that passed both gates:

```
  (after - before) as a region, per layer, sorted by area
```

A total hides one long bar among many small patches. 3.066 um2 in 31
pieces is a repair; 142 um2 with a 182 um piece is a short waiting for LVS
to find it.

**A repair prints what it did.** A fix that silently did not run reports
exactly the count of a run without it, which reads as "it did not help".
That happened twice here, once because the close had already turned the
cell's boxes into merged polygons and `shape.box` is None for a polygon, so
a later loop skipped every shape. Hence `N drawn, M refused`.

**A search window must be at least as wide as the rule it is testing.**
Looking for metal near a plate in a 2 um box, for a rule that reaches
1.34 um from an edge outside that box, returns "nothing there" -- and reads
exactly like evidence. Five repairs were argued from that one.

**A\* is complete, so "no path" is an accusation against the obstacle
model, not the search.** A refusal must say which refusal it is: no start,
no goal, or a genuine wall.
