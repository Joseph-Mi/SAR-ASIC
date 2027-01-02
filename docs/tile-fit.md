# Getting the analog half to fit, routed and verified

A working checklist, not a design document. Every figure here is measured;
where a number is a model's rather than a drawing's, it says so. Tick items
off in place and keep the measurement beside each one -- a tick with no
figure behind it is the failure mode this repository catalogues.

## Where it stands

Measured, 2026-12-26:

| | |
|---|---|
| analog strip, `DIGITAL_HEIGHT` 70 | 334.880 x 155.760 um |
| blocks drawn | 6 of 6 (`build/layout/*.gds`) |
| area utilisation | **98.5%** -- clears the 70 um split by 2.392 um |
| legal placement | **no** -- `tile-draft.py`: 1 block outside the strip, blocks overlap |
| inter-block routing | **none drawn** |

The DAC switch block alone, drawn and gated:

| | |
|---|---|
| drawn bbox | 319.070 x 59.835 um |
| DRC | 0 on all five decks |
| LVS | matching uniquely, no property errors |
| PEX | extracted (`studies/output/dac_switches_pex_baseline.txt`) |
| **band it must fit** | **39.230 tall x 309.110 wide** |
| over by | **20.605 um in height, 9.960 um in width** |

The band's height is `155.760 - 93.640 (array) - 22.890 (phase gen)`. Its
width is `334.880 - 25.770`, because the comparator sits at x 0..25.770 in
the same band -- so the width shortfall is a *placement* and not a property
of the block.

## The binding constraint, stated correctly

Three blocks are **mutually too wide**: no two of `cap_array` (199.170),
`dac_switches` (319.070) and `phase_gen` (162.560) fit side by side in
334.880, the closest pair by 26.850. So all three stack --
`93.640 + 59.835 + 22.890 = 176.365` against 155.760 -- and that permits a
digital half of **49.395 um** against a hardened floor of 61. No ordering or
rotation changes a sum, which is why an exhaustive placement search returns
INFEASIBLE at 70, 65 and 61.

**"The DAC is 20.605 um over its band" is the same fact from the other end**,
because the band is defined as the strip less the other two. Only this end
says what could fix it: stop a block spanning the width.

### And at the declared split it is short on *area*, not only shape

With the array bottom-left and the input switches bottom-right -- the
arrangement everything has assumed -- the free space is an L plus a sliver,
and the sliver is unusable:

```
  above the array      199.17 x 62.12 = 12,372 um2
  above the input sw   135.71 x 75.44 = 10,238
  sliver beside them    23.78 x 80.32 =  1,910   <- only top_switch fits it
  ------------------------------------------------
  usable L                              22,610
  DAC + phase gen + comparator          23,678
                                        -------
  DH 70: short by 1,068 um2   DH 65: 607 spare   DH 61: 1,946 spare
```

So at the declared split **no shape closes it**, because area does not close
it -- the strip's 1.5% global slack is spent on a sliver 23.78 um wide. At
65 and below the slack is real (2.5% and 7.6%) and shape becomes the
question rather than the answer.

### The lever that removes the sliver, and it is not the DAC

The sliver exists because the input switches are 111.935 um wide in a
135.710 um column. Widen them to fill it and they also get *shorter*, which
is the same principle that makes them fit beside the array at all -- a block
that does not span the width does not spend the tile's height. Measured on
the real packer:

| row width | drawn | sliver | usable L | at DH 70 |
|---|---|---|---|---|
| 120 (committed) | 111.94 x 80.32 | 1,910 | 22,610 | short by 1,068 |
| 128 | 132.06 x 75.14 | 275 | 23,313 | short by 365 |
| **130** | **135.59 x 62.94** | **8** | **24,969** | **fits by 1,291** |
| 140 | 144.58 x 55.92 | -- | -- | wider than the column |

At 130 the block fills the column to within 8 um2 and is 17.4 um shorter,
and the area closes at the **declared** 70 um split with 1,291 um2 to spare.

**It does not route today.** A build at that width failed with `('bulk','p1')
has no free metal3 column in 132.78..132.98`. That is a router limit on one
net in one row, not a geometric impossibility, and it is a far smaller
problem than 20.605 um of block height. **This is the top item on the list.**

### Every lever on one scale

Graded with `tile_draft.usable_area`, which drops a rectangle no remaining
block fits. **These are area verdicts: necessary, not sufficient** -- the
exhaustive placement search says geometry fails at 65 even where area
passes.

