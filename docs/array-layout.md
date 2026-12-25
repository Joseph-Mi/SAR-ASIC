# Capacitor array layout

`make array-layout` generates `build/layout/cap_array.gds`. `make verify-layout`
checks placement, streamed plate geometry, and extracted conductor connectivity.
`make drc-array` regenerates the GDS and checks it with both Magic and KLayout
through `sak-drc.sh` in the pinned tool container.

## Checking a saved artifact

`make check-layout LAYOUT=path/to/saved.gds` reads that exact GDS. It has no
layout-generation prerequisite and never calls the generator. To include
Magic and KLayout DRC, use
`make validate-layout LAYOUT=path/to/saved.gds`. DRC runs on a private snapshot
named for the top cell, so the input can have another filename or contain
spaces and the original remains untouched. Each DRC run keeps its snapshot
and reports in a unique directory under `build/layout/checks/`.

Add `ARGS="--report build/layout/validation.json"` to retain a JSON report.
It records the source file hash, resolution, electrical and dummy unit counts,
and recovered membership counts for each bottom net. Device LVS and parasitic
verification are explicitly reported as absent. A hash identifies the checked
artifact; it is not a geometry-equivalence test. Check the command's exit
status and the report's input hash when using reports in automation.

The checker requires the array's unit-reference hierarchy, slot properties,
branch cell ownership and terminal labels. It checks the supplied geometry,
including capacitor dimensions, block-interleaved ordering, dummy perimeter, strip
bounds, upper contacts, branch membership and orphan lower-metal conductors.
It permits changes such as moving an output label along its existing net;
it does not require an exact copy of the generator's routing polygons.
Flattening or discarding the slot properties is rejected rather than silently
reducing coverage. This is an array checker, not a full-tile signoff deck.

The generated-layout tests and the saved-file command share their conductor
extraction and upper-island checks. Tests edit a saved file after generation
and require rejection of removed contacts, wrong geometry, missing labels,
damaged metadata and orphan metal without changing the edited file. DRC
snapshot and report-path tests protect the original input from accidental
replacement, including through symlinks or hardlinks.

## Placement and contact access

`layout/array_place.py` takes the resolution from `interface.N_BITS`, unit side
from `sky130.mim_side()`, and available dimensions from `template.analog_strip()`.
The short dimension sets the rows; the width check reserves room for the
contacted field and the branch output trunks. Coordinates are local to the
analog strip, whose origin is the tile origin.

Electrical slot `j` is placed at physical index
`block_interleaved(N_BITS)[j]` -- the bit-reversed order of DD-17, applied
to chunks of `PLACEMENT_BLOCK` slots rather than to single slots.
Physical indices increase left to right, then bottom to top. Branch ownership
comes from `sar.branch_slices()`. The terminating electrical unit has a slot
and belongs to `branch_N_BITS`; perimeter and unused interior sites belong to
`dummy` and have no electrical slot. The terminating capacitor contributes to
total capacitance; the edge and filler dummies supply the surrounding pattern.

The bare-unit pitch from `sky130.mim_pitch()` is a lower bound once contacts
and wires are present. `layout/array_geometry.py` derives the horizontal pitch
from the metal3 contact tab's reach and its separation from the neighbouring
capacitor. It derives the vertical pitch from the row-channel track count and
via landing widths. Rows are fitted with that pitch, not with the bare-unit
bound. Both the plate locations and the final routed GDS are checked against
the analog strip.

Every unit has a metal3 bottom plate enclosing capm and a via3 contact to a
metal4 landing pad on its upper plate. A metal3 tab reaches left of capm to a
via2 contact and metal2 landing. The via2 cut stays outside the capacitor;
Magic's effective contact edge includes the enclosure that must be added
back when computing the drawn-cut clearance. Perimeter and filler units use
the same contacted geometry as electrical units but retain isolated terminals.
The layers, grid, spacings and enclosures are declared in `tech/sky130.py` and
checked against the running PDK decks.

## Upper and bottom connections

Electrical upper plates share metal4 row buses and a spine beside the left
dummy column. The spine is labelled `TOP_PLATE`, corresponding to the schematic
array terminal `top`; the terminating electrical capacitor joins it too.
Perimeter and filler dummies retain isolated upper pads.

Each electrical bottom plate reaches metal2 through its outside-capm via2.
A metal2 drop reaches the row track assigned to its branch, where a via1 joins
it to a horizontal metal1 bus. Row buses join vertical metal2 trunks to the
right of the field through via1. A crossing without a via is not a connection.
The trunks are labelled `b0`, `b1`, and so on for the weighted branches, and
`bd` for the terminating bottom terminal, matching the schematic's array
boundary. They are access points for the sampling and reference switches;
`bd` is not hard-wired to ground because the terminating unit also samples.

Track spacing includes the landing pads rather than only minimum-width wire.
The output margin and row pitch are reserved before placement, so adding
routing cannot silently extend a valid plate placement outside the strip.
Bottom connections run under the capacitor stack; metal3 shields the floating
upper plate as required by DD-13. Separate metal3 polygons use the distinct-net
spacing even when their branch names match. Shared-plate pitch requires an
actual merged polygon, not just a shared electrical owner.

## Checks and remaining circuit work

GDS references carry electrical slot properties. Readback uses transformed
capm polygons to recover positions and branch cells to recover ownership,
without a coordinate sidecar. Tests compare the physical ordering with the
golden permutation and check plate geometry and enclosure.

Upper-net tests union streamed metal4 polygons and identify the island under
`TOP_PLATE`. It must reach every electrical contact and no edge or filler
dummy. Removing a row or shorting a dummy are injected defects it must detect.

Bottom-net tests use KLayout's conductor extraction across metal1, via1,
metal2, via2 and metal3. Probing each bottom plate and labelled output must
recover exactly the slot sets in `sar.branch_slices()`, plus the separate
terminating unit. Distinct branch labels must identify distinct extracted
nets, and no branch may reach a perimeter or filler dummy. Removing a via2
must disconnect its unit, and an injected branch bridge must merge the nets.
This is extracted conductor connectivity, not capacitor-device LVS.

Dummy ties, guard rings, switches, capacitor-device LVS and parasitic
extraction remain circuit work. DRC runs at macro scope; chip density,
antenna closure and full-tile connectivity require the assembled layout.
The row/trunk routing establishes connectivity, not a measured bound on
branch resistance, settling or coupling. The placement study's gradient is
a scalar in physical-index order; folding that order into rows preserves the
permutation but does not establish cancellation of every gradient direction
in the plane.

## Inspecting the layout

Reload the generated GDS in KLayout and show the hierarchy below `cap_array`.
Enable metal4 drawing and its label purpose to see the upper row buses and
spine. Enable metal1, metal2 and the via layers to see branch collection and
the labelled outputs on the right. Toggle metal3 and capm to inspect each
bottom contact tab and its separation from the capacitor plate.

## What the extraction reads, and the linearity term it found

`make pex-array` (`scripts/array-pex.sh`). The extraction is flattened,
because the question is what hangs on one net. Converged against its own
threshold: cthresh 0.1, 0.01 and 0.001 fF all read **3701.855 fF over 70
couplings**, and 0.5 reads 3699.770.

Two checks that the netlist is the array and not something else: the 1024
units with a plate on `top` are exactly the electrical array, and the 149
dummies netlist as `vss vss` -- both plates tied -- so they are isolated,
as this document's connectivity section claims and as nothing had yet
confirmed from geometry.

**The top plate's parasitic to a *fixed* node is 0.2495 fF.** That is the
quantity M3 Step 1 cares about, since a parasitic to a fixed potential moves
no threshold and only divides the comparator's input swing. Against 9.87 pF
of array it divides the swing by 0.999975, so the 0.999 that figure has been
quoted at is confirmed and was, if anything, pessimistic.

**The other 403.50 fF is the finding.** It couples `top` to the *driven*
bottom plates, so it sits in parallel with the MiM units themselves and adds
to each branch's weight. It is roughly binary-weighted and not exactly, and
the error is in the direction that costs a code:

