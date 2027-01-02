# SAR ADC (Tiny Tapeout, Sky130)

## What we're building

A mixed-signal charge-redistribution SAR ADC on a Tiny Tapeout analog tile
(2x2, fallback 1x2). A binary-weighted capacitor array serves as both
sample-and-hold and internal DAC; a StrongARM latch comparator makes bit
decisions; a Verilog FSM runs the binary search and hands results out over the
digital pins.

Analog half is hand-drawn custom layout. Digital half goes through LibreLane.
Both live in the same tile, and **we own the merged GDS** — TT hardens nothing on
our behalf for an analog submission. The flow is:

```
hdl/      --LibreLane-->  macro.gds + macro.lef  --+
                                                    +--> tile GDS --> DRC/LVS --> submit
xschem/   --Magic-->      analog GDS             --+
```

Not targeting a near-term shuttle. A first custom analog layout on a two-week
deadline is how you miss a submission.

---

## Design decisions

**DD-01 — RTL is pure Verilog-2005. No SystemVerilog in the RTL tree.**
The TT-mandated `tt_um_*` top must be Verilog-2005 regardless; a single dialect
avoids a synthesis-support boundary running through the middle of the digital
half. Consequence: no `always_comb` latch detection, so we compensate with
default-assignment style and `yosys check -assert` in CI.

**DD-02 — Container tag is pinned, never `:latest`.**
Image: `hpretl/iic-osic-tools:2026.07`. The `iic-osic-tools` helper repo is
checked out at tag `2026.07` to match — the start scripts and the image are
versioned together. Bump both at once, deliberately, and re-run the M0 smoke
test after any bump. `make container` enforces the match: it checks the helper
repo out at `OSIC_TOOLS_TAG` before starting the image at that same tag. No
devcontainer — VNC plus VS Code over WSL covers it, and a devcontainer image is
a separate tag namespace that would be a third thing to keep in sync.

**DD-03 — Vref gets its own analog pin, separate from VDD.**
The array pulls charge from Vref on every bit trial and TT analog pins have real
series R (mux switch + bond wire + trace). Sharing with VDD means Vref hasn't
recovered when the comparator fires.

**DD-04 — Comparator interface carries both outputs (`cmp_out`, `cmp_out_n`).**
Their being equal is a free metastability flag.

**DD-05 — Host OS is not a project dependency. No EDA tools installed outside
the container.**
Course docs warn against Ubuntu 24; that applies to the manual-install path, not
to us. The WSL2 distro only runs `docker`, `git`, and bash — everything else
lives in the pinned image (itself Ubuntu 24.04). We ended up on Ubuntu 26.04
"resolute" and it is irrelevant.

**DD-06 — Docker Engine installed natively inside WSL2 Ubuntu, not Docker
Desktop integration.**
Docker Desktop's WSL shim failed to relocate its proxy binary into 26.04
(`install: No such file or directory` across `/run`, `/tmp`, `/dev/shm`). Native
Engine removes the shim entirely, drops a filesystem hop on every container I/O,
and decouples the daemon from Docker Desktop's update cycle. Requires
`systemd=true` in `/etc/wsl.conf` (WSL default now) and the apt repo pinned to
`noble` — Docker publishes no `resolute` directory. Revisit that pin when they do.

**DD-07 — All work lives on ext4, never `/mnt/c`.**
drvfs adds per-syscall latency across the VM boundary (brutal for the
hundred-thousand-file LibreLane runs), mishandles the symlink forest `open_pdks`
builds under `sky130A/libs.tech/`, and forces uid/gid regardless of what the
container start scripts pass. Repo lives at `~/github/SAR-ASIC`. Note: files
copied in from drvfs arrive mode 777 and show up as spurious git mode changes —
normalize to 644/755 before committing.

**DD-08 — The top plate is referenced to Vcm, not ground.**
The reference cancels out of every decision, so both choices convert the same
codes; they differ in where the node travels. The widest swing is the first
trial, +-VREF/2 around the sampling reference. Referenced to ground that is
-VREF/2..+VREF/2: switch junctions on the node forward-bias below roughly
-0.5 V and leak the held charge, and an NMOS-input StrongARM cannot resolve
near 0 V. Referenced to Vcm (`VCM_FRACTION` of VREF in `sar.py`) it is
0..VREF, inside the rails, with the same ratios, so every matching and yield
result carries over. Contract this creates: leaving the sample phase, bottom
plates go straight to the first trial word -- never through all-ground, which
would drop the node to Vcm - Vin, down to -VREF/2 even with Vcm. The
comparator compares the top plate against Vcm. The FSM honours this by
driving the first trial word (`protocol.py:first_trial`) from reset and from
start, so `dac_b` is never all-zeros while a sample is held and the word does
not change between the sample and the first decision. In M3 Vcm is an ideal
source; whether silicon gets it from its own pin or an on-chip divider is an
open interface question, answered by M3's settling runs, not decided here.

**DD-09 — Circuit simulation harness lives in `sim/`, not `sandbox/`.**
Design code may not import from the sandbox, and M3's harness is design code:
its pass criterion is the golden model's decisions. So the deck runner moved to
`sim/`, the sandbox imports it from there (never the reverse), and `make
verify-analog` runs `sim/`'s tests. Tests needing the simulator skip where
ngspice is absent -- CI has none -- so the parser and generators stay checked
everywhere and the circuit runs are checked in the container.

**DD-10 — Vcm is its own analog pin, driven and decoupled off-chip.**
M3 Step 4b measured every on-chip option: a divider stiff enough costs ~mA of
static current; hung on the VREF pin it sags the reference into a gain error of
tens of LSB; a light one needs nF of decoupling, which the tile cannot hold; a
buffer is a new small-signal design. Off-chip, a divider from the Vref source
plus a 1-10 uF ceramic at the pin (or a bench supply) costs nothing on-chip,
and the pin's kick settles through R_pin * C_total -- in the same loop as
sampling Vin: the two pins are in series with the top switch, so sampling's
tau is (R_vin + R_top + R_vcm) * C_total (Step 6). Only its steadiness within a conversion matters, not
its accuracy (proven: a 10%-wrong steady Vcm converts identically). Bonus: a
settable Vcm is a zero-area DFT knob -- sweep it to measure comparator offset
vs common mode, and to find where the top plate starts to leak.
Pins: `vin`, `vref`, `vcm` = 3 of the 6 usable `ua`.

**DD-11 — Bottom-plate sampling, phases made inside the analog block by a
self-timed generator from the one `sample` wire.**
When sampling ends, the top switch (holding the top plate at Vcm) must let go
*before* the input switches (holding the bottom plates at Vin). Every MOS
switch dumps its channel charge when it turns off; the top switch passes a
constant Vcm, so its dump is the same every conversion -- an offset, removable.
The input switches' dump depends on Vin -- distortion -- and with the top plate
already sealed it lands on bottom plates that are about to be driven to
VREF/GND anyway, so it never reaches the sample. Measured (Step 4c): top first
leaves ~0.1 LSB that varies with Vin; together ~0.9; bottoms first ~1.7.

The generator is drawn (`xschem/phase_gen.sch`, `sim/phase_gen.py`): a logic
sheet, every gate a stack, the lines between gates carried by name, because
what a reader needs from it is which line each gate watches. It is generated
from `analog.generator_devices` and netlisted back against it, and the
arrangement names where each gate goes and never what is in one -- the gates
are read out of the netlist by the names `_inverter`, `_nor`, `_buffer` and
the detectors give their devices, so a gate that gains a transistor gains it
on the page and a gate the drawing places and the circuit does not is refused.

How the generator guarantees the order: three NOR gates, two of them
cross-coupled. phi_top (top switch) follows `sample`. phi_bot (input switches)
= NOR(NOR(sample, top_still_on), conv_still_on): it cannot fall until the top
line is off, nor rise until the conversion line is off. phi_conv (conversion
switches) = NOR(sample, bot_still_on): it cannot rise until the input line is
off. Each "still_on" is an off-detector on the line the switches' gates
actually hang on -- a skewed inverter (strong NMOS, weak PMOS lengthened
rather than narrowed) whose switching point sits near the transistor
threshold, below where the top switch conducts --
so each phase waits for the previous switch to be *really* off, however slow
its wire, load or corner. Like a relay baton: runner 2 cannot leave until the
baton is in hand, whereas a delay chain is runner 2 leaving on a stopwatch.
The first version read the lines at the NOR's mid-supply threshold and failed
a slowed-line test; the off-detectors are what made the order hold by
construction. Keeps the interface frozen; timing lives next to the switches.

**DD-12 — Single-ended, conventional binary switching.**
One array; the comparator sees the top plate against `vcm`. Differential was
weighed and not taken for risk and schedule, not area (a second array fits the
strip): what limits this design is settling time at the slow corner, and
differential doubles the switches and the load on the reference pin; it needs
a fourth `ua` pin and a differential bench source; and it reopens most of
M3. Vcm-based switching halves the array but makes `vcm` a
DAC level (Vcm != VREF/2 becomes INL, undoing DD-10's "steady is enough"),
adds a mid-rail switch per branch, and makes `dac_b` three-level. Revisit it
only if the floorplan stops fitting; differential is the second-tapeout
upgrade. Reasoning in `docs/topology.md`.

**DD-13 — The single-ended top plate is protected by layout, supplies and
timing.** Top plate on the MiM's upper plate (met3 bottom plate shields it
from substrate); comparator input pair in its own n-well; double guard ring
around array + comparator; nothing routed over the array; comparator inputs (top,
`vcm`) routed as a matched pair; `dac_b` buffers at the array edge;
star-routed analog ground; decap on the comparator supply; decap on
`vref`/`vcm` only as the settling laws size it. In the RTL (M4): one clock
domain, external SPI synchronised and register writes to the analog half held
until a conversion ends, result pins change only at the end of a conversion
(DFT streaming modes are exempt and are not accuracy measurements). Board:
`vin` clamped to ground..VREF with series R. Shields cost comparator margin,
never linearity (Step 1). List and reasoning in `docs/topology.md`.

**DD-14 — The result is read in parallel, its most significant bits on the
dedicated outputs; SPI carries configuration, never the result.**
A dedicated output cannot contend with anything on the board, so the result
sits there, and the bidirectional group carries what is left over, the flag,
and SPI where the platform's own conventions put it -- a convention worth more
than a tidier map, because it is what lets an off-the-shelf daughterboard talk
to the chip. Most significant bits first: those pins alone have to read as a
number across the whole input range, where the low bits alone wrap, a resistor
ladder on them draws a sawtooth instead of a ramp, and an analyser short of
channels reads nothing meaningful. Rejected, and why: serialising the result
(the conversion rate is nowhere near the pins' limit, so a protocol buys
nothing and costs a decoder at the other end), a second beat on the dedicated
outputs (measured, the bidirectional pins are electrically the same as the
dedicated ones, so there is nothing to save), and truncating (the spare pins
are there).

The register behind those pins takes a result under one of two modes, each
selected by a pin so the part moves between them with a jumper and no
firmware: every conversion while the hold pin is low, or one when that pin's
rising edge asks for it. A request outlives the edge that made it, so a press
between conversions is never lost and a bouncing contact captures once rather
than needing a debounce. The flag is up for exactly the cycle the register took
a result, in both modes, so firmware is written against one rule -- wait for
the flag, then read the pins -- and never has to know the mode. Holding the
result does not hold the converter: an asynchronous pin gating the search is
how a half-finished code gets latched.

`pins.py` declares the map and derives the bidirectional group's output
enables; a test fails if the RTL states either again.

**DD-15 — The part is specified at room temperature, and the corner set is
read against that.**
What is being built is a bench part on a Tiny Tapeout board, measured on a
desk. The industrial range the corner runs use was inherited rather than
required, and naming the real one changes what a failing corner means. Two of
the comparator's corners fail outside the bench range and neither is inside
it: fast silicon at high supply and 125 C leaves its noise margin at nothing,
and slow silicon at -40 C does not resolve inside the conversion clock. Both
are the tail's current spread -- the tail is a switch, so its current is
whatever the process, supply and temperature give it, and the extremes of
temperature are where that spread runs out of margin.

So the corners are still run over the wider range, because a result that only
exists inside the specification cannot say how close to the edge the design
sits. They are read as margin rather than as pass or fail. Widening the
specification later is a circuit change and not a re-run:
`docs/comparator.md` says what it costs, cheapest first.

---

**DD-16 - The unit capacitor stays at 2.0 um square, held rather than chosen.**
The value does not move; what it is does. `CAP_MIN_AREA_MIM` was 4.00 um2
presented as the smallest the process draws, and it is not -- no running deck
states a minimum area for the MiM, the only size rule is a 1.0 um minimum
width, and the device's own model defaults to a micrometre each way. So a
square a quarter of this is legal to draw, and whether to draw it was open.

**What the evidence actually supports, axis by axis.** The honest summary is
that almost nothing discriminates, and saying so is the decision:

| Axis | Where the number comes from | Does it choose a size? |
|---|---|---|
| Matching, sigma_DNL(MSB) | `CAP_A_C` read from the PDK, the law confirmed in ngspice (`test_mim`: 0.057% measured against 0.059%), 10,000 arrays per point | **No.** `p_missing` is 0.000000 at 1.0 um and at 2.0 um; halving the unit costs 0.0185 ENOB |
| kT/C | arithmetic on the PDK's capacitance | **No.** 0.040 against 0.021 LSB, both far under one |
| Fit in the strip | the PDK's `capm` pitch rules through `mim_fit` | **No.** Every candidate fits interleaved at every split |
| Gradient | the closed form, and measured over 10,000 arrays a point (`placement_baseline.txt`) | **No.** Size-independent; placement decides it (DD-17) |
| Sampling speed | the loop measured at each corner, `R_PIN` from the platform spec | **Rate only.** The acceptance's clock is 225 ns and a conversion 4.7 us (212 kSa/s) at this size and the large capacitance corner; a 1.0 um unit would rescale it to about a third. Nothing fails, and no conversion rate is specified |
| Top switch charge | the measured R(W) curve | **Favours smaller**, 0.42x at a 1.0 um unit -- but it is an offset, and DFT mode 4 measures it in the field |
| Off-switch leakage | measured, below | **Favours smaller**, by 15x at the hot corner, and it is the one axis whose margin is thin: 1.5x at ff/125 C against 676x at the specified temperature |
| Coupling onto the top plate | nothing | **Cannot be evaluated without a layout** |
| Top-plate parasitic | nothing | same |

So the four quantities a smaller array is usually argued to spoil do not
spoil: two are immaterial, one is size-independent, and one never bound. Of
what is left, two favour a smaller unit and the two that could plausibly
favour a larger one are rungs of the fidelity ladder that need a drawn and
extracted array -- which is M6, not today. That circularity is the real
reason this is underdetermined.

**Why it stays here, then.** Because every measured result in this repository
sits at this size: `analog.Mim.area` defaults to this constant, so the corner
acceptance, `sim/offset_baseline.txt`, `test_mim`'s anchors, the first-trial
error figures and the settling measurements were all taken at a 2.0 um unit.
Moving it spends a re-verification -- the twenty-minute corner acceptance
among it -- to buy nothing that has been demonstrated. That is a weaker claim
than an optimum and it is the one the numbers carry.

**The decision is reversible and has a trigger.** When M6 draws the array and
`sak-pex.sh` extracts it, coupling and the top-plate parasitic become
measurable; if either argues for a different size, or if the leakage margin
below is confirmed against a real layout rather than the models' default
junction geometry, this is reopened. Nothing downstream depends on the value
except through this constant.

**The floor the constant is not is now a separate quantity, and tested.** This
decision rests on the process stating no minimum *area* for the MiM, only a
1.0 um minimum width -- which was read once and then repeated in prose, a
docstring and a test name without anything checking it. Both running decks are
now asserted to state no `capm` area rule, with met3's and met4's own area
rules as the control that proves the search works, and the smallest drawable
plate is `sky130.mim_min_area()`, the width rule squared, which is a quarter of
this constant. The test the comment here has been promising -- that the unit is
held to a width rule rather than to a rule it invented -- exists.

What it caught is that the yield figure was drawing the claim. Its boundary
between matching an array can reach and matching it cannot was computed from
`CAP_MIN_AREA_MIM`, so a committed panel declared unbuildable everything past
0.26% when the real floor is 0.47% -- a factor of 1.8, since matching goes as
the root of area, and most of the range the sizing argument happens in. The
line is `plots.buildable_area()` now, each flavour by its own kind of rule, and
a test disagrees with it. The VPP's own 3.24 um2 turned out to be right and
merely unverified: that device is not parametric but a menu of fixed drawn
sizes, so its smallest shipped cell is its floor, and a minimum area is a real
quantity there and a category error here.

**Three wrong answers preceded this one, and the pattern is worth more than
the conclusion.** First 1.0 um, from reading `unit_study`'s committed "area is
the constraint" as a measurement -- it had a passing test, but the test
asserted the same square-block-against-strip-height comparison, so it
confirmed the arithmetic and not the claim, while `docs/floorplan.md` carried
the right table in the same tree. Then 1.5 um, from a seven-column margin
table whose discriminating column was still that square fit: adding axes to a
table whose dominant axis is wrong yields a more confident wrong answer, and
the appearance of rigour was the failure. Then 2.0 um for the wrong reasons --
having found the real constraint dissolved, four axes were promoted to
decisive that are not, including leakage, which points the other way. The
discipline that would have caught all three: per axis, state the budget, the
margin, *and whether the axis can discriminate at all*, and when none can,
report that instead of reaching for a reason. `test_every_candidate_fits_
interleaved_by_rows` is the guard against the specific error; this paragraph
is the guard against the general one.


**DD-17 - The array is scattered in chunks of `PLACEMENT_BLOCK` = 16 slots:
neither grouped nor fully interleaved, and the middle is forced rather than
chosen.**
*Superseded in part by extraction.* What follows below is the gradient
argument, which stands and is why the array is scattered at all. What it
could not see is the routing, because routing has no capacitance until a
layout exists -- and when the array was finally drawn and extracted, the
full interleave this decision originally mandated turned out to **lose two
codes**. The amendment is at the end of this decision.

Grouped placement amplifies a linear gradient by about a quarter of the
array. For an end-to-end fractional gradient `s`, DNL at the MSB transition
is `mismatch.gradient_dnl_msb` times `s` -- exactly
`(M^2 - 2M - 2) / (4(M-1))` with `M = 2^N`, which is **255.749** LSB per unit
of `s` at ten bits. The familiar `(2^N - 1)/4`, 255.75, is the asymptotic
form of that: right to three parts in a million here, and out by 1.3% at four
bits, so it is the expression to reason with and not the one to compute with.
Interleaved placement -- branch-order slot `j` taking the physical position
whose index is `j`'s bits reversed -- leaves **0.999** LSB per unit of `s`.
The ratio is `2^(N-2)`, so the advantage *grows* with resolution: four times
at four bits, 256 times at ten.

So grouped loses a code at `s = 1/255.749`, four parts in a thousand across
the array. Measured over ten thousand arrays per point
(`studies/output/placement_baseline.txt`, `make placement`, drawn by
`plots.plot_placement`): at `s = -0.3%` grouped scraps 0.05% of parts, at
`-0.4%` it scraps **62%**, and at `-0.5%` and beyond it scraps **all** of
them and the model declines to report an ENOB at all. Interleaved scraps
nothing anywhere in the sweep, which reaches 5%, and holds 10.008 ENOB
across the whole of it.

**Three things the first version of this decision got wrong, all found by
writing the study it already claimed to rest on.**

* **The sign is not a formality, and a one-sided sweep measures the gentle
  half.** Which end of the die is thicker is arbitrary. A slope that makes
  the MSB branch the *large* one widens the MSB step -- positive DNL, a
  linearity cost that is survivable to 5% and beyond. The opposite slope
  narrows it, and at DNL = -1 LSB the code is unreachable and the part is
  scrap. At `s = +5%` grouped placement scraps nothing; at `s = -0.5%` it
  scraps everything. A sweep of positive gradients alone reports `p_missing`
  of zero at every point and passes a placement that loses whole wafers.
* **Interleaving does not cancel the gradient, it divides it by `2^(N-2)`.**
  The residue is about one LSB per unit of `s`, approaching one from below as
  the array grows. That is still a code surviving any gradient short of 100%,
  so the conclusion stands, but "unaffected" was wrong and the number is
  worth having: it is what a future resolution change scales.
* **The stated mechanism was false.** It said interleaving puts every
  branch's centroid within 0.0005 of the array's. It does not, and not
  nearly: the LSB branch is a single unit and bit reversal strands it at
  physical position 0, the far end of the die, for a centroid of -0.5 -- the
  worst value available. Only the top four branches are anywhere near the
  middle. What is actually centred is each branch's centroid *times its unit
  count*, and those come out antisymmetric from the second branch upward, so
  they cancel in pairs. A branch at the very edge of the die costs nothing
  when it has one unit there, because one unit is one LSB. `mismatch.
  centroids` reports them and the mechanism is asserted rather than described.

The gradient term carries no capacitance, so a bigger unit buys no immunity
and only placement does. (Strictly the two are not independent: a fixed
process gradient in percent per micrometre spans less of a physically smaller
array, so a smaller unit does see a smaller `s`. The effect is real, is far
too small to outweigh DD-16, and does not change this decision, because
nothing makes grouped safe.) Interleaving costs rows, which is the trade
`mim_pitch` describes -- and since those rows are available at every size,
there is no trade left to make.

**The amendment: the question was never grouped-or-interleaved, and the
first extraction said so.** Everything above weighs one term, the gradient,
and it weighs it correctly. It is silent on a second term that does not
exist until there is a layout: the wire that collects each branch. A
branch's weight is `C_k = 2^k u + p_k`, and `p_k` is not proportional to
`2^k`, because a one-unit branch needs a whole trunk exactly as a 512-unit
branch does. Fully interleaved, every branch must cross the array however
few units it owns, and the disproportion reaches 2.3x -- which at ten bits
is worth two codes. Measured, and then confirmed in the closed loop: the
converter emitted 508, 509, 512, skipping **510 and 511**.

**So the two failures pull opposite ways and the scheme is a continuum, not
a pair.** Scatter in chunks of `B` slots -- bit-reverse the chunk indices,
keep each chunk contiguous -- and `B = 1` is the full interleave above while
`B = 2^N` is grouped. `mismatch.block_interleaved` is that permutation and
`PLACEMENT_BLOCK` picks the value. The figure of merit has to charge both
failures to one budget, which is the widest end-to-end gradient the array
survives:

    s* = (budget - |DNL_routing|) / gradient_coefficient

its numerator measured from an extraction of that exact placement, its
denominator the exact arithmetic above. `studies/block_study.py` extracts
all ten powers of two. When this was written 16 was the maximum on both
budgets, against 0.31% and 0.12% for grouped and *nothing at all* for the
full interleave, which is already broken before any gradient is applied.

**It is no longer the maximum on either, and the fourth amendment below is
why.** `FIRST_LANE` = 3 improved the routing term at every chunk size, and
it did not improve it uniformly, so the optimum moved:

```
  block   dnl_lsb  folded   inl_pp   s*_1.0    s*_0.5
      4    -0.449       0    0.581   0.22104   0.02057
      8    -0.153       0    0.303   0.18869   0.07729   <- max at 0.5 LSB
     16    -0.101       0    0.178   0.10600   0.04701   <- committed
   1024    -0.235       0    0.285   0.00299   0.00104
```

The figure of merit now names **4** at the whole-LSB budget and **8** at the
half-LSB one; 16 is second on one and fourth on the other. **16 is kept
anyway, and that is a decision rather than an oversight**, because `s*` is
not the only axis and the three disagree: 16 has the best DNL of any chunk
size measured (-0.101 against 8's -0.153 and 4's -0.449), the best INL
(0.178 against 0.303 and 0.581), and the lightest load (1413 fF against 1751
and 2166), which is settling the DAC drivers do not have to pay for. What 8
buys is 1.64x the gradient margin at the half-LSB budget.

So the trade is a real one -- measured linearity today against unmeasurable
process gradient tomorrow -- and it is Joseph's, not a number's. What makes
it safe to defer is that **no chunk size from 4 to 1024 folds a code**, which
is the failure this decision exists to prevent; the choice between them is
margin, not correctness.

A caution for whoever takes it: the first time this sweep disagreed with the
committed value it was because the instance was broken, and acting on it
would have been wrong (the amendment below). This time the instance is the
best the array has measured, so the disagreement is informative -- but the
rule stands that `s*` recomputed after any routing change is a new
measurement and not a confirmation of the old one.

What it costs is gradient suppression, 256x down to 30x, and what it costs
in area is **nothing**: the footprint is 199.17 x 93.64 um at every `B`,
because the metal that changes runs in channels that already exist. The
load the DAC drivers charge halves, 3298 fF to 1722 fF, so settling
improves rather than paying. Drawn and extracted, the array reads DNL
-0.268 / +0.227 LSB and INL -0.315 / +0.328, with no code missing.