| strategy | DH 70 | DH 65 | DH 61 |
|---|---|---|---|
| today | **short 1,068** | fits 607 | fits 3,856 |
| input switches at row width 128 | short 365 | fits 1,309 | fits 2,649 |
| **input switches at row width 130** | **fits 1,291** | fits 2,965 | fits 4,305 |
| DAC switches halved (2:2) | fits 1,963 | fits 3,637 | fits 6,887 |
| both | fits 4,322 | fits 5,996 | fits 7,336 |
| phase generator folded narrow | short 1,070 | fits 604 | fits 1,943 |

Two things to read off it.

**Folding the phase generator buys nothing at the declared split**, and the
reason is worth keeping: folding conserves area, and at 70 um what binds
*is* area. Folding changes which block spans the width, so it attacks the
stack -- a geometry constraint that only becomes the binding one once area
closes. The right lever depends on which constraint is active, and at 70 um
that is not the one every study has been attacking.

**The input switches win because they do two things at once.** At row width
130 the block is 8,534 um2 against 8,990 -- 456 smaller, because filling the
column takes fewer rows and each row carries ring allowance -- *and* it
retires the 1,910 um2 sliver. 456 + 1,910 = 2,366, which is the 1,068 +
1,291 swing. The arithmetic closes on itself.

## What is already closed, so nobody re-opens it

- **Under-array silicon.** Dead. met1/met2/met3 repeat every 4.08 um, the
  widest met1 channel is 2.75 um against a 5.39 um row, and met3's legal
  centreline area in the field is **0.0%**. 2,314 um2 of device cells fit
  geometrically; **0 um2** fits as a routed block.
- **Narrower rows.** Measured on the real packer at widths 320/240/199/160/
  135: height never comes below the 320 um figure, because total device
  width is fixed so narrowing multiplies rows (1:1 goes 8 rows to 20). Ring
  allowance is 44-48% of height at every width, and device height alone
  still grows 28.6 -> 62.6 um. Area is not even monotonic.
- **`GATE_GAP` / six logic rows.** The open finding's lever does not exist:
  the logic row count saturates at four and never reaches two, at any gap
  down to the 0.800 um floor. 2.600 also makes the block 349.94 wide, past
  the strip, and is independently refused by riser demand (the DAC wants
  3.053 columns per gap against three available).
- **Row cutting.** Rows *can* be cut -- diffusion is not continuous (227
  shapes, minimum separation 0.52 um, no top-level diffusion or poly), and
  the cheapest cuts are the 2.01 um gaps between ladder branches, which
  sever no signal net. It still does not fit: a beam search over cut
  placements tops out 2.91 um over, with 32 pieces, assuming zero clearance
  to neighbours, no source spines and no gate channel -- all of which make
  it worse. By area alone the cut-and-stacked block needs 99.7% fill of the
  two free regions. And 26 signal nets would have to cross between pieces,
  into logic channels already at 7/8 and 8/8 metal4 tracks.
- **Rectilinear guard rings.** The process permits them -- every rule named
  (`nwell.4`, `LU.2`, `LU.3`, implant) is a containment, reach, width or
  spacing rule, and an L-shaped ring with a notch was drawn and came back
  clean on Magic and all KLayout decks, with controls at 14.5 um clean and
  15.5 um firing `LU.2`. But **ring shape saves no height**; ring *sharing*
  does, and plain rectangles are enough for that. Latch-up is nowhere near
  binding: 11.18 um of margin as drawn against a 14.915 um limit, and still
  5.03 um with one ring per flavour over four rows.
- **Shared guard rings, pairs.** Implemented and drawn. Worth 2.700 um per
  nfet pair and 3.950 per pfet pair; the block shares one pair, because the
  gap a ring returns is also a metal4 routing channel and sharing both takes
  the ladder's channels to 2, 6, 2 tracks where 13 nets want one.

## The checklist

### 0. The logic rows are mostly empty, and nobody has asked why

Found while killing the row-cut idea, and it is the largest unexamined
lever in the block. Device width against gap width, per row:

```
  n0    252.26 device   17.16 gap      nl0    47.56 device   265.10 gap
  n1    251.06            3.90         pl0    51.62          252.68
  p0    253.69           21.16         nl1    74.44          227.05
  p1    250.96            8.89         pl1   116.98          194.16
```

