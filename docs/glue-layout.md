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

All of it on `build/layout/glue.gds` at `GLUE_ROWS` 4, 18.180 x 23.120 um.

| Gate | Result |
|---|---|
| Magic DRC, `drc(full)` | clean |
| KLayout FEOL, BEOL, pin, zero-area | clean |
| netgen | 148 devices, 89 nets, circuits match uniquely, no property errors |
| antenna (Magic `antennacheck`) | 0 violations; the control fires 6 |
| density (max, `met_min_ca_density`) | li1 17.85%, m1 24.65%, m2 26.89%, m3/m4/m5 0.00%, against 60% / 76%; the control fires at 69.44% |
| ERC (`m1.x`..`m5.x`, `floating_met=true`) | 0; the control fires `m1.x` and `m2.x` |
| PEX | 501 capacitors, 143.391 fF at cthresh 0.01 fF |

**Density is two rules and only one of them is a block's.** The maximum --
a layer over 60% of the boundary, metal5 over 76% -- is
`klayout/drc/met_min_ca_density.lydrc`, and that is the row above. The
*minimum*, 35% for li and metal1..4 and 45% for metal5, lives in
`magic/check_density.py` and is measured in a **700 x 700 um window** stepped
by 70; that script refuses anything smaller than one window. The whole Tiny
Tapeout tile is 334.88 x 225.76 um, under half a window on each axis, so
neither this block nor the tile has a minimum-density figure the process
defines, and filling 368 um2 to 35% would add metal over the block's own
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

## Size

18.18 x 23.12 um = 420.3 um2 in four rows (`GLUE_ROWS`), of which 2.88 um of
height is the fan-out channel that buys the ordered top face below.

The row count was measured over the whole grid the generator offers, at two
seeds each, before the face was ordered -- so these four are a comparison
among themselves and not with the shipped block:

| rows | bbox | area | seed 1 | seed 2 |
|---|---|---|---|---|
| 2 | 33.300 x 11.120 | 370.3 um2 | 53 s | 44 s |
| 3 | 22.980 x 15.680 | 360.3 um2 | 46 s | 49 s |
| **4** | **18.180 x 20.240** | **368.0 um2** | 66 s | 48 s |
| 5 | 15.540 x 24.800 | 385.4 um2 | 109 s | 77 s |

Four is kept because it is the squarest, which is what a block wedged between
two halves of a tile wants; the area argument does not choose, since the
spread across all four is under 7%.

## The top face is in the macro's pin order

The twelve nets that leave the top face -- `dac_b[9:0]`, `force_en`,
`force_hi` -- face the hardened macro's twelve bottom pins, and the two
orders were unrelated: 36 of the 66 pairs inverted, and an inversion is a
crossing the tile router has to find a layer and a via pair for whatever it
does, because the count is a property of the two orders and not of the
search.

Neither order is written down. The macro's is read from the pin template its
hardening config names (`template.macro_pins`), and the glue's is whatever
the drawn block emits, so the fix is to make the glue's follow the macro's:
`ordered_bands` gives each port a disjoint stretch of the face and the
router's goal is narrowed to it, which holds under the negotiation's rip-ups
in a way "leave to the right of the last one" would not.

What it costs is routing room, and the measurement is in
`scripts/glue-layout.py`: a wider frame and a taller fan-out channel buy the
same thing at different prices, and the channel is cheaper by 45.1 um2 and
by half the run time. Both numbers are three seeds, because a setting that
routes on the shipped seed and not its neighbours is the seed's result.

| setting | seeds 1, 2, 3 | bbox | area |
|---|---|---|---|
| margin 4, channel 0 | fail, fail, fail | -- | -- |
| margin 12, channel 0 | ok, fail, ok | 22.020 x 20.240 | 445.7 um2 |
| margin 14, channel 0 | ok, ok, ok | 22.980 x 20.240 | 465.1 um2 |
| margin 20, channel 0 | ok, ok, ok | 25.860 x 20.240 | 523.4 um2 |
| margin 4, channel 6 | fail, fail, ok | 18.180 x 21.680 | 394.1 um2 |
| **margin 4, channel 12** | **ok, ok, ok** | **18.180 x 23.120** | **420.3 um2** |

The conflict census is why the channel was tried: at 40 iterations it names
the shared fan-out nets first -- `sel` 13, `sel_hi` 9, `bit_dac[4]` 7,
`force_en` 7, nineteen nets in all -- which is metal1 transport over the
cells, not width at the face. Widening the frame pays for that transport in
both dimensions; the channel pays for it in the one it happens in.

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
  `PLACEMENT` puts the block at (281.945, 134.070), centred in the gap above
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
  `studies/glue_pex_baseline.txt` and in the commit that wrote it.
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