**A third term was invisible to both, and it folded a code.** Everything
above weighs the gradient and the trunk routing, and both are about *which
plate* a branch owns. Neither can see **which metal1 lane inside a row** a
branch's trunk is drawn on -- and that is a linearity term too, because a
row's eight lanes span +-1.785 um about the plate centre while the bottom
plate's own metal3 covers only +-1.14. The outer lanes are therefore
unshielded from the top plate and the inner ones are not: a b9 row segment
reads 187.06 fF on lane 3 and 187.55 on lane 7, and a one-unit b4 segment
goes 6.346 fF to 6.667.

Lanes were packed from lane 0 upward by rank within the row, which puts the
light branches on the exposed outer lanes and keeps the MSB -- which ranks
last -- under the plate. `p_k / 2^k` then ran 0.365 fF/unit at b9 against
0.399 at b7, the MSB step came out 0.701 LSB short while b0..b8 were 0.715
LSB over in total, and **the array folded a code**: DNL -1.416 with
`PLACEMENT_BLOCK` = 16, where the same placement had measured -0.268.

`FIRST_LANE` = 3 is the fix, and it is a one-line change that starts each
row's block of ranks under the bottom plate instead of at the row's edge.
Measured by extraction, worst DNL against first lane: 0 gives -1.416, 1
gives -0.907, 2 gives -0.307, **3 gives -0.101 with INL 0.178 p-p and no
code folded**. Lanes 4 and 5 reach a similar worst DNL with large positive
error instead. So the array is now better than it has ever measured --
-0.101 against the -0.112 of the routing this replaced and the -0.268 of
the figure this file carried for a month -- at an unchanged 199.170 x
93.640 um footprint.

**And the chunk size was nearly changed instead, which would have worked
and been wrong.** On the broken routing, `s*` recomputed over the whole
sweep put its maximum at B=64, which folds no code -- so DD-17's own figure
of merit, applied correctly to the layout as drawn, selected a different
answer. It would have bought monotonicity by giving up three quarters of
the gradient margin the decision exists to buy (`s*` 0.0255 against 0.106),
to compensate for a defect one lane index away. **A figure of merit
evaluated on a broken instance recommends working around the breakage**,
and it reads exactly like a measurement.

**The lesson is about the order the three terms became knowable, not about
any of the answers.** The gradient is closed-form, so it could be settled at M1
from arithmetic alone, and it was. Routing is geometry, so it could not be
settled until M6 drew it -- and sky130 ships **no spatial model whatever**
(zero files in `libs.tech/` mention a gradient, a systematic or an
across-chip term; the MiM's only mismatch parameter is an `AGAUSS` draw
independent per instance, taking no position argument). So a decision was
taken early, correctly, on the only term that could be computed, against a
risk that cannot be simulated at all -- and the term that actually bound was
the one nobody could see yet. That is an argument for `s*` as the figure of
merit: when one of two terms is unknowable, maximise how much of it the
design could survive.


**DD-18 - Each branch's DAC switches get a driver of their own, as deep as
that branch's own load.**
The switches are binary-sized -- branch `k` is `2**k` units wide -- so the
gate a driver has to charge runs from 0.5 um on the LSB branch to 512 um on
the MSB's PMOS. That is 512 to 1 across one bus, and what the decision is
really about is where the taper lives.

**Not on the digital side.** The macro would have to charge the widest
branch's gate itself, across a tile-crossing route, and the bus's ten bits
would be ten different loads for STA to close against. **Nor one depth for
the whole bus**: sized for the MSB it is four stages of delay and area on a
branch whose switch is half a micrometre wide, and sized for the LSB it does
not drive the MSB at all. So each branch's chain is as deep as its own load
asks and no deeper -- `_taper_exponent` solving `fanout**(e+1) * unit >=
load`, which is nothing cleverer than the usual taper applied per branch
instead of per bus. It comes out at zero stages on the four lightest
branches, where the NOR that forms the gate is the driver, and five on the
MSB's reference switch.

**What the digital half sees of it is one number.** 4.00 um of gate on every
bit -- one NOR input and the bit's own inverter -- the same on bit 0 as on
bit 9 (`analog.dac_bit_load`, measured rather than asserted of itself:
`test_every_bit_of_the_bus_carries_the_same_load` reads the widths out of
the netlist). The 512-to-1 spread is entirely behind the drivers, which is
the point: the boundary carries a load, not a distribution.

**The logic is two NORs and an inverter a branch**, off the conversion line
inverted. The switch to ground wants the line up and the bit down, which is
`NOR(cnv_n, bit)` and already the polarity its gate wants; the switch to the
reference wants both up, which is that same gate against the bit's
complement, and its gate wants the opposite polarity. So one taper is even
and the other odd, and where a load's depth comes out the wrong parity the
extra stage goes at the *front*, where it is a unit inverter, rather than at
the back, where it would be the widest device in the block. Which is the
phase generator's own complement-line trick, mirrored -- there the chain is
shortened by one and started a step larger to end inverted at the same
width.

**What it replaced**, and why the replacement was overdue: a pair of
B-sources computing each gate as a product of the two lines. They converted
correctly, and they are what ended ngspice 46's full-scale stalls, so they
earned their place. But a gate with no width has no delay and no load, so
everything about this boundary went unmeasured behind them -- both of the
open findings it closes were open for that reason and not for want of
attention.

**And it cost the ordering guarantee**, which is an open finding below
rather than a footnote here. DD-11's phases hold their order because each
watches the line the switches' gates actually hang on; these gates now sit
behind a taper and the generator still watches `phi_conv`. The order holds
at every corner measured, by 114 to 310 ps -- but by arithmetic on two
independent delays rather than by construction, and 5 pF on the MSB's gate
line loses it.

**What it did not cost is the shape of the error**, which was an open
question for three weeks because only one side of the comparison was ever
run. Measured against the pre-change module kept beside it
(`build/dacdrv/oldmod`, byte-identical to the commit before this one;
`build/dacdrv/shape.py`, both logs beside it), every threshold away from the
top of the range is *identical to five decimals* -- 60.56262, 252.56262,
508.57043, 892.58606 -- and so is the offset, -3.4296 LSB. Only the top code
moves, and the bend at full scale goes 0.6992 -> 0.7383 LSB, a margin of
1.43x -> 1.35x against the 1.0 where a code is lost. So the bend is a
property of the block and not of the drivers, which add 5.6% to it; what is
thin at full scale was thin before. The one axis to watch is that this is
the thinnest margin anywhere in the block, which is why it is an open
finding below rather than a line here.

**Do not reconcile the 0.7383 here with the 0.7344 in the committed
`threshold_baseline.txt`.** They are the same quantity measured in two runs,
and the committed one is not more correct -- it is differently timed. This pair was
taken in one session against the module kept beside it, so the 5.6% is a
*paired* result and substituting either half from another run destroys the
only thing the comparison establishes. Which the two runs themselves show:
every threshold away from the top agrees *exactly* -- 60.56262, 252.56262,
508.57043, 892.58606 and the -3.4296 offset are the committed control row's
figures to the digit -- and only code 1023 moves, by 0.0039 LSB. That is
half of the search's 0.0078 bracket, and bisection cannot return half a
bracket: `locate` has exactly one path that can, the early exit when an
input's repeated readings straddle a code, which its docstring records as
what the generic block's *top* transition does. So the least reproducible
code in the sweep is the one the bend is measured at, by construction, and
the figure to carry is the ratio rather than either endpoint.

**DD-19 - The comparator's filter capacitance is drawn, as five identical
MiM plates on one `vss` plane, and the flavour is forced rather than chosen.**
`Cxp`, `Cxn` and `Cbias` are not load models. `Sizes.c_node` says so --
"added deliberately... a design knob and not a parasitic" -- and the noise
law makes it load-bearing: `sigma = sqrt(4kT/(gm*t_int))` with
`gm*t_int = efficiency * C_node * dV`, which at the worst corner's measured
1.647 pF puts four sigma at **0.41 LSB** against a half-LSB budget. Halve it
and that becomes 0.58; quarter it, 0.82. So 200 fF a node is the
specification, not padding, and a layout without it is a layout of a
different circuit.

**Which is what the gate was excusing.** `scripts/comparator-lvs.sh` removed
all five declared capacitors to make LVS pass, and `docs/comparator-layout.md`
recorded that as a virtue on the grounds that "none of them is drawn". Two of
the five -- `Coutp`, `Coutn` -- are the digital half's input and legitimately
absent. The other three were 510 fF of this block's own circuit, excused by a
filter that could not tell a component from a load because both are spelled
with a leading C. `EXTERNAL_CAPACITORS` and `ONCHIP_CAPACITORS` are separate
lists now and only the first is removed.

**The flavour is `cap_mim_m3_1`, and the alternative is not available.**
sky130 ships two MiMs; `cap_mim_m3_2` sits a level up and would have cost no
floor area, because this block's met4 is empty -- and `docs/floorplan.md`
forbids met5, which is where its contact goes. VPP is worse than a density
problem: it is absent from `libs.tech/combined/continuous/` entirely, 0
occurrences, and exists only in the 76 superseded `libs.ref` files that the
same document calls superseded. A MOS capacitor is 8.33 fF/um2 against the
MiM's 2.00 (`toxe = 4.148e-9`, read from the PDK) and would fit in a
quarter the area, and it is wrong here for a reason that is not area:
`t_int` depends on `C_node`, so a voltage-dependent capacitance makes the
integration time a function of the signal, on the node the decision is taken
from. MiM is linear. `Cbias` sits at a fixed mirror voltage and is the one
of the three where a MOSCAP would be defensible; it is drawn the same way
for uniformity.

**It does not fit over the block, and the figure that said it might was a
bound.** `capm.11` holds a plate 1.34 um off unrelated met3 -- Magic's
value; the running klayout deck says 0.5 and the strict one is corroborated
twice. Growing the twelve met3 trunks by that leaves 199 um2 of the 415 um2
footprint free against 250 um2 needed, which reads as a near miss and is
not one: what is left sits in bands about 3 um tall and no plate is under
6.9 um on a side. **A free area is not a free rectangle** -- the same error
`docs/floorplan.md` records making with the array's pitch, made again here
and caught by asking where the rectangles were. So the band is new area,
below the devices: the block goes 25.77 x 16.12 to 25.77 x 33.59 um, which
is 2.6% of the analog strip against 1.3%.

**Every bottom plate is `vss`, and that pays for the matching.** All three
capacitors return to one rail, so the met3 under all five plates is a single
polygon: two plates on one bottom plate need only `capm.2a` (0.84) between
them, where two on different bottom plates need 1.48. Sharing the plane puts
every pitch at the narrow figure -- the distinction `mim_pitch` already draws
for the array -- and it settles the orientation in favour of the netlist as
written, since `c0` is the upper plate, so `Cxp xp vss` puts the signal on
`capm` with the rail beneath it shielding the node from the devices and
routing below. The plates are identical squares because `mim_unit` warns
that the bias acts on both dimensions, so equal area is not equal value, and
`Cxp` against `Cxn` is offset.

**Common centroid was considered and declined on a number.** Interleaving
the two integration capacitors diagonally cannot be wired without crossing
met4 over the plates, since the 0.84 gaps cannot carry met3 and met5 is
forbidden. What it would cancel is random mismatch of `CAP_A_C/sqrt(area)` =
0.047%, about 0.09 fF on 200 fF, against a latch whose own threshold
mismatch gives several LSB of offset -- two orders larger, and calibrated in
the field by DFT mode 4. So the term is below the term that dominates and
the price is coupling over the quietest node in the block.

**What it cost to build, and both are the recurring lesson.** A plate side
of 6.925 um -- one grid step, not two -- put every centred shape's edges on
opposite roundings and drew a 0.205 um via3 against the exact 0.2 allowed;
only the BEOL deck saw it. And the first strap scheme gave each capacitor a
horizontal met4 lane at its own height, which reads as the obvious thing and
**shorted all three nets onto one**: a riser climbs through the lanes above
it, met4 is one layer, and a crossing is a short. Five plates extracted onto
`xp` and **all five DRC decks called it clean**. `ORDER` is now chosen so
that each column rises straight into its own trunk with no jog at all, the
origin is solved for rather than nudged (`band_origin_x`), and `connect`
refuses to draw a jog rather than drawing a short. Mutation-checked:
bridging two risers gives 13 nets against 14 and fails pin matching.

**DD-20 - A tile candidate is accepted by DRC AND LVS together, never by
one, and a repair that adds metal is collision-checked before it is
drawn.**
Both halves of this were paid for in one session, three times each.

**DRC cannot see a short, because a short is legal geometry.** Two wires of
different nets that overlap merge into a single polygon, and a single
polygon breaks no width or spacing rule. Chasing the tile's last DRC
violations produced three repairs that each read **Magic COUNT 0 on five
decks** -- a perfect score -- while LVS reported b0 b1 b2 b4 b6 b8 b9 and
phi_bot welded into one net and phi_bot_n welded to vdd. Rendered, the
added metal was a bar lying straight across the ends of ten bit lines that
the router had deliberately stopped short of a trunk. The danger is
specific and worth naming: **the moment you are chasing a DRC number is the
moment DRC alone feels like the gate**, and it is exactly then that it
cannot see what you are breaking. M7 learned the same thing on the
comparator, where three defects passed every deck and only the
extraction's net count disagreed; this is that lesson at tile scale.

**So neither number is a result on its own.** The tile's gate is the pair,
and the artifact to compare against is the last one that passed BOTH. A
candidate that improves one and regresses the other is a worse tile, and
`build/tile/v13` -- 19 of 19 whole, 0 shorts, one met3.1 sliver -- is
better than any of the three DRC-perfect ones.

**A repair that adds metal must be bounded and checked, and all three
failures were unbounded and unchecked.** They computed a fill and inserted
it blind. Two rules follow, and both are arithmetic rather than judgement:

* **Bound the fill by the feature, not by the shape it is attached to.**
  Squaring off a ledge wants a right angle one minimum width deep. Running
  it to the route shape's far end instead gives a bar, because that shape
  is a trunk tens of micrometres long: 52 um, then 47, then 182, against
  the 0.126 um2 a corner needs. Measure what a repair ADDED against the
  clean artifact -- `(after - before)` as a region, largest piece first --
  because the total hides one long bar among many small patches.
* **Test every candidate against every other net's metal, grown by that
  layer's spacing, before drawing it.** Then the worst case is a surviving
  violation, which is a known state, rather than a short, which is a
  broken chip that reports as clean.

**And a repair says what it did.** A fix that silently did not run reports
exactly the count of a run without it, which reads as "it did not help".
That happened twice here -- once because a close had already turned the
cell's boxes into polygons and `sh.box` is None for a polygon, so a later
loop skipped every shape. So the pass prints `N drawn, M refused`. This is
the file's own rule about measurements, applied to fixes: **a no-op and an
ineffective fix are indistinguishable unless the fix can report itself.**

When a route, a deck or a search refuses, `docs/routing-lessons.md` is the
symptom-to-cause table; this decision is why the tile is graded the way it
is.

---

## Environment

Everything runs inside **IIC-OSIC-TOOLS**
(https://github.com/iic-jku/iic-osic-tools). We do not install EDA tools on the
host. Ever.

Layout:

| Path | What |
|---|---|
| `~/github/SAR-ASIC` | this repo |
| `~/github/iic-osic-tools` | helper scripts, cloned by `make osic-tools` at the pinned tag. Never committed, never edited — we only ever read them and check out the tag |
| `/foss/designs/SAR-ASIC` | the same repo, seen from inside the container |

`DESIGNS=$HOME/github` is bind-mounted to `/foss/designs`. Host and container see
the same bytes — edit on the host, run tools in the container, no syncing.

Two doors into the container, both opened by make from the host:

| Command | Use for |
|---|---|
| `make container` -> `http://localhost` (pw `abc123`) | Xschem, Magic, KLayout, GTKWave — anything GUI |
| `make shell` | CLI work in the *same running* container |

`make shell` is exactly `docker exec -it iic-osic-tools_xvnc_uid_$(id -u) bash`
with `-w /foss/designs/SAR-ASIC`. Use the raw form when make is unavailable or
when a second terminal is wanted. Editing is done on the host (VS Code over WSL)
against `~/github/SAR-ASIC` — same bytes, no third environment.

`make container` is the only supported way in. A hand-rolled `docker run`
misses the uid/gid mapping the start scripts pass and leaves root-owned files
in the designs tree.

XQuartz is macOS-only and irrelevant here; VNC mode needs no X server on any
platform.

**PDK selection is not optional and does not live in the designs dir.** The
image defaults to `PDK=ihp-sg13g2` and derives `PDKPATH`, `STD_CELL_LIBRARY`,
`SPICE_USERINIT_DIR`, and `KLAYOUT_PATH` from it *before* sourcing anything of
ours — so setting `PDK` alone leaves four variables pointing into the IHP tree,
and magic, ngspice, and KLayout load the wrong technology with no error.

All five live in `pdk.env`, in this repo, under git. `$DESIGNS/.designinit` is
reduced to a three-line shim that sources it, written by `make designinit` and
never edited again. Project env goes in `pdk.env`, never in `.designinit`: the
designs dir is outside every repo, shared with sibling projects, and invisible
to CI and to anyone who clones. `make doctor` refuses to start the container if
the shim is missing.

**Never** `pip install` or `apt install` a tool into a running container and rely
on it. It vanishes on restart and isn't in anyone else's environment. If we
genuinely need something absent, add a thin `FROM hpretl/iic-osic-tools:2026.07`
layer and commit it. Check the tool list first — `gdsfactory`, `gdspy`, `pygmid`,
`cocotb`, `pyuvm`, `spicebind`, `cace`, `chipify` are all already in there.

---

## Toolchain

| Layer | Tool |
|---|---|
| Schematic capture | Xschem |
| Analog simulation | ngspice (`spicebind` for mixed-signal co-sim) |
| Mismatch / sweeps / yield | `chipify` (new in 2026.07 — wraps xschem+ngspice) |
| Device sizing | `pygmid` (gm/Id) |
| Layout | Magic |
| Array generation | `gdsfactory` / `gdspy` — the 256-cell array is scripted, not hand-placed |
| DRC / LVS / PEX | `sak-drc.sh`, `sak-lvs.sh`, `sak-pex.sh` (reworked in 2026.07) |
| Synthesis / P&R | LibreLane (yosys + OpenROAD) |
| Digital sim | Verilator (fast), iverilog (fallback) |
| Waveforms | GTKWave, surfer |
| Figures | matplotlib through `figures/house.py` -- one dark house style, enforced by a test. `make figures` draws the lot |
| Verification | cocotb; pyuvm if the testbench wants agents/scoreboards |
| Lint | `verilator --lint-only -Wall`, `verible-verilog-lint`, `yosys check -assert` |
| Format | `verible-verilog-format` |
| PDK | sky130A |

Two things that are easy to get wrong:

- **Verilator lints, it does not format.** Formatting is `verible-verilog-format`.
- **SystemVerilog OOP testbenches do not work in the open-source flow.** Classes,
  constrained random, mailboxes, and UVM need a commercial simulator. Verilator
  and iverilog don't implement them. The equivalent here is **pyuvm** — UVM
  structure in Python on cocotb. So: cocotb for everything, pyuvm when the
  testbench wants drivers/monitors/scoreboards rather than a flat coroutine.
  A commercial simulator *is* available to this project (QuestaSim, with
  SystemVerilog UVM), which changes what is possible and not what gates: it
  cannot run in CI, so `make verify` stays the gate and anything built on it is
  exploratory. What it would buy, what it would cost, and the order to take it
  in are in `docs/verification-tools.md` (M10).

---

## Verification

- cocotb + Verilator on the SAR FSM, including deliberately hostile comparator
  responses (all-ones, all-zeros, random) — the FSM must still terminate, in the
  bound the protocol model declares. A bit trial is two cycles: the comparator
  precharges while the array settles and evaluates on the strobe, so a strobe
  held across trials would decide once and repeat itself.
- Every combinational `always @(*)` block default-assigns all outputs at the top,
  then overrides. Latch inference becomes structurally impossible.
- `yosys -p "read_verilog ...; hierarchy -top sar_top; proc; check -assert"` in
  CI. Fails on inferred latches and undriven wires. Runs in seconds.
- Python Monte Carlo model runs in CI as a regression, so changing the unit cap
  size shows up as a diff in DNL/INL numbers rather than a vibe.
- `make coverage` answers the question a passing suite cannot: how much of the
  design the suite reached. Verilator's line, toggle, branch and expression
  coverage merged over every bench, and `pytest --cov` over the model. A
  passing suite that never drove a path is the failure mode this exists to
  surface, and it found one the first time it ran.
- CI's `analog` job runs the figures, the proofs, the analog harness and the
  closed loop inside the pinned image, one step each so the run says where its
  time went and a wedged level is named rather than taking the job with it,
  with `SAR_REQUIRE_TOOLS=1` (root `conftest.py`: a skip fails). Each level
  writes a report under `build/verify/`, which becomes a table on the run's
  summary page and an artifact.
  The `digital` job builds its tools on ubuntu-latest and installs
  `requirements.txt`, which now carries `gdspy`, `matplotlib` and `PyYAML`
  because it did not and that was a coverage hole rather than a saving.
  `make model` is the only target reaching `studies/` and `reference/`, and
  only the digital job runs it, so with those packages absent **17 plot and
  diagram tests and one `info.yaml` test had never executed anywhere in
  CI**: a skip no other job covers is not a skip, it is a test that does not
  exist. Cost, measured: about 55 s of plots and one source build of gdspy.
  What the runner still does not have is the **PDK and the EDA tools**, and
  nothing puts them there -- so a test needing those must still skip rather
  than fail (`pytest.importorskip`, the `needs_pdk` mark), and the way to
  check a new dependency is to run it with `PDK_ROOT=/nonexistent`, not
  against the container, which has everything. Two failures on one branch
  came of not doing that: a decorator split from its function left
  `test_the_declared_area_is_the_klayout_decks` unguarded, and a
  module-level `import gdspy` turned a skip into a collection error that
  took the whole target with it.
- **The expensive measurements are committed artifacts, and a schedule is
  what keeps them honest.** `threshold_baseline.txt` costs six corners of
  closed-loop bisection to produce and half a second to check, so PR CI reads
  it and never regenerates it -- which is the right trade and leaves exactly
  one thing unwatched. The tests on a committed table check its *internal*
  claims; none of them can notice that a device model, a netlister fix or a
  sizing change has moved the circuit out from under it. The workflow
  `thresholds.yml` is that check: Friday 02:00, a matrix over
  `threshold_study.ROWS`, and a pull request when the numbers move. It never
  commits -- the baseline is what every linearity claim is drawn from.
  Four things about it that were decided by measuring rather than guessing.
  **One corner per job**, because a corner is ninety minutes and fits a
  hosted runner's six-hour cap while six in sequence do not; the split is
  sound because a row is wholly one measurement and `merge_rows` refuses
  parts whose settings or corner identity disagree. **The matrix comes from
  `ROWS`**, so a corner added to the set is measured rather than silently
  skipped. **`plan` and `merge` run on a bare runner**, because the assembly
  needs numpy and neither the PDK nor the simulator -- checked by importing
  the module and merging a table with every PDK variable cleared -- so they
  do not pay twenty gigabytes to spend three minutes. And **it runs on a push
  that touches it**, because `workflow_dispatch` is offered only for
  workflows already on the default branch: without that trigger its first
  execution would be its first unattended one.
  What its first run found is the reason to have it. Two rows moved three and
  four counts of the bisection's own bracket against the committed figures --
  17% of the margin the design is graded on -- because `law_clock` is
  measured from the circuit every run. Nothing had changed in the circuit.
  The lesson is in the bend finding below: a margin quoted to three digits
  where it reproduces to one is quoting the run.
- **`make verify-analog` is not the regression.** It is `sim/`. The controller
  running in ngspice, the formal proofs and the full-converter benches are
  behind `verify-integration`, `verify-formal` and `verify-unit`/`-system`,
  and only `make verify` runs the lot. A comparator sizing once landed gated
  on the narrow one, leaving the most sensitive bench in the repository --
  the real latch on a floating top plate -- never run against it. Anything
  that touches `strongarm.py` wants `verify-integration` at least. Consider
  mirroring the tag to GHCR if pull times get annoying -- the image is ~20 GB.

### When a route, a DRC deck or a search refuses, read `docs/routing-lessons.md` first

It is a symptom-to-cause table, not prose, and every row was paid for.
Its index, so the common ones need no second file open: a net that cannot
leave its own port was an obstacle to itself; a net sealed in with no
router setting helping was a keep-out applied to the net it protects; a
region impassable on every layer was an obstacle tested without a layer;
a block that looks free but refuses routes had its BOX banned where only
its PLATES are forbidden (met1/met2 UNDER the array are legal and
shielded, met3/met4 over the plates are not, and surfacing through a via
beside a plate is a third thing again); `capm.*` beside the array is a
via owing the MiM its spacing WHATEVER net it is on, because a rule
between a shape and a DEVICE is not waived by connectivity while a rule
between two WIRES is; spacing violations that move between layers when
fixed mean "spacing" is three relationships (route-to-block,
route-to-route, cut-to-device) and only one was changed -- a
redistribution is invisible if you watch only the total; scattered
non-systematic violations mean the clearance EQUALLED the rule, which is
not a margin against it; and sub-minimum-width slivers of 0.03-0.09 um
are route metal and port metal meeting with unaligned edges in different
cells, not a routing decision.

Two that generalise past layout. **A\* is complete, so "no path" is an
accusation against the obstacle model, not the search** -- and a refusal
must say WHICH refusal it is, since no-start, no-goal and a genuine wall
have different fixes. And **a diagnostic has to model every refusal path
or it reports the ones it knows and calls the rest geometry**: three
wrong diagnoses in a row came of flooding a graph without `via_blocked`
and then probing neighbours without `banned`. The rule below is that a
measurement has to be able to fail; the corollary is that a confident
wrong diagnosis reads exactly like a finding.

### A measurement has to be able to fail

The recurring defect in this project is not a wrong circuit. It is a
measurement that cannot report failure, and then reports a pass. Fourteen so
far, and every wrong conclusion the record has had to withdraw traces to one:

| | Why it could not fail |
|---|---|
| `test_the_array_converts_with_the_comparator_it_will_be_built_with` | its tolerance *was* the offset it was blind to |
| `test_every_candidate_fits_interleaved_by_rows`, predecessor | asserted the same arithmetic it was checking |
| the corner acceptance | 0.021 LSB of margin against a 0.055 LSB error |
| the generic designed-block bench | both sides of every top carry saturated at 1023 |
| `threshold_study.locate` | the window never bracketed the answer, so it returned the window |
| `threshold_study.locate`, again | it bisected every code in one batch, so each reading's predecessor was a jump of hundreds of LSB |
| `corner_study.inputs_at` | the inverse: it reported a failure that was its own, because the acceptance's input-placement fix landed in one of the two places that needed it |
| `test_a_mim_unit_is_the_smallest_drawable_square` | it compared `Mim`'s default side against the constant that default is derived from, so the size was never under test -- and the name asserted a floor the process does not state |
| the MiM area search, first version | `[^"]` matches newlines, so it joined two distant quotes through 116 lines of unrelated rules and reported a MiM area rule the deck does not have |
| the full-scale bend finding | it named a clock its own instrument has never used -- 225 ns, which is the acceptance's -- so the experiment it asked for had already been run, and the artifact stated `law_clock per corner` without the values, so nothing could check it against its own condition |
| every sheet-vs-netlist check, through `sheet.calls` | it read the netlist a line at a time, so a device's `+` continuation was invisible -- and every device compared until the top switch has `m=1`, which the editor suppresses, so "absent" and "one" agreed and the parser's blindness to the multiplier could not show |
| the generator's ordering bench, PMOS side | `Phase(sample=1)` defaults `dac_b` to zero, a word `protocol.first_trial` exists to say the controller never drives, so the margin it reported belongs to a transition that does not occur |
| `strongarm.boundary`, and so every offset ever measured | it interpolated a separation read at 0.98 of the strobe, where a regenerated latch puts both outputs on a rail -- so the two straddling points came back equal and opposite, the interpolation returned the midpoint of its own bracket, and all 201 draws landed on a 1.6 mV node |
| `test_a_boundary_is_interpolated_and_not_rounded_to_a_step` | its ramp crossed dead between two points, where the interpolated answer *is* the bracket midpoint -- so bisection satisfied the one test named for telling the two apart |

They do not look alike while you are writing them, and they all look like a
pass afterwards. What they share is that the quantity reported is a property
of the instrument rather than of the circuit. So:

- **A bounded search refuses an answer at its bound.** `strongarm.boundary`
  does, and `locate` does now. A search that does not bracket converges on
  whichever end it was walking toward and returns a column of identical
  numbers -- which reads as a beautifully consistent measurement and is the
  shape of the window.
  This file called `boundary` "the one instrument here that has never lied",
  and that was wrong in a way the sentence itself invited: refusing one
  failure is not evidence against the others. It refused its bound faithfully
  and was meanwhile reporting its own grid, because the separation it
  interpolates is read where the latch has railed, so both straddling points
  come back equal and opposite and the interpolation is the midpoint. A clean
  refusal at the edges says nothing about the middle.
- **An interpolation earns its decimals only if the quantity varies between
  the points.** Interpolating a sign returns the bracket, which is bisection
  -- correct, and not what six decimals report. `strongarm.informative` is
  that check, and the rule generalises past this instrument: before trusting
  a number finer than the grid it came from, show that what was interpolated
  actually changed across the step.
- **A bench asserts that its own inputs can disagree with it**, before
  spending the simulation. `straddles` is that check for the designed-block
  benches: each pair must sit either side of a threshold, so the model
  answers `k-1` then `k`. It is arithmetic and costs nothing.
- **A margin finer than the thing it grades reports the grading.** Compare the
  two before trusting a verdict: the acceptance allowed itself 0.021 LSB while
  measuring 0.055.
- **When a result is suspiciously clean, vary the instrument and show the
  answer does not follow it.** A spread of exactly zero, a perfectly flat
  column, a number that is exactly the setting -- all of these have been real
  here. The `gmin` sweep in the leakage finding is this rule applied to a
  solver floor; the window check above is the same rule applied to a search.
- **A committed artifact states the setting it was taken at, not the name of
  the rule that chose it.** `threshold_baseline.txt` said `clock=law_clock
  per corner` for months and never said what those clocks were, so a reader
  -- including this one -- could attribute a different bench's 225 ns to it
  and nothing in the repository could disagree. A named policy is not a
  recorded condition: the policy can be read correctly and still applied to
  the wrong artifact. The clock is a column now.
- **A control is what makes a small number a measurement.** A bounded search
  that reports four counts of its own final bracket is indistinguishable
  from a search blind to the quantity, and the fix is not a tighter grid but
  a row where the same instrument reads a large number. The generic device
  library is that row for the bend; `gmin` was it for the leakage. Keep the
  control committed beside the result, labelled as a control -- the
  temptation is to delete it because it is not a figure for the chip, which
  is exactly backwards.
- **A gate and the artifact drawn from it are one experiment, or they are two
  results.** `corner_study` draws what the corner acceptance asserts, and for
  a while it placed its inputs the way the acceptance had placed them *before*
  the fix -- so the committed table reported a lost code the passing gate did
  not, and the table is what a reader believes. `bench.at_corner` is in
  `bench` because this was learned once for the *block*; the inputs and the
  `straddles` check are in `sweep` because it had to be learned again for
  them. The failure mode is not a wrong measurement, it is a fix applied to
  one of two callers, so the test for it is that there is only one definition
  to fix.
- **Measure the quantity, not a correlate of it.** `first_trial_error` is a
  real measurement of the top plate at the *first* trial, where its excursion
  scales with the input; a *threshold* is decided by the last trials, where
  the plate has converged near Vcm. Reading the first as though it were the
  second produced a 0.67 LSB "gain error" where the converter has 0.055, and
  two fixes were designed for it before anyone bisected a threshold.
- **A measurement controls the question it asked just before.** A
  conversion's code depends on the input of the conversion *before* it --
  Step 4b's kick, measured at the loop level at ss/-40/typical and on that
  corner's own clock: a +895 LSB jump between conversions costs three codes,
  +384 and +128 one each, jumps of +0.125, -0.5 and -127 cost nothing, and
  the first conversion after a reset is wrong by three. `locate` advanced
  every code in one batch, so each reading sat behind a jump of hundreds of
  LSB, and it put code 896 at the slow cold corner 0.69 LSB from its
  neighbours where the settled answer is 0.38. It converts each input three
  times and reads the last now, so the predecessor is the input itself and
  the kick is zero by construction; the last two share that predecessor, so
  they must agree, which is a check and not an assumption. The general form
  is the rule above it: the order of the questions was a setting of the
  instrument, and the answer followed it.

### Understanding the digital half beyond simulation

Simulation shows it does the right thing for the inputs tried. The rest:

| Question | Tool | What it says |
|---|---|---|
| Right for *every* input? | SymbiYosys (`sby`), `make verify-formal` | proves what the benches only sample: DONE within the protocol's step bound, `dac_b` never all-ground while a sample is held (DD-08's digital side), the strobe precharging between trials, the flag up for one step, the metastability flag both ways, and the phases being mutually exclusive — over every comparator answer, request and stall. Mutation-checked: four known defects are introduced and each must fail a proof |
| What hardware was built? | `yosys stat` / `show` | cell and flop counts, the actual gates |
| Limiting path | OpenSTA (inside LibreLane) | critical path = slowest flop-to-flop chain; its slack sets the max clock |
| Current-limited nets | STA max-slew / max-cap checks | a small gate on a big load charges slowly (I = C dV/dt) |
| Unbalanced clock network | CTS report | skew between flops -> hold violations |
| Supply current | OpenROAD IR-drop | whether the power stripes droop under switching |