```
  branch  units    MiM fF    par fF   par/unit fF     effective fF
    b9      512   4733.44   192.3700      0.3757          4925.81
    b8      256   2366.72   101.2200      0.3954          2467.94
    b7      128   1183.36    49.4297      0.3862          1232.79
    b6       64    591.68    26.2836      0.4107           617.96
    b5       32    295.84    16.0666      0.5021           311.91
    b4       16    147.92     8.3191      0.5199           156.24
    b3        8     73.96     4.1838      0.5230            78.14
    b2        4     36.98     3.3186      0.8297            40.30
    b1        2     18.49     1.4480      0.7240            19.94
    b0        1      9.25     0.8568      0.8568            10.10
    bd        1      9.25     0.2495      0.2495             9.49
```

Per unit the parasitic runs **0.3757 fF on the MSB branch to 0.8568 on the
LSB**, a spread of 2.3x, and the direction is the one a reader should expect
once stated: a one-unit branch still needs its own met2 trunk, so its routing
per unit is the highest in the array. The nine lower branches therefore carry
**211.38 fF** of parasitic between them against the MSB's 192.37, while
holding one unit *less* MiM.

So at the mid-scale transition the lower branches outweigh the MSB:

```
  C_total                     9870.63 fF   (MiM alone 9466.88: routing adds 4.26%)
  1 LSB                          9.6393 fF
  code 511, all lower on      4935.32 fF
  code 512, MSB alone         4925.81 fF
  step                           -9.51 fF  =  -0.987 LSB
  DNL(MSB)                                    -1.987 LSB
```

**The step is negative.** This is not a missing code, it is non-monotonicity:
the array as drawn goes backwards at mid-scale. MiM alone gives exactly
+1.000 LSB, so every bit of this is routing.

**What is not yet established, and it matters before anyone redraws
anything.** Three things:

* The extraction is of the array *alone*. The switches and their drivers are
  not attached and their routing is not in it, so this is a lower bound on
  the routing term rather than the figure the chip will have.
* It assumes Magic's coupling capacitances are additional to the MiM device
  rather than double-counting its plates. The evidence is that 192.37 fF is
  4% of the 4733 fF device, which is the size of a fringe term and not of a
  duplicate -- but that is an argument, and the way to settle it is a test
  array of known geometry.
* Nothing here has measured the alternative. **DD-17 chose interleaved
  placement over grouped on the gradient alone**, and interleaving is what
  spreads a one-unit branch's routing across the whole array. So the
  hypothesis this extraction raises is that interleaving buys gradient
  immunity and pays for it in routing parasitic -- and the price measured
  here, 1.987 LSB, is larger than the gradient it was bought to cancel.
  Grouped placement loses a code at an end-to-end gradient of 0.4%; this
  loses one outright. The generator draws both, so this is one run and not
  an argument.

### That run is done, and the placements differ by two LSB

The same generator with `interleaved` replaced by the identity permutation,
extracted and measured by the same script:

```
                    par/unit, MSB   par/unit, LSB   mid-scale step   DNL(MSB)
  interleaved          0.3757 fF       0.8568 fF        -9.51 fF     -1.987 LSB
  grouped              0.3651 fF       0.8340 fF       +10.18 fF     +0.060 LSB
```

Grouped's per-unit parasitic is **flat across every branch that carries
weight** -- 0.3495 to 0.3799 fF from b3 to b8 -- and only climbs on the
one- and two-unit branches, where it cannot do much harm. Interleaved's
climbs steadily from the MSB down. The mechanism is the obvious one once
measured: a grouped branch is a compact block with a short trunk, and an
interleaved branch is scattered across the die and needs a long one.

**This did reverse DD-17, once the question was asked properly.** What the
measurement indicts is the *routing*, not the placement as such: the
parasitic is non-uniform because the trunks are. But interleaving is what
forces a one-unit branch to cross the whole array, so placement and routing
are not separable, and the choice was never the binary DD-17 posed.

