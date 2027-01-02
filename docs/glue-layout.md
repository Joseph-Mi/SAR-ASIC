# Forced-input glue layout

The block between the two halves of the tile: it renames `phi_conv` to
`phi_dac` and `dac_b[k]` to `bit_dac[k]`, forcing both under DFT mode 4
(`analog.force_glue_devices`, 51 gates, 148 transistors).

```
make glue-layout    # draw it
make drc-glue       # Magic and the four KLayout decks
make lvs-glue       # Magic extraction against the netlist, netgen
make pex-glue       # and the capacitance it adds
make antenna        # Magic's antenna rules, with their control
make density        # maximum metal pattern density, with its control
make erc            # the floating-metal rules, with their control
```

A short is one legal polygon to every deck, so DRC alone is not evidence;
run both gates.

## What every gate reads

All of it on `build/layout/glue.gds` at `GLUE_ROWS` 4, 18.180 x 21.625 um -- 20.240 of devices and a 1.385 um band of antenna islands above them.

| Gate | Result |
|---|---|
| Magic DRC, `drc(full)` | clean |
| KLayout FEOL, BEOL, pin, zero-area | clean |
| netgen | 148 devices, 89 nets, circuits match uniquely, no property errors |
| antenna (Magic `antennacheck`) | 0 violations **as a block**; the control fires 6. Six in the TILE, now fixed by the islands -- see below |
| density (max, `met_min_ca_density`) | li1 17.85%, m1 24.65%, m2 26.89%, m3/m4/m5 0.00%, against 60% / 76%; the control fires at 69.44% |
| ERC (`m1.x`..`m5.x`, `floating_met=true`) | 0; the control fires `m1.x` and `m2.x` |
| PEX | 501 capacitors, 143.391 fF at cthresh 0.01 fF |

**This block is antenna-clean on its own and is not antenna-clean in the
tile.** Both are true and they are different measurements. `make antenna`
checks this block against its own geometry and finds nothing -- the log
carries `antennacheck finished`, so the check ran. `make tile-antenna`
finds **six** violations on these gates, metal3, 670 to 2071 against a
limit of 400.

Nothing about the block changed. Antenna is a ROUTING quantity: a
conductor gathers plasma charge while it is etched and discharges through
whatever is attached to it, so the metal that counts is the metal the net
owns, and in the tile that includes the inter-block routes this block does
not contain. The worst gate sits at (283.400, 135.490) inside this block's
footprint; its conductor begins at (283.955, 158.515), four micrometres
outside it.

**And these gates are the exposed ones for a reason.** A gate is at risk
only where its net reaches no junction at the layer being etched. Most nets
crossing the tile land on a gate whose driver's drain is a few hundred
nanometres away in the same block, tied at met1, so the charge drains long
before met3 is cut. This block's inputs come from the digital macro, across
the tile, so the gate's only connection is the route and there is no local
drain at all.

The six are recorded in `studies/output/tile_antenna_baseline.txt` as known
and unfixed, with three candidate repairs costed there. The row above says
"as a block" because a reader who takes it for "antenna-clean" is reading a
scope this block cannot answer for.

**Density is two rules and only one of them is a block's.** The maximum --
a layer over 60% of the boundary, metal5 over 76% -- is
`klayout/drc/met_min_ca_density.lydrc`, and that is the row above. The
*minimum*, 35% for li and metal1..4 and 45% for metal5, lives in
`magic/check_density.py` and is measured in a **700 x 700 um window** stepped
by 70; that script refuses anything smaller than one window. The whole Tiny
Tapeout tile is 334.88 x 225.76 um, under half a window on each axis, so
neither this block nor the tile has a minimum-density figure the process
defines, and filling 393 um2 to 35% would add metal over the block's own
signals for a rule evaluated across an area 1,300 times larger. **Minimum
density and fill are chip assembly's, not ours.**