The four ladder rows are nearly solid. The four **logic** rows are 62% to
85% gap -- about 939 um of gap against 290 um of device. At `GATE_GAP` 3.2
um over 94 gaps only ~300 um is accounted for, so roughly **640 um is n/p
column-alignment padding**.

Those rows are also the widest in the block (304-313 um end x), so they set
the 319.070 width that misses the band by 9.960, and they are four of eight
rows, so they carry about half the height through ring allowance.

- [ ] Decompose the gap per category and per row
- [ ] Establish whether n/p alignment is a routing requirement, a DRC one,
      or a convenience
- [ ] Price re-wrapping the logic by width rather than by gate pairing

### 1. A sizing that both fits and routes

- [x] Size knob exists (`MosSwitches.dac_divisor_n/_p`), refuses to write the
      committed baseline
- [x] 1:1 regenerates byte-identical (19 layers, 0 differing) so the packing
      change retires no baseline
- [x] Lane packing in `ladder_lanes` -- unblocks the two-row ladder, 5 tests
- [ ] **A divisor whose block routes end to end.** Packed extents so far:
      2:1 gives 316.95 x 52.00, 2:2 gives 319.76 x 46.58 but fails on the
      *logic* channels (wants 9 of 8 tracks in two of them, over by 2 after
      its own 1000 annealing moves). 4:2, 8:2, 8:8, 4:4 in flight.
- [ ] DRC 0 on all five decks for that block
- [ ] LVS matching uniquely for that block
- [ ] PEX, and a baseline regenerated beside it

### 2. The linearity that sizing costs

The switches are **not** sized from any clock -- `w_dac_n`/`w_dac_p` are
dataclass defaults and no derivation exists in the tree. But the NMOS is 4x
to 70x stronger than the PMOS per unit at every corner, which is what makes
shrinking plausible rather than reckless.