**Scattering in chunks is the continuum between them.** Bit-reverse the
chunk indices and keep each chunk contiguous: `B = 1` is the full
interleave, `B = 2^N` is grouped. `studies/block_study.py` extracts all ten
powers of two and grades each on the only figure of merit that charges both
failures to one budget --

    s* = (budget - |DNL_routing|) / gradient_coefficient

the widest end-to-end gradient the array survives, its numerator from an
extraction of that exact placement and its denominator exact arithmetic:

```
   block   dnl_lsb  folded  grad_per_s   s*(1.0 LSB)  s*(0.5 LSB)   load_fF
       1    -1.987       5       0.999        broken       broken     3298.1
       8    -0.633       0       4.488         8.18%       broken     2082.0
      16    -0.268       0       8.477         8.64%        2.74%     1722.0   <- drawn
      32    -0.173       0      16.453         5.03%        1.99%     1398.4
    1024    -0.204       0     255.749         0.31%        0.12%      921.3
```

`PLACEMENT_BLOCK` is 16 because it is the maximum on both budgets. The
footprint is identical at every `B` -- 274.17 x 93.64 um, 71 columns by 17
rows -- so this costs no area, and the load the DAC drivers charge halves,
which is a settling gain rather than a price.

**Drawn and extracted, the array now reads:**

```
  DNL   min -0.268  max +0.227 LSB
  INL   min -0.315  max +0.328 LSB
  folded codes: 0
  C_total 9853.57 fF,  1 LSB 9.6226 fF
```

and the per-unit parasitic is flat from b3 to b9 (0.365 to 0.385 fF) where
the full interleave ran 0.376 to 0.857.

**The other two routes were considered and are not needed.** *Equalising the
routing* with dummy trunk segments would work and costs total capacitance,
since every branch then pays the worst branch's wire -- worth keeping if
block interleaving ever proves insufficient. *Going grouped* gives the
gradient back entirely, surviving 0.31%. Neither is free and block
interleaving is better than both on the combined budget.

What is now certain is only that the array **as currently drawn** is
non-monotonic at mid-scale, and that the placement is where the fix lives.

### Which metal carries it, measured

Drawn area by layer, the two placements side by side:

```
                        interleaved   grouped    ratio
  met1 (row tracks)        7780.5      2310.5     3.37x
  met2 (branch trunks)     1250.3      1053.1     1.19x
  met3 / MiM bottom        6463.9      6463.9     1.00
  capm (top plate)         4828.0      4828.0     1.00
  met4 (top-plate bus)     2298.0      2298.0     1.00
```

Three of the five layers are **identical** -- same plates, same buses, same
bottom plates -- so neither the capacitors nor the top-plate routing is where
the two placements differ. The difference is almost entirely **met1**, the row
tracks that gather each branch's units along a row, and interleaved needs
**3.37x** as much of it, because a branch whose units are scattered along a
row must traverse the whole row to collect them.

**And this closes off shielding as the cheap fix.** A shield works by putting
a grounded conductor between the victim and the aggressor, and between met1
and the top plate sit met2 and met3 -- both carrying branch signals, neither
spare. `docs/floorplan.md` forbids met5. **There is no free layer to shield
with**, so the fix has to be less wire or equal wire, not a shield.

### Why 4% of the array is enough to break it

The parasitic is small, and the intuition that says so is correct: the plates
hold 9466.88 fF and the routing adds 403.50 fF, which is **4.3%**, a ratio of
23 to 1. Per unit area the routing is weaker still -- met1 sits four layers
below the top plate against the MiM's own thin dielectric -- and it only
reaches 4.3% because there is more drawn metal than there is plate.

What makes 4.3% fatal is the resolution, not the size. **One LSB is 1/1024 of
full scale, 0.098%.** So the routing term is worth about 44 LSB of
capacitance, and it needs to be only ~2.3% out of proportion to spend a whole
LSB. Measured, it is **2.3x out of proportion** between the MSB and LSB
branches -- and that is where the two LSB comes from. A converter at `N_BITS`
has no room for a 4% term it does not control, however small 4% sounds.