**The imbalance that matters most is at the boundary.** `dac_b[MSB]` drives half
the array's bottom plates and `dac_b[0]` drives one unit: a 2^(N-1):1 load
spread across one bus. The macro drives one small inverter per bit; the analog
side owns per-branch tapered buffer chains sized to each branch's load.
LibreLane's SDC must `set_load` those outputs, or STA reports slack that does
not exist.

Digital area check (floorplan assumption #1): rough RTL for SPI, register file,
divider (right flop count, not right behaviour), then `yosys stat -liberty` on
the whole tree under the `tt_um_*` top. Bottom-up flop count says ~3x the FSM.
Make the divider a clock-enable tick, not a divided clock — one clock domain.

### Parasitics and junctions — three ways to get a number

1. **Hand**: MATH.md formulas + PDK params (its grep). Says whether to worry.
2. **Simulate**: DC-bias the node, 1 V AC source, C = |I|/(2 pi f V) — the
   `sandbox/cap-matching/` trick. Sweep the DC bias to get C(V) directly, with
   every junction the models carry. `.op` also prints per-device caps
   (`@m.xm1.msky130_fd_pr__nfet_01v8[cgd]`).
3. **Extract**: Magic `extract` -> `ext2spice` (`sak-pex.sh`). 2 vs 3 = routing.

---

## Milestones

- **M0** — Container running, `tt06-analog-relax-osc` LVS test clean, tag recorded.
- **M1** — Python Monte Carlo model: unit cap size, resolution, MiM vs VPP decided.
- **M2** — Interface frozen: declared once, Xschem `.sym` committed and checked
  against it, floorplan budget fixed.
- **M3** — Architecture converges in ngspice with ideal switches and comparator.
  Broken down under "M3 — what it is made of" below.
- **M4** — Digital half: FSM, SPI, clock divider, all six DFT modes, cocotb green.
- **M5** — StrongARM sized, Monte Carlo offset known, preamp decision made.
  Sizing, noise, the corner reading of DD-15 and the preamp decision are in
  `docs/comparator.md`; the offset spread is measured per part and committed
  (`make offset` -> `sim/offset_baseline.txt`). What is left is the process'
  own threshold-mismatch coefficient, which `tech/` does not carry yet and
  which `model/latch.py`'s offset law cannot be evaluated without -- measured
  through the same netlister the benches use, the way the capacitors' is.
- **M6** — Cap array laid out (scripted), DRC clean. The drawing rules it has
  to obey are read out of the PDK rather than recalled (`tech/sky130.py`,
  `make verify-rules`). The two numbers every pitch comes in are the grouped
  and interleaved placements, and which one the array is placed as is no
  longer this milestone's to decide: DD-17 settled it, and then its first
  extraction amended it -- the gradient wants scattering and the trunk
  routing wants grouping, so the array is scattered in chunks of
  `PLACEMENT_BLOCK` = 16, which is the maximum of the only figure of merit
  that charges both to one budget. The shape is still the rules': square is
  what makes a gradient shortest in both directions, a square array plus its
  ring misses the strip at the declared split, and what fits is the same
  array drawn long -- the height sets the rows and the width has room to
  spare. So this milestone draws a block-interleaved array of a known shape
  rather than choosing a placement. Drawn, it is DRC clean on all five
  decks, LVS clean at 12 devices / 13 nets, and extracts to DNL -0.268 /
  +0.227 LSB with no code missing.
  Its schematic is drawn and held to the netlist the same way the
  comparator's is (`xschem/cap_array.sch`, `sim/cap_array.py`,
  `sim/tests/test_cap_array.py`): eleven elements, one per branch, each
  carrying the units in it as a multiplier. One per branch and not one per
  unit on purpose -- a schematic's job here is the ratio, and which 1024
  pieces build the array and where each sits is this milestone's, scripted.
  So the sheet is what LVS is handed and the placement is what DRC checks,
  and they are different documents answering different questions.
  The placement generator is `layout/array_place.py`; `make array-layout`
  streams the MiM units, perimeter ring and unused-site dummies to
  `build/layout/sar_array.gds`. `make verify-layout` reads the streamed plate
  geometry back and compares its ordering with `mismatch.interleaved`, with
  the terminating electrical capacitor kept distinct from edge dummies.
  `make drc-array` runs Magic and KLayout at macro scope, and the analog CI
  job runs both verification targets. The commands and physical contract are
  in `docs/array-layout.md`. Metal4 row buses and a side spine connect every
  electrical upper plate to `TOP_PLATE`, including the terminating unit, while
  the perimeter and filler dummies stay isolated. Geometry-union tests check
  that connectivity and detect an opened row or a shorted dummy. Electrical
  bottom plates reach metal2 through outside-capm via2 contacts, then metal1
  row tracks through via1. Metal2 trunks at the right collect each branch
  under its schematic bottom-terminal label. The contacted placement reserves
  row channels and output margin using process-derived pitches. KLayout
  conductor extraction across the lower metal stack holds each labelled net
  to its golden-model unit slots, including the separate terminating unit;
  missing contacts and branch bridges are injected defects. These checks are
  conductor extraction, not capacitor-device LVS. `make check-layout LAYOUT=...`
  checks the specified saved GDS without regenerating it; `make validate-layout`
  also runs DRC on a private snapshot. Reports identify the exact input hash
  and distinguish conductor checks from device LVS and parasitic verification.
  Unit hierarchy and slot metadata are required by the saved-array checker.
  Electrical and geometry ownership are distinguished in `docs/authority.md`;
  the array remains generator-owned until an explicit protected handoff.
  Dummy ties, guard rings, switches, device LVS and parasitic extraction
  remain layout work. Folding
  the scalar study's physical-index order into rows preserves the permutation,
  not a proof of cancellation for every gradient direction in the plane.
