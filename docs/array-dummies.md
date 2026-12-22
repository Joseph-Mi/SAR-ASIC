# The array's dummies, and what LVS needs of them

Written before implementing, because the cheapest option changes the
schematic and the conventional one changes a frozen symbol.

## What forces the question

Running device LVS for the first time (`sak-lvs.sh -m`) reported the circuit
correct and the comparison unclean:

```
sky130_fd_pr__cap_mim_m3_1 (1207->12)  |  sky130_fd_pr__cap_mim_m3_1 (1024->11)
Device classes cap_array and cap_array are equivalent.
Final result: Top level cell failed pin matching.
```

The 183 perimeter and filler dummies extract as real capacitors on nets the
schematic does not have. They are not stubs: a `dummy` cell carries the same
seven polygons as `branch_0`, capm and both contacts included, so each one is
a fully formed MiM that is simply not routed anywhere.

## Two facts that narrow it

**A MiM has no bulk terminal.** The device is
`.subckt sky130_fd_pr__cap_mim_m3_1 c0 c1 mult=1` and its body is one
capacitor between those two nodes. Both plates are metal, sitting on oxide
above the substrate. There is no body, no well and no substrate contact to
tie a dummy to, the way one would tie an unused transistor's bulk. Whatever a
dummy connects to has to be a net brought to it.

**The array block has no rail.** `plates.terminals()` is the upper plate and
the bottom plates and nothing else -- no `vdd`, no `vss`. The tile's sheet has
them one level up. So "tie the dummies to ground" is not a routing change, it
is a new terminal on a symbol whose port order is frozen.

## The options

### A -- describe the dummies in the schematic
Add an element to `cap_array` for the dummies on an isolated net, so both
sides agree that they exist and are connected to nothing.

* The layout does not change. `array_check.py` already asserts the dummies
  stay isolated, so this makes the schematic say what the design already
  deliberately does, rather than changing the design to suit the checker.
* Cheapest by a wide margin, and the only option that does not touch the
  frozen boundary.
* Leaves 183 floating plates. For a MiM that is less alarming than it sounds
  -- there is no gate to damage, so the antenna argument that forces ties on
  transistors does not apply -- but floating metal is still the thing a
  reviewer asks about, and it cannot be measured by anything here.

### B -- tie the dummies to a new declared port
Route every dummy's bottom plate to a new terminal, tie its upper plate to
the same net so the device is shorted and contributes no capacitance, and let
the tile tie that terminal to `vss`.

* The conventional answer, and the one a production flow would take: inert
  because shorted, visible to LVS, and nothing floats.
* Costs a terminal on a frozen symbol. It would have to go last in
  `plates.terminals()` to disturb the least, and `cap_array.sym`,
  `sar_analog.sch` and the tile's wiring tests all move with it.
* Costs routing in a block whose pitch is already the thing that decided the
  floorplan (DD-17's interleaving buys rows; this would want more).

### C -- short each dummy locally, to nothing
Via-stack each dummy's upper plate to its own bottom plate, no external net.

* No new port, and the device becomes a capacitor whose terminals are one
  node, so it contributes nothing electrically.
* Does not actually fix the LVS mismatch: the shorted pair is still a net the
  schematic has never heard of. It converts 183 two-node mismatches into 183
  one-node mismatches. Rejected unless netgen is also told to drop shorted
  devices, at which point option D is the honest version of it.

### D -- tell netgen to ignore them
Exclude the dummy device class in the netgen setup.

* No layout or schematic change at all.
* It is the "turn the check off" answer, and it turns off more than the
  dummies: a dummy accidentally shorted to a live branch would stop being
  reportable, which is the one failure a dummy can actually cause.
* Rejected on this project's own rule -- a measurement has to be able to
  fail.

### E -- tie the dummies to `top`
They already sit beside the met4 spine, so this needs no new port.

* Rejected on DD-13. It hangs 183 plate-to-substrate parasitics on the
  floating node the whole shielding argument is about, which is the one node
  in this design that cannot afford them.

## Decision: B, implemented

Both the memo's own reasoning and the proposal that replaced it were wrong
once, and the measurements are what caught each.

**The ring is not the guard ring.** This memo argued that the tie and DD-13's
guard ring are one structure and that B should therefore wait for it. They
share an outline and nothing else: a guard ring is a tapped diffusion ring in
silicon, and this memo's own second section establishes that a MiM has no
substrate contact at all. The tie is metal1 and metal2 on bottom plates. It
costs 0.510 um of width; the guard ring is built separately and afterwards,
out of the 3.720 um of height this tie deliberately does not spend.

**And the twelfth trunk would have shorted every dummy to the LSB.** The
replacement proposal was one more trunk at one more lane index. The row pitch
is exactly `n_bits + 1` track pitches, so a twelfth lane lands *on the next
row's lane zero* -- same layer, same y, no gap -- which ties all 183 dummies
to branch 0, the single-unit LSB, the most destructive target available. It
is DRC-clean in Magic and all four KLayout decks, because two metal1 wires of
equal width at one y merge rather than violate a spacing. Only
`layout/array_check.py` sees it. It was built and extracted before it was
believed.

What is built instead takes a **free reserved lane**: every row's channel
reserves eleven and the busiest uses eight, so the tie needs no new lane and
no pitch changes.

### What it is

* Each dummy's two plates **shorted to each other** on metal4 --
  `add_dummy_short`. There is no via3 down from capm, so a second via3 lands
  on the bottom plate's own metal3 and a strap carries it to the upper pad.
* All 183 brought to one net as a **ring** -- `route_dummy_tie`: two metal2
  spines on the dummy columns' own contacts, one metal1 track along each
  all-dummy row, one segment per row of interior fillers. 586 um of metal
  under the plates against 4627 um for a track per row.
* `vss` appended **last** to `plates.terminals()`, so every existing terminal
  keeps its index.
* One element on the sheet, `m=183`, both plates on `vss`
  (`analog.dummy_tie_capacitor`).

### What it measures

```
  DRC          Magic, KLayout FEOL/BEOL/pincheck/zeroarea   all clean
  LVS          1207->12 | 1207->12, 13 nets | 13 nets       match uniquely
  area         272.570 x 92.040 um in 334.880 x 95.760       +0.510 x +0.000
  extraction   dummies 1 net, electrical 11, disjoint
               183 of 183 shorted, 0 electrical shorted
```

Before this work LVS read `1207->12 | 1024->11`.

### Two defects it introduced and the checks that caught them

Neither was a wrong number; both were one quantity stated twice, which is
this repository's recurring defect and not a coincidence.

* **The short went through capm.** `add_dummy_short` recomputed the contact
  tab's left edge as `-bottom_offset()`, 0.24, where the tab actually reaches
  `-bottom_offset() - _contact_half()`, 0.405. The via3 landed 0.165 to the
  right of its intent, across `x = 0`, shorting every dummy's bottom plate to
  its own upper plate. **DRC passed it.** The fix is `contact_tab_left()`:
  one definition, read by both.
* **The filler selection picked interior *columns* in every row**, the
  all-dummy rows included, so the group spanned three rows, took the first
  one's identity, and gave each row-15 filler a metal2 stub running the full
  height of the array through the contact pad of every electrical unit in its
  column. All eleven branches became one net. **DRC passed that too.** What
  caught it was `test_extracted_branches_match_the_golden_unit_sets`, which
  is the argument for having it.

`array_check.py` now asserts the tie rather than the isolation it replaced,
and in both directions: the dummies on exactly one net, that net disjoint
from every branch, an electrical unit never shorted, and a dummy always
shorted. "Isolated" would have passed the first defect.

### The guard ring, drawn

Closed, and it is what the tie was keeping room for. `layout/array_guard.py`
draws a contacted p+ frame around everything the array streams and joins it
to this net, so the block gains a ground ring and not a second ground: LVS
still reads 12 devices and **13 nets**, which is the evidence rather than the
label -- an isolated ring would have made 14, and the saved-array checker
counts nets instead of reading names.

Four stacked shapes, each sized by its own layer's rule, and the implant is
the one that binds:

| shape | width um | sized by |
|---|---|---|
| psdm | **0.660** | its own 0.38 minimum, or the tap plus `PSDM_TAP_ENCLOSURE` either side -- the latter |
| tap | 0.410 | `licon.7`, a p-tap's overlap of its own contact |
| li | 0.330 | `li.5`, two adjacent edges |
| metal1 | 0.330 | drawn at li's width, so an mcon is enclosed without leaning on `m1.4` |

So the ring costs 0.660 um a side where this memo guessed 2, and the array
with it comes to 274.170 x 93.640 um in a 334.880 x 95.760 strip -- +2.120 um
of height still spare. Contacts run the whole perimeter at 0.360 um rather
than sitting at the corners, because `licon.16` is a containment rule and not
a dimension: it cannot be satisfied by making a number bigger.

The join is made outside the array, never across it. The tie's trunk is the
only metal2 out there, so a stub along it crosses nothing, whereas a metal1
run inward would pass over every row track in its column -- which is the
second defect above, and the reason not to repeat its shape.

**What found the four defects in it was DRC, and three of the five decks
called one of them clean.**

* **`sak-drc.sh` refuses a layout whose file name and top cell disagree.**
  The commit before this one renamed the cell to `cap_array` and kept the
  file as `sar_array.gds`, reasoning that a path is not an identity. The DRC
  script is the authority on that and says otherwise, so `OUT` is derived
  from `TOP` now and the churn was owed after all.
* **A p-tap overlaps its contact by `licon.7`'s 0.12, not `licon.5c`'s
  0.06.** That one is diffusion's rule, and it was picked out of a table this
  work had already printed -- the right layer and the wrong row. 0.12 um in
  the unsafe direction, caught by Magic.
* **The licon and the mcon above it sit on one pitch**, so it has to meet
  whichever spacing is stricter: mcon's 0.19, not licon's 0.17. And a metal2
  stub ending on a via's centre covers half of it.
* **13024 off-grid contacts**, because dividing a side into equal steps lands
  between grid points. Magic and the BEOL deck both called that layout clean;
  only the FEOL deck caught it. Worth keeping as the reason the script runs
  all five.

The orphan-conductor mutation had to move. Injected at `(0, 0)` its metal1
used to be isolated; once the ring existed it landed on the ring's own metal1
and became a stub on `vss`, so the mutation stopped mutating and the test
passed for the wrong reason. An orphan has to be placed where nothing else
is -- the ring moved where "isolated" is.

### What stays open

Parasitic extraction. `sak-pex.sh` has never been run on this array, so the
top-plate parasitic and the coupling DD-16 defers to a drawn array are still
unmeasured, and the shielding this memo's configuration buys is argued from
the antenna ratio rather than measured in farads.