- [ ] **Paired five-corner threshold sweep**, 1:1 and the chosen divisor, in
      one session. Running now (`build/resize/`). Paired because the
      committed baseline's code-896 row does not reproduce to better than a
      few hundredths, so comparing a resized figure against the committed
      table measures the run as much as the circuit (DD-18's own lesson).
- [ ] Check code 1023 at ff/125 specifically. Its bend margin is 4.9x today
      and is the thinnest in the block; a weaker reference switch is expected
      to make it worse.
- [ ] Check the DD-18 ordering race still holds -- the conversion switches'
      gates sit behind a taper and the margin is 92.5 to 254.4 ps.
- [ ] If the cost is real, this lever dies and section 3 has to carry the
      whole 20.605 um.

### 3. A legal placement

- [x] **Widen the input switches to fill their column.** Done: `ROW_WIDTH`
      120 -> 130 gives 135.495 x 62.940 in a 135.710 um column, 0.215 um
      spare. DRC clean on Magic and all four KLayout decks, LVS unique at
      22/22 devices and 16/16 nets, mutation-checked both ways. The blocker
      was one metal3 column -- the n0 and p1 rings end 0.235 um apart and
      different nets need 0.68 -- and the fix was to *remove* the claim
      rather than fit it: the rings of one flavour are one net, so a metal1
      strap joins them and only the topmost climbs. PEX re-extracted and the
      total parasitic **fell** 2.8%, 865.988 to 842.149 fF.
- [ ] **Reorganise for signal flow.** `PLACE` follows the floorplan
      finding's arrangement and signal flow was never a criterion in it. The
      DAC drives the array's bottom plates and currently sits *above* the
      comparator and phase generator, so every one of its ten outputs
      crosses both. The phase generator drives the input switches, the DAC
      switches and the top switch, so it wants to be central. Neither has
      been measured against a placement.
- [x] **Exhaustive placement search.** Done, and it closes. Corner-point
      placement over every permutation of the six drawn blocks, each with and
      without a 90 degree turn -- 46,080 arrangements -- at 0.215 um
      clearance. **Closes at 70, 65 and 61; fails at 75 and 80.** The
      placement at 70:

          cap_array        (  0.000,   0.000)   199.170 x  93.640
          dac_switches     (  0.000,  93.855)   281.565 x  59.835
          input_switches   (199.385,   0.000)   135.495 x  62.940
          phase_gen        (199.385,  63.155)   103.160 x  22.890
          comparator       (302.760,  63.155)    25.770 x  33.595
          top_switch       (328.745,  63.155)     3.440 x  11.380

      Corner-point is exact for rectangle packing -- any packing slides down
      and left until it touches -- so this is a search space, not a heuristic.
      **It is first fit and not a plan**: nothing in it weighs signal flow,
      which is the item below and the one that matters now.

      The clearance is measured rather than assumed, and it is what the whole
      thing turned on. The array and the input switches abutted at 0.215 um
      are clean on Magic and all four KLayout decks; a 1.5 um **overlap** of
      the same pair fires 617 FEOL and 429 BEOL errors and fails Magic. At
      0.38 -- the figure for two p-ringed cells -- nothing closes at any
      height, by 0.165 um.
- [x] **The comparator out of the DAC's band.** Moot: the DAC is 281.565 um
      wide now, inside the 309.110 band by 27.545, so the 9.960 um it used to
      cost is no longer the difference between fitting and not. Kept as a
      lever if the band tightens again.
- [x] **Rectilinear guard rings.** Measured, and the answer is that the
      *shape* saves nothing -- an L-shaped ring is DRC clean (controls: 14.5
      um tap reach clean, 15.5 fires `LU.2`), so the process permits it, but
      a ring's height cost is `2 * ring_allowance` whatever its outline.
      **Sharing** one ring between stacked same-flavour rows is what pays,
      and that is what the input switches' `stacked=True` does. Not needed
      for the fit, so not pursued further.
- [x] **Row cuts. Dead.** Made rigorous and it still does not close: cuts
      are legal at every inter-cell gap (227 diffusion shapes, minimum
      separation 0.52 um), and the best beam search over 32 pieces under
      *free* assumptions is over by 2.91 um. Not needed now in any case.
- [ ] Place `tile-draft.py`'s `PLACE` from whatever wins, and have it report
      LEGAL rather than the aggregate refusal it prints today.

Signal flow is **not** a criterion in `PLACE` today and should become one:
the DAC drives the array's bottom plates and currently sits above the
comparator and phase generator, so its outputs cross both.

### 4. Routing between blocks

Nothing exists. Six islands.

- [ ] The net list that crosses block boundaries, counted from the sheets
      (`xschem/sar_analog.sch` is the authority, held to `sim/analog.py`).
      Partly counted: the input and DAC switches share **11** nets, not 10
      (b0..b9 plus the dummy `bd`), and the array is on all 11. Also found
      that `vin` reaches the input switches only through the forced-input
      mux, which **is not drawn** -- three B-sources in `sim/analog.py`, no
      transistors, no area, and DFT mode 4 is what every field calibration
      in the record depends on
- [x] **Which layers are free for it, measured per region rather than assumed.**
      Done (`make route-space`), and it answers the channel worry: the blocks
      abut at 0.2-0.4 um so an inter-block route goes **over** a block or not
      at all, and met4 is 1.9 to 10.7% occupied over every one of the six,
      with a real corridor in each:

      ```
        block            met4 occ   widest V   widest H
        cap_array           10.7%      9.00u      3.50u
        input_switches       1.9%      2.50u     53.75u
        phase_gen            4.7%      4.25u     19.25u
        strongarm            3.7%      7.00u      6.50u
        dac_switches         9.5%      7.25u      5.75u
        top_switch           EMPTY       all        all
      ```

      Reported as occupancy **and** widest corridor, because they are
      different questions: a layer 10% covered by a scatter of small shapes
      carries no route, while one 30% covered at one end carries plenty. Area
      is not a corridor -- recorded for the sixth time, in a sixth coordinate.
      met3 is the congested one (44.9% over the comparator, 33.3% over the
      array) and met1 has no corridor at all over the array or the top switch,
      both being device layers. DD-13 still forbids signal routing over the
      array whatever the space says
- [~] **Drawn and connected, not yet legal.** `make route-two-layer` routes
      met3 (horizontal) and met4 (vertical) with via3 between, charging a via
      eight steps so the preferred directions mean something. It connects
      **15 of the 16 settled nets**, proven by conductor extraction with the
      unrouted draft as the control (`make route-connected`: draft 0 whole of
      16, routed 15); `bd` draws but does not join.

      **702 DRC violations, every one the router's** -- the draft reads 0 on
      all four decks:

      ```
        beol 225   via3.1_a/b 135   m3.2 29   m4.2 27   m3.1 4   via2.* 22
        feol 477   via3_OFFGRID 217   m3/m4_OFFGRID 180   via2_OFFGRID 25
                   capm.2b_a 55
      ```

      Four things the router does not know yet: nothing snaps to the
      manufacturing grid; a via is a bare 0.2 um square with no enclosure;
      only a wire's endpoint cell is marked as an obstacle rather than its
      footprint plus keep-away; and the array's MiM plates want 1.2 um of
      keep-away the obstacle map does not carry.

      One layer carries six nets (`make route-draw`), two carry fifteen, and
      what is left is bounded: grid snapping, via construction, footprint
      marking, one keep-away. **A short is not a DRC error** (overlapping
      metal merges into one polygon), so the gate stays the decks *and* an
      extraction's net count -- and tile LVS at device scope has not been run
      at all
- [x] **The supply stripes have a lane.** Done, and it was a blocker nobody
      had checked: the platform paints vertical met4 stripes spanning the
      tile, and the analog strip had **no corridor at all** at the 2.0 um its
      script draws. A stripe there would have merged with existing met4 into
      one legal polygon -- a short to a supply that all five decks call
      clean. Now x 190.80..198.14 holds both at the 2.94 um electromigration
      width, at an unchanged DAC size, clean DRC and LVS, and +0.23% on the
      DAC's parasitics. `make tile-stripes`, gated by
      `tests/test_stripe_lane.py`.
      Three things it taught. **We choose the positions**: `POWER_STRIPES
      { VDPWR 1um  VGND 4um }` is net and *x position*, the width is a
      separate value, and the local record had been read as a width -- which
      would have had this project clearing a lane too narrow for the stripe
      the platform actually paints. **The script draws further than the
      specification requires**, y 5 to 220.76 against the 10 um rule, so the
      instrument was optimistic at both ends of every lane it reported until
      it read the script. And **the array never needed slotting**: its met4
      is a comb stopping at x 189.97 inside a block 199.170 wide, and it
      shields nothing from above, so the expensive option was never on the
      table -- the bounding box had been read as a plane

- [ ] **Compact the input switches' escape band: 11.39 um of the block's
      62.940 is routing above the last device.** Spotted by eye on the
      rendered tile -- the met3 risers run far past the top of the shielded
      device rows and the met4 lanes sit entirely above them -- and then
      measured:

      ```
        diffusion (the actual devices)   y  0.440 ..  50.300
        met1 / li                        y -1.085 ..  51.870
        met2                             y -0.045 ..  50.805
        met3                             y  1.030 ..  61.690   <- 11.39 past
        met4                             y 52.515 ..  61.665   <- wholly above
      ```

      So the devices end at 50.300 and the block is 62.940 tall. The band
      between is escape routing and nothing else: **18.1% of the block's
      height, and 11.39 um of the analog strip.**

      That is a large lever against a strip with **2.285 um** of spare height
      at the declared 70 um split -- it is roughly five times the entire
      margin the floorplan closes with. Worth taking before any other height
      is bought, and worth taking before the digital half is asked to shrink.

      What to try, cheapest first: pitch the met4 lanes onto the met3 riser
      channels that already exist rather than giving them a band of their
      own (the error DD-19 records as giving each capacitor its own lane --
      though there it *shorted* nets, so this wants the net-count gate, not
      just DRC); then fold the risers so a port's climb starts at its own row
      instead of at the block top. Both are `layout/` changes to the block's
      own generator, not to the tile router.

      Note the band is where the tile router currently lands every one of
      this block's 28 met4 ports, so compacting it and re-running
      `make route-two-layer` are one change

### 5. Signoff gaps nobody has run

Found 2026-12-26 by checking rather than remembering:

- [x] **Antenna. Run, and it found 70 violations.** `scripts/antenna-check.sh`
      and `make antenna`. Clean: strongarm, top_switch, input_switches,
      cap_array. **Not clean: phase_gen 27 (all metal3) and dac_switches 43
      (35 metal3, 8 metal4).** Those 70 are open work -- the usual fix is a
      higher-layer jumper or a protection diode on the offending net, and
      neither has been drawn.
      The control is what makes the four zeros mean anything: a layout with
      one minimum transistor under a 60 x 60 um metal1 slab reports 6 and
      exits 1. It caught a real bug in the script, which counted violations
      in the log where they do not appear -- they go to the feedback file --
      and so reported 0 on a layout over by orders of magnitude.
- [x] **Metal density. Run at block scope, and the rest is not ours.**
      `make density`, with a control that fires. Both halves of the earlier
      note were wrong: Magic's `sky130A.tech` carries **no** density DRC rule
      at all -- its density support is a `style density` that an external
      script drives -- and the KLayout tree carries one,
      `met_min_ca_density.lydrc`, which `sak-drc.sh` runs only at
      `-l regular`. That deck is the **maximum**: a layer over 60% of the
      boundary, metal5 over 76%. Every drawn block passes, the worst being
      the comparator's 44.86% of metal3.
      The **minimum**, 35% for li and metal1..4, is `magic/check_density.py`
      in a 700 x 700 um window, and that script refuses anything under one
      window. The tile is 334.88 x 225.76 um, under half a window on each
      axis, so the minimum is not a figure this project has at any scope and
      **fill is chip assembly's**. Distinct from the array's *matching*
      dummies, which exist and are for gradient and etch uniformity.
- [x] **ERC, as much of it as exists here. Run at block scope.** `make erc`,
      with a control that fires. See the item below for what the name turned
      out to cover.
- [~] **ERC.** Partly run now -- see above. What follows is why the name
      covers less here than it does elsewhere, and it stands. Magic 8.3 has
      no `erc` command and netgen no ERC mode; CVC is installed and ships no
      sky130 model, power or rc file. What was added is the KLayout deck's
      `m1.x`..`m5.x`, metal interacting with no via, which sit behind
      `-rd floating_met=true` and had never run on anything here: the
      classic electrical-rule checks are floating gates, unconnected wells
      and missing taps. `nwell.4` (every well holds a tap) is a DRC rule
      here and **is** run, and floating nets are covered on the schematic
      side by `xschem -b -n -q` plus the sheet-vs-netlist tests. What is
      genuinely unchecked is the *merged tile*: a net floating because two
      blocks were never wired is exactly what nothing today would catch,
      because there is no tile-scope extraction. Fold it into item 4 rather
      than running a separate tool.
- [ ] CI gates DRC and LVS for 2 of 6 drawn blocks. `top_switch`,
      `input_switches`, `phase_gen` and `dac_switches` have none.

Not needed, and decided rather than skipped: **spare/filler logic cells** for
metal-only ECO. That economics wants mask ownership and volume; on a shuttle
there is one shot and no metal respin, so spares cost area and buy nothing.

## The route that closes it

Two gates, not one, and each lever answers only one of them.

**STACK (geometry).** No two of array, DAC and phase generator fit side by
side, so all three stack to 176.365. Over at *every* digital height down to
61 -- by 20.605, 15.605, 11.605 -- so **shrinking the digital half never
fixes it**. Only narrowing one of the three under 135.710 does, and only the
phase generator is near: over by 26.850 against the DAC's 183.360.

**AREA.** Folding conserves area, so the fold cannot answer this one, and at
the declared split it is what binds.

So **folding the phase generator is necessary at every height and sufficient
for the stack**, and something else closes the area. Measured, both gates
together:

| input switches | phase gen | DH 70 | DH 65 | DH 61 |
|---|---|---|---|---|
| today | flat | no | no (stack) | no (stack) |
| today | folded | no (area) | **passes** +604 | **passes** +1,943 |
| row width 130 | flat | no (stack) | no (stack) | no (stack) |
| row width 130 | folded | **passes** +1,288 | **passes** +2,963 | **passes** +4,302 |

**What this kills is the premise the whole effort started from.** The DAC
switches do not have to be resized, at any height -- which takes five
corners of circuit re-verification off the critical path, along with the
risk to code 1023's 4.9x bend margin at ff/125.

So there are two routes, and they are independent:

1. **Fold the phase generator + widen the input switches.** Holds the
   declared 70 um split. Both are router problems in generators we own.
2. **Fold the phase generator + digital half at 65.** Ten LibreLane runs
   exist between 61 and 80 um, all clean on Magic DRC, KLayout DRC, route
   DRC, XOR, antenna and LVS. 65 um is 18 rows at 78.6% utilisation; the
   routing wall is at 60 um, where global route fails outright (met1 104%,
   met3 119%). Only the 70 um run used the project SDC, so 65 wants one run
   to confirm -- six to eleven minutes.

Doing both gives +2,963 um2 and a digital half with room to grow.

## The honest bottom line

There is a route, and it needs no circuit change. Fold the phase generator
so it leaves the three-block stack, and close the area either by widening
the input switches or by taking the digital half to 65. Both halves are
router work in generators this project owns.

What took so long to see is that there were **two** constraints wearing one
name. Every study measured "does the DAC fit", which is the area gate, and
reported on the stack, which is geometry -- and the levers that move one do
not move the other. Folding conserves area; shrinking the digital half
cannot change which blocks span the width.

## The array's port stack bounds intra-analog routing

The committed router reaches **13 of 16 nets electrically whole at 136 DRC
violations** (`make route-tile`, graded by `make route-connected`, which
extracts the written GDS; the unrouted draft reads 0 whole, so a whole net is
the router's doing). It does not improve, and the reason is geometric rather
than algorithmic.

Seven of the cap array's thirteen ports sit in a stack stepping 0.510 um:

```
  b0 (192.575, 4.745)   b1 ( ... 5.255)   b2 ( ... 5.765)   b3 ( ... 6.275)
  b4 ( ... 6.785)       b8 ( ... 7.295)   b9 ( ... 7.805)
```

Two minimum-width wires need `WIRE + METAL3_SPACING` = **0.600 um** between
centrelines. The stack is short by 0.09 um per wire. The ports step 0.510 in
*both* x and y, so they are 0.721 um apart diagonally and legal where they
sit; they conflict only once their escapes turn parallel.

**All 132 spacing violations are inside blocks and none between them** -- 92
inside the array, 18 in the input switches, 14 in the DAC switches. So the
remedy is not in the router.

### Four attempts, each measured, all rejected

| change | whole | DRC |
|---|---|---|
| keep-away halo charged in the negotiation | 13 | **136** <- committed |
| sharing forbidden on the final rounds | 12 | 144 |
| escape corridor drawn rather than freed | 13 | 343 |
| escape corridor traversed rather than drawn | 8 | 134 |
| escape layers alternated through the stack | 13 | 187 |

The first four all addressed contention *between routes*, and there is no
contention between routes; locating the violations took one query and
overturned all of them. The fifth addressed the real cause and still lost:
alternating met3 and met4 does make the same-layer pitch 1.020 um, and it
moves the congestion instead of removing it -- `m4.2` goes 67 to 124, because
half the escapes are forced onto the layer that was already the busier one.

### What would fix it

The block has to fan its own port stack out, which is what the glue block
does: all twenty of its signal pins sit on met4 along one edge, each with a
clear face, and it needs no escape corridor at all. A stack on a 0.510 um
pitch cannot be presented to a router and legalised by it.

That is a change to `layout/array_place.py`, and it is the next thing on the
critical path for intra-analog routing.

## Gates closed so far, with what each one measured

Ticked here only when the number is beside it, and only against a named file.

- [x] **Full-tile DRC on the unrouted placement: 0 on all five decks.**
  `build/tile/sar_tile_draft.gds`, six analog blocks plus the hardened
  digital macro, **360,557 shapes** over the full 334.88 x 225.76 die.
  Magic "No errors found."; KLayout FEOL, BEOL, pin check and zero-area each
  0, with the `feol:`/`beol:` switch lines read out of the logs, since a raw
  deck call reports 0 on anything. The macro is genuinely present and not a
  dangling reference: **168,549 polygons and 23,441 um2** sit above y 155.76.
  What this does NOT establish: the routed tile, which has not been run
  through the decks as a whole.
- [x] **The array's port fan-out.** 0.510 um pitch to **2.000 um**, measured
  through `crossing_nets.ports` against the 0.600 um two minimum-width wires
  need, mutation-checked at 0.51. Footprint unchanged, couplings to `top`
  moved under 0.001 fF.
- [x] **Inter-block routing, best measured: 13 of 16 nets electrically whole
  at 38 DRC violations**, on `build/tile/sar_tile_routed.gds` as the run
  wrote it, graded by `make route-connected` (the unrouted draft reads 0
  whole, so a whole net is the router's doing). Was 136 before the fan-out.

### Still open, and not to be read as nearly done

- [ ] 3 nets never whole: `top`, `phi_top`, one of the `phi_bot` pair. `top`
      has no legal met3 exit from the array at all -- a via3 between plates
      needs about 2.98 um against a 2.08 um row gap, and met4 to the right
      crosses the supply stripe lane and shorts to a stripe, which **no DRC
      deck reports**.
- [ ] 38 violations, of which **30 are inside blocks**: 12 `m4.2` in the
      input switches, 6 `m3.2` in the comparator, 7 in the array, 4 in the
      top switch. 3 `capm.2b_a` and 5 others fall between blocks.
- [ ] Full-tile DRC on the **routed** tile.
- [ ] Tile LVS. Nothing has counted the tile's nets, and five clean decks do
      not substitute: the comparator had three joined net pairs that every
      deck called clean and only an extraction's net count caught.
- [ ] Tile PEX, antenna, ERC, density. None attempted **at tile scope**.
      All four now run per block (`make pex-glue` and the five other `pex-*`,
      `make antenna`, `make erc`, `make density`), each with a control, and a
      block being clean says nothing about the assembled tile: the
      comparator's three joined net pairs were clean on five decks and only
      an extraction's net count disagreed.
- [x] The floorplan holds the DFT glue. It did not when the glue was drawn a
      gencell a device at 114.355 x 80.160 um; drawn as two-rail cells it is
      18.180 x 21.625 = 393.1 um2, and **seven blocks are 89.1% of the
      strip** against the seven-block 102.2% this line used to carry. It is
      placed at (281.945, 134.070), chosen by ranking the 67 positions that
      hold it at the full implant clearance, and it keeps a channel on both
      sides of the comparator gap -- 6.455 and 5.065 um, about eight met4
      tracks on the thinner side -- instead of the zero that being flush with
      the strip's edge gave. The band of antenna islands that took it from
      368.0 um2 does not move the percentage above at this precision, and
      evening the two gaps up again is measured to cost six DRC violations.
- [ ] `dac_switches` carries **2 antenna violations**, which is why
      `make antenna` is red: metal4 at a ratio of 7649.07 against a limit of
      2786.92, and metal3 at 434.72 against 400. Found when the per-block
      loops stopped swallowing their own failures, and sized when the
      counter stopped counting feedback boxes -- it had read 34, which is
      how many edges the two regions' outlines take.

## The instruments were the bottleneck, not the die

Three defects found in one night, each of which made the routing problem
look harder than it is. None was a parameter, and tuning parameters is what
the preceding week went on.

**1. The MiM's own contact was counted as a via.** In the drawn array 1173
of 1322 via3 shapes land on a `capm` plate -- they are the capacitor's
top-plate contacts. Counted as met3-to-met4 cuts they weld all 1024 plates
into one conductor, so `b0..b9`, `bd` and `top` extracted as a single net
before anything was routed.

* In `scripts/route-connected.py` that made every whole-net count this
  branch produced meaningless: a bit could read whole because a route
  touched *any other* array net, and a short between two bits was
  indistinguishable from correct wiring.
* In `sim/crossing_nets.py` it was worse, because that module does not
  grade -- it **declares which faces a port may escape on, and the router
  aims at what it declares**. With the plates welded, every bit claimed
  every face was open, `left` included, which is through the middle of the
  array. Hence 68.7 um2 of route met4 over the array, 22% of all of it: the
  DD-13 violation had a cause and was not a router that wandered.

Fixed in both. After the fix `b0` reads `right:met3; bottom:met2/met3;
top:met2`, which matched an independent audit's prediction exactly, and the
ports still claiming `left` are down from twelve to `vss`, `b8` and `top`.

**2. Obstacles were rasterised by bounding box.** A guard ring blocked the
whole cell it surrounds and an L-shaped block blocked its notch. The free
fraction the router could see, against the true one:

```
   met1  11.8%  against  40.2%
   met2  35.7%           51.2%
   met3  41.5%           51.5%
   met4  48.9%           53.8%
```

On met1 it was shown a quarter of the space that exists. It had been solving
a much harder problem than the die poses, on every layer.

**3. Every net contested itself.** `occupy()` stamped a halo per path cell
with no deduplication, so one route of 40 cells alone read 210 contested cells.
The congestion signal counted wire rather than conflict, the convergence
exit could never fire, and `history` charged each net for keeping its own
path.

**The common shape, and it is this project's most repeated one.** Each is a
quantity that is correct on the layer it came from and false on the layer it
was read into -- via3 *is* a cut, everywhere except on a capacitor; a
bounding box *is* the obstacle, for a convex one. And each was invisible
because the thing that would have disagreed did not exist: no DRC deck
reports a short, none reports metal over a block, and the only connectivity
instrument had defect 1 in it.

**What makes the difference between finding these in a night and not is
having written DD-13 down.** Nothing in the tooling knew the array may not
be crossed. A person reading a rendered picture did.