**ERC is not what the name suggests here.** Magic 8.3 has no `erc` command
and netgen has no ERC mode; CVC is installed and ships no sky130 model,
power or rc file. What this toolchain has is `nwell.4` (every nwell holds a
metal-connected N+ tap) and LU.2 / LU.2.1 / LU.3 (diffusion within 15 um of
a tap) inside Magic's `drc(full)`, which `make drc-glue` already runs, plus
the floating-metal rules above, which default to off and had never run on
anything in this project.

## How it is drawn

`layout/glue_cells.py` draws the transistors itself rather than placing one
gencell a device:

* one poly stripe a gate crosses the nfet below and the pfet above;
* neighbours share source/drain diffusion where their nets agree;
* rows alternate upright and flipped, sharing a tap strip and an n-well;
* supplies reach the tap strip on li; signals go up in place
  (licon, mcon, via1) and are routed on metal1 and metal2 over the devices by
  a negotiated-congestion maze router;
* ports leave by the face their consumer is on: bus and force pins at the
  top, gated bus and line at the bottom, `phi_conv` at the left.

No metal3 or metal4 is used, so both are free above the block.

## The sheet, and what holds it

`xschem/glue.sch` is this block as a drawing, generated from
`analog.force_glue_devices` by `sim/glue.py` and netlisted back against it
device by device -- the same chain the comparator, the array, the generator
and the two switch blocks are on. It is a logic sheet: every gate is a stack,
the lines between gates are carried by name, and thirteen rows read the way
the signal travels. Three shared rows make `phi_dac`, `sel` and `sel_hi`; then
one row a bit.

**The ten bit rows are identical, which is the one thing a drawing of this
block can get wrong while looking right.** So the row a cell goes in is
derived from the bit in the cell's own name rather than written out, and the
check on top of it reads each bit's two ends out of the netlisted sheet.
What that adds over the device comparison was measured, because the first
version of its docstring asserted something false:

```
  two bus labels swapped in the sheet          both tests fail
  two bits swapped in force_glue_devices,
    the sheet regenerated from it              only the bit-gating test fails
```

The second row is the point. The comparison is sheet against netlist, so when
the netlist is wrong the sheet agrees with it; the bit-gating test is netlist
against the naming convention, and bit `k` has to begin at `dac_b[k]` and end
at `bit_dac[k]` whatever either side says.

**And one gate of the tile's sheet could not fail, which this found.** A
symbol whose sheet is missing netlists as an **empty subcircuit, not an
error** -- deleting `glue.sch` leaves `.subckt glue` in place with 0 devices
against 148 with it. Six tests on `sar_analog.sch` asserted that each block's
subcircuit appeared exactly once, which that passes. They assert the devices
now, from one definition, and the mutation that was invisible fails.

The block has both gates a block here gets: this sheet, held to the netlist,
and the layout, held to the same netlist by `make lvs-glue`. They are
deliberately not chained -- extracting the sheet into the LVS would compare
the layout against the netlist by a longer route through a second tool and
call it a different check.

## An ordered top face, available and not shipped

The glue's twelve top ports -- `dac_b[9:0]`, `force_en`, `force_hi` -- face
the hardened macro's twelve bottom pins, and the two orders are unrelated:
**36 of the 66 pairs are inverted**, and an inversion forces one crossing
whatever the tile router does, because the count is a property of the two
orders and not of the search. Neither order is written down. The macro's is
in the pin template its hardening config names; the glue's is whatever the
block emits.

`glue_cells.ordered_bands` can fix that -- it gives each port a disjoint
stretch of the face and narrows the router's goal to it, which survives the
negotiation's rip-ups in a way "leave to the right of the last one" would
not. Asking for it costs routing room, and which room was measured over
three seeds, because a setting that routes on the shipped seed and not its
neighbours is the seed's result as much as the design's:

| setting | seeds 1, 2, 3 | bbox | area |
|---|---|---|---|
| **margin 4, channel 0 (shipped)** | **n/a -- no order asked** | **18.180 x 20.240** | **368.0 um2** |
| **the same, plus the antenna band** | **n/a** | **18.180 x 21.625** | **393.1 um2** |
| margin 4, channel 0, ordered | fail, fail, fail | -- | -- |
| margin 12, channel 0, ordered | ok, fail, ok | 22.020 x 20.240 | 445.7 um2 |
| margin 14, channel 0, ordered | ok, ok, ok | 22.980 x 20.240 | 465.1 um2 |
| margin 20, channel 0, ordered | ok, ok, ok | 25.860 x 20.240 | 523.4 um2 |
| margin 4, channel 6, ordered | fail, fail, ok | 18.180 x 21.680 | 394.1 um2 |
| margin 4, channel 12, ordered | ok, ok, ok | 18.180 x 23.120 | 420.3 um2 |

The conflict census is why the channel was tried rather than the frame: at
40 iterations it names the shared fan-out nets first -- `sel` 13, `sel_hi`
9, `bit_dac[4]` 7, `force_en` 7, nineteen nets in all -- which is metal1
transport over the cells and not width at the face. Widening the frame pays
for that transport in both dimensions; the channel pays for it in the one it
happens in, and is cheaper by 45.1 um2 and by half the run time. Two cheaper
ideas were measured and are dead: three-step bands centred on each port
(fail on all three seeds), and dropping the snake that reverses every other
cell row, which turns out never to have been what scrambled the face --
unsnaked and unordered it still crosses 32 times.

**It is not shipped, and the reason is that a crossing is nearly free here.**
sky130's `max` technology LEF gives via2 and via3 **8.0 ohm a cut**, so one
crossing is two cuts, 16 ohm. Against the load `analog.dac_bit_load`
measures at the far end -- 4.00 um of gate, 3.07 to 4.15 fF -- plus a
generous 20 fF of wire, that is a time constant of **386 fs** against a
225 ns conversion clock, 1.7 parts in a million. Even all 36 crossings on
one net would be about 7 ps. So an inverted pair costs routability and DRC
risk and nothing else, and 52.3 um2 of block -- 0.097% of the analog strip
-- is not obviously the cheaper side of that trade while the tile router
draws all 47 of its nets either way.

What would reopen it is the tile route needing the room: if the channel
between the strip and the macro turns out to be what refuses, an ordered
face is one `channel=12, port_order={"top": ...}` away, and the table above
says what it costs.

## Size

18.18 x 20.24 um in four rows (`GLUE_ROWS`). Measured over the whole grid the
generator offers, at two seeds each, and the answer does not depend on the
seed:

| rows | bbox | area | seed 1 | seed 2 |
|---|---|---|---|---|
| 2 | 33.300 x 11.120 | 370.3 um2 | 53 s | 44 s |
| 3 | 22.980 x 15.680 | 360.3 um2 | 46 s | 49 s |
| **4** | **18.180 x 20.240** | **368.0 um2** | 66 s | 48 s |
| 5 | 15.540 x 24.800 | 385.4 um2 | 109 s | 77 s |

Four is kept because it is the squarest, which is what a block wedged between
two halves of a tile wants; the area argument does not choose, since the
spread across all four is under 7%.

This table is the second one. The first said "five did not route", and five
routes: it failed on the convergence defect below, as did the other three --
18 of 18 (rows, seed) trials failed on the tree as merged, and nothing said
so, because every GDS-dependent test here is `skipif(not GDS.exists())`.

The previous gencell-per-device layout was 114.355 x 80.160 um, its width
mostly routing gaps and its height mostly rings and lane channels.

## A cut is asked about its own layer, and that was the whole defect

`own_faults` refuses a cut with another cut within one grid step, and
`cuts_of` used to put both kinds of cut in one set. An access node is
contacted with `MCON_GDS` and a z transition with `VIA1_GDS`, and sky130
states a spacing between two mcons (0.19 past 0.17), a spacing between two
via1s (0.17 past 0.15) and **none between an mcon and a via1** -- the only
geometry they share is the metal1 pad both draw, which is one polygon of one
net.

So the refusal landed on a via beside the very pin that via was reaching, and
a pin is where the cell put the device's contact: no routing choice could
satisfy it. Traced per iteration and split three ways, every residual fault
was an mcon against a via1 -- 14 pairs, flat -- and the two populations that
do carry a rule were 0 at every iteration of every trial. `cut_layers`
returns them apart; 8 of 8 trials then converge.

Checked by drawing both configurations rather than argued. A via1 one grid
step from another via1 fires `via.2` on the BEOL deck at an 0.09 um edge pair,
which is 0.24 of grid less 0.15 of via, while Magic and the other three decks
call it clean. A via1 one grid step from an mcon is clean on all five.

`crowded` still tests the eight neighbours and not the four, as arithmetic
rather than caution: both cuts are squares, so a diagonal pair's nearest
approach is corner to corner, 0.0990 um for mcon and 0.1273 for via1, both
short of the spacing.

## Open

* **The faces are the shipped ones and the placement does not settle them.**
  `PLACEMENT` puts the block at (281.945, 134.070), in the gap above
  the comparator and 0.380 from the DAC switches' right edge -- so "the face
  the consumer is on" would read as *left* for `bit_dac[9:0]` and `phi_dac`,
  not bottom. Measured, that is not the cheap answer and not the obvious one:

  - routed with those eleven on the left face, four rows and three rows
    **do not converge** (114 and 25 conflicting nodes) and five does, at
    15.540 x 24.800 = 385.4 um2 -- one more row, +17.4 um2, and 21 of the
    26 ports crammed onto one face at the 0.48 um pitch the note below
    already flags as too tight for the tile router's via stacks;
  - and the DAC's own bus ports do not face its right edge anyway. Read out
    of `build/layout/dac_switches.gds`, `dac_b[0..9]` and `phi_conv` sit at
    x 9.5 to 241.3 inside a block 281.565 wide, and the nearest face for
    eight of the eleven is its **top**. Its right edge is 40 to 272 um from
    them.

  So the eleven cross tens of micrometres over the DAC whichever face they
  leave by, and the face does not decide the route. The shipped assignment
  stays, and this is the measurement the routing branch should start from
  rather than re-derive.

* **The rename puts a spread back on a bus DD-18 reduced to one number.**
  Extracted, the glue's own metal carries 0.851 to 4.096 fF on `dac_b[k]` and
  1.266 to 6.091 fF on `bit_dac[k]`, 4.81x across each bus, against a gate
  term of 3.07 to 4.15 fF. The two halves anti-correlate -- the bus enters at
  the top face and leaves at the bottom -- so the per-bit total is 1.50x. What
  that costs is a timing question this cannot answer: there is no project SDC,
  and the route from the macro across the die is a second term and undrawn.
  The next SDC has to account for it; the figures are in
  `studies/output/glue_pex_baseline.txt` and in the commit that wrote it.
* **`dac_switches` carries 2 antenna violations**, found by `make antenna`
  when the block list was unified. Not the glue's and not touched here.
  Quoted as 34 until the counter was fixed: that figure was boxes in the
  feedback file, which outlines each violating region one box per edge.
  `antennacheck debug` reports the violations and their size --
  metal4 at a ratio of 7649.07 against a limit of 2786.92 (2.74x over) and
  metal3 at 434.72 against 400 (1.09x over).
* No sheet or symbol: the block is reached through
  `crossing_nets.UNSHEETED`.
* Port pitch is the block's own 0.48 um grid. The tile router's metal3 and
  metal4 via stacks need more than that between neighbours, so it may want
  the ports spread.
* `layout/glue_route.py` and the gencell packer in `layout/glue_place.py`
  (`pack`, `widths_of`, `best_order`) are no longer used by the driver.


## The antenna islands

Twelve n+ islands sit in a band above the bus ports, one for each net the
digital macro drives into this block: `dac_b[0..9]`, `force_en` and
`force_hi`. They are the repair for the six tile-scope antenna violations
this block reports and cannot see in isolation.

**Why the block needs them and cannot show why.** Antenna is a property of
the conductor attached to a gate, and these gates' conductors are the tile's
met3 routes -- metal this block does not contain. Checked alone it is clean,
which is not a weaker version of being clean in the tile; it is a different
question. The mechanism is in `studies/output/tile_antenna_baseline.txt` and
in the `far` case of `make antenna-model`: these gates reach their only
junction, the macro's output driver, by climbing to met4, and during the met3
etch met4 does not exist yet. The `drawn` case of the same run is this exact
island construction, called through the shipped generator, so what is
measured is what is built.

**What an island is.** 0.410 um square of n+ diffusion in substrate with no
n-well over it, contacted licon -> li -> mcon -> metal1 -> via1 -> metal2,
which is where every one of these ports surfaces. Not a device: Magic
extracts it as junction area on the net and writes no `device` line, so the
netlist, `xschem/glue.sch` and LVS's device count are untouched -- **148
devices and 89 nets before and after**, which is also the proof that all
twelve are connected, since a floating island would be a thirteenth net.

**Twelve and not six.** Only wire length decides which of the twelve show up
over the limit today, and a re-route changes that. `diode_nets()` derives the
set from who drives each net rather than from the baseline's rows.

**What it costs.** 368.0 -> 393.1 um2, +6.8%, all of it height: 1.385 um,
which the 11.520 um gap between the comparator and the strip's edge absorbs.
The block does not move: it grows upward, so the gap goes 6.455/6.450 to
6.455/5.065. On the area bound for the digital split it is 0.075 um of strip
height.

**Re-centring it is measured to be worse, which is why it did not move.**
Dropping it 0.695 um to even the gaps up routes -- 48 nets, 0 failed -- and
the tile then fails DRC with four `met1.2` and two `via.4a`: a met1 route
passes 0.095 um from `dac_switches`' own met1 against a 0.140 rule, and
`route-repair` refuses 24 notch fills instead of 1 rather than risk a short
for them. At 134.070 every deck is clean. The symmetry was a means to a
channel on both sides and the channel is already there, so the end is what
was kept.

**Two things that had to be measured rather than reasoned.** The island's
metal2 landing was first drawn at the DIFFUSION's 0.410 um, which is a figure
about a different layer -- wider than the block's own 0.320 pads, it closed to
0.115 um against met2's 0.140 rule. And the implant was drawn per island,
which put cross-row edges 0.05 um apart for nine `nsdm.1` notches; one shape
over the band is the same device with no such edges.

**What it costs electrically, and the figure is a second measurement of the
island itself.** The extraction goes 143.391 -> 145.194 fF, +1.803 fF over
twelve islands, and each protected net gains about 0.150 fF against the 4.1 fF
it already carried -- 3.7%, on nets whose load DD-18 measures in picofarads of
gate. Worth having for its own sake: 0.168 um2 of n+ at the PDK's own
zero-bias junction capacitance of 0.9123 fF/um2 predicts 0.1534 fF an island
and 1.840 fF for twelve, against 1.803 fF extracted -- 2%. So the diffusion
that is drawn is the diffusion that was intended, confirmed by a route with
nothing in common with the antenna checker: one counts area against a gate,
the other charges it.

**And the island placed in an n-well would be a fix that passes its own
gate.** There it is an ohmic contact, not a junction, so it protects nothing
-- while still being diffusion on the net, which the checker may well credit.
`antenna_diode.no_nwell_over` asserts the band's strip is well-free and the
build fails if it is not.