- **M7** — Comparator laid out, DRC/LVS clean. The geometry is generated,
  from the same netlist the benches measure, and both gates pass: all five
  DRC decks clean, and netgen matching uniquely at 20 devices and 14 nets
  with no property errors, in 25.77 x 16.12 um. `make comparator-layout`,
  `make drc-comparator`, `make lvs-comparator`; the physical contract and
  the three findings below are in `docs/comparator-layout.md`.
  Two rows by flavour sharing one ring each (`layout/rings.py`, the array's
  definition reused rather than copied), the input pair split into two
  segments each and interleaved ABBA so netgen's parallel reduction is what
  sums them back, supply ties on metal1, and one metal3 trunk a net --
  in the channel if the net crosses both rows, outside its own row if it
  does not, so a row-local net's stubs travel away from the channel.
  **What this milestone taught, and it is the recurring one:** three
  defects that every deck but one called clean. A **short is not a DRC
  error** -- overlapping metal merges into a single polygon, so three
  joined pairs of nets passed all five decks and only the extraction's net
  count disagreed, 11 against 14. **Off-grid geometry** was seen by the
  FEOL deck alone, 46 shapes from two midpoint divisions, while Magic and
  BEOL passed it. And a **port pin hanging off the end of its own metal**
  was seen by the pin deck alone. So the gate here is the pair -- all five
  decks *and* the extraction -- and neither half is evidence without the
  other. The LVS gate is mutation-checked both ways
  (`build/cmp/mutate.py`): a bridged trunk and a deleted via2 each fail it.
  The first short mutation bridged at an x where only one of the two trunks
  existed and got a clean verdict that was *correct*; a mutation that does
  not mutate tests nothing, so it now reports the bar it drew.
  Its schematic was generated
  from the netlist the benches are measured on (`make schematic` ->
  `xschem/strongarm.sch` and its symbol), so what LVS is handed and what M5
  measured cannot be two circuits; `sim/tests/test_schematic.py` netlists the
  sheet back with the editor and compares it element by element.
  Generation is a bootstrap and not the steady state. The sheet's
  *arrangement* is drawn by hand from `schematic.ARRANGEMENT = "drawn"`
  onward, because a readable analog sheet needs things the generator has no
  vocabulary for and regenerating would throw them away: `make schematic`
  therefore leaves it alone and writes what it would have produced under
  `build/` (`FORCE=--force` overrides, asserted by a test, because the
  failure it prevents is silent). What the stage does not change is the
  guarantee -- netlisting the sheet back is what holds it to the circuit, and
  it is a stronger check once the sheet is hand-drawn than before, since
  against a generated sheet it compares the generator with itself. The symbol
  stays generated in both stages: it carries the interface and no
  arrangement. Two things only the netlist-back sees, both found by
  measuring rather than reasoning: **a symbol's port order is the order of
  its pin records**, so laying inputs out on one side and everything else on
  the other published `vref clk inp inn vdd vss outp outn` against a netlist
  declaring `vdd vss vref clk inp inn outp outn` -- an instance of it wired
  vdd to vref, and a test comparing the pins as a set passed. Sides are now a
  table and the records are emitted in the subcircuit's order. And **a port
  symbol deleted from a sheet does not show up in the element comparison**,
  because the net keeps its name from the wire it was drawn on, so the sheet's
  own port list is asserted separately.
  The tile's own sheet, `xschem/sar_analog.sch`, is drawn by hand -- above the
  device level a sheet is a block diagram, and a block diagram is a drawing --
  and held to `sim/analog.py` the same way: netlisted back and compared. It
  carries the comparator, the array and the phase generator so far, with the
  switches arriving as they are laid out, so its tests check the boundary,
  whatever is drawn, and which nets still float -- a check that tightens by
  itself, since the top plate stopped floating the moment the array arrived
  and the bottom plates took its place. Each block is held twice: once here,
  where the instance's wiring is compared against the netlist, and once on
  its own sheet, where every device in it is. An instance of the right symbol
  wired to the right nets is therefore the measured circuit whatever is inside
  it. The comparator's wiring lives
  in `analog.COMPARATOR_NETS` because the sheet and the bench both need it and
  a drawing cannot be diffed against a string: the latch's terminals are not
  symmetric (`inp` is Vcm, `inn` the top plate, which is what makes a high
  `cmp_out` mean the plate sat *below* Vcm), so swapping the pair draws a sheet
  that looks right and inverts every decision the converter makes. The array
  needs no such table and is not given one: its terminals are named after the
  nets they carry (`analog.array_terminals`, frozen in that order for the
  reason the block's own ports are), so the sheet is held to the order
  directly, which a table cannot be -- a table can be written to agree with a
  mistake.
- **M8** — Digital hardened by LibreLane, macro + LEF fit the floorplan budget.
- **M9** — Merged tile GDS, DRC/LVS against TT template, `info.yaml`, docs.
- **M10 — optional, and after the tile: the licensed simulator.** QuestaSim and
  SystemVerilog UVM are available and unused. Binding `sar_fsm_props.sv` into
  simulation and adding the functional coverage no structural metric can state
  are days of work and worth doing on their own; a UVM agent for SPI is a
  learning exercise whose value to this chip is small and should be described
  that way; a real-number analog model is the one item that would change what is
  measurable, and the one that most needs the authority rule. None of it gates
  anything, because a licensed tool cannot run in CI.
  `docs/verification-tools.md` has the split and the order.

M4 has no analog dependency and runs fully parallel from M2 onward.

**Floorplan budget is decided at M2, not M8.** Fix how many um of tile height the
digital macro gets, over-budget it deliberately, and give LibreLane a hard
`DIE_AREA`. Finding out at M8 that the macro doesn't fit means redoing layout
under deadline.

### M3 — what it is made of

The question M3 answers: does the architecture work in a circuit simulator, and
does the frozen interface survive contact with it? Treat the `.sym` as "frozen
pending M3" — M3 is the evidence the interface is right.

Progress: Step 0 (DD-08 Vcm, DD-09 harness in `sim/`) done. Step 1
(`top_plate_voltage()` in `sar.py`, with Vcm and a top-plate parasitic;
`test_top_plate.py`) done. Step 2 (`sim/analog.py` generates the block from
`N_BITS`/`PORTS`/unit constants, ideal switches, behavioural StrongARM with
precharge-high outputs, Vcm = `VCM_FRACTION`*vref internally, force mode;
`sim/bench.py` drives it phase by phase; `sim/tests/test_analog.py` replays
`protocol.py` open loop) done — which is most of Step 3 too: every top-plate
voltage and every decision matches the model at 4 and 10 bits. The MiM
variant (`analog.Mim`: `w`/`l`/`m`, top-then-bottom) verified in the container.
Step 3 (`sim/tests/test_sweep.py`) done: the pass criterion. Inputs sit
`EDGE_OFFSET_LSB` either side of thresholds -- every threshold at 6 bits, every
carry plus a random spread at `N_BITS` -- and the circuit's codes must equal
the model's, i.e. its thresholds are within that offset of the model's.
Checked by mutation: a 0.1 LSB comparator offset fails it, 0.01 LSB passes.
Also proven: moving the pin after sampling changes no code (the comparator
never sees the pin).

Step 4 is split: 4a finite resistance (done), 4b Vcm source (done), 4c
sampling phases (done). Step 5, closed loop (done). Step 4d, transmission-
gate input switches (done). Step 6, sky130 sizing and the corner acceptance
(done): M3 is closed. Carried forward: the comparator's input common mode at
full scale (M5), the top plate's transient dip at the first trial, and
whether an on-chip vref decap earns its area (both in Step 6's notes).

`make show-loop` (`sim/show.py`): runs the RTL against the block and writes
`build/show/loop.png` + `loop.raw`. `VIN="0.3 0.95"`, `BITS=4`, `DESIGNED=1`
(uses `bench.DESIGNED` and `measure.law_clock` for the clock, and prints the
model code shifted by the block's measured sampling offset), `ZOOM=<i>` for
one conversion. Nothing asserted -- it's for looking.

Step 6 (done):
- **The "-482 LSB reference switch" was a netlister bug, not sky130.** The
  PDK's FET wrappers take `mult` only to scale their mismatch term
  (`/sqrt(l*w*mult)`); the device inside is one transistor. `devices.Sky130`
  made copies and fingers with `mult` alone, so every binary-sized sky130
  switch was a single unit (the MSB's 512 was 1) and every wide device one
  finger. Fixed: the instance carries `m=` too (`mult` kept equal, so the
  mismatch is the whole device's); `sim/tests/test_devices.py` fails on the
  old netlister. Generic models were never affected (`m=` on the M line).
  Everything measured with sky130 before this is suspect: the Vref sweep,
  "PMOS |Vt| ~1 V makes the reference switch useless", "the TG's PMOS is
  useless at Vin <= 1 V". Generic-model results stand.
- Re-measured (first trial after a settled sample, vin 0.05*Vref, Vref 1.0):
  the design's 1 um/unit pfet_01v8 settles to the sampling offset
  (-0.27 LSB) within a 10 ns trial at tt and ss; so do LVT, n-well-at-Vref and
  3.3 V thick-oxide NMOS variants. No device change needed; Vref stays 1.0 V.
  Exploration scripts in `build/step6/` (not committed).
- **Top switch: 2 -> 8 um.** sky130 on-resistance passing Vcm (DC, gate at
  VDD): 2 um 686 ohm tt / 1438 worst; 8 um 163 / 326; 12 um 109 / 217. The
  worst corner for it is ss *hot* (125 C, 1.62 V), not cold. 8 um keeps it
  under one pin (500 ohm) at every corner. Cost: channel charge on the top
  plate grows with width -- sky130 first-trial error at 12 um is -1.6/-1.1/
  -0.6 LSB at 0.05/0.5/0.95 Vref (offset + ~1 LSB gain, bend ~0.06), ~6x
  the 2 um figures; 8 um is two-thirds of that. The two-gap tau method is
  unreliable for a switch alone (large-signal slewing, solver floor); use
  DC resistance for the switch and the two-gap method only on the whole loop.
- **Sampling charges through both pins in series.** The loop is vin pin ->
  array -> top switch -> vcm pin: tau = (R_vin + R_top + R_vcm) * C_total
  (`settling.sampling_loop_resistance`, circuit test in `test_settle.py`).
  The vcm pin's off-chip decoupling is behind its pin R, so it does not take
  the pin out of the loop -- DD-10's "same law as Vin" understated it 2x.
- `bench.DESIGNED` is now behind `tinytapeout.R_PIN` (500 ohm, the spec's
  bound, `tech/tinytapeout.py`) on `vin`, `vref` and `vcm`. `measure.law_clock`
  takes its tau from `sampling_tau` (renamed from `top_switch_tau`): the
  whole loop, pins included; it raises when the loop is too fast for its two
  sample lengths instead of dividing by zero. `Block.temp` sets `.temp`.
- **The reference pin sags at the first trial.** The ground-side NMOS
  switches (no pin) pull their half down at once; the reference-side PMOS,
  behind the pin, cannot keep up, so the top plate and the MSB plate are
  dragged down (0.11 V / 0.23 V at vin 0.5, generic), the pin supplies ~1 mA
  and sags to ~0.48 V -- which starves the PMOS, whose gate drive is the
  sagging level. Recovery ~4 ns generic, not the R*C/4 = 1 ns law. At the
  loop's clock it is long over; at `bench.PHASE` (10 ns) it is not, and
  `first_trial_error` read a -44 LSB "offset" the loop never sees.
  `first_trial_error(..., phase=)` now reads at the loop's clock. Open: the
  transient dip of the top plate toward ground at high inputs (DD-08's
  contract, transiently) and whether an on-chip vref decap is worth it.
- **Acceptance with sky130 (done):** `test_sky130_devices_convert_within_budget_at_every_corner`
  in `test_sar_loop.py`. The designed block, sky130 devices, 500 ohm on
  `vin`/`vref`/`vcm`, the real RTL; mid-code inputs either side of every
  carry (top code included); one clock for all corners, from the slowest
  sampling corner -- ss, 0.9*VDD, 125 C and the *large* capacitance corner,
  which is where the array it charges is biggest: tau 22.6 ns (the
  three-resistance law says 15.5 -- the measured loop is 46% slower, so the
  clock takes the measurement), clock 225 ns at 0.05 LSB, ~21 clocks per
  conversion, 4.7 us a conversion. Every code right with each corner's offset
  removed at tt / ss hot / ss cold / ff cold / ff hot; no metastability flag.
  Mutation: at half the clock the slowest corner gets 6/23 wrong. ~20 min in
  the container (needs the PDK; skips without it). The clock is the sampling
  loop's and only the sampling loop's, and that was recorded here as a known
  hole on the grounds that the reference pin's recovery scales with the array
  too. The mechanism was wrong and the hole is real. The reference does
  recover in 2.7-4.9 ns against a 225 ns clock, so it is not the reference
  pin; but bisecting the loop's own thresholds at each corner's own clock
  finds a second path of 33 to 43 ns against the sampling law's 18.4, which
  costs 0.38 LSB at one code at that clock and 0.11 LSB at this one. This
  clock covers it 4.6 times over because it is the slowest corner's and
  over-settles everywhere else, which is the margin rather than the law.
  Both the withdrawn finding and the open one below have the measurements.
  Its inputs sit at the offset the model is told about, which is less
  obvious than it looks and was wrong here for a while: placed on the ideal
  grid and graded against a model shifted by half an LSB of measured offset,
  the bench kept two hundredths of an LSB of margin while grading an error of
  0.055, and failed a code for it.
  The figures here read 13.6 ns and 135 ns until the capacitance corner was
  swept, and that pair was stale rather than wrong-at-the-time: the law it
  quoted, 10.9 ns, implies 7.92 fF a unit, which is the 8 fF placeholder
  Step 4c used and not `mim_unit`'s 9.245 fF. So the array was sized from the
  PDK and the prose beside the test was not. The test itself never drifted --
  it derives the clock at run time from `law_clock` -- which is the argument
  for a committed baseline over a number in a sentence, made by the sentence.
- The generic designed-block acceptance now runs behind the same pins, its
  clock from its own loop.

Step 4d (`sim/analog.py`, `model/injection.py:beyond_a_line`,
`sim/tests/test_sampling_phases.py`, the designed-block tests in
`test_sar_loop.py`):
- Input switches are transmission gates (`MosSwitches.w_unit_p`, 1 um per
  unit), and the sky130 slow-cold comparison that was outstanding now says
  why. Measured per unit switch at ss / -40 C / 0.9*VDD: at half the
  reference the PMOS contributes nothing at all (the two are equal to a part
  in a thousand -- it has less than a threshold across it), and at the whole
  reference the NMOS alone reads 2.8 Gohm against the gate's 140 kohm. In
  settling that is 26 us against 1.3 ns, or about 1800 sampling phases
  against a tenth of one. The NMOS does not become slow at the top of the
  range, it stops conducting; the gate carries that end on its own, and it is
  necessary. At nominal supply the margin is narrower (10x at full scale, and
  nothing below three quarters), which is why measuring at tt alone said the
  opposite. `sim/tests/test_probe.py` holds both ends.
  A loop test asserting "NMOS alone fails" flipped between ngspice 42 and 46
  (one code, at the budget edge) and was removed.
  CAUTION -- an earlier measurement with *ideal* conversion switches showed a
  ~0.96 LSB kink for NMOS alone; that was mostly the ideal switch snapping
  shut in the float window, an artifact. Don't trust float-window numbers
  taken with ideal conversion switches.
- Bottom-plate DAC switches are transistors in the designed block
  (`NonOverlap`): NMOS to ground, PMOS to Vref per branch
  (`w_dac_n`/`w_dac_p`, binary-sized). Their gates were smooth B-source
  functions of c_cnv and the bit, and that is what ended the full-scale
  "timestep too small / bvcm#branch" stalls in ngspice 46 (conversion 21 of
  23, vin 1023.5 LSB, where the top plate sits ~0 V and the top switch
  conducts while ideal switches snap). Since DD-18 they are driven by logic
  and a per-branch taper instead, and those stalls have not returned.
  Gapped keeps ideal DAC switches (its results are verified).
  Gotcha found on the way: a node named `gnd` IS ground in ngspice -- the
  dummy's gate "g" + "n" + "d" collided; gate nodes are gate_n{tag}.
- Generator: `phi_bot_n` from `bot_pre` through a 3-stage buffer starting
  one taper step up; a mirrored off-detector (`_still_on_p`, strong PMOS vs
  long-L NMOS) on it; conversion waits on a 3-input NOR of sample and both
  input lines. Order checked for the PMOS line at every supply/temp corner
  and with the PMOS line alone slowed; mutation (NOR ignoring the PMOS
  detector) caught.
- Acceptance: the closed loop with transistor switches, the generator and
  the RTL, clocked at the top switch's settling-law clock (tau measured from
  a two-length gap ratio), inputs at mid-code around every carry, model given
  the measured offset (`cmp_offset`): every code right. NMOS-only input
  switches fail it at full scale (1020/1021 for 1023).
- Solver lessons, all three needed for transistor benches:
  (1) `chgtol` default (1e-14 C) exceeds one LSB of charge (C_unit * Vref,
  8 fC at 8 fF): floating top plate drifted ~0.16 LSB per edge. Now
  `bench.options`: chgtol = 1% of an LSB's charge on the smallest unit.
  (2) Conversion switches read `phi_conv` as a 0-1 level with the switch's
  own hysteresis, not a u() step (stalled at -40 C / 1.98 V: the jump
  coupled back through the TG gates onto the line the step sat on).
  (3) Ideal bottom-plate switches are defined by a time constant
  (`IDEAL_UNIT_TAU`, 1 ps) not by 1 ohm: scaled per branch that was 2 mOhm
  on the MSB, a sub-ps event the solver could not resolve with transistors
  mid-transition (the "bvcm#branch timestep too small" stalls).
  Tried and reverted: tighter reltol (stalls the ideal switches), smooth
  ramps on every digital read (hung with (3); `limit()` in B-sources also
  misbehaves -- use max/min), minbreak (no effect).
- The order experiment (Gapped top-first/together/bottoms-first) now pins
  NMOS-only switches: with TGs the "together" distortion falls to 0.496 LSB,
  just under its 0.5 threshold -- the TG's cancelling charges, a separate
  effect.

Step 5 (`sim/cosim.py`, `sim/loop.py`, `sim/tests/test_cosim.py`,
`hdl/verification/integration/tb_sar_loop/test_sar_loop.py`) done:
- `sar_fsm.v` runs inside ngspice as an XSPICE `d_cosim` element, compiled by
  ngspice's `vlnggen` script (Verilator underneath), with `adc_bridge` /
  `dac_bridge` as the input gates / output drivers at the boundary. ~0.1 s per
  conversion. What the suite as a whole costs is in its own report rather than
  here, where it would be true of whichever benches existed when it was typed.
- `cosim.build` runs vlnggen's steps itself (verilator --cc, write the order
  headers, verilator --build --exe with ngspice's `scripts/src/` glue, g++
  --shared) instead of calling the script. Through the script it broke in the
  IIC image (ngspice 46): the argument reached Verilator as `--mdir`,
  lowercased by ngspice's command interpreter (not reproduced on 42, even
  with ngbehavior=hsa -- cause unconfirmed; bypassing makes it moot).
  ngspice 46's `d_cosim` never initialises its record of the last value it
  drove on each output (`cm_event_alloc(1, ...)`, no memset). A first change
  that matches the leftover bytes is taken as no change and never reaches
  the wire: in the IIC image `dac_b_o[2]`'s first rise was dropped, the
  first 4-bit conversion read 4 for 0 (the FSM itself was right -- the
  word on the wire lacked bit 2). 42 happens to get zeros. Fix: `build`
  compiles a patched copy of the glue whose `previous_output` starts at 2,
  so its first scan reports every output and overwrites the garbage
  (`cosim.reporting_every_output`). Worth reporting upstream.
  Other gotchas that stand: the element's pin order is Verilator's storage
  order (1-bit ports first, then 16-bit buses at 10 bits; declaration order
  at 4 bits) -- parsed from `Vlng.h` every build; `d_cosim` wants a third
  (inout) port list, `null` when empty; the `.so` path must be absolute.
- Solver stall found: an edge in a PWL at the same instant as a PULSE edge,
  each computing the time its own way, lands two breakpoints ~1e-19 s apart
  and ngspice never advances (only at clock periods whose multiples don't
  round the same way both routes). Start/vin/reset edges now sit a quarter
  cycle off the clock (`loop.START_OFFSET`).
- Tests: every threshold at 4 bits, every carry at 10 bits, flag never raised,
  top plate never below the model's lowest between sampling and result
  (DD-08's contract, the RTL's side), and the pin settling law's clock converts
  while half of it does not (the FSM samples for exactly one clock).
  Mutation-checked: scrambled bus bit order -> 10/23 codes wrong; an FSM that
  detours through all-ground after sampling -> top plate to -0.5 V, caught.
- Ideal-switch block only. With the real generator the loop is badly wrong --
  see the NMOS input switch open finding.

Step 4c (`model/injection.py`, `sim/devices.py`, `sim/tests/test_sampling_phases.py`,
plus the Vcm pin from DD-10) done:
- Real MOS switches for top and input (generic BSIM4 everywhere; sky130 via
  `devices.Sky130(corner)`). Measured at the decision point, realistic 8 fF
  unit: see DD-11 numbers.
- sky130 device rules the first container run taught: no model below
  W = 0.42 um (the detector's weak PMOS was 0.3 -> "could not find a valid
  modelname"); size bins are bounded, so wide devices are split into equal
  fingers <= 5 um (`devices.SKY130_W_FINGER_MAX`); to weaken a device at
  minimum width, lengthen it. The detector (NMOS 2 um, PMOS 0.42 x 1 um)
  switches at 0.41 V generic and 0.51-0.68 V across sky130 corners -- an
  inverter cannot flip below its NMOS threshold. That is well below where the
  top switch (at Vcm) conducts; an input switch at Vin ~ 0 may still conduct
  faintly as conversion starts, costing the Vin pin a little current, not a
  code (top plate already sealed). Corner test passes tt/ff/ss/fs/sf, run in
  the cloud against the raw skywater-pdk-libs-sky130_fd_pr models (a trimmed
  nfet/pfet library; the container's open_pdks "combined" library is the
  authority).
- Offset doubles with the top switch's width (the model's channel charge).
- Generator: every edge ordered at VDD +-10% and -40/27/125 C; ordering held
  with a line slowed >5x; the top switch's step is the same for every input
  (varies 0.0007 LSB). Mutation-checked: without the off-detectors, fails.
- Confirmed with real devices: holding the array at all-zeros after sampling
  drives the top plate to Vcm - Vin, below ground, and the off top switch leaks
  -- DD-08's "go straight to the first trial word" contract.

Step 4b (`model/common_mode.py` + `sim/tests/test_vcm_source.py`) done:
- What a threshold sees is Vcm(at end of sampling) - Vcm(at the decision).
  A steady but 10%-wrong Vcm converts exactly as the model; sampling to one
  Vcm and comparing against another fails (mutation-checked).
- Sampling kicks Vcm by charge ~ C_total * (Vin_new - Vin_previous): the kick
  is the *input's change between conversions*, not VREF. Same inputs through
  the same divider: in order they convert, zig-zagged they don't -- predicted
  by `drift_within_conversion` before the circuit confirmed it. A memory
  effect that grows with input frequency.
- A divider hung on the VREF pin draws its static current through the pin R:
  the array's reference sags (`loaded_reference`) = gain error. Circuit
  matches the model at the sagged reference, not the source's.
- Illustrative real numbers (C_total 8 pF assumed, VREF 1.8 V, 50 ns sample,
  1/2 LSB): a bare divider stiff enough for a full-scale jump needs R_th
  <= ~820 ohm, ~0.55 mA / ~1 mW static; on the VREF pin that sags 3 LSB at
  10 ohm, 30 LSB at 100 ohm, 135 LSB at 500 ohm. A light 45 uA divider needs
  ~1.3 nF decoupling (160x the array) -- not buildable on-chip -- and even a
  1 LSB/conversion input shifts it 0.5 LSB bare.
- Recommendation (not yet a DD -- Joseph decides): Vcm on its own `ua` pin,
  driven off-chip with off-chip decoupling. Its kick then settles through
  R_pin * C_total, the same law as Vin sampling, which already binds -- no new
  constraint, no on-chip current, costs one pin (vin, vref, vcm = 3 of 6).
  The alternative is an on-chip buffer, which is an M5-style small-signal
  design (loop stability, output impedance), not an M3 one.
- Harness lessons: the open-loop replay must replay the same model it is graded
  against (`sweep.convert(model_vref=...)`), and only a replay's *first*
  disagreeing decision means anything -- `mismatches` reports that bit.

Step 4a (`model/settling.py` + `sim/tests/test_settle.py`) done:
- Law: residual = step * e^(-t/tau); `settle_time(tau, step, tol)`. The
  textbook (N+1) ln2 tau is this at a full-scale step and half-LSB tolerance.
- Paths, each measured in ngspice to within 1% of the law:
  sampling through the Vin pin, tau = R_pin * C_total;
  top-plate switch while sampling, tau = R_top * C_total;
  reference at the first trial, tau = R_ref * C_total/4
  (`c_seen_by_reference`: selected in series with unselected, worst at half);
  bottom switches binary-sized (branch k is 2^k units wide) settle every branch
  with the same tau = R_unit * C_u -- checked by mutation (unscaled fails).
- The comparator now decides on the strobe's rising edge and holds, like a
  latch. A continuous one got the evaluate phase free and hid settling;
  mutation-checked (it passes a sweep the latched one correctly fails).
- The law is conservative: the sweep holds from ~0.65x its phase, fails at 0.5x.
- Minimum phase for the real design = settle_time(R * C, VREF, tolerance) per
  path, with R_pin from the TT analog spec (not yet read -- blocked from the
  cloud session) and C_total = 2^N_BITS * (MiM unit capacitance, which the
  container can measure with the PDK). Sampling through the pin is the slowest
  path: it charges the whole array, the reference only a quarter.

Solver notes, all measured:
- ngspice's default reltol (1e-3) let the floating top plate drift ~40 uV at
  10 bits; 1e-4 gives ~1 uV at the same speed; 1e-5 stalls on the ideal
  switches' edges. `bench.RELTOL`.
- Times need ~12 significant digits: at 5, a read 0.5 ns before a phase end
  rounds by 1 ns at tens of microseconds -- into the wrong phase or past the
  run. `bench.TIME_DIGITS`.
- One simulation of a whole sweep (thousands of ideal-switch edges) eventually
  aborts with "timestep too small"; the same conversions in batches of tens
  never do. Smoothing the switch controls (tanh) did not fix it and tripled
  run time. `sweep.BATCH`.
- Aperture: the pin must not move on the edge that ends sampling -- the switch
  opens mid-move and samples a blend. A real constraint on the pin's driver,
  worth remembering for the Vin source spec in Step 4.

Step 1 overturned a belief: a top-plate parasitic to a fixed potential moves
**no threshold**, linear or not. At every decision the node is back at Vcm,
where it was sampled, so the parasitic holds the charge it started with. Its
real cost is dividing the comparator's input swing by C_tot/(C_tot+C_par), i.e.
multiplying input-referred comparator offset and noise by the inverse. It is a
comparator-budget item (M5), not gain error or INL.

1. **Schematic** (xschem): real PDK capacitors for the array, ideal `sw`
   switches, behavioural comparator (B-source `v(top) > v(vcm)`).
2. **Control**: PWL waveforms generated from `protocol.py` first; then the real
   `sar_fsm.v` through `spicebind`/cocotb co-sim.
3. **Pass criterion**: over a Vin sweep, ngspice's codes equal `sar_convert`'s.
   The same model-first gate the RTL answers to.
4. **Then add realism, one item per run**, and record what each one costs:
   - top plate sampled to Vcm, not ground (MATH.md, "Top plate at Vcm")
   - TT pin series R on `vin` and `vref` (value from the TT analog spec)
   - a top-plate parasitic C -> codes unchanged, swing divided as `top_plate_voltage` predicts
   - one `sample` wire vs two non-overlapping phases (bottom-plate sampling)
5. **Outputs**: settling margin per bit trial against the conversion clock
   (MATH.md, "Settling through the pin"); Vref recovery after the MSB trial;
   a yes/no on each interface question. If the interface changes, change
   `interface.py` then, before M4 grows around it.

In MATH.md's fidelity ladder ("How each number is obtained"), M3 is level 2.

---

## The interface (freeze at M2)

Digital -> analog:

| Wire | Meaning |
|---|---|
| `dac_b` | bottom-plate select, one per binary branch (VREF or GND) |
| `sample` | sampling phase, drives bottom-plate sampling switches |
| `cmp_clk` | StrongARM strobe (rising = evaluate, low = precharge) |
| `force_en`, `force_hi` | forced-input mode: enable, and which rail. An enable and a level rather than one control per rail, so no encoding shorts the reference to ground |

Analog -> digital:

| Wire | Meaning |
|---|---|
| `cmp_out`, `cmp_out_n` | differential latch outputs; equal = metastable |

The bus is as wide as the resolution, and neither its width nor the number of
wires is written down twice: the interface module declares them, the symbol is
drawn to match, and a test fails when the two disagree. Freeze the `.sym`
around this and the two halves decouple.

**The order of the terminals is part of the freeze, and was not at first.**
The reasoning for leaving it out was that consumers wire by name; a SPICE
subcircuit instance does not, it wires by position, and a symbol's port order
is the order of its pin records -- which a person drawing one assigns by where
the pins looked best. So `sar_analog.sym` published `dac_b[9:0] cmp_out sample
cmp_out_n vdd cmp_clk vss ...` against `analog.terminals()`'s `dac_b[9:0]
sample cmp_clk force_en force_hi cmp_out ...`, and an instance of it tied the
strobe to the sampling phase and a supply to an output. Nothing failed,
because both agreed on the set and the test compared sets. `interface.PORTS`
is now the one order, the symbol's records are in it, and the test is ordered.
Where a pin sits on the symbol stays free -- that is the lesson both times
this bit: the side is a drawing choice, the order is electrical, and tying
one to the other is what made a correct-looking symbol wrong.

---

## Key numbers

Worst-case DNL is at the MSB transition, where every LSB cap
switches off and the MSB switches on — no shared devices, mismatch maximally
exposed:

    sigma_DNL_MSB = sqrt(2^N - 1) * (sigma_u / C_u)   [LSB]

Amplification therefore grows with resolution, and each added bit shrinks the
LSB as well, which is why raising resolution costs more than it first appears.
The model sweeps this rather than asserting it; read the committed study for
where the trade lands, and do not restate its numbers here.

Whether kT/C matters is a function of resolution: the noise budget scales with
the square of the LSB, so a constraint that is irrelevant at low resolution
becomes real a few bits up. At the resolutions under consideration the unit
capacitor is set by the smallest geometry the process will draw, not by
matching and not by noise -- both have margin at minimum size.

**MiM vs VPP** — sky130's two capacitor flavours for the array.
- *MiM* (metal-insulator-metal, `cap_mim_m3_*`): an extra thin-dielectric layer
  and plate sandwiched between two metal layers. High capacitance per area.
- *VPP* (vertical parallel plate, `cap_vpp_*`): interdigitated fingers in the
  ordinary metal stack, coupling through their sidewalls. No extra layer, lower
  density.

Matching depends on area, and both share a coefficient, so MiM does not match
better — it buys more farads in the same area. More farads: less kT/C, but
slower settling and a bigger charge kick on Vref. Fewer farads (VPP): faster,
but top-plate parasitics become a larger fraction of the array, dividing the
comparator's swing further (no threshold moves -- see M3 Step 1). Decided with M3's settling numbers and MATH.md's kT/C line.

---

**Where sky130 keeps its capacitor numbers.** Not in a datasheet: inside the
device subcircuits, as a mismatch term proportional to `1/sqrt(area)` and a
density multiplying the plate.

**The PDK ships them twice and the two disagree.** `libs.tech/combined/
continuous/` is what a simulation reads — the PDK's own xschem setup selects
it — and `libs.ref/sky130_fd_pr/spice/` plus `libs.tech/ngspice/r+c/` are the
superseded micro-binned originals. They differ by about six times on matching,
and on the MiM they are not even the same equation: the originals add a fringe
term on a plate biased inward, the continuous models use area alone on a plate
biased outward by more than a tenth of a micrometre. A grep that finds a
plausible number in the wrong tree is the expensive mistake here, because
nothing about the number looks wrong.

`mc_mm_switch` also defaults to 0, so a Monte Carlo run without setting it
shows exactly zero spread and invites a different wrong conclusion. Both traps
cost real time once.

**And a branch has to say how many units it is, twice, in two spellings.** The
MiM's model takes `mult` and divides its mismatch term by `sqrt(w*l*mult)`;
SPICE's own `m` makes the copies. With `m` alone the capacitance is right and
the matching is one unit's -- the whole branch is a single draw of a unit's
spread. Measured at sixteen units: `m=16` alone 0.20 %, `m=16 mult=16`
0.051 %, sixteen separately drawn instances 0.057 %, one unit 0.21 %. So a
circuit-level Monte Carlo of an array netlisted with `m` alone reports it
matching a power of two worse than it does, and nothing about the run looks
wrong. `sim/analog.py` emits both; `sim/tests/test_mim.py` measures all four
constructions and `sim/tests/test_analog.py` holds the netlist to it. It is
the same defect the transistors had when a 512-unit switch netlisted as one
(M3 Step 6), which is why the pair is now checked for both device kinds.

**The PDK's own capacitor symbol cannot state it.** `cap_mim_m3_1.sym` emits
`MF=@MF`, and `MF` is a parameter its model does not read -- so a MiM drawn in
xschem reports one unit's matching however many units the page says it is. The
transistor symbols beside it in the same library get this right (`mult=@mult
m=@mult`), which is how it was noticed. What makes it fixable without keeping
a copy of a PDK symbol here to rot: **an instance's own `format` attribute
overrides its symbol's**, measured by netlisting one of each side by side.
`sim/cap_array.py` puts the corrected format on each branch and
`sim/tests/test_cap_array.py` asserts both ends of it -- that the sheet
netlists `mult`, and that the PDK's symbol still does not, so a PDK bump that
fixes it says so.

**And the drawing rules are shipped three times, which is worse.** The tree
carries `klayout/drc/sky130A.lydrc`, `klayout/drc/sky130A_mr.drc` and
`magic/sky130A.tech`, and `sak-drc.sh` -- our own DRC script -- runs the second
and the third. Not the first, which is the one named after the process, the one
a search finds, and the one whose capacitor rules each name the metal a layer
below the device's plate: `m2` and `via2` where the plate is on met3 and its
contact is via3. Its numbers are mostly the right numbers attached to the wrong
layers, so nothing about reading it looks like a mistake.

The rule to distrust most is `capm.11`, the keep-away from unrelated metal,
because the tree states it three ways: 0.14 in the unused deck's code, 0.5 in
that same deck's message *and* in the running deck's own `capm.11`, and 1.34 in
Magic. What settles it is that the running deck states the constraint a second
time as 1.2 from the bottom plate (`capm.2b_a`), and the bottom plate runs 0.14
past the plate -- so two independent expressions give 1.34 and one gives 0.5.
The strictest is also the corroborated one, which is the only direction in
which guessing is safe.

The reverse trap is `capm.6`, the largest a plate may be drawn: a real rule of
the process that *only* the unused deck codes, so a plate too large passes our
own DRC and fails at whoever checks it next. It is declared and guarded in
arithmetic for that reason. The array is nowhere near the bound; one shape
drawn as a decoupling or bias capacitor could be.

`tech/sky130.py` declares all of them, `tech/tests/test_drc.py` reads them back
out of the decks -- each from the deck that is actually its authority -- and
`make verify-rules` is the seconds-long CI step that runs it.

A seeded Monte Carlo has the same failure from the other end: ngspice applies
`.option seed` again on every redraw, so one run of many draws is one part
measured many times, reporting a spread of zero while looking in every other
way like a finished sweep. `set rndseed` does not seed the draws at all. A
population is therefore one run per seed, each seed derived from what the draw
is rather than where it sits, and `strongarm.deck` refuses a seed with more
than one draw instead of explaining itself.

No number is repeated here. `tech/sky130.py` declares the continuous tree's
parameters, `mim_unit()` evaluates the device's own expression, and a test
reads them back out of the PDK and checks the expression against the capacitor
ngspice instantiates. `sandbox/cap-matching/` measures the mismatch spread the
same way.

```
make shell first, then:

  C=$PDK_ROOT/$PDK/libs.tech/combined/continuous

  # The MiM as a simulation builds it: area times a biased plate, no fringe
  sed -n '/subckt .*cap_mim_m3_1/,/^.ends/p' $C/models_capacitors.spice

  # Its density and plate bias, per capacitance corner
  grep -H 'sw_cap_mim_' $C/parameters_cap_{nom,low,high}.spice

  # The matching coefficient, as a ratio: times 100 for percent-micrometres
  grep -n sw_mm_cmim $C/models_global.spice

  # What a section actually pulls in. The capacitance corner does NOT ride
  # with the device corner: the tree ships the cross product, so ss_hh is slow
  # devices with large capacitors, ff_ll the other way, and hh / ll carry the
  # capacitance against typical silicon alone. Listing the sections is how you
  # find that out, and believing otherwise cost this project five corners.
  grep -n '^.lib ' $PDK_ROOT/$PDK/libs.tech/combined/sky130.lib.spice
  grep -A8 '^.lib ss_hh$' $PDK_ROOT/$PDK/libs.tech/combined/sky130.lib.spice

  Then measure it yourself -- takes about a minute:

  cd /foss/designs/SAR-ASIC/sandbox/cap-matching
  ngspice -b mim_mc.spice 2>/dev/null | grep -oE
  'c = [0-9.e+-]+' | awk '{print $3}' >
  /tmp/caps.txt
  python3 -c "
  import statistics as st
  v = [float(x) for x in open('/tmp/caps.txt')]
  print(f'n={len(v)}  mean={st.mean(v)*1e15:.3f}
  fF  sigma/C={100*st.pstdev(v)/st.mean(v):.3f}
  %')
  "
```

## Cleanup branch (architecture + STYLE)

- Layers, bottom first: `tech/` (sky130 facts: device names, W_MIN,
  W_FINGER_MAX, CAP_A_C, CAP_MIN_AREA_*, mosfet geometry) -> `reference/`
  (moved out of hdl/: it is the chip's contract) -> `model/` (laws, metrics)
  -> `studies/` (yield/noise sweeps, baselines, plots) and `sim/` -> 
  `hdl/verification/`. Declared and enforced in `tests/test_layers.py` (also
  fails on duplicate module names and stdlib shadowing), run by `make lint`.
  `docs/architecture.md` explains; the README defers to both.
- `bench.Block` holds the block's settings; `Bench(phases, block, ...)` and
  `loop.Loop(inputs, library, block, clock)`. `sweep.convert(..., phase=,
  **block_args)`. Measurements shared by tests live in `sim/measure.py`
  (settled_for, tau_from_gaps, first_trial_error). `BATCH` is in `ngspice`.
  Studies share `studies/study_points.py` (seeding, table widths).
- One N-input `_nor` in analog.py (was _nor + _nor3).
- STYLE: languages now say cocotb/pyuvm for benches, SystemVerilog only for
  formal properties (`<block>_props.sv`, SymbiYosys). Literals named across
  production and tests; the ngspice parser tests keep their text fixtures
  inline (the literal and its expected parse are one fact on one line).
- Prose test finds the root by pyproject.toml and scans `git ls-files`.
- cocotb 2.0 needs Verilator >= 5.036: the cloud sandbox's 5.020 cannot run
  the unit tests (fails on main too); the container and CI can.

## Open findings

Delete each one when it is fixed.

- ~~**A foreign net runs over the comparator's filter capacitors, and no deck
  can see it.**~~ Fixed: `force_en` is off the comparator's plates and the
  baseline that recorded it is empty of rows. Kept because the cause is a
  shape this project keeps paying for and the gate it produced is permanent.

  **What it was.** The router's only plate keep-out was `capm.11`'s, a met3
  SPACING rule, so met4 -- the layer the coupling rule exists for -- was
  barred by nothing. There *was* a met4 ban, per net with the top plate
  exempt, and it was clipped to the array's footprint: two blocks carry
  `capm`, `cap_array` with 1173 plates over 4692.000 um2 and `strongarm`
  with DD-19's five over 240.125 um2, and the clip kept the first. So the
  comparator was unprotected by a mechanism that already existed and simply
  could not see it.

  **The fix** rasterises plates PER INSTANCE and bars a net from a block's
  plates unless it terminates there -- `Net.blocks`, the predicate
  `route-quality` was already grading with, so the router can now express
  the rule the grader applied. Checked behaviour-preserving where it had to
  be: `cap_array` gets the identical 101695 grid cells, zero either way.
  `force_en` moved from x 289.650..289.950 to 289.275..289.650, wholly
  inside the 0.840 um gap between plate columns it used to overshoot by
  0.085. All four gates re-pass.

  **The array keeps the stricter rule, deliberately.** The grader asks whose
  metal a trespass is, so it can be attributed; the router decides what may
  be drawn, and over the array that is a linearity question the grader is
  not asking -- metal over plate k couples into branch k's weight whoever
  owns it, and DD-17 is the decision that `p_k` must scale with `2^k`.

  **What the re-route cost is the reusable half.** It is global even where
  the fix is local: the direct output carried 22 KLayout violations and a
  Magic abut error at sites far from the comparator. All were the known
  class, all cleared by `scripts/route-repair.py` -- which was writing to a
  side path no gate reads, so the predecessor's clean signoff was luck. That
  pass is part of `make route-two-layer` now.

  The original statement of the problem, which stands as the reason the gate
  exists: DD-13 bans routing over the array and DD-19 declined a
  common-centroid comparator rather than accept "coupling over the quietest
  node in the block". Both are rules about *coupling*, and coupling is not a
  quantity any deck in the PDK evaluates: metal above a MiM plate breaks no
  width or spacing rule, so **all five decks, LVS, the extraction and every
  other term of `route-quality` called it clean**.

  Measured on the tile that carried it, green on every gate it had, against
  the same tile re-routed with the keep-out:

  ```
    over the plates of   met4 route metal   net              before -> after
    cap_array                  0.909 um2    top, b9, vss     exempt, unchanged
    strongarm                  1.178 um2    force_en         foreign -> GONE
  ```

  `cap_array`'s figure being unchanged is the control: a fix that moved it
  would have been moving something it was not aimed at. It is exempt rather
  than tolerated -- the top plate has to leave on met4 over its own plates,
  and coupling from a net onto itself is a little more capacitance on one
  node, which M3 Step 1 proved moves no threshold. The first version of the
  check banned met4 over plates outright and failed on correct layout.

  **What the 1.178 um2 was**, kept because the sizing is the reusable part:
  0.300 um wide at x 289.650..289.950 where the plate column begins at
  289.865, overshooting the 0.840 um gap between columns by 0.085 um -- one
  shift of 0.140 um from being wholly inside it, which is exactly where the
  re-route put it. From the PDK's own geometry (via3 spans z 3.6311..4.0211,
  so the met3-met4 gap is 0.390 um and `capm` is 0.200 um thick on met3,
  leaving 0.190 um; `C = eps0*3.9*A/d` = 34.53 aF per um2/um) that was 214
  aF, 107 a side, on 200 fF nodes.

  **It was tolerable because of which net it is, and naming the net is what
  settled that.** `force_en` is a mode pin a register writes once, so what it
  coupled onto xp/xn was a fixed offset while the mode is on rather than a
  disturbance on any decision, and DD-13 exempts the DFT modes from accuracy
  claims. The two pieces were 0.589 um2 each, one over a plate of each side,
  so to the extent it was anything it was common mode. The first estimate was
  taken before the nets were identified and was the alarming reading of a
  benign fact -- which is why it was fixed on its own schedule rather than in
  a hurry.

  **The correction that would have been wrong** is worth keeping too: a
  blanket met4 ban traps `top` inside its own comb, which the router's own
  comment records discovering. The ban had to be per net, and the per-net
  machinery already existed -- what was missing was only that it could not
  see a second block's plates.

  Graded by `make route-quality` against `studies/output/plate_trespass_baseline.txt`,
  which now holds no rows and is the strictest this check has been: any
  foreign net over any block's plates fails as new. What it can no longer
  catch is a row going stale, there being none.

- **Two extractions cannot run at once, and the failure is silent.** Magic
  writes its `.mag` and `.ext` files into the working directory, which for
  every LVS and PEX script here is the repository root, and eight of them
  open with `rm -f ./*.mag ./*.ext` to stop a stale cell winning over the
  GDS (`array-lvs`, `array-pex`, `comparator-lvs`, `comparator-pex`,
  `dac-switch-lvs`, `input-switch-lvs`, `phase-gen-lvs`, `top-switch-lvs`).
  So two concurrent runs delete each other's intermediates and each reads
  whatever the other left.

  Found by it happening: a batch of parallel extractions failed this way
  while a `verify-layout` / `drc-array` / `lvs-array` chain was running, and
  the chain's own result had to be discarded and re-run. Nothing reported a
  conflict -- an extraction that reads a half-deleted `.ext` produces a
  netlist, and a netlist is what the next stage expects.

  No tracked file is at risk: the three committed `.mag` files are under
  `sandbox/inv-example/` and the glob only reaches the root. The cost is
  silently wrong verification, which is worse.

  The fix is one shared helper that runs Magic with a private scratch
  directory as its working directory, rather than eight scripts each
  clearing a shared one -- a per-run directory makes the `rm` unnecessary as
  well as the collision impossible. Deferred rather than done because it
  touches every LVS and PEX gate at once and each would want re-running to
  confirm it still reports what it did; serialise extraction runs until then.


- ~~**The committed array folds a code, and every gate it has is green.**~~
  Fixed -- `FIRST_LANE` = 3, DD-17's third amendment: DNL -0.101 with none
  folded, better than the array has ever measured, at an unchanged
  footprint. Kept because the reason no gate caught it is worth more than
  the defect was.
  Measured three ways, with the same grader throughout
  (`studies/block_study.py`, `make blocks`):

  ```
    pre-#104 routing, same grader     dnl -0.112   folded 0   inl 0.599
    committed baseline (#97)          dnl -0.268   folded 0   inl 0.643
    HEAD                              dnl -1.416   folded 1   inl 1.422
  ```

  A folded code is not a degradation. It is a converter that skips an
  output -- DD-17's lost 510 and 511 returning through the routing term,
  which is the half of that decision with no closed form and the half only
  an extraction can see.

  **What did it.** PR #104, titled for the floorplan ledger, also replaced
  the array's row-bus routing: the old scheme gave each electrical owner its
  own metal1 track, the new one reserves `ROW_LANES` tracks per row and sets
  **a branch's lane index to its rank within its own row**. The purpose was
  area -- 274.170 um of width down to 199.170 -- and it was mutation-checked
  for routing *sufficiency*: six lanes fails four tests, seven fails one.
  Nothing graded linearity, so nothing could disagree.

  **The lane count is not the variable**, which is worth knowing before
  anyone tries tuning it. At B=16, editing the constant in the file: 8 lanes
  -1.416 folding 1, 9 lanes -1.568 folding 1, 10 lanes -2.112 folding 3, 11
  lanes -1.571 folding 1. Eleven is the pre-#104 count and reproduces the
  pre-#104 *load* to 0.6% -- 1712.5 fF against 1722.0 -- while its DNL is
  nowhere near. Near-identical geometry, completely different linearity: it
  is the assignment rule and not its size.

  **The mechanism follows from DD-17 and was predicted before it was
  measured.** A branch's weight is `C_k = 2^k u + p_k` and the array is
  linear only if `p_k` scales with `2^k`. Ranking lanes within a row makes a
  branch's trunk length depend on its rank in whatever row it happened to
  land in, which has nothing to do with its weight, so `p_k / 2^k` varies
  and that spread is the DNL. DD-17 chose `PLACEMENT_BLOCK` by exactly this
  argument for the *plates*; the lane assignment is the same quantity one
  layer up and was never chosen at all.

  **Why no gate caught it is the reusable part, and it is the sharpest
  instance of this file's own rule yet.** `make verify-array` runs
  format-check, lint, the layout check, the model, DRC on five decks, LVS
  and PEX -- and grades no linearity. Each of those asks a real question:
  whether the shapes are legal, whether the netlist matches, what the
  capacitances are. None of them asks whether the converter still emits
  every code. **A suite of sound gates can leave the design's actual
  specification ungated**, and the more rigorous each individual gate looks
  the less likely anyone is to notice which question is missing.
  `tests/test_array_linearity.py` is that gate now, with the digest guard
  below as the thing that makes a cheap gate honest, and the full interleave
  kept as a labelled control so a grader that stops seeing the failure fails
  rather than passing.

  **And the committed artifact could not have told anyone.** It read
  `folded 0` throughout, because it was measured at #97 and the routing
  changed at #104 with the table untouched -- so the gate above, reading the
  table, *passed* while the array folded. `block_baseline.txt` now carries a
  digest of every source that decides the drawn array and a test recomputes
  it, which is the committed-artifact rule this file already states applied
  to a second artifact: a number expensive to measure has to say what it was
  measured from, or it becomes a memory of a layout that no longer exists.

  **What it turned out to be is one lane index**, and the full account is
  in DD-17's third amendment. The row's eight lanes reach past the bottom
  plate's shielding, so the outer ones couple to the top plate and the
  inner ones do not; packing from lane 0 put the light branches outside and
  the MSB under cover. Starting the block of ranks at lane 3 fixes it
  outright. No revert, no rewrite, and the area #104 bought is kept.


- ~~**The analog half does not close at a 70 um digital split.**~~ Closed, and
  not by any of the levers this finding weighed. Kept because what it got
  wrong about its own subject is worth more than the arithmetic was.

  **It closes at the declared split, with 2.285 um of height to spare.** A
  corner-point search over all 46,080 arrangements of the six drawn blocks --
  every permutation, each with and without a quarter turn -- places them
  legally at 70, 65 and 61 um, and fails at 75 and 80. Corner-point placement
  is exact for rectangle packing, since any packing slides down and left until
  it touches, so this is a search space rather than a heuristic.

  ```
    cap_array        (  0.000,   0.000)   199.170 x  93.640
    dac_switches     (  0.000,  93.855)   281.565 x  59.835
    input_switches   (199.385,   0.000)   135.495 x  62.940
    phase_gen        (199.385,  63.155)   103.160 x  22.890
    comparator       (302.760,  63.155)    25.770 x  33.595
    top_switch       (328.745,  63.155)     3.440 x  11.380
  ```

  **What closed it was three blocks getting smaller, and the finding's levers
  were all about packing them as they were.** It priced split rings, a
  collapsed logic row-pair, the L-notch, row cuts and rectilinear rings -- and
  the answer was that two of the three blocks were wider than they needed to
  be for reasons nobody had looked at, and the third had never been measured
  on the axis that bound:

  ```
    input switches   111.935 x 80.320  ->  135.495 x 62.940
    DAC switches     319.070 x 59.835  ->  281.565 x 59.835
    phase generator  162.560 x 22.890  ->  103.160 x 22.890
  ```

  Each is a claim nobody needed. The input switches' rows were capped at
  `ROW_WIDTH` 120 while their column is 135.710 wide. The DAC's
  `phase_gen_place.gate_of` is `name[1:-1]`, so `Xgn0n0` and `Xgn0p0` became
  two separate gates with one row empty in each -- the NORs the placer is
  built around were never aligned, and merging them took 37.5 um off the
  width. The generator's `join_on_lanes` gave all 112 pads a full-height
  metal3 column where its own docstring says one per (net, gate), 64.

  **The axis that bound was one nobody had measured.** Everything written here
  -- the finding, the cost model, every lever -- was about *height*, and
  treated the band above the comparator as though its width were the strip's.
  It is 309.110 um, because the comparator sits in the same band, and the DAC
  at 319.070 missed by 9.960 in a dimension no lever in this document touches.
  That is the free-rectangle error for the fourth time, and the first time it
  was the *width* half of it.

  **And the whole thing came down to 0.165 um at the end.** With the three new
  sizes the strip closes only if the array and the input switches may sit
  0.215 um apart; at 0.38, the figure that applies between two p-ringed cells,
  nothing closes at any height. That is measured, not reasoned: the two blocks
  abutted at 0.215 are clean on Magic and all four KLayout decks, and a 1.5 um
  **overlap** of the same pair fires 617 FEOL and 429 BEOL errors and fails
  Magic.

  That control was needed twice. The first version of it merged the blocks
  with gdspy, referencing cells read into two other libraries -- the
  references are written out, the cells are not -- so the merged file held
  **zero shapes**, and six DRC runs including a 1.5 um overlap all came back
  clean on nothing. The tell was free and unread: the written bounding box was
  negative. Third instrument to fail that way in one session, all three the
  same way -- the quantity swept had no path to the quantity reported.

  **Area and packing are now kept apart on purpose.** By area the blocks fit
  even the 80 um split the digital half hardened at, with 1,520 um2 to spare,
  and they do not pack there: the packing wants 14.5 um more height than the
  area does. An area figure that fits is exactly when that distinction is
  cheapest to lose, and this project has lost it three times.

  **What is still open is the placement above being first fit.** Nothing in
  the search weighs signal flow, and the DAC and the input switches drive the
  *same ten nets* -- the array's bottom plates, one owning them while sampling
  and the other while converting -- while sitting on opposite sides of the
  array, so those nets cross two faces of it. Choosing the arrangement for
  that, rather than for whatever the search found first, is the live question,
  and it may cost some of the 2.285 um just won.

- **Sampling error with the designed block is offset + gain.** Settled
  first-trial error, TG input switches: -0.90 LSB at 0.05 V to -0.45 at
  0.95 V, straight to 0.005 LSB (endpoint fit). Offset -0.68 LSB at
  mid-scale (generic, 2 um top switch). With sky130 and the 8 um top switch,
  at the loop's clock, the mid-scale offset is -0.66 to -1.27 LSB across
  corners (largest ff, smallest ss cold): it moves with the corner, so a
  one-time factory calibration is not enough -- M4's DFT modes (forced
  input) let firmware measure it in the field.
  The designed latch adds its own, and it is an offset and nothing else:
  measured over every threshold of the 4-bit loop with the transistor latch
  on the floating top plate, each one sits 0.05 LSB below the model's,
  constant to within the measurement's own resolution. Pinned by
  `test_what_the_latch_adds_is_an_offset_and_not_a_shape`, which bisects every
  threshold and holds the spread of their errors to that resolution and no
  finer -- the claim this rests on is a test rather than prose and a scratch
  script. The apparent gain in the first run of it was a line fitted through
  one bisection step; there is no gain to calibrate.
  Which cost a day's confusion once, and the lesson generalises:
  `test_the_array_converts_with_the_comparator_it_will_be_built_with` judged
  codes from inputs `EDGE_OFFSET_LSB` (0.05 LSB) from a threshold against the
  bare model, so its tolerance *was* the offset. It failed three codes, and
  calibrating it at one threshold only moved the failures to the other end of
  the range -- a criterion whose margin is finer than the resolution of the
  thing it measures reports the measurement, not the circuit. It now uses
  mid-code inputs like every other designed-block run, which leaves the
  offset ten times inside tolerance and still sees what only that bench can:
  a kick that varies with the code, a latch that cannot resolve against a
  floating node, a flag raised.
- ~~**`dac_b` load imbalance.**~~ Designed, and it is DD-18: the 512-to-1
  spread sits behind per-branch drivers and the bus carries 4.00 um of gate
  on every bit. What it cost is the ordering finding below, and what it
  leaves open is the wire half of the `set_load` figure.

- ~~**At full scale the generic block bends by 0.74 LSB, which is its
  thinnest margin anywhere.**~~ Withdrawn: 1.35x was never a margin for this
  chip, and the answer had been sitting in a committed file for weeks. What
  kept it from being read is worth more than the finding was, because the
  finding misdescribed its own instrument.

  **The quantity.** `bend = error(1023) - error(512)`, in LSB
  (`threshold_study.bend`). Mid-scale is where a one-point field calibration
  is taken (DFT mode 4), so subtracting it is what the part itself will do,
  and what is left at the top of the range is the error no calibration
  reaches -- INL at full scale. Graded against a whole LSB rather than the
  half-LSB budget because half an LSB is what a code may be *wrong* by and a
  whole one is where it stops existing. Signed, because only a narrowing top
  step loses a code; DD-17 learned that on the gradient.

  **What it reads, same instrument throughout**
  (`sim/threshold_baseline.txt`, `make thresholds`):

  ```
    corner            bend LSB   margin to a lost code   clock ns
    tt                 0.0313      32.0x                   112.99
    ss 125 high        0.0625      16.0x                   224.11
    ss -40 typical     0.0078     128.0x                   181.92
    ff -40 low         0.0156      64.0x                    91.46
    ff 125 typical     0.2031       4.9x   <- worst silicon 117.12
    generic (control)  0.7344       1.36x  <- not this one  137.41
  ```

  So the process being taped out has about 5x at its worst corner. The
  control's 1.36x was generic BSIM4, which overstates this curvature by 3.6x
  against sky130's worst corner and by 23x at tt.

  **And the figure is quoted to about one significant digit on purpose,
  because that is how well it reproduces.** The same code, the same corner
  set and the same grid, run twice on different machines, moved `ss/125`
  from 0.0391 to 0.0625 LSB and `ff/125` from 0.1719 to 0.2031 -- three and
  four counts of the search's own 0.0078 LSB bracket, which is a 17% move in
  the margin the design is graded on. The cause is visible now and was not
  before: `law_clock` is *measured* from the circuit each run, and `ss/125`'s
  came out 223.98 ns one time and 224.11 the other, while `tt`'s was
  identical to five digits both times and so was its bend. So the clock is
  the free variable and the bend follows it at the corners where the second
  settling path matters. The older rows cannot be checked this way at all,
  because that artifact did not record its clocks -- which is the whole
  reason `clock_ns` is a column, demonstrated by the first run that had it.
  Anything quoting this margin to three digits is quoting the run.
  **The clock was never the difference, and the finding said it was.** This
  text claimed the sky130 sweep might be hiding the bend at "225 ns,
  over-settled". `threshold_study` has never run at 225 ns: it derives
  `law_clock` per corner -- the *harsh* clock -- which the code does at
  `sweep()` and the table's own header says. 225 ns belongs to the corner
  acceptance, a different bench. Both figures were already at their own law
  clock, so there was no confound to resolve and the experiment this finding
  asked for had already been run.

  **And it is one instrument, not two.** `build/dacdrv/shape.py` imports
  `locate` from `threshold_study`, centres on the same measured offset,
  bisects on the same grid and defines the bend the same way, so the two
  numbers differ in the device library and in nothing else. That is what
  makes the comparison worth committing rather than discarding.

  **The generic row is kept, as a labelled control.** sky130's tt bend is
  0.0313 LSB against a final bracket of 0.0078 -- four counts. A small
  number out of a bounded search is a shape this project has believed twice
  and been wrong twice (`locate` returning its own window; the leakage run
  returning `gmin`), so a row where the same search reads ninety-five counts
  is what separates "the circuit is good" from "the ruler is blunt".
  `test_the_control_sees_a_bend_the_sky130_rows_do_not` fails if that
  distinction is ever lost. It also carries DD-18's shape claim, which is a
  separate result and generic-only: the pre-driver module reads 0.6992 LSB
  against 0.7383, so the drivers added 5.6% to the bend and did not create
  it.

  **What stays open, at about 5x rather than 1.35x.** The mechanism is still
  unidentified, and the eliminations stand: not the reference pin
  (2.7-4.9 ns against a 137 ns clock; `r_vref = 0` moves a threshold
  0.063 LSB), not the offset (flat to 0.0078 LSB from code 64 to 896, and
  removed in the field).

  **A third candidate is now dead too, and the corner ordering is what kills
  it.** The obvious mechanism for an error at one end of the range is the
  input switch running out of drive there -- an NMOS passes worst at the top
  of the range, which is the whole argument for the transmission gate
  (`docs/sar-primer.md`), and that margin is thinnest at slow devices, low
  supply and cold. If that were the bend, the ss/-40 row -- slow devices at
  0.9*VDD and the coldest temperature -- would be the worst of them.
  It is the *best* row, by 26x over ff/125. So the bend is not the input
  switch's drive.

  **What the ordering does track is temperature and fast devices**, which is
  the leakage signature: 0.0078 at ss/-40 against 0.0625 at ss/125, and
  0.0156 at ff/-40 against 0.2031 at ff/125 -- about 8x and 13x for
  temperature alone, with ff above ss at both. That is the same corner
  dependence, in the same direction, as DD-16's off-switch leakage, whose
  own worst case is ff/125 at exactly this operating point: the top code,
  where every branch sits at the reference, the top plate is furthest from
  Vcm and the off top switch has the most across it.

  **It does not yet add up quantitatively, which is why this is a hypothesis
  and not a cause.** Over the same two corners the leak at today's 8 um
  switch goes 1.4489 pA to 649.5692 pA, a factor of 448, while the bend goes
  6.5x. So leakage cannot be the whole of it unless it is a small term
  riding on something flatter. What the agreement in *direction* buys is
  that the cross-check this finding has always asked for is now the first
  thing to run rather than one idea among several, and the bend is the
  loop-level observable it would show up in. Both want the extracted switch
  at M7, so this is the natural regression target for that extraction.
- ~~**Array pitch vs analog strip height.**~~ Answered, and it binds. The
  rules are read now, and a square array plus a dummy ring comes to 97.00 um
  on a side, 99.68 once unrelated metal is held off the plates, against a
  95.76 um strip. `docs/floorplan.md` had estimated 76 um, so it was wrong by
  twenty-three micrometres in the direction that does not announce itself.
  What fits is the same array not drawn square: the strip is three times as
  wide as it is tall, so the height sets the rows and the width has room to
  spare. The cost is not area but symmetry -- a gradient is no longer the same
  length both ways, so a placement scheme has a long axis and a short one to
  treat differently.
  The compact figure is a bound and not a layout, which is worth keeping
  straight because the first version of this arithmetic was not: the narrow
  pitch is what two units of *one branch* get, so applying it to a whole row
  assumes no branch boundary falls on that row, and a ring never qualifies at
  all -- a dummy carries no charge, so it is tied off on its own and the step
  across it is the wider one whatever the branches inside do. That ring is the
  entire 3.9 um by which the compact square array misses, and charging it
  correctly cost a row at two of the three splits in that document's table.
  The pitch itself turns on something that is not a property of the
  capacitors. Units of one branch share a bottom plate and step at the
  plate-to-plate spacing (2.84 um); units of different branches are different
  nets, so the metal under them is two polygons that must be apart *as metal*,
  and the step is 3.48 um. Grouping each branch is the compact array and
  interleaving them is the matched one -- a common-centroid scheme interleaves
  on purpose, so the gradient it cancels is paid for in rows, six of them at
  this split. What is still open is which of the two the array is placed as,
  which is M6's to decide with the yield study beside it.

- ~~**The unit capacitor's size is a choice nobody has made.**~~ Made, and
  it is DD-16: 2.0 um square, the value unchanged and its standing changed
  from an invented process floor to a decision with the axes written down.
  What `studies/unit_study.py` contributed, and what it got wrong, both
  matter enough to keep:

  * **Matching is not the constraint, at any size in the sweep.** The MSB's
    spread runs 0.050 to 0.150 LSB and kT/C 0.015 to 0.040 LSB, all of it
    far inside half an LSB. A reader who assumes Pelgrom decides this picks
    the wrong size, which is why that is asserted as a test rather than left
    to be noticed. It does, however, order the sizes, and with every other
    axis pointing the same way that is what DD-16 rests on.
  * **Nor is the top plate's parasitic.** The switch's own diffusion leaves
    the swing above 0.999 everywhere. The comparator's input is the part
    that does not shrink with the array and is therefore the one that could
    argue against a smaller unit -- measured, 2.58 fF precharging and
    11.77 fF regenerating, which at the smallest unit the process draws
    still leaves 0.996 of the swing (`test_the_comparator_leaves_the_array_
    its_swing_at_any_unit_size`). Routing over the array is not in either
    number and is a layout quantity.
  * **Area was never the constraint, and the study said it was.** Its
    `block_group` and `block_inter` columns are the array drawn *square*,
    and comparing them against the strip height asks whether a square array
    fits rather than whether the array does. Through `mim_rows_within` every
    size in the sweep fits interleaved at every split, so the column that
    looked decisive was a bound being read as a measurement. The columns
    stay, relabelled as bounds; the conclusion is gone.
  * **And the switch's charge is the one axis that favours a smaller unit.**
    The sampling loop is R times C, so a smaller array settles faster and
    the speed can be given back as a narrower top switch -- whose width is
    what its charge on the top plate is proportional to. The size of that
    gain is overstated here: `w_top_um` extrapolates the switch as R ~ 1/W,
    and measured against the PDK the product R*W is flat only from 8 um down
    to 4 um, degrading 1.20x by 0.74 um at tt and 1.71x at W_MIN under ss
    hot. The width that actually holds today's clock at a 1.0 um unit is
    0.95 um, not 0.74, so the injection lands at 0.42x today's rather than
    0.33x. The correction belongs in `top_switch_ohms`, from a measured
    table rather than a law.
- **The off top switch leaks, and the margin is thinnest at today's unit
  size.** Measured through the same netlister the benches use: an off nfet,
  gate at ground, the vcm side at Vcm, the plate at ground, body at ground.
  The plate at ground is the worst case, because that is where the switch has
  half a volt across it and conducts subthreshold -- the same mechanism Step
  4c saw when an all-zeros array drove the plate below ground. Reached by a
  DC sweep, because an `.op` at these currents takes a hundred seconds a
  point and a sweep walks there in one.

  ```
                       leak      /W   budget pA     margin   scaled    margin
                                      fixed clock              clock
    tt, 27 C
      1.00 um (W 0.95)    0.0496   1.00     280.1     5648x   1310.2    26416x
      1.50 um (W 2.31)    0.2943   5.93     576.7     1960x   1310.2     4452x
      2.00 um (W 8.00)    1.4489  29.19     979.2      676x   1310.2      904x
    ff, 125 C
      1.00 um (W 0.95)   42.7437   1.00     280.1      6.6x   1310.2     30.7x
      1.50 um (W 2.31)  159.2812   3.73     576.7      3.6x   1310.2      8.2x
      2.00 um (W 8.00)  649.5692  15.20     979.2      1.5x   1310.2      2.0x
  ```

  The budgets here are the second version of them. The first used a 135 ns
  clock read out of this file, which was stale by 1.67x (the acceptance
  derives 225 ns; see Step 6), so every budget was that much too generous and
  the hot-corner margin at today's size read 3x where it is 1.5x. The
  currents are unaffected -- a leak does not know what the clock is -- which
  is the only reason the direction survived the correction.

  **The budget cancels if the clock is allowed to scale.** It is half an LSB
  of charge over a conversion, so `0.5*Ctot*Vlsb/(N*clock)` with `clock`
  proportional to `Ctot` leaves 1.7434 nA at every size -- checked against
  the closed form on six rows. Margin is then purely the leakage, so the
  narrower switch a smaller array allows wins outright. At a fixed clock the
  budget scales with the array instead and a smaller unit still wins. Either
  way the direction is the opposite of what DD-16's first draft claimed,
  which compared tolerances and forgot that the leaking device shrinks too.

  **And the leakage grows faster than the width**, which is the `/W` column:
  8.4x the width costs 15.2x the current at the hot corner and 29.2x at tt,
  so the smaller unit wins by more than the width ratio rather than by it.
  The exponent is real and the explanation this once carried was not
  (`sim/leakage_baseline.txt`, `make leakage`).

  It said the superlinearity was an artifact of the netlisting -- a split
  device giving every finger its own source and drain diffusions where a drawn
  one shares them -- so the direction was safe and the exponent was not.
  **The diffusions contribute none of it.** The same total width built as
  separate devices and as one multi-finger device, which is what a drawn
  switch is, leaks the same to four decimals at 27 C and within 5% at ff/125,
  while carrying 1.9x the junction area (`test_finger_split` has the
  geometry; see the finding below for what those ratios are and are not --
  1.33x is **not** the top switch's, which is drawn `nf=1` and is 1.0000x).
  Subthreshold channel current scales with width and does not care what the
  junctions look like.

  **What the split actually decides is each finger's width, and that is worth
  twelvefold.** Per micrometre, leakage climbs to a peak at about 5 um and
  then falls to a plateau above 7 um: 0.052 at W_MIN, 0.198 at 4.9 um, 0.016
  from 7.1 um out to 20. The same switch drawn as one device would sit on the
  plateau -- 11.6x less at tt and 18.4x less at ff/125.

  **Two things this paragraph claimed are now measured to be false, and both
  were load-bearing.** It said `W_FINGER_MAX` is 5.0 "so every finger the
  netlister makes lands on or just under that peak". Counted out of the
  netlist, across every PDK device in the block: 98 lines at 0.5 um per
  finger and 50 at 1.0, against 7 at 4.571 and 9 at 4.923 -- about 4200 of
  4500 unit devices sit at the *bottom* of the curve, not the peak.
  `Sky130._instance` computes its finger count from the *per-unit* width, so
  an input or DAC switch of 512 units netlists as 512 single-finger devices
  of 0.5 um and the rule never engages. The only devices it splits are the
  top switch and the driver taper stages -- which is what the 4.923 um lines
  are. So this axis is about the top switch and the drivers, and about
  nothing else in the block.

  And it said the bands "are continuous at their edges, so this is a modelled
  dependence and not a binning seam". That reasoning is backwards:
  continuity at a seam is what a binned extraction *enforces*, so it is
  evidence of stitching rather than against it. The tell is elsewhere, and it
  is decisive -- read from the PDK, the L=0.15 cards bin width at
  0.42/1/3/5/7/1010 um, and `vth` has a minimum at exactly 4.90 um, the last
  grid point below a bin edge, with `dvth/dW` negative in [3,5], positive in
  [5,7] and zero in [7,1010]. Three adjacent bins, three signs, at all four
  corners. No physical width effect knows where a model's bins are. The
  control is that `Ron*W` over the same devices in the same solve runs
  smooth and monotonic through all five bins with no feature at 5 um at all:
  a device property that moves the off state 12x and leaves the on state's
  trend untouched is not a device property.

  So the twelvefold is a fit artifact and is unavailable. **The conclusion
  below was right and its reason was not**, which is the part that matters,
  because the reason is what a future reader would have reused.

  **Do not spend it.** It would take the hot-corner margin below from 1.5x to
  about 28x and retire the thinnest axis of the size decision, which is
  exactly why it wants more than a model's word. Over the same 2 to 12 um the
  on-state resistance-width product is flat to 5% -- 1372, 1304, 1308
  ohm.um, from the top switch's own sizing run -- and an off state that moves
  twelvefold where the on state does not move at all is a coherent model
  feature rather than a measured one. It also makes a layout question out of
  something nobody has decided: whether a wide switch is drawn as fingers at
  all. Both belong to M7 with the extracted switch, not to a table of models.

  **At the hot corner the margin is 1.5x at today's size.** Per DD-15 that
  corner is read as margin and not as pass or fail, and at the specified room
  temperature the thinnest margin is 676x, so nothing fails. What is open is
  that 1.5x is by a wide way the thinnest margin any axis of the size
  decision has, and that it is thin enough to be inside the factor of two the
  measurement is worth. What that factor is has changed: it was recorded as
  the models' default junction geometry against a laid-out switch whose
  fingers share diffusions, and sharing them is now measured to be worth 5% at
  this corner and nothing at all at the specified one. So the margin can be
  told from no margin, and the uncertainty that remains is the one above --
  whether a wide switch is drawn as fingers, which is worth twelvefold and is
  a model's claim rather than a measured one. Re-measure it from the extracted
  switch at M7, and treat it as a reason to revisit DD-16 if the specification
  ever widens to the industrial range.

  **What the first version of this measurement got wrong is worth more than
  the numbers.** ngspice shunts every junction with `gmin` to help it
  converge, 1e-12 S by default, which across the plate's range is 0.5 to
  1 pA -- larger than this device's real current at room temperature. So the
  first run read the floor and not the switch: lowering `gmin` three decades
  dropped those points by a factor of three hundred and then they stopped
  moving, which is what a shunt does and a device does not. Worse, the floor
  is applied per junction, so the device split into two fingers read exactly
  twice as much of it, and a measurement whose quantity under test scales
  with width was contaminated by an artifact that scales with width too. It
  reported 466x against 958x against 812x -- not even monotonic, which is the
  tell that was there to be read and was not. The plate-at-ground point was
  always clean (it is unchanged at `gmin` 1e-12, 1e-15 and 1e-18) and it was
  always the worst case; the run was taking a maximum over three points, two
  of which were the solver. The general form: when a measured quantity is
  near a solver's floor, vary the floor and show the measurement does not
  follow it. `build/leak/gmin.py` is that check, and `make leakage` carries it
  as a committed column rather than a scratch script.

- **Every bench runs transistors with about twice the junction a drawn device
  would have, and only leakage has been checked against it.** `devices.Sky130`
  splits anything wider than `W_FINGER_MAX` into that many separate
  single-finger devices. A drawn multi-finger device shares a diffusion
  between neighbours and the PDK models exactly that -- `nf` is forwarded to
  the transistor and the junction terms carry `int((nf+1)/2)` regions instead
  of `nf` -- and the netlister never passes it.

  **Both figures this finding was argued from are wrong, and in opposite
  ways.** It said "1.33x at the top switch, 1.91x over the whole block,
  848 um2 of junction (`sim/tests/test_finger_split.py` holds the
  arithmetic)". That parenthetical is true of the first and false of the
  other two, and the first is true of a device this project does not build.

  *1.33x is not the top switch's.* `test_finger_split.as_drawn` takes
  `ceil(W / W_FINGER_MAX)` fingers, so it answers for `nf=2`. The block is
  drawn `nf=1` -- `scripts/top-switch-layout.py` sets `FINGERS = {"top": 1}`
  on three on-resistance measurements (`docs/switch-layout.md`) -- and at
  `nf=1` the PDK's own expression gives `ad = as = 2.32`, so the drawn
  junction is 4.6400 um2 against the benches' 4.6400: **1.0000x, exactly.**
  The benches carry precisely the junction the top switch has. So this block
  is not an instance of the finding at all, and the thinnest-looking case in
  the table was the one case already closed.

  *1.91x and 848 um2 are held by no test.* Neither appears in
  `test_finger_split`, which asserts only `4 / 3`. Recomputed over the
  designed block as it stands (282 PDK device lines at tt): **1.7687x and
  1188 um2** of excess. The input-switch group alone is 1.9061x, which is
  the likely origin -- the figure predates DD-18's 205 driver and switch
  lines, so stale rather than wrong when written, and untested either way.
  The direction is unchanged and nothing that was pessimistic becomes
  optimistic.

  *And the model is not the drawing even at `nf >= 2`.* The gencell's end
  regions grow from `DIFF_EXT` to 0.310 um and each shared region is
  0.330 um, where the model uses 0.29 throughout, so it draws 9-11% more
  diffusion than the model assumes. The real penalty of the split at `nf=2`
  is 1.22x, not 1.33x.

  **Why it went stale is the reusable part.** No test stated which
  construction any block is *drawn* as, so a figure computed for `nf=2`
  could sit beside a block built at `nf=1` and nothing could disagree.
  `layout/tests/test_drawn_construction.py` is that test now: it reads
  `FINGERS` and holds the junction ratio to it, so changing the drawing or
  letting this paragraph drift fails a gate.

  **And for one group it is now measured against a real drawing rather than
  against a construction.** The input switches are drawn -- folded into
  segments of at most 64 fingers, which share a diffusion between
  neighbours -- so the two sides of the ratio are both geometry that exists:
  the benches netlist **890.88 um2** of junction and the layout carries
  **455.01 um2**, a ratio of **1.9579x** and **435.87 um2** of excess. That
  is the figure the group's old 1.9061x was reaching for, now taken against
  the fold instead of against an assumed finger count, and
  `test_the_benches_carry_about_twice_the_junction_the_block_is_drawn_with`
  holds it -- the ratio had been sitting in a neighbouring docstring, quoted
  and unasserted, which is how the last one went stale.

  **Leakage is now measured to be indifferent to it** (above), which was the
  one quantity the record had blamed on it. What has not been re-checked is
  everything the junction's *capacitance* feeds: the top plate's parasitic,
  where the switch's diffusion is a term in a swing presently quoted at 0.999,
  and the charge the switch dumps when it turns off, which is DD-11's whole
  subject. Both are plausibly small -- the swing has room, and the dump is an
  offset the field removes -- and neither has been run with the shared
  construction, so that is a guess and not a result.

  The fix is one argument, since `instance()` already takes `nf` and the
  netlister already computes the finger count. What makes it a decision rather
  than a typo is that it moves every transistor figure in the repository at
  once, and the direction is not uniformly conservative: it would lower the
  junction terms, so measurements that were pessimistic become tighter, and
  the corner acceptance would want re-running to say by how much. Do it with
  the fingering question above, at M7, not separately.

- ~~**The corner acceptance has only ever run at the nominal capacitance
  corner.**~~ Fixed, and the diagnosis it came with was wrong in a way worth
  keeping. The finding said the PDK ships no section for slow devices with
  large capacitors and that the fix was to add `ff_hh` and `ss_ll` to the
  corner set. Both halves are false.

  **The PDK ships the whole cross product.** `ss_hh` is slow devices with
  large capacitors, `ff_ll` the other way, `hh` and `ll` carry the
  capacitance against typical silicon, and the `sf_*` and `fs_*` families are
  there too -- forty-eight sections. The belief that the two corners ride
  together came from a comment in `test_mim.py` beside
  `SECTIONS = {"tt": ..., "ff_hh": ..., "ss_ll": ...}` saying only the
  extreme device corners carry a capacitance corner, which is the shape of
  that dictionary and not a property of the tree. A wrong statement in a
  committed test is how something comes to be believed, and this is the
  second time on this branch (`test_every_candidate_fits_interleaved_by_rows`
  was the first).

  **And adding a section would have changed nothing**, which is the part that
  would have produced a false pass. `devices.Sky130(corner)` puts a section in
  the header, but the array is not PDK devices: a thousand of its subcircuits
  is not a deck that finishes, so `bench.DESIGNED` carries
  `analog.MIM_SIZED`, an *ideal* capacitor whose value `tech` computes from
  the PDK's expression -- at the typical corner, hard-coded. Selecting
  `ss_hh` leaves `parameters_fet_ss` for the transistors, exactly what `ss`
  already gave, and leaves an ideal capacitor entirely alone. The corner set
  would have named every capacitance corner the process ships and every run
  would still have been at the nominal one.

  So the capacitance corner is now a fourth axis of `bench.Corner`, applied
  where the capacitance comes from (`analog.mim_sized(corner)`), the slowest
  sampling corner is slow-devices-and-large-array, and `ff` cold carries the
  small array where a fixed injected charge is the most LSBs. Two tests pin
  it: that the three corners give three different arrays separated by more
  than a tenth, and that the corner set covers `sky130.CAP_CORNERS` with the
  slowest naming the large one. What makes the ideal substitution faithful is
  `test_the_closed_form_is_the_device_the_simulator_builds`, now run over all
  seven sections above -- `tech`'s arithmetic equals the device ngspice builds
  at every capacitance corner, so an ideal capacitor at a Python-side corner
  is the PDK's capacitor.

  What it cost: the clock, and then a corner. The true slowest corner wants
  tau 22.6 ns and a 225 ns clock against the 168 ns the nominal-capacitance
  array asked for, and against the 135 ns the record carried. DD-16's speed
  numbers are measurement rather than arithmetic now -- and the measurement
  does not pass. See the finding below.

- ~~**At the large capacitance corner the reference pin costs a code at full
  scale.**~~ Withdrawn. The circuit was never at fault; the bench was grading
  itself. Kept because the way it was wrong is worth more than the finding was.

  **What the record claimed**, and what each part measures as
  (`sim/threshold_baseline.txt`, `make thresholds`; scripts in `build/refpin/`
  for the exploratory half):

  ```
    the reference recovery wants ~2x the clock   tau 2.7-4.9 ns, done by 40 ns
                                                 (a 2x clock implies 45 ns)
    the pin costs a code at full scale           it moves a threshold 0.063 LSB
    a gain error calibration cannot remove       0.094 LSB end to end, of which
                                                 0.055 survives the calibration
  ```

  **The real defect was in the acceptance's input placement.** It puts each
  input half a code from the *ideal* threshold and then grades it against a
  model shifted by the offset the block was measured to have. At the slow
  corner that offset is 0.52 LSB, so the shift moved the model's decision
  point onto the input:

  ```
    acceptance input            1022.5000 LSB   (mid-code off the ideal grid)
    model threshold, bare       1023.0000 LSB   -> 0.5000 LSB of margin
    model threshold, calibrated 1022.4788 LSB   -> 0.0212 LSB of margin
    loop threshold, measured    1022.5195 LSB   -> 0.0195 LSB
  ```

  The two thresholds straddle the input by 0.041 LSB and the codes disagree.
  The bench believed it had half an LSB and had two hundredths, while the
  error it grades is 0.055. **A criterion whose margin is finer than the
  resolution of the thing it measures reports the measurement and not the
  circuit** -- which is the sentence already written in the sampling finding
  below, about a different bench, failing the same way. This is the third
  time. The fix is one line: place the inputs at the same offset the model is
  told about, so each sits half a code from the threshold it is graded
  against.

  It also explains the two "fixes" that appeared to work and are now
  understood to be neither. `r_vref = 0` moves a threshold 0.063 LSB and 2x
  the clock moves it similarly; each merely nudges one code back across a
  0.04 LSB window the bench had drawn around itself. Nothing was settling
  slowly and nothing was being decoupled.

  **Two of the three wrong answers were reached with the right instrument
  pointed at the wrong quantity.** `measure.first_trial_error` reads the top
  plate at the *first* trial, where its excursion scales with the input, so
  its error runs -0.81 to -0.14 LSB across the range and reads as a 0.67 LSB
  gain error. A threshold is decided by the *last* trials, where the plate
  has converged to within an LSB of Vcm, and there the error is nearly
  constant. The proxy measures something real that is not what decides codes.
  Everything built on it -- a two-path clock, then a two-point gain
  calibration -- was wrong, and both were argued from tables that looked like
  evidence. The instrument that settles it is bisecting the loop's own
  thresholds (`threshold_study.locate`), because that is the quantity in
  question rather than a correlate of it.

  What the block actually is, at the slowest corner: an offset of -0.52 LSB
  and 0.055 LSB of everything else, which is nine times inside the half-LSB
  the bench allows -- over the codes `carry_codes` probes. It is not nine
  times everywhere, and the finding below is the code that says so: 0.11 LSB
  at this clock, 4.6 times inside, which is the figure to quote for the
  block. The offset moves with the corner, so it is removed in the
  field by DFT mode 4 as the sampling finding already says; nothing needs a
  second calibration point, because there is no gain term worth one (two-point
  leaves 0.027 LSB against one-point's 0.055, an improvement of two against a
  measurement grid of 0.0125).

- **The conversion clock is the sampling loop's, and a second path is about
  twice as slow.** Found by bisecting the loop's own thresholds at each
  corner's own `law_clock` (`sim/threshold_study.py`, `make thresholds`): at
  ss/-40/typical every threshold in the sweep sits at -0.570 LSB and code 896
  sits at -0.187. It is settling-limited and decays as the clock lengthens --
  0.3789 LSB at 182.83 ns, 0.1055 at 224.83, 0.0039 at 365.66 -- which fits
  one time constant of 33 to 43 ns against the 18.4 ns the sampling law the
  clock is derived from implies. Codes 768 and 1023 are flat to 0.001 LSB
  across all three clocks, so it belongs to that transition and is not a
  global sensitivity to the clock.

  **Nothing fails, and what provides the margin is the acceptance's clock
  rather than the law.** The acceptance runs every corner at the slowest
  corner's 225 ns, so it over-settles here by 23% and the deviation is
  0.1094 LSB against the half-LSB budget, 4.6x. Mid-code inputs either side
  of every multiple of 32, at the *law* clock -- the harsher one -- give no
  wrong code at all, 0 of 64. So this is a threshold shift inside the
  half-code margin and not a lost code. What it costs is the claim that the
  slow corner has nine times its margin: over the codes now measured it has
  4.6, and a clock derived from sampling alone would have 1.3.

  **The mechanism is not identified and five candidates are dead.** 896 is
  the only deviant member of the family `2^n - 2^w`, by sixteen times, so it
  is not the carry width; not the upper branches already on (1023 has nine
  and is flat); not the DAC step into the marginal trial nor the time
  constants it needs (512 and 768 need more of both and are flat); not the
  reference load at the decision (1023 is the largest and is flat); and not
  the device sizing (branch 7's *driver* final stage has fingers at 4.923 um,
  as branches 6, 8 and 9 do -- the switch itself is `W=0.5 m=128` and is not
  fingered at all, so the sentence named the wrong device; the elimination
  stands, because the drivers really are uniform). A denser sweep is what would say how many such codes there are;
  until then the deviant set cannot be characterised, which is the reason the
  coverage fix below is a family and not this code.

  **And it is a coverage hole as much as a timing one.** `sweep.carry_codes`
  is the powers of two and the top code: one representative of each carry
  width, and every one of them with no upper branch on. 896 is 0b1110000000,
  eight bits changing with branches 8 and 9 already at the reference, and the
  acceptance cannot reach it -- which is why a 0.38 LSB deviation sat in the
  design unmeasured through every green run. Probing each width at both ends
  of the range takes the set from 11 codes to 19 and the acceptance from
  ~36 minutes to about an hour. That trade is undecided; the measurement
  says the 19-code set would pass at 4.6x.

- **The conversion switches' gates sit behind a taper, and the generator
  still watches the line in front of it.** DD-11's guarantee is that a phase
  cannot move until the switches it waits on are really off, read by an
  off-detector on the line those switches' gates hang on. For the top and
  input switches that line *is* the generator's output, so the guarantee is
  whole. For the conversion switches it stopped being whole at DD-18: their
  gates are driven per branch now, and the heaviest branch's lags `phi_conv`
  by 364 ps at the fast corner and 676 ps at the slow one.

  **Nothing fails, and what separates them is two independent delays.**
  Measured on the MSB at every supply and temperature corner, against the
  word the controller actually drives, the reference switch lets go 92.5 to
  254.4 ps before the input PMOS starts turning on and branch 8's ground
  switch 136.5 to 359.5 ps, both worst at high supply and cold. The reference
  side on the heaviest branch governs. A margin is what the off-detectors
  exist to replace, and the generator's first version failed a slowed-line
  test for exactly this before they were put in.

  **The bench that produced the old figures measured a transition the
  converter never performs, and the correction is 3.06x to 4.14x.**
  `order()` ran `Phase(sample=1)`, whose `dac_b` defaults to zero, and DD-08
  forbids zero at exactly that moment -- `protocol.first_trial` is where the
  word is decided and its docstring says "that is why it is this word and not
  zero". What the default cost is not a slightly wrong number. With bit 9
  falling, `bit_n9` *rises*, so the MSB's reference pre-gate is pulled down by
  two NMOS instead of one and its 90-10% fall goes 80.3 ps to 47.8 ps -- and
  it is pulled down by the **bus**, 290 ps before the conversion line has
  arrived at all. Measured at 1.8 V and 27 C: `bit_n9` rises at +86.4 ps after
  the phase edge, `gp_pre9` falls at +126.2 ps, and `cnv_n` does not rise
  until +416.0 ps. So the run timed an event triggered by a signal that is not
  the one the ordering is about, and the gate went off at +422.9 ps against
  +775.2 ps for the word that is driven: 522.8 ps of margin against 150.3 ps.
  Over the nine corners the overstatement is 3.06x to 4.14x. Fixed: both
  sampling phases hold `first_trial`, the conversion phase defaults to it as
  well so the word is unchanged across the boundary and every pre-gate is
  pulled by `cnv_n` alone -- the worst case by construction rather than by
  argument, confirmed by the three word pairs the converter really produces
  agreeing to 0.4 ps -- every crossing is windowed to the phase with `td`, and
  an absent crossing is refused rather than defaulted. Mutation-checked:
  setting the word back to zero fails three tests.

  **The MSB's ground-side margin was never a margin.** `first_trial` holds
  bit 9 high, so that branch's ground pre-gate is pinned low for the whole
  sample and its gate line has no edge at all -- the 114 to 310 ps this
  finding used to quote is that non-event, and it was the *smaller* of the two
  columns, so the headline came from the transition that does not occur while
  the one that does sat at 522.8 ps unread. The two happened to land within
  1.23x of each other, which is why the conclusion survived and the number did
  not. `GROUND_BRANCH` is derived from the word now, and a test asserts the
  non-event rather than silently skipping it.

  **And the load bar belonged to a glitch rather than to the order.** 2 pF and
  5 pF were the mutation, and 5 pF leaves +105.7 ps against the real word and
  loses nothing; the reference side crosses zero between 17 and 18 pF, about
  17.3 pF. Which also corrects "five picofarads is some twenty times a
  plausible gate wire", wrong by about twenty-five: metal1 is 25.78 aF/um2 of
  area and 40.57 aF/um of perimeter, so 95 um of micrometre-wide met1 is about
  10 fF, and the losing load is some *seventeen hundred* times a plausible
  wire. No route loses this. What is thin is the two delays skewing over
  process and temperature, which is a weaker guarantee than one against wire,
  and a reader told to watch the wire would watch the wrong quantity.

  **What the correction turned up is a glitch nobody had recorded.** `cnv_n`
  cannot rise until the conversion line has fallen and the shared taper has
  run, while the bus changes on the phase edge -- so every branch whose bit
  goes from one to zero has a window where its NOR sees both inputs low and
  its switch to ground turns **fully on**. Nine of ten under `first_trial`,
  staggered by taper depth from +61.5 to +287.3 ps and conducting 424 to
  457 ps, peaking at 1.010 to 1.017 of the supply. The plates are pulled to
  about -0.1 V: 599 mV below the sampled level, **613 LSB**. It is harmless,
  and the measurement says so rather than the argument -- the plates recover
  to the sampled level with 1.0 uV left, fifty times below what reltol
  resolves on that node, because during a sample both ends of the array are
  driven and the charge goes to the sources. The deepest excursion over the
  nine corners is -115.9 mV at 1.98 V and 125 C, 4.3x clear of the roughly
  -0.5 V where DD-08 says the junction forward-biases. It is pinned because it
  was invisible twice over:
  `test_both_switches_of_every_branch_are_off_while_the_array_samples` reads
  the *end* of a phase, and its phase 0 has no conversion before it, so
  neither half of that bench can see a glitch at the start of a sample that
  follows one. A level read at the end of a phase cannot report an event at
  its beginning -- the same defect as reading a margin at a clock the
  instrument never used.

  **The fix is the one the generator already made once**: move the conversion
  off-detectors onto the heaviest branch's two real gate lines -- `_still_on`
  on the NMOS one, `_still_on_p` on the PMOS one, `nor_bot` widened to three
  inputs, which is the pattern the input switches' PMOS line already uses.
  Both detectors are needed, because which of the two switches conducts
  during a conversion depends on the bit. What it costs is two input ports on
  a frozen symbol, and `phase_gen.py` carries `ARRANGEMENT = "drawn"`, so the
  sheet would be regenerated under `FORCE` and arranged again by hand. Left
  undecided for that reason and not because the race is comfortable.

  **The test that should have caught this did not, until it was pointed at
  the gate.** `test_the_generator_orders_every_edge_*` reads `phi_conv`,
  which was the conversion switches' control right up to DD-18 and is now
  the line in front of their drivers -- so it would report the order holding
  however late the gates were. It is about the lines now and says so, and
  `sim/tests/test_dac_drivers.py` carries the same question for the gates:
  the margin per corner, and `test_enough_load_on_a_gate_line_loses_the_
  order`, which fails if the margin is eaten *and* if the mechanism changes.
  So a detector that moves onto the gate breaks that test, which is the right
  way for this finding to be deleted.

- **The DAC switches do not fit the free area beside the comparator, and the
  gap is not close.** The block is drawn and held to its netlist now
  (`sim/dac_switches.py`, `xschem/dac_switches.sch`), which is the first time
  its size could be counted rather than guessed: 205 devices, of which 4,095
  switch fingers and the rest logic, coming to **4,498 um2 of bare drawn
  device** -- W times L summed over every finger, which is a lower bound on
  what the transistors occupy and not an estimate of a block.

  **The free region is 3,728.6 um2.** The array leaves one rectangle 59.975 x
  95.76 = 5,743 um2; the comparator takes 865.6 um2 of it (25.77 x 33.59, per
  DD-19), and what remains partitions into 3,728.6 um2 above it and 1,149.0
  um2 beside. Those are two rectangles and not one: **a free area is not a
  free rectangle**, which is the error `docs/floorplan.md` records making with
  the array's pitch and DD-19 records making with the capacitor band, and
  which was made a third time while scoping this block -- 4,898 um2 was quoted
  as a rectangle and is the sum of the two.

  ~~**Against the only density factor this project has measured, it is short
  by about eight times.**~~ The conclusion stands and every number in it was
  wrong, which is worth separating. It said the block is 4,498 um2 of bare
  device, that the comparator's 6.726x is "the only density factor this
  project has measured", that the block therefore comes to roughly 30,000
  um2, and that a 110 um digital half "does not close it either".

  **The size was never the netlist's.** 4,095 fingers and 4,498 um2 appeared
  in this file and nowhere else in the tree -- no test, no script, no
  artifact -- which is the shape the junction finding below records twice.
  Measured from the netlist the benches build: **2,437 fingers** and
  **428.4 um2** of channel over **2,856 um** of channel width. The device
  count beside them, 205 lines, is exactly right, so the figures were
  computed over the right block and are still not its size. The control that
  this is DD-18's block and not some other reading is that the widest device
  present is 512.000 um, which is the MSB PMOS gate DD-18 names.

  **And the comparator was the wrong block to scale from -- though the first
  correction got the direction backwards, which is worth recording with it.**
  That correction said the drawn switch row is 39.0x against the comparator's
  6.7x and therefore "5.8 times less dense". **The comparator's 128.7 um2 of
  device reproduces from nothing**: its bare channel area is **10.500 um2**
  (17 single-finger devices, 32.000 um of channel width), so on that basis the
  block is **82.44x** and is *looser* than the switch row, not denser. 128.7 is
  not the channel area, not the channel width and not the drawn cell total, and
  like the two figures above it appears in this file and nowhere else.

  The test written to hold the correction reproduced the error, and how is the
  lesson: it read 128.7 out of this file, divided the footprint by it, and
  asserted the quotient was 6.73 -- arithmetic on its own input, so it could
  not fail. A borrowed constant does not become a measurement by being divided.

  What survives is the claim the error was reaching for, and it is stronger
  without a direction: the two blocks differ by more than a factor of two on a
  quantity they were being treated as sharing, so **no single density carries
  from one block to another**. An estimate built by borrowing one describes the
  lender. The DAC block's size is settled from the process rules instead, which
  needs no transfer at all.

  **Carried across properly, the lumped block still misses.** Two independent
  metrics, and only two -- every device in both blocks is drawn at one gate
  length, so per square micrometre of channel is per micrometre of width with
  a constant folded in:

      per finger                  4.390 um2/finger  ->  10,699 um2   2.9x short
      per um of channel width      5.854 um2/um     ->  16,718 um2   4.5x short

  against 3,728.6 um2 free. **So the finding holds: a lumped block does not
  fit, and the distributed form DD-13 asks for is still undrawn.**

  **What does not hold is that the split is settled.** The shortfall is 2.9x
  to 4.5x and not 8x, and at a 110 um digital half -- 20 um of the ~50 um the
  one successful harden left in reserve -- the free region is 12,152 um2,
  which the per-finger metric fits and the per-width metric does not. The two
  disagree, so whether that split would be enough is a judgement and not an
  arithmetic result, and it is Joseph's. It is recorded here as live rather
  than closed because the sentence that closed it was computed from a size the
  block does not have, using a density from a block it is not like.

  `tests/test_dac_switch_area.py` holds all of it -- the size from the
  netlist, the two densities, the 512 um control, and the disagreement about
  110 um, which fails if the metrics ever agree.

  **What is wrong is the lumped reading, and the layout this block wants is
  not the comparator's.** A compact block is what matching demands, and these
  switches match nothing: each branch's switch wants to sit beside that
  branch's own capacitor columns, so its bottom-plate wire is short and its
  parasitic scales with its own weight. DD-13 already says where they go --
  "`dac_b` buffers at the array edge". The strip is 334.88 um wide and the
  array occupies about 97 of it, so the room is alongside and beneath the
  array rather than in the rectangle beside the comparator, which is where
  the drivers' few wide final stages belong. None of that is measured yet,
  which is exactly why this is a finding: the honest statement is that the
  one density figure available says a lumped block does not fit, and that
  nobody has drawn the distributed one.

  ~~**And a construction question sits upstream of the area one.**~~
  Withdrawn, and it was stale rather than wrong when written. It said
  `device_strap` needs **0.780 um** of diffusion height and refuses anything
  narrower, so that at `w_unit` and `w_dac_n` of **0.5 um** "2,048 of the
  4,095 switch fingers have no drawable construction today", and that
  widening the unit -- a DD-16-class change moving every transistor figure in
  the repository -- was the way out.

  **A block in the tree already refutes it.** The input switches draw
  **1,024 fingers at exactly 0.500 um** (22 of their 44 folded segments),
  five decks clean, netgen matching uniquely, and now extracted. The floor
  belongs to `strap` alone, which puts both rails *inside* the finger;
  `strap_outside` arrived with that block and puts them above and below, so
  -- in its own words -- "the finger's height stops being a constraint on
  strapping at all". The DAC switches are netlisted at the same width as the
  input switches and are drawable by the same route. Nothing here needs the
  unit widened, and the width question is not upstream of the area one.

  **Two details the withdrawn text also had wrong**, neither load-bearing and
  both worth not repeating: the requirement is `2 * RAIL_WIDTH + RAIL_GAP`,
  and `0.320 + 0.140` is 0.460 rather than the 0.780 it was equated to; and
  the count was of netlisted fingers, where the block is drawn as folded
  segments.

  **Why it went stale is the reusable part, and it is this file's own
  recurring shape.** The claim was prose about a constructor's precondition,
  and no test stated that the width the switches are netlisted at has a
  construction -- so `strap_outside` could be written, used on a thousand
  fingers, and documented in its own docstring while this paragraph went on
  saying the opposite, with nothing in the repository able to disagree.
  `test_the_switch_unit_width_has_a_drawable_construction` is that test now,
  with `test_the_outside_rails_leave_the_device_rather_than_shrinking_to_fit`
  as the control that the *reach* is what gives way rather than the spacing;
  mutation-checked both ways -- rails returned inside the device fails the
  pair, and a parity split that drops the unported bar fails the first.

  Nothing on the sheet depends on any of this: the schematic is device for
  device and placement free, and the netlist it is held to has not moved.

- ~~**The reset distribution does not meet max slew.**~~ Withdrawn: the
  finding took its *count* from one measurement and its *net name, slew value
  and corner* from a different one, so the quantity it named does not exist in
  any single report. Kept because the way two reports got spliced is the
  reusable part.

  It said "all 109 of the LibreLane run's max-slew violations name `rst_n` or
  `RESET_B`, at 2.518 ns against a 0.75 ns limit at `ss_100C_1v60`". Read back
  out of the run's own reports:

  * **The 109 is the post-PnR signoff count at `ss_100C_1v60`, and exactly one
    of those pins is a `RESET_B`** (`_1423_/RESET_B`, -0.010 ns). Classified by
    cell, the 109 are ordinary logic and fanout-repair buffers -- 15
    `clkdlybuf4s50_1`, 12 `o221ai_1`, 11 `nand3_1`, 8 `a21oi_1`, 8 `o22ai_1`,
    6 `nand2_1` and so on. The worst is -0.185 ns.
  * **The 2.518 ns and the all-reset character come from another step and
    another corner** -- `08-openroad-staprepnr/nom_ff_n40C_1v95`, *pre*-PnR,
    where `rst_n` drives 208 un-buffered flop resets. That corner has 233
    pre-PnR violators of which 179 are `rst_n`/`RESET_B`, and **post-PnR it has
    zero**: the flow's own reset tree fixes it.
  * **A driving cell is modelled.** The written SDC carries `set_driving_cell
    -lib_cell sky130_fd_sc_hd__inv_2 -pin Y [get_ports {rst_n}]`, so "with no
    driving cell modelled" was wrong too -- what the 2.518 ns measures is one
    `inv_2` into 208 flop resets before clock-tree synthesis has run.

  So the recommended fix -- buffer `rst_n` at the tile top -- addressed the
  pre-PnR number, which the flow already fixes, and would not touch the 109.
  **The general form is the rule this file already states about committed
  artifacts, applied across two steps rather than within one**: a figure and a
  count that come from different reports read as one measurement, and nothing
  in a prose finding can disagree. Quote the step and the corner with the
  number, or do not quote the number.

  **What is actually open is the opposite of what was claimed.** The compliant
  runs have *more* max-slew violations as the die tightens, not fewer -- 149 at
  80 um rising to 243 at 61 um, 324 at 62 -- all at the three `ss_100C_1v60`
  corners, all on logic nets, and **none of them a gate**. The count tracking
  die height is a wire-length effect. Worst-case slack at 61 um has not been
  chased.

- **Half of the SDC's load on `dac_b_o` is measured now, and it is the
  smaller half.** The gate the bus reaches inside the analog block is the
  4.00 um of DD-18, which measures 3.07 to 4.15 fF across process, supply
  and temperature -- worst at ff and 125 C, through the same netlister the
  benches use (`build/dacdrv/busload.py`).

  **There is no project SDC, and "the SDC declares 33.4 fF" was wrong in its
  premise.** `git ls-files '*.sdc'` returns nothing; `PNR_SDC_FILE` and
  `SIGNOFF_SDC_FILE` are null in every run on record, and the flow logs "Using
  generic fallback SDC". The 33.4 fF is `OUTPUT_CAP_LOAD`, which LibreLane's
  own `base.sdc` applies as

      set cap_load [expr $::env(OUTPUT_CAP_LOAD) / 1000.0]
      set_load $cap_load [all_outputs]

  -- one blanket value on every output port of every design, never chosen for
  `dac_b_o` and never chosen by this project at all. So the comparison was
  against a default, not a declaration, and the only `.sdc` in the tree is
  `build/synth/min.sdc`, which labels itself "NOT the project constraint file:
  no set_load on dac_b_o". **Writing the real SDC changes what every timing
  number measured so far means**, which makes it a prerequisite rather than a
  retrofit.

  **That is not an eight-fold error, in either direction.** What is measured
  is the gate; the route from the macro's output across the die to the array
  edge is not drawn, and on a route of a few hundred micrometres the wire
  would plausibly dominate the total. So what the measurement settles is the
  *shape* -- one uniform load per bit, because the taper is behind the
  drivers -- and the gate term. The figure itself cannot be closed until the
  route exists, and until then the declared number being the larger one is
  the safe direction for STA. Resolve it with the committed config the
  floorplan finding asks for, not before.

- **Values still restated in docs:** `docs/floorplan.md`'s die is read out of
  the vendored template by a test, and the height it splits that die at is
  declared beside it now (`template.DIGITAL_HEIGHT`, `template.analog_strip()`)
  rather than living in that document -- the analog half's budget is arithmetic
  on it, and a budget checked against a number in prose is checked against
  nothing. The LibreLane run has now happened and is deliberately not spent:
  `sar_top` hardened into 334.88 x 80 um with no DRC, LVS, XOR or antenna
  violations and +26.92 / +0.112 ns of slack at 61.2% utilisation, against a
  declared 130, so there is about 50 um of tile height in reserve. It stays in
  reserve because M2's rule is to over-budget this half deliberately, because
  the array fits at the current split and so nothing needs the room, and
  because that run placed its pins freely and carried no tile power stripes --
  80 um is a floor rather than the answer. The measured figure to beat, and
  the yosys estimate it inflates from (8216.6 um2 of cells, 1.57x to placed
  logic, not the 1.4x that was guessed), belong in a committed baseline beside
  the config that produced them.

- ~~**The platform names its supplies twice, differently.**~~ Resolved, and
  the names do not move: `VGND`, `VDPWR`, `VAPWR`, exactly as declared. What
  changes is the reason, which was weaker than the finding knew and is why
  this sat open as an M9 blocker.

  It read as two upstream repositories contradicting each other -- the DEF's
  `VPWR` against the specification's `VDPWR` -- to be settled against
  whichever shuttle was targeted. **They do not contradict, because the DEF
  does not place power.** All four analog templates, 1x2 and 2x2 and both
  `_3v3`, carry the identical `SPECIALNETS 2 ;` of `VGND + USE GROUND` and
  `VPWR + USE POWER`, with **no geometry** under either and **no supply among
  the 51 `PINS`**. What puts supplies on a submitted layout is the platform's
  own Magic script, which reads the template for -- its comment -- "the pin
  positions" and then paints met4 and labels it itself, from `POWER_STRIPES {
  VDPWR 1um  VGND 4um }` with `VAPWR` commented for the 3.3 V templates. So
  `VPWR` never reaches a layout and nothing downstream had a choice to make.

  `VPWR` is the sky130 standard cells' own rail name -- what a digital tile's
  PDN is built from -- inherited by an analog template that places no PDN.
  **Which is this project's recurring error shape, and that is the part worth
  keeping:** a name read out of the authoritative-looking file, correct for
  the layer it came from and wrong for the one it was read into, exactly like
  `capm.11`'s three values and the MiM's absent area rule. The question was
  not which repository to believe; it was what the file it came from actually
  does. Nobody asked for three months.

  Held by reading rather than memory: `template.special_nets()` parses the
  block and `tech/tests/test_template.py` asserts both that the entries carry
  no geometry and that a refresh adding any would be noticed, which is what
  would reopen this.

  Two things found on the way. The deferral pointed nowhere -- `template.py`
  sent a reader to `docs/floorplan.md` and that document did not mention
  either name, so the finding partly stayed open because what it referred to
  did not exist. And upstream disagrees a second time, benignly: the
  specification says to set `uses_3v3: true` and the template's own
  `info.yaml` ships `uses_vapwr`. This project sets neither rail, so either
  spelling reads false; `reference/submission.py` records it against the day
  a 3.3 V rail is wanted.

- **The supply stripes have to be about three times the width the platform
  permits, and no DRC deck would say so.** Found while settling the names
  above: 1.2 um is a *drawing* rule -- what the process will etch -- and the
  two laws that decide whether a wire survives are stated only in the
  technology LEF. Neither the Magic deck nor the KLayout one mentions current
  or electromigration at all, so a stripe that melts is clean on all five.

  Against this project's own budget, `I_PDN_DROP` 20 mA and `V_PDN_DROP`
  100 mV, with met4 at `max` -- 0.056 ohm/sq and 6.8 mA per micrometre of
  width at 90 C:

  ```
                                          at 1.2 um      width 20 mA needs
    electromigration            8.16 mA carried, 2.45x over      2.94 um
    IR drop, fed one end             192 mV, 1.92x over          2.30 um
    IR drop, both ends, spread       24 mV, inside                  --
  ```

  **Electromigration binds, and it is the one no floorplan decision can
  soften:** the whole current passes the narrowest point whatever the feed
  does, while the drop figure moves by a factor of eight with where the
  platform's grid lands on the tile -- which is not a fact this project has,
  so the pessimistic feed is what `model/pdn.py` assumes by default. Also
  42 via3 cuts to bring 20 mA down off met4, at 0.48 mA a cut, which is the
  usual way a compliant width still fails.

  The laws are `model/pdn.py`, their four feed factors checked
  against a solved ladder rather than asserted, and the process figures are
  read by `sky130.conductor()` from the LEF, whose unit is established rather
  than assumed: it says `RPERSQ 0.056` where Magic says `resist
  (allm4)/metal4 56`, and the two agree across all three corners.

  **Where they sit is decided now, and asking that question found a blocker
  this finding had not reached.** The stripes run *through* the analog strip,
  because the platform's script paints them from y 5 to 220.76 over a tile
  225.76 tall -- and the strip had **no met4 corridor at all** at the 2.0 um
  that script draws, in any candidate placement. A stripe painted over
  existing met4 merges with it into one legal polygon, a short to a supply,
  and all five decks call that clean. So this finding was pricing the width
  of a wire that could not have been drawn.

  Opened at x 190.80 .. 198.14, which holds both stripes at 2.94 um, by
  cutting the DAC's met4 lanes and carrying them underneath
  (`layout/stripe_lanes.py`; stripes at x 191.0 and 195.0). Unchanged block
  size, DRC clean on five decks, LVS matching uniquely, +0.23% on the DAC's
  parasitics. `make tile-stripes` measures it and
  `tests/test_stripe_lane.py` gates it.

  **Three readings that were wrong, and all three were of the same kind --
  a figure correct for the layer it came from and wrong for the one it was
  read into**, which is this file's most repeated error shape:

  * `POWER_STRIPES { VDPWR 1um  VGND 4um }` is net name and **x position**.
    The width is a separate `POWER_STRIPE_WIDTH`, set to 2um. Read as a
    width, 1 um says a lane narrower than the stripe the platform paints;
    read as fixed positions, it sends a project to clear the tile's left
    edge, where this one has both the array and the DAC. The positions are
    the project's to choose and the comment says so.
  * The specification's inset is 10 um; the script hard-codes **5**. Every
    corridor measured against the bound was optimistic at both ends.
  * The array's met4 was read as a 182 x 82 um **plane** and is a **comb** --
    a spine plus one bar per row, about 12% of that box, stopping at x 189.97
    inside a block 199.170 wide. So the expensive option this created, a slot
    through the top plate with a supply over the array against DD-13, was
    never necessary: the window was already free. Measured anyway, for the
    record -- a slot costs DNL -0.129 against -0.101 and folds nothing, and
    its real price is 3.62 fF of supply coupling onto the floating node that
    no linearity gate would see. The lane costs 0.00 fF by the same
    extraction, which is what makes that zero a measurement.

  **The straps question is answered and the stripes are drawn.** They are
  drawn by THIS PROJECT, which is the correction the finding above needed:
  `magic_init_project.tcl` is an init script a designer runs once, not a
  submission step, so nothing was ever going to paint into the cleared lane.
  Believing otherwise is why the tile reached a green signoff with no supply
  stripes at all, the analog `vdd`/`vss` connected to nothing outside the
  strip, and the macro's grid a closed island -- three separate things, with
  ground as ONE NAME on two disjoint conductors and supply as TWO NAMES on
  two. No gate asked whether a supply reaches a pin.
  Closed in `docs/tile-power.md`: stripes at x 191.000 and 195.000, 2.940 um
  wide, y 5.000 to 220.760, each a pin over its whole length; the analog half
  on one via3 per stripe with 0.000 um2 of metal4 merged outside either; the
  macro's straps landed on over y 160.760..161.150, measured first to have
  0.000 um2 of metal4 in the 6 um below them. The macro needed no re-pitching
  and no bridge across its own straps -- every strap reaches its bottom edge,
  so the analog strip reaches all four from below.
  The analog half does not want its own pair: it shares these two, which is
  what makes `interface.PLATFORM_RAIL` and `interface.MACRO_RAIL` necessary --
  three vocabularies for two rails, reconciled in `reference` because
  `layout` and `sim` may not import each other.

- ~~**The supply taps are one via3 each against 42 the budget asks for.**~~
  Fixed: a drawn via farm of 56 cuts per stripe, every tile gate still green.
  Kept because the count was wrong in the direction nobody checks and because
  what it cost to draw is this file's most repeated mistake twice over.

  **A cut is fixed in size, so current between two layers is a COUNT.** The
  process etches one geometry and fills it; a wider hole is not on offer. So
  the 2.940 um the stripe was sized to says nothing about what gets down off
  it, and `pdn.vias_for_current`'s own docstring had said so -- "a wide stripe
  landing on a single via is the usual way a compliant width still fails" --
  written when the width was sized and never asked of the landing it feeds. **A
  model that predicts a failure is not a gate against it.**

  ```
    one via3 cut     0.48 mA    electromigration, the PDK's technology LEF
                     8.0 ohm    LEF `RESISTANCE 8.0`, Magic `contact via3 8000`
    one cut, 20 mA   41.7x the current limit
                     160 mV, which is 1.60x the whole V_PDN_DROP budget
    56 cuts, 20 mA   0.4579 mA worst cut, 2.857 mV
  ```

  So the single cut failed **both** laws independently, and the IR half was
  new: nothing had read a via's resistance. `sky130.via_resistance` does now,
  and the LEF spells it with the same keyword as a metal's sheet and a
  different quantity -- plain `RESISTANCE 8.0 ;` against `RESISTANCE RPERSQ
  0.056 ;` -- so the parser tells them apart by whether digits follow the
  keyword, and a regex that did not would read 0.056 as ohms a cut and size
  every farm 143x too small. Corroborated the way met4's sheet is: Magic
  states it in milliohms per contact and the two agree across all three
  corners, exactly rather than within a rounding.

  **And 42 was not enough, which is the part worth carrying.** That figure
  divides the current by a cut's limit, which assumes every cut carries the
  same. A via array does not: it is a ladder, the two metal layers its rails
  and each row of cuts a rung, and current entering the upper rail prefers the
  first rung it meets because every later one costs two traverses of sheet
  metal. `model/pdn.py` already had this reasoning for the stripe, in `FEED`,
  and not for the via the stripe lands on. The closed form is `u * coth(u)`,
  the same expression for both feeds with only the effective length differing,
  and `u` is the array's length in units of

      lambda = sqrt(via_ohm / (layers * sheet)) = sqrt(8.0 / 0.112) = 8.4515 rungs

  **`lambda` is independent of the pitch and of how many cuts are in a row**,
  because widening a row divides the rung and the rail by the same factor. So
  widening an array is free of crowding and lengthening it is not, and that is
  the whole design rule: take every cut the stripe can cover before growing a
  row. At 6 rows of 7 -- the widest a 2.940 um stripe takes -- the worst cut
  carries 0.535 mA against 0.48, 11% over, and the count is a fixed point
  rather than a division because adding rungs adds crowding. It solves at 8
  rows, 56 cuts, crowding 1.2822.

  Checked against a nodal solve of the same ladder at six lengths and both
  feeds, the way `FEED`'s factors are checked against a solved line: the closed
  form must be conservative and within 25%, since a `coth` that came out BELOW
  the solve would undersize the array while every gate passed.

  **Two things drawing it cost, both the wrong-layer figure.** `foot_columns`
  first read `tt.POWER_STRIPE_WIDTH_DRAWN`, the platform init script's 2.0 um,
  instead of the 2.940 these stripes are drawn at. That gives 5 cuts across
  where 7 fit, and a narrower farm does not fail -- it needs **105** cuts
  instead of 56. And the metal3 enclosure is stated as TWO numbers, 0.06 all
  round and 0.09 in one direction (`ENCLOSURE BELOW 0.06 0.09`, `via3.4` and
  `via3.5`); grown by 0.06 both ways the pad draws perfectly well and fires
  sixteen `via3.5` violations, four at each corner of each farm, each exactly
  the missing 0.03 um. `VIA3_METAL3_ENCLOSURE_CORNER` had been declared in
  `tech` and asked of nothing until this.

  **Where a farm may sit is not free**, which is worth knowing before the next
  one. Searched over the drawn tile for a band of each stripe clear of every
  other net's metal3 and via3: `VGND` has 64.5 um through the analog strip,
  and `VDPWR` has **none at all below y 110**, because the capacitor array's
  twelve metal3 trunks run under its x range. Its widest band in reach is
  4.63 um between the DAC's metal3 crossings.

  **The gate is that the farm is the only path between the layers**, not that
  56 cuts exist. Drawing them proves nothing if the route brought the current
  down through a cut of its own elsewhere on the stripe -- the farm would be a
  decoration on a net that still melts. So the route lands on the farm's
  metal3 pad and no via3 may sit under a stripe outside its farm: measured,
  0.000 um2. Mutation-checked both ways, a second cut and a deleted cut.

  **It also retired a waiver rather than tuning one.** A supply no longer
  wants metal4 in the lane at all, so `_free_a_supply_its_own_stripe` is gone
  and the lane holds the two stripes and nothing else -- 1268.6688 um2 of
  metal4 in the lane, 1268.6688 of it the stripes. The lane check is an
  equality now instead of a subtraction with an exemption, which closes the
  soft spot it used to record: geometry cannot tell a pad carrying `vdd`
  inside the VDPWR stripe from one inside VGND's, and the farm removes the
  case rather than deferring to LVS for it.

- **The tile's LVS grades the analog half, and the boundary is graded as
  conductors rather than as a circuit.** `tile-lvs.sh` drops `sar_top` by
  cell selection and reports the cost in its own output: sixteen nets "not
  checkable here", each with one terminal among the analog blocks and the
  other inside a macro it has removed.

  `make tile-boundary` grades those sixteen. The macro is stripped to
  interconnect -- every conductor kept, 0 device-layer shapes left, which
  is measured and printed rather than asserted -- and union-find over
  Magic's `.ext` grades its 60 pin labels beside the blocks' 100 terminals.
  No schematic is needed, which is the point: the far side has no netlist
  here. Measured on the routed tile: 4450 nodes, 160 labels, 48 tile nets,
  0 open and 0 welded.

  **Why it is a conductor check and not more.** A weld to the macro's metal
  is invisible to everything else -- DRC cannot see a short because merged
  metal is one legal polygon, and `tile-lvs`'s netgen half compares against
  `xschem/sar_analog.sch`, which has no macro on it. Re-extracting the
  macro's 10,805 instances would re-prove what LibreLane's own netgen step
  already matched and what nothing here can change.

  **The two things it could not see are closed, and not by the flat
  extraction this finding used to name.** Both are geometry, both need no
  netlist, and both now run in the same gate.

  *Macro identity* is what makes LibreLane's verdict transferable.
  `sar_top`'s layout was already matched to its netlist in
  `66-netgen-lvs`; that result reaches this tile only if this tile holds
  that macro, which until now was an assumption -- and
  `template.macro_gds` records it failing once, three callers carrying
  literals where two named the 70 um run against a declared 65, differing
  in 44 of 60 pins. `macro_identity.digest` hashes each layer's MERGED
  geometry, so a cell renamed or a polygon split differently on import
  changes nothing; the tile and the disk read `d1da74d5ecc5b392`.

  *Internal trespass* is foreign metal on the macro's own metal away from
  its pins -- a weld to a net with no label for the union-find to collide
  with, on 1,869 um2 of internal met2 in 3,404 pieces.

  **The two are complementary, and that was measured after proposing one
  as a replacement for the other.** The trespass check was offered as the
  cheap substitute for a flat LVS and it FAILED its own mutation: the met4
  bar bridging two `dac_b` pins and both supply straps lies on PIN metal,
  so geometry reads a legitimate landing and reports nothing, while the
  union-find calls it a weld of four nets. **Geometry cannot tell "a route
  lands on pin A" from "a route bridges pin A to pin B"; connectivity can,
  and is blind to the internal case.** Pointed at its own class the same
  check reports 0.122 um2 and one piece. A gate built from either alone
  would have looked complete.

  So `make tile-lvs-flat` stays a stub. Every class it would close is now
  closed, and the internal-weld class is closed BETTER -- exhaustively
  over geometry rather than dependent on a label existing. Build it only
  if a digest mismatch ever makes it necessary.

  **A bug this cost, and it is the recurring shape.** `pins()` unioned
  every layer's pin shapes into one region and subtracted it from every
  layer's overlap, so a met2 trespass lying under a met4 pin was excused
  by a shape it cannot touch. A pin invites contact on its OWN layer and
  on no other -- a figure correct for the layer it came from and wrong
  for the one it was read into, for the fifth time in this file.
  `test_a_pin_on_another_layer_does_not_excuse_a_trespass` is the
  synthetic control, and its partner asserts that a pin on the SAME layer
  still does excuse one, so the fix cannot be "subtract nothing".

  **And the first digest cried wolf.** It hashed `str(shape)` and called
  the tile's macro and the macro on disk DIFFERENT while all 34 layers
  carried identical shape counts -- a guard that fires on every run gets
  switched off, which `readme-figures` already taught this project once.
  Mutation-checked both ways now: one met1 shape moved 5 nm inside the
  tile's copy reads DIFFERENT, and the same geometry nested two ways
  under differently-named cells reads the same.

  **Mutation-checked both ways, and the second is the one that matters.** A
  met4 bar across the macro edge is reported as a weld of four nets, since
  it crosses the power straps as well as two signals. And removing the met4
  LABEL purpose from the strip makes the script refuse: without those
  labels a weld merges with an unlabelled node, collides with nothing and
  reads clean. The supplies are labelled from the macro's own text and not
  from `crossing_nets.macro_ports`, which carries only the sixteen signals
  that cross -- so the largest weld target on the die is graded from a
  source that the obvious one does not contain.

- ~~**Six antenna violations live only at tile scope, and every gate this
  project had was blind to them.**~~ Fixed: twelve n+ islands in the glue,
  all six gone at an unchanged route, with both `dac_switches` control rows
  carrying over to six digits. Kept because the scope lesson is permanent and
  because what the repair cost is not what this finding predicted. `make antenna` checks each drawn block
  against its own geometry. Antenna is a ROUTING phenomenon -- a conductor
  collects plasma charge while it is etched and discharges through whatever
  is attached to it -- so the quantity depends on metal a block does not
  contain, and the inter-block routes are the longest conductors on the die.
  Checking the blocks is therefore not a weaker version of checking the tile.
  It is a different question.

  `make tile-antenna` asks it. Measured on the routed tile, 3,600 gates and
  89 minutes because the macro's devices are extracted too:

  ```
    glue_0   metal3   2071.24 1937.51 1792.99 837.32 721.78 670.87   limit 400
    dnd      metal4   7649.07                                        limit 2786.92
    dn0      metal3    434.72                                        limit 400
  ```

  **The last two are the control and they carry over to six digits** -- they
  are `dac_switches`' rows in `antenna_baseline.txt`, so this run measures
  the same quantity as the per-block one. The six `glue_0` rows are new, and
  **the glue block alone is clean**: `build/antenna/glue.antenna.log` reports
  0 with `antennacheck finished`, so the check ran and found nothing.

  **Why those gates.** A gate is only at risk when its net reaches no
  junction at the layer being etched. Most crossing nets land on a gate whose
  driver's drain is a few hundred nanometres away in the same block, tied at
  met1, so the charge drains long before met3 is cut. The glue's inputs are
  driven by the MACRO, across the tile, so the gate's only connection is the
  route -- no local diffusion, nothing to bleed into. The worst gate is at
  (283.400, 135.490) inside glue's footprint and its conductor begins at
  (283.955, 158.515), four micrometres outside it, where `inter_block_routes`
  has met3 starting at exactly that y.

  **It is predicted wrong if you reason only about the metal.** 2,123 um2 of
  route metal over 48 nets is 44 um2 a net, which against a 400:1 limit needs
  0.11 um2 of gate where the smallest sky130 gate is 0.063 -- so the bound
  said "marginal" and the mechanism above said "protected", and the answer was
  neither. The diffusion argument is right for most nets and wrong for
  exactly the ones whose driver is on the other side of the boundary.

  **What fixed it, and it is cheaper than this finding predicted.** Twelve n+
  islands of 0.410 um square in a band above the glue's bus ports
  (`layout/antenna_diode.py`, `docs/glue-layout.md`), each a junction reachable at met1 and so
  attached from the first metal etch onward. Twelve and not six: only wire
  length decides which cross the limit on a given route, so the set is derived
  from who DRIVES each net, and the six rows were one route's exposure.

  **The predicted cost was wrong in the useful direction.** This finding said
  a diode "adds devices so the sheet and LVS move with it". It adds none:
  Magic extracts a bare diffusion as junction area on the NET and writes no
  `device` line, so the netlist, the schematic and LVS are untouched -- 148
  devices and 89 nets before and after. That count is two results at once,
  since no device confirms the extraction finding and no NET confirms every
  island is connected, a floating one being an eighty-ninth.

  **And one of the three repairs was impossible, which the controls caught
  before the router did.** "A via down to met2 and back" cannot work: met2 is
  already present while met3 is etched, so the run stays attached to the gate.
  Moving UP to met4 is proven by the `hop_up` control and measured not to
  route -- a single net disciplined alone fails identically to all fourteen,
  so the path does not exist rather than being contested.

  **What it cost:** the glue 368.0 -> 393.1 um2, all height, and 0.150 fF a
  net. That capacitance is a second and independent measurement of the
  islands -- 0.168 um2 at the PDK's own zero-bias junction capacitance
  predicts 1.840 fF over twelve against 1.803 fF extracted, 2% -- taken by a
  route with nothing in common with the antenna checker, which is what would
  have caught a contact landing outside its own island.

  **The trap it had to avoid is the reusable part.** An n+ island inside an
  N-WELL is an ohmic contact and not a junction: it protects nothing while
  still being diffusion on the net, which the checker may well credit. That
  is a fix which passes its own gate and leaves the chip exposed, so
  `antenna_diode.no_nwell_over` asserts the band is well-free and the build
  fails if it is not.

  **Not a DRC question, which is why it sat unseen.** The running KLayout
  decks carry no antenna rule at all and `sak-drc.sh` never issues
  `antennacheck`, so all five decks are clean on a question none of them asks.

  The grader now takes repeats as separate violations; it used to refuse a
  repeated `(block, device, plane)` as a duplicated row, and the glue block
  puts six in one key. The protection that refusal gave is kept by comparing
  the ratios as a sorted list, so a row recorded twice expects two violations.

- **The routed tile has no boundary of its own and inherits the macro's,
  which is 28.8% of the die.** Found by `make tile-density` refusing to run.
  `sar_top` draws a `(235,4)` prBoundary over `(0,0; 334880,65000)` -- correct
  for a 334.88 x 65.00 um macro -- and the tile, placing it at y 160.76, ends
  up stating that as the boundary of a 334.88 x 225.76 um die.

  **A boundary that does not cover what is measured is worse than none.**
  `met_min_ca_density.lydrc` divides every layer's area by
  `input(235,4).area`: with no boundary that is a division by zero, and
  `stamp-boundary.py` already records that klayout then exits 0, logs
  `-Infinity` and `NaN`, and emits **no items at all** -- indistinguishable
  from clean. With the macro's boundary it is a division by 28.8% of the
  area, so every density reads about 3.5x high and nothing looks wrong. The
  first is caught by the finiteness assertion that script was built around;
  the second would not have been.

  So a non-covering boundary is replaced with the extent and the replacement
  is ANNOUNCED, naming the cell that drew it, rather than either refused
  (which blocks a well-defined measurement) or used quietly. Tile density is
  then clean with room to spare: li1 17.07%, m1 20.35%, m2 8.18%, m3 15.29%,
  m4 6.25%, m5 0.00%, against 60% and m5's 76%.

  What is still open is whether the submitted tile should carry a die-sized
  prBoundary of its own. Nothing downstream here reads it, and the density
  run now supplies its own, so this is a submission question rather than a
  measurement one -- but a consumer that reads prBoundary to mean "the
  design's extent" gets the digital half.

  **Only the MAXIMUM rule is answerable at this size, and that is the
  process's own doing.** sky130A states a minimum density of 35% too, in
  `magic/check_density.py`, evaluated in a 700 x 700 um window stepped by
  70 um and refused below ten tiles a side -- against a whole tile of
  334.88 x 225.76 um, under half a window each way. Minimum density is the
  shuttle's at chip assembly.

- **The clock the board is asked for is undecided**, and `info.yaml` carries
  the platform's zero placeholder until it is. The settling law fixes how
  short a conversion *step* may be at the slowest corner; the divider stands
  between that and the clock a board supplies, so the rate is a board choice
  and nothing on the die waits on it. Decide it before submission, because it
  is what the datasheet advertises the part at.

- **Which analog pin carries which signal.** `ua[0..2]` are claimed in order,
  because the platform bonds them that way and bills per pin; `pins.py` fixes
  the count and the no-gap rule and marks the assignment provisional. It
  follows the analog strip's own placement -- pad coupling does not decide it
  at a twenty-micrometre pitch, routing does -- so it is answered when the
  strip is drawn, and `info.yaml` regenerates from the map when it is.

  **The strip is drawn and the declared order routes, which is weaker than
  deciding it.** `vin`->`ua[0]`, `vref`->`ua[1]`, `vcm`->`ua[2]` draws at 143,
  309 and 335 um with 4, 9 and 5 vias, every tile gate green. No alternative
  ordering has been measured, so what is established is that this one is
  routable and not that it is the best of the six: `vin` draws shortest only
  because `ua[0]` is the easternmost of the three pads and the input switches
  are the easternmost block. `pins.py` keeps its provisional marking for that
  reason.

  What the routing did settle is the *corridor*, and it cost a micrometre of
  floorplan. All three nets must run east past the array before they may turn
  north, because DD-13 bans routing over the plates, so they share one band
  rather than taking one each -- three met4 wires at minimum rules need
  3 * 0.300 + 2 * 0.300 = 1.500 um and the array left 0.940. The array is
  lifted 1.0 um off the die edge for it (`tech/floorplan.py`), which the DAC's
  band pays for: 67.120 -> 66.120, and the worst unshared eight-row ordering
  no longer fits. `tests/test_dac_floorplan.py` has what that is and is not.

- **The router draws where the platform paints its supplies, and the lane is
  the only thing standing between that and a short.** `route-two-layer.py`
  never mentioned a stripe until the analog pins were routed, so the keep-out
  `tests/test_stripe_lane.py` grades had no mechanism behind it and every
  tile before this one missed the lane by luck. The first net ever sent to a
  pad ran 0.490 um of met4 from y 0.035 to 90.685 at x 192.115..192.605,
  inside `LANE` = 191.000..197.940.

  **Neither half of the tile's own gate could see it.** DRC cannot, because a
  stripe merging with route metal is one legal polygon -- DD-20's whole
  subject. LVS cannot, because the stripes are not drawn yet: the platform
  paints them from its own script at submission. So all five decks, LVS and
  every term of `route-quality` called that tile clean, and the only thing
  that disagreed was a test grading an outcome nothing produced.

  `rasterise` bars it now, and **where** is the reusable half. Applied to the
  grid `rasterise` returns at the top of `main`, the ban left the route
  byte-identical -- 335 / 309 / 143 um and 207 vias, the same figures to the
  micrometre -- because every net rebuilds its own maps by calling
  `rasterise` again with its own MiM waiver. A keep-out that changes no path
  is a keep-out that was not consulted, which is this file's rule about
  confirming a mechanism against the mechanism that is running.

  Grown by 0.245 um and not `WIRE / 2`: a via pad comes out 0.490 um across.
  Only met4, because only met4 is painted -- `stripe_lanes` carries the DAC's
  crossings underneath on met3 and below and that stays open.

  What is still open is the rest of the stripe finding above: whether the
  analog half wants its own pair, and how the digital macro's straps join
  these two.

---

## Design for test (non-negotiable)

Lives entirely in the digital half, costs near-zero area:

1. Raw DAC mode — drive cap array bottom plates from a register, bypass the FSM.
   Characterizes the array independently of the comparator. Highest value item.
2. Comparator output exposed on `uo_out`.
3. SAR state / bit index exposed.
4. Internal forced-input mode — short Vin to Vref and to GND on-chip.
5. Programmable conversion clock.
6. Single-shot and continuous modes with a ready flag.

**These are characterization DFT, and the initials are shared with a
discipline this chip has none of.** Everything above exists so a person on a
bench can measure INL, DNL and comparator offset on a part that already
works, and so firmware can calibrate offset in the field. *Manufacturing*
DFT -- scan, ATPG, compression, MBIST -- exists to prove a fabricated die
carries no fabrication defect, in milliseconds, on a tester, over a volume
where test time is a cost. There is no scan chain, no fault model and no
memory to BIST anywhere in this tree, and at Tiny Tapeout volumes none of it
pays for itself. `docs/dft.md` lists what could be added anyway and what each
one would teach, with the pin and area budget counted; the two cheapest cost
the die nothing, and one of them is already half-measured in the off-switch
leakage finding.

---

## Repo conventions

- Xschem `.sch`/`.sym` and Magic `.mag` are text — diff and merge normally,
  and a sheet can therefore be generated and checked rather than only drawn.
  Two things about writing one cost real time once. **The two FET symbols are
  drawn opposite ways round**: `pfet_01v8.sym` keeps its drain where
  `nfet_01v8.sym` keeps its source, so pin offsets taken from one flavour swap
  the other's drain and source -- a circuit that is wrong and draws right, and
  invisible without netlisting it back. Read each symbol's own `B` records.
  **And the editor suppresses `m=1`** while emitting `m=3`, so an instance
  that does not state its multiplier netlists without one; that multiplier is
  what the parallel fingers of a device too wide for the models are made of,
  the same quantity whose absence once read as a reference switch five hundred
  times too small.
  **An instance's name is written through verbatim**, and a SPICE subcircuit
  call is spelled with a leading X -- which is why the editor's own default
  instance name is `x1`. A block named `cmp` on a sheet netlists to a line
  beginning `cmp`, which is not a call and not an element any simulator
  knows, and the sheet looks right.
  **An instance may carry a `format` of its own, and it overrides its
  symbol's**, measured by netlisting one of each side by side. That is the
  way out when a PDK symbol's format is wrong -- the MiM's emits `MF=`, a
  parameter its own model does not read -- and it is better than a corrected
  copy of the symbol kept here, which would quietly stop matching the PDK.
  The cost is that the format is now something a hand edit can delete, which
  the netlist comparison catches on the next run.
  **A name drawn on a stub can land on the neighbour's pin.** The generator's
  sheet first drew each gate's input name on a short wire out to its gate
  pin, which is what a person draws; between the parallel legs of a NOR that
  stub reached one leg-pitch left, onto the neighbour's body tie, and the two
  nets merged. It netlisted a NOR whose second input was the ground rail --
  a gate that can never go high, so the phase it guards was free to move
  whatever the line it waits on was doing, which is the one property that
  circuit exists to have. The page looked right; `xschem -b -n -q` said only
  that *something* floated. Names now sit on their pins. The general form is
  asserted instead of the instance: in that block nothing is tied off, so a
  gate on a rail is always a mistake (`test_no_gate_is_held_at_a_rail`).
  **A PDK capacitor's `c0` is its upper plate** -- the straight plate on the
  symbol, against the curved one, and the plate magic extracts first (`device
  csubcircuit sky130_fd_pr__cap_mim_m3_1 *mimcap *m3`). So the array's
  floating top plate belongs on `c0`, which is DD-13's shielding the way
  round LVS will see it, and a sheet with the two swapped draws identically.
  **And the editor runs a check of its own**: `xschem -b -n -q` exits 10 when
  it finds something and 0 otherwise. One of those things is a net with
  nothing driving it, measured by giving such a net a driver and watching the
  same sheet go to zero -- but not the only one, and reading it as only that
  misled this project once. A second is **two symbols placed on one point**:
  two `vss` labels left on one body tie took the generator's sheet from 0 to
  10 with every device line identical, which is a drawing that is correct and
  a status that is useless. It is a flag and not a count, so it never says
  which thing -- the netlist is still written and still correct. Worth
  knowing because an unfinished sheet has the condition by construction, so
  the status cannot be a gate until the block is whole; `sim/tests/
  test_top_sheet.py` asserts which nets float instead, from the netlist,
  which is a check that tightens by itself as blocks are drawn.
- GDS is binary — gitignored and regenerated. LFS only for final submission.
- `.gitignore` must cover `runs/`, `*.raw`, ngspice output dirs. Otherwise the
  first commit is a gigabyte of waveforms.
- Treat `.sym` like a C header: freeze the interface early, parallelize after.

## Tinytapeout Analog Requirements
https://tinytapeout.com/specs/analog/
analog R2R DAC: https://youtu.be/DQAA4MrG8pM?si=YeRKnLGhNBUwcbCK: https://github.com/mattvenn/tt06-analog-r2r-dac (github for it)

## Tinytapeout GPIO Pins
https://tinytapeout.com/specs/gpio/