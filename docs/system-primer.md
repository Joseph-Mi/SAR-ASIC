# The system, end to end

A map of everything in this repository, written to be read before the deep
documents rather than instead of them. Each section says what the thing is,
why it is that way, and which file or document is its authority. Nothing here
is the source of any number: where a quantity matters, this page names the
file that declares it.

Read `.claude/CLAUDE.md` first if you read only one thing. It is the decision
record, and this page is its table of contents.

---

## 1. What the chip is

A successive-approximation analogue-to-digital converter on a Tiny Tapeout
analogue tile, in the sky130 process. A binary-weighted capacitor array is
both the sample-and-hold and the internal DAC; a StrongARM latch makes each
bit decision; a Verilog state machine runs the binary search and hands the
result out on the digital pins.

Both halves share one tile, and **we own the merged GDS** — Tiny Tapeout
hardens nothing on our behalf for an analogue submission. That single fact
drives most of the physical plan.

```
hdl/      --LibreLane-->  macro.gds + macro.lef  --+
                                                    +--> tile GDS --> DRC/LVS --> submit
xschem/   --Magic-->      analogue GDS           --+
```

The resolution is declared once, in `reference/interface.py`, and deliberately
restated nowhere — a test fails if any document writes it in prose. Treat that
as the house style: a number lives in one file and everything else refers to it.

---

## 2. The physics, in one idea

A charge-redistribution SAR has no subtractor and no amplifier. It has one
array of capacitors and one comparator, and it works by **conservation of
charge on an isolated node**.

1. **Sample.** Bottom plates to the input, top plate to a reference level.
   The array now holds charge proportional to the input.
2. **Hold.** The top plate's switch opens. That node is now isolated: whatever
   charge it has, it keeps.
3. **Trial.** Drive some bottom plates to the reference and the rest to
   ground. Because the top node is isolated, its voltage moves by exactly the
   weighted fraction of bottom plates you moved. The comparator reports
   whether that lands above or below the sampling reference.
4. **Repeat**, halving the step each time, most significant branch first.

The whole converter is that loop. The array is a passive divider whose ratios
are set by *area*, which is why matching, placement and drawing rules decide
the accuracy rather than any active circuit.

Authority: **`docs/sar-primer.md`** walks one conversion by hand, at the level
of charge. Read it second.

### 2.1 Units, branches and trunks -- and why the wiring is a circuit element

Three words get used loosely and mean different things, and the open
linearity finding is entirely about the third.

A **unit** is one MiM capacitor, 2.0 um square, 9.245 fF. There are 1024 of
them and they are all identical. That is not a style choice: matching between
capacitors goes as the square root of area and only *identical* shapes match
predictably, so a converter that needs a 512:1 ratio builds it from 512 copies
of one thing rather than from one big plate and one small one. There is no
"single plate" alternative; a 512x bigger plate would not match its 1x
neighbour to anything like the required accuracy, because the two would differ
in edge effects, etch and surroundings. **The distributed array is correct and
is not in question.**

A **branch** is the set of units belonging to one bit. Branch 9 is 512 units
wired in parallel, branch 8 is 256, down to branch 0's single unit. Every
unit's upper plate goes to the shared top plate; a branch is defined by which
units share a *lower* plate node.

A **trunk** is the metal wire that collects one branch's lower plates into
that single node and carries it to that branch's switch.

![The branch weight model](img/trunk-model.png)

*Left: the physical picture. Right: the measured trunk parasitic per unit,
from `studies/output/trunk_baseline.txt`. Flat is what keeps the array binary.*


The trunk is drawn as a line, and a line on silicon is a capacitor. It runs
*past* the top plate for its whole length, so every micrometre of trunk adds
capacitance between that branch and the top plate -- **in parallel with the
branch's own units, and therefore part of its weight.** The array's accuracy
depends on branch 9 being exactly 512 times branch 0, and the trunks are a
second, uncontrolled contribution to both sides of that ratio.

### 2.2 What monotonic means, and what we measured

An ideal converter's thresholds march upward: raise the input and the code
never falls. Monotonicity is weaker than accuracy -- a converter can be
several LSB *wrong* everywhere and still be monotonic, and that is usually
tolerable, because a constant error is calibrated out. Non-monotonic is a
different kind of broken: the transfer curve doubles back.

![DNL and the mid-scale transition](img/trunk-linearity.png)

*Not a sketch: each code's DAC level is the measured weights through the
charge-balance law, so the fold is arithmetic on the extraction. Left, DNL
over all 1024 codes; the dashed line at -1 LSB is where a code becomes
unreachable. Right, the mid-scale transition, where the interleaved curve
steps down.*


Measured on the extracted layout: at the mid-scale transition the step is
**-9.51 fF, or -0.987 LSB, giving DNL = -1.987 LSB** -- and mid-scale is not
alone. Over all 1024 codes the interleaved array folds at **five** of them
(128, 384, 512, 640, 896), with INL running -1.09 to +1.11 LSB. Grouped folds
at none: DNL -0.204 to +0.129, INL -0.24 to +0.25. The sign is the whole
finding. Turning the MSB on and all nine lower branches off is supposed to
*add* one LSB of weight; here it subtracts one. Codes around mid-scale
overlap, so the converter can report a lower code for a higher input, and no
calibration repairs it, because calibration shifts and scales a curve and
cannot un-fold one.

Why: per unit, the trunk parasitic runs **0.3757 fF on branch 9 and 0.8568 on
branch 0**. A one-unit branch still needs its own trunk, so its wiring per
unit is the worst in the array. The nine lower branches therefore carry
211.38 fF of trunk capacitance between them against the MSB's 192.37, while
holding one unit *less* capacitance -- and they outweigh it.

### 2.3 Why spreading out and shielding do not address this

Both are real and both are intact; neither is aimed at this.

**Interleaving** (DD-17) spreads each branch across the die so that a smooth
process gradient -- one end of the array slightly thicker than the other --
averages out. It does that, and the measurement does not dispute it. But
spreading a branch out is exactly what makes its trunk long, so the property
that defeats the gradient is the property that grows the parasitic. Measured
against grouped placement through the same extractor: grouped reads **+0.060
LSB** where interleaved reads -1.987.

**Shielding** (DD-13) puts the top plate on the MiM's upper plate with met3
beneath it, guard rings around the block, and nothing routed over the array.
That defends the top plate against *outside* aggressors -- the digital half,
the clock, the supplies. It cannot help here, for a reason worth stating
plainly: **this coupling is between the array's own two terminals.** The
offending capacitance is top plate to bottom plates, which are the signal
nodes themselves. A shield works by intercepting field lines between a victim
and a third party; there is no third party. You cannot shield a net from the
net it is supposed to be measuring.

### 2.4 Where the capacitance comes from, and why 4% is fatal

The parasitic is small. The plates hold **9466.88 fF** and the routing adds
**403.50 fF** -- **4.3%**, a ratio of 23 to 1 -- and the intuition that says
a far-away wire couples weakly is right: met1 sits four layers below the top
plate, against the MiM's own thin dielectric. It only reaches 4.3% because
there is more drawn metal than there is plate (7780 um2 of met1 against
4828 um2 of capm).

What makes 4.3% fatal is the resolution. **One LSB is 1/1024 of full scale,
0.098%.** So the routing term is worth about **44 LSB** of capacitance, and
it needs to be only ~2.3% out of proportion to spend a whole one. Measured,
it is **2.3x out of proportion** between the MSB and LSB branches. At eight
bits the same layout would cost a quarter of an LSB and nobody would notice.

**Which metal, measured.** Drawn area by layer, interleaved against grouped:

```
                        interleaved   grouped    ratio
  met1 (row tracks)        7780.5      2310.5     3.37x
  met2 (branch trunks)     1250.3      1053.1     1.19x
  met3 / MiM bottom        6463.9      6463.9     1.00
  capm (top plate)         4828.0      4828.0     1.00
  met4 (top-plate bus)     2298.0      2298.0     1.00
```

Three of five layers are identical, so neither the capacitors nor the
top-plate bus is where the placements differ. **met1 is**, by 3.37x -- the
row tracks gathering a branch's units along a row, which a scattered branch
must traverse whole.

And that rules out the fix that first suggests itself. A shield needs a
grounded conductor *between* victim and aggressor; between met1 and the top
plate sit met2 and met3, both carrying branch signals, and `docs/floorplan.md`
forbids met5. **There is no spare layer.** The fix has to be less wire or
equal wire.

### 2.5 The answer: scatter in blocks, and there is an optimum

Interleaving is not a yes or no. Units can be scattered in **blocks of `B`**,
bit-reversing the block indices and keeping each block contiguous -- so a
branch with no more units than a block lands contiguous, and those are
exactly the branches whose wire per unit is worst. `B = 1` is today's full
interleave; `B = 1024` is grouped.

Two failures pull against each other, and the only honest figure of merit
charges both to one budget:

$$s^{*} \;=\; \frac{\text{budget} - |\mathrm{DNL}_{\text{routing}}|}
{\text{gradient coefficient}}$$

the widest end-to-end gradient the array survives. The numerator is measured
from an extraction of that exact placement; the denominator is exact
arithmetic (`mismatch.gradient_dnl_msb`).

![Block-interleave sweep](img/block-sweep.png)

Every row extracted, `studies/output/block_baseline.txt`, `make blocks`:

```
   block   dnl_lsb  folded  grad_per_s   s*(1.0 LSB)  s*(0.5 LSB)   load_fF
       1    -1.987       5       0.999        broken       broken     3298.1
       2    -1.595       1       1.497        broken       broken     2880.8
       4    -1.114       1       2.494        broken       broken     2466.7
       8    -0.633       0       4.488         8.18%       broken     2082.0
      16    -0.268       0       8.477         8.64%        2.74%     1722.0   <- best
      32    -0.173       0      16.453         5.03%        1.99%     1398.4
      64    -0.204       0      32.406         2.46%        0.91%     1230.1
     128    -0.204       0      64.312         1.24%        0.46%     1056.7
     256    -0.204       0     128.125         0.62%        0.23%      975.4
    1024    -0.204       0     255.749         0.31%        0.12%      921.3
```

**`B = 16` is the optimum on both budgets**, and it is better than today's
array on every measured axis but one:

```
                            now, B=1    proposed, B=16     grouped
  footprint um2                25673             25673       25673
  met1 um2                    7780.5            4254.3      2310.5
  bottom-plate load fF        3298.1            1722.0       921.3
  routing DNL LSB             -1.987            -0.268      -0.204
  folded codes                     5                 0           0
  gradient suppression          256x             30.2x          1x
  gradient survived            broken             8.64%       0.31%
```

The footprint is **identical at every `B`** -- 274.17 x 93.64 um, 71 columns
by 17 rows -- so this costs no die area at all; the metal differences are
routing inside channels that already exist. The load the DAC drivers must
charge *halves*, which is a settling gain rather than a cost. And 30x
gradient suppression is ample: it survives 8.64% where grouped survives 0.31%
and today's array survives nothing.

**Hypothesis against measurement, because three of four predictions were
wrong.** Before the sweep ran, the written hypothesis was that DNL would
improve monotonically with `B` and that the useful point would be the
smallest `B` that was safe. Measured:

* **Monotonic: no.** DNL bottoms at `B = 32` (-0.173), *better than grouped*
  (-0.204), then flattens. Mild scattering beats no scattering, which no
  part of the reasoning predicted.
* **Smallest safe `B`: no.** `B = 8` is safe against losing a code and the
  optimum is `B = 16`, because `s*` is a ratio and the numerator is still
  moving fast at `B = 8`.
* **A floor exists and is irreducible.** From `B = 64` out to grouped, DNL
  sits at exactly -0.204 -- that is the one- and two-unit branches, which
  need a whole trunk apiece however they are placed, and no placement
  removes it.
* **Right:** branches fitting inside a block do become contiguous, and the
  per-unit wire of the small branches is what drives the whole effect.

**The arithmetic was asked to fail, and it did not.** The DNL figures above
are the charge-balance law applied to `C_k = 2^k u + p_k`, which is not a
simulation, so both placements were run through the real closed loop -- the
controller in ngspice, the designed block, the extracted weights -- and the
emitted codes compared with what the model's own binary search predicts over
the same inputs:

```
  nominal input   predicted   measured      (B = 1, today's placement)
    510.0-510.4      508        508
    510.6-511.4      509        509
    511.6-512.4      512        512      <- jumps 509 -> 512
    512.6-513.0      513        512      <- one threshold, ~0.4 LSB later

  B = 16:  predicted {509, 510, 511, 512} == measured {509, 510, 511, 512}
```

So the converter really does skip 510 and 511, and really does not at
`B = 16`. The one edge disagreement is a threshold sitting about 0.4 LSB
later in the circuit than in the arithmetic, which is what a model with no
comparator, no settling and no switch charge should be expected to miss; it
moves no code.

**Two things the confirmation got wrong before it got it right**, both the
instrument rather than the circuit, and both the recurring shape. The first
run asserted that code **512** would be unreachable. The arithmetic never
said that: with `level(512) < level(511)` it is 511 whose interval goes
negative, and at `|DNL|` near two it takes a neighbour with it -- so the test
named a code the prediction does not mention and duly reported DISAGREE on a
claim neither side had made. A verdict has to be derived from the prediction,
not written alongside it.

And the batching lost readings silently. `loop.convert` returns one code per
input and its first is the conversion after reset, which this repository has
measured to be wrong by three codes; `locate` feeds it a sacrificial input
and the first version of this did not, so each batch dropped a real reading
off the front and shifted the rest onto the wrong inputs. `BATCH` is also not
a multiple of the settle count, so a group straddled a boundary -- and the
reading kept is the last of a group *because its predecessor must be the
same input*, which is the whole mechanism that makes the inter-conversion
kick zero. It survived only because a `reshape` happened not to divide. The
counts are asserted now.

### 2.6 What was redesigned, and what was not

**Does not:** the unit capacitor and its size (DD-16), the number of units,
the use of a distributed array at all, the shielding scheme (DD-13), the
comparator, the switches, the controller, and every result measured through
the schematic -- none of which this touches.

**Did:** the placement, and only the placement. `array_place` now draws
`mismatch.block_interleaved(N_BITS)` with `PLACEMENT_BLOCK = 16` instead of
the full interleave. It is a one-line change to the generator, because the
array was always scripted rather than hand-drawn -- which is the single
reason this defect cost hours rather than weeks.

**Re-verified after the change**, all from the regenerated GDS: five DRC
decks clean (Magic plus KLayout's feol, beol, pincheck and zeroarea, 0
items each), LVS matching uniquely at 12 devices / 13 nets with no property
errors, and the extraction reading

```
  DNL   min -0.268  max +0.227 LSB      INL  min -0.315  max +0.328 LSB
  folded codes: 0                       C_total 9853.57 fF
```

against the half-LSB budget, with the footprint unchanged at 71 columns by
17 rows. Section 2.5 measured three candidates and the answer was the
third:

1. **Equalise the trunks** with dummy metal. Would work, and costs total
   capacitance -- every branch pays the worst branch's wire -- so it is a
   settling cost for a linearity gain. Not measured; worth keeping if
   block interleaving ever proves insufficient.
2. **Group the array.** Monotonic, and gives back the gradient immunity
   entirely: it survives 0.31%.
3. **Scatter in blocks** -- measured, and `B = 16` is better than either
   extreme on both budgets while costing no area. **This is the
   recommendation.**

**And the gradient itself cannot be measured in advance.** The PDK ships no
spatial model whatever: zero files in `libs.tech/` mention a gradient, a
systematic or an across-chip term, and the only MiM mismatch parameter is
`sw_mm_cmim = 4.700e-03` through an `AGAUSS` draw that is independent per
instance and takes no position argument. A simulation literally cannot
express "one end of the array is thicker". That is why `s*` is the figure of
merit: the gradient is unknowable, so the right thing to maximise is how much
of it the array could survive.

Authority: **`docs/array-layout.md`**, section "What the extraction reads".

---

## 3. The decisions, grouped

Eighteen numbered decisions in `.claude/CLAUDE.md`. They are not in a useful
reading order there, so here they are by theme.

**What the converter is**
- **DD-12** — single-ended, conventional binary switching. Differential was
  weighed and rejected on schedule and risk, not area.
- **DD-08** — the top plate is referenced to the common mode, not ground. Both
  choices convert identically; they differ in where the node *travels*.
  Referenced to ground it would go below the rail, forward-bias switch
  junctions and leak the held charge.
- **DD-14** — the result is read in parallel on the dedicated outputs, most
  significant bits first. Configuration goes over SPI; the result never does.

**The array**
- **DD-16** — the unit capacitor's size, *held* rather than chosen. The most
  instructive decision in the repository: it documents that almost no axis
  discriminates, and says so instead of inventing a reason.
- **DD-17** — interleaved, not grouped. Forced by a linear process gradient,
  which grouping amplifies by about a quarter of the array.

**The switches and their timing**
- **DD-11** — bottom-plate sampling, with the phases made inside the analogue
  block by a self-timed generator. The top switch must let go before the input
  switches, and the generator guarantees the order by *watching* each line
  rather than by a delay chain.
- **DD-18** — each branch's DAC switches get their own driver, as deep as that
  branch's own load. The widths span a factor of 512 across one bus; the taper
  lives behind the boundary so the digital half sees one uniform load.

**The pins and the board**
- **DD-03**, **DD-10** — the reference and the common mode each get their own
  analogue pin, driven and decoupled off-chip. Three of the six usable
  analogue pins are spent: input, reference, common mode.
- **DD-13** — the single-ended top plate is protected by layout, supplies and
  timing: shielding, guard rings, nothing routed over the array, matched
  comparator inputs, one clock domain.

**What is being built, and for whom**
- **DD-15** — the part is specified at room temperature. Two comparator
  corners fail outside the bench range and neither is inside it; the corners
  are still run, and read as margin rather than as pass or fail.

**Process and environment**
- **DD-01** — the RTL is pure Verilog-2005, one dialect, no SystemVerilog.
- **DD-02**, **DD-05**, **DD-06**, **DD-07** — the container tag is pinned,
  no EDA tool is installed on the host, Docker runs natively inside WSL, and
  everything lives on ext4.
- **DD-09** — the circuit-simulation harness is design code and lives in
  `sim/`, not in the sandbox.

---

## 4. The analogue half, block by block

Six blocks. The tile sheet is `xschem/sar_analog.sch`, and its own test
(`sim/tests/test_top_sheet.py`) names which nets still float, so the sheet is
a live inventory of what is not drawn yet.

| Block | Circuit | Sheet | Layout |
|---|---|---|---|
| Capacitor array | `sim/cap_array.py`, `reference/plates.py` | `cap_array.sch` | `layout/array_*.py` |
| Comparator | `sim/strongarm.py` | `strongarm.sch` | — |
| Phase generator | `sim/analog.py` | `phase_gen.sch` | — |
| Top switch | `sim/top_switch.py` | `top_switch.sch` | — |
| Input switches | `sim/input_switches.py` | `input_switches.sch` | — |
| DAC switches + drivers | `sim/dac_switches.py` | `dac_switches.sch` | — |

**The array.** Branches of binary-weighted units, interleaved so each
branch's centroid-times-unit-count cancels against its pair. Its schematic
carries one element per branch, each with the units in it as a multiplier —
a schematic's job is the ratio; which pieces build the array and where each
sits is the generator's. Authority: `docs/array-layout.md`,
`docs/array-dummies.md`.

**The comparator.** A StrongARM latch: a clocked differential pair whose
drains are capacitors, followed by a cross-coupled pair that regenerates the
difference. Input pair and tail are PMOS and the nodes precharge low, because
the top plate travels from ground up to the reference and an NMOS-input latch
cannot resolve near ground. The distinctive decision is that **the tail is a
mirror, not a switch**, referenced to the converter's own reference pin — so
that process mobility cancels out of the noise figure of merit. Authority:
`docs/comparator.md`.

**The phase generator.** Three NOR gates, two cross-coupled, plus
*off-detectors*: skewed inverters that switch near the transistor threshold,
watching the line each set of switches actually hangs on. A phase cannot move
until the previous switch is really off, however slow its wire, load or
corner. The first version read the lines at a mid-supply threshold and failed
a slowed-line test — the off-detectors are what made the order hold by
construction. The analogy in the record: a relay baton, not a stopwatch.

---

## 5. The digital half, block by block

Pure Verilog-2005 in `hdl/rtl/`, with a Python reference model for every
module in `reference/`. The pattern throughout: **the Python declares the
contract and the Verilog answers to it**, with a test that fails when the two
disagree.

| Verilog | Reference | Job |
|---|---|---|
| `tt_um_josephmi_sar_adc.v` | `reference/pins.py` | the platform-mandated top; pin map and output enables |
| `sar_top.v` | `reference/interface.py` | wires the halves together |
| `sar_fsm.v` | `reference/protocol.py` | the binary search; a bit trial is two cycles |
| `sar_spi.v` | `reference/spi.py` | configuration; asynchronous and oversampled |
| `sar_regfile.v` | `reference/registers.py`, `regmap.py` | the configuration registers |
| `sar_readout.v` | `reference/readout.py` | the result register and its flag |
| `sar_start.v` | `reference/start.py` | conversion requests, which outlive the edge that made them |
| `sar_tick.v` | `reference/tick.py` | the clock *enable*, not a divided clock |
| `sync2.v` | — | two-flop synchroniser for every asynchronous input |
| `sar_analog.v` | `reference/comparator.py` | the analogue block's digital stub |

Two things to notice:

**A bit trial is two cycles.** The comparator precharges while the array
settles, and evaluates on the strobe. A strobe held across trials would decide
once and repeat itself.

**The divider is a clock-enable tick, not a divided clock.** One clock domain
means clock tree synthesis builds one balanced tree instead of two unbalanced
ones, and there are no crossings between them to time.

---

## 6. The boundary

Frozen at M2 and declared once, in `reference/interface.py`.

Digital to analogue: the bottom-plate select bus, `sample`, `cmp_clk` (the
latch strobe), and `force_en`/`force_hi` for the forced-input test mode — an
enable and a level rather than one control per rail, so that no encoding can
short the reference to ground.

Analogue to digital: `cmp_out` and `cmp_out_n`. Their being equal is a free
metastability flag.

**The order of the terminals is part of the freeze**, and was not at first.
A SPICE subcircuit instance wires by *position*, and a symbol's port order is
the order of its pin records — which a person drawing one assigns by where the
pins looked best. An instance of the tile symbol once tied the strobe to the
sampling phase and a supply to an output, and nothing failed, because the test
compared the pins as a *set*. Where a pin sits on the symbol is a drawing
choice; the order is electrical.

---

## 7. How anything here is known

This is the part worth learning most, because it generalises past this chip.

### The fidelity ladder

Three ways to get a number, in `.claude/MATH.md`:

1. **Analytic** — a formula plus a process parameter. Says whether to worry.
2. **Schematic** — simulate the devices. Carries every junction the models do.
3. **Extracted** — pull the parasitics out of drawn layout and re-simulate.

Level 2 against level 3 is *routing*. Everything measured so far is level 2;
level 3 arrives with the layout.

### A measurement has to be able to fail

The recurring defect in this project has never been a wrong circuit. It is a
measurement that *cannot report failure*, and then reports a pass. Ten so far,
catalogued in `.claude/CLAUDE.md`, and every withdrawn conclusion traces to
one. What they share is that the quantity reported was a property of the
*instrument* rather than of the circuit.

The rules that came out of them, each paid for:

- **A bounded search refuses an answer at its bound.** A search that never
  brackets the answer converges on whichever end it was walking toward and
  returns a column of identical numbers — which reads as a beautifully
  consistent measurement and is the shape of the window.
- **A bench asserts that its own inputs can disagree with it**, before
  spending the simulation.
- **A margin finer than the thing it grades reports the grading.** One
  acceptance allowed itself two hundredths of a unit of error while measuring
  five hundredths.
- **When a result is suspiciously clean, vary the instrument and show the
  answer does not follow it.** The leakage study's solver-floor sweep is this
  rule: the first run was reading the simulator's own conductance floor, and
  lowering it three decades moved the answer by a factor of three hundred and
  then stopped.
- **A committed artifact states the setting it was taken at**, not the name of
  the rule that chose it.
- **A control is what makes a small number a measurement.** Keep it committed
  beside the result and labelled as a control — the temptation is to delete it
  because it is not a figure for the chip, which is exactly backwards.
- **Measure the quantity, not a correlate of it.**

### What is committed as evidence

| File | What it records |
|---|---|
| `sim/threshold_baseline.txt` | every threshold bisected, per corner, with each run's own clock as a column |
| `sim/corner_baseline.txt` | the corner acceptance |
| `sim/offset_baseline.txt`, `offset_draws.txt` | the comparator's offset spread, per part |
| `sim/leakage_baseline.txt` | the off-switch leak, with the solver-floor control |
| `studies/output/yield_baseline.txt` | resolution and unit size against yield |
| `studies/output/placement_baseline.txt` | grouped against interleaved, over a signed gradient sweep |
| `studies/output/noise_baseline.txt` | the noise budget |
| `studies/output/unit_baseline.txt` | the unit-size sweep, axis by axis |

These are the chip's actual claims. Prose that disagrees with them is wrong.

### Verification layers

`make verify` runs the lot; the individual gates are `verify-rules` (the
process's own drawing rules, read back out of the decks), `verify-schematic`
(each sheet netlisted back and compared element by element), `verify-analog`,
`verify-unit`, `verify-integration`, `verify-system`, `verify-formal`
(SymbiYosys proofs, mutation-checked against four known defects), and
`verify-layout`.

`make coverage` answers the question a passing suite cannot: how much of the
design the suite reached. It found a hole the first time it ran.

---

## 8. The physical flow

What each artifact is, and what it is for:

| File | Carries | Read by |
|---|---|---|
| `.v` | behaviour | simulation, synthesis |
| `.sch` / `.sym` | the intended circuit, and its interface | people, and netlisters |
| `.spice` / `.cir` | the circuit as a netlist | ngspice, LVS |
| `.sdc` | timing constraints | synthesis, static timing |
| `.lib` | timing and power, per cell per corner | synthesis, static timing |
| `.lef` | the abstract: outline, pin shapes, blockages | placement, routing |
| `.def` | placed and routed positions | the tools, and the tile template |
| `.spef` | extracted per-net resistance and capacitance | signoff timing |
| `.gds` | every polygon | manufacturing, DRC, LVS |

The digital half goes through **LibreLane**, which orchestrates yosys
(synthesis), OpenROAD (floorplan, power, placement, clock tree, routing),
OpenSTA (timing) and Magic/KLayout/netgen (signoff). The analogue half is
drawn, extracted and checked by hand. The two meet as a GDS plus a LEF beside
hand-drawn geometry, merged into one tile.

**Where authority sits, and when it moves**, is `docs/authority.md`. An
artifact is authored, generated, or stale — there is no fourth kind, and a
generated artifact someone has edited is stale whatever it says. Authority
moves three times: at the comparator's topology freeze, at synthesis, and at
layout. Each move is an event with a date rather than a drift.

---

## 9. The toolchain, one line each

Everything runs inside the pinned `iic-osic-tools` container; nothing is
installed on the host.

| Tool | Job |
|---|---|
| Xschem | schematic capture. Text files, so a sheet can be generated and checked |
| ngspice | analogue simulation |
| Magic | layout, extraction |
| KLayout | layout viewing, a second DRC deck, conductor extraction |
| netgen | LVS — compares two netlists as graphs |
| gdspy / gdsfactory | scripted array generation |
| yosys | synthesis: elaborate, optimise, technology-map. Reports cells and flops, never timing |
| OpenROAD | floorplan, power, placement, clock tree, routing |
| OpenSTA | static timing: slack, worst negative slack, slew and capacitance checks |
| LibreLane | the orchestrator wrapping all of the above |
| Verilator | fast digital simulation, and coverage |
| SymbiYosys | formal proofs over every input |
| cocotb | Python testbenches driving the RTL |
| pyuvm | available, for benches that want agents and scoreboards |
| matplotlib via `figures/house.py` | every figure, one enforced style |

---

## 10. Where the project stands

Done: the container, the model, the frozen interface, the architecture
converging in ngspice through every realism step, the digital half with cocotb
and formal green, and the comparator sized.

In progress: the array's layout, which has just reached device LVS — the first
time that check has ever run here, and it found two defects nothing else in
the repository could have found.

Not started: five of the six analogue blocks' layouts, the tile merge, and a
reproducible hardening run for the digital half. One hardening run exists and
its numbers are recorded, but its configuration was never committed, which by
this project's own rule leaves them in the weakest form available: a paragraph.

---

## Appendix A — what to hand a fresh reader

In order. The first group alone is enough to hold an intelligent conversation
about the chip.

**1. The spine**
```
.claude/CLAUDE.md          the decision record. The single most valuable file
.claude/MATH.md            the fidelity ladder
docs/system-primer.md      this page
docs/sar-primer.md         one conversion by hand, at the level of charge
docs/model.md              the mathematics, from one equation outward
docs/topology.md           why single-ended, and how the node is protected
docs/comparator.md         what the latch is and what its noise costs
docs/authority.md          which artifact is authoritative, and when that moves
docs/architecture.md       how the repository is layered
README.md  STYLE.md
```

**2. The contract** — what the chip promises, declared once each
```
reference/interface.py  pins.py  protocol.py  plates.py
reference/registers.py  regmap.py  readout.py  spi.py  timing.py
hdl/rtl/*.v  hdl/rtl/sar_regs.vh
```

**3. The laws** — closed-form physics, independent of any simulator
```
model/settling.py  mismatch.py  injection.py  common_mode.py
model/latch.py  noise.py  junction.py  sampling.py  metrics.py
tech/sky130.py  tech/tinytapeout.py  tech/template.py
```

**4. The evidence** — the committed measurements. Hand these over whenever a
number is in question
```
sim/threshold_baseline.txt  corner_baseline.txt
sim/offset_baseline.txt  leakage_baseline.txt
studies/output/yield_baseline.txt  placement_baseline.txt
studies/output/noise_baseline.txt  unit_baseline.txt
```

**5. The circuits**
```
sim/analog.py  strongarm.py  cap_array.py  phase_gen.py  top_switch.py
input_switches.py
dac_switches.py
sim/bench.py  devices.py  sweep.py  loop.py  measure.py
xschem/*.sch  xschem/*.sym
```

**6. The physical half**
```
layout/array_place.py  array_gds.py  array_bottom.py  array_check.py
docs/floorplan.md  array-layout.md  array-dummies.md  dft.md
```

A good default: groups 1 and 2 as project knowledge, and the rest pasted in
when the conversation reaches them. Group 1 is small and carries the reasoning;
the rest is detail that reasoning points at.

---

## Appendix B — topics worth drawing

Learning these visually is how the fundamentals stop being vocabulary. The
ones this repository can already draw are marked with the command.

**The conversion itself**
- The top plate's voltage through one whole conversion, with the phases shaded
  and the comparator's decision marked at each trial. — `make diagrams`
- The same, as a binary search tree: which code each decision eliminates.
- The array as a charge divider: redraw it at each trial as the two
  capacitances either side of the isolated node.

**Where the accuracy goes**
- Differential and integral non-linearity against code, for one array draw, and
  then for a population. — `make study`, `make plots`
- Why the most significant transition is the worst case: every small branch
  off, one large branch on, no shared devices.
- Matching against area — the square-root law, and where the budget sits on it.
- A linear process gradient across the die, drawn as unit values, then the
  branch sums it produces, grouped against interleaved. — `make placement`
- The interleaving permutation itself: branch order against physical position,
  by bit reversal.

**Timing and settling**
- An exponential settling to within a fraction of a least-significant step, and
  how many time constants that is.
- The sampling loop as one resistance-capacitance network: input pin, array,
  top switch, common-mode pin, all in series.
- The phase handover: the four control lines against time, with the
  off-detector thresholds drawn as horizontal lines. — `make phases`
- A clock tree before and after synthesis: ideal arrival against real arrival,
  and skew as the spread.

**The comparator**
- The two phases: the integration nodes separating, then the cross-coupled
  pair taking over.
- Input-referred noise as a capacitance built out of transconductance and time.
- Offset as a histogram over a population, against the budget. — `make offset`
- Regeneration as exponential separation, and metastability as the case where
  it has not separated enough in the time available.

**The physical stack**
- One metal-insulator-metal unit in cross-section: plates, dielectric, the
  contacts to each.
- The array in plan view: units, the dummy ring, the row buses, the spine.
- The tile floorplan to scale: the die, the split between halves, the analogue
  strip, the power stripes crossing both.
- A standard cell five ways — the same cell as timing, abstract, geometry,
  behaviour and transistors. This single exercise teaches the file formats
  better than any reading.

**The flow**
- The artifacts as a graph: which file is produced from which, and which checks
  sit on the edges. `docs/authority.md` is this diagram in prose.
- The fidelity ladder as three rows of the same measurement, with the gap
  between the last two labelled *routing*.

**The systems view**
- Signal-to-noise against resolution, with each noise term drawn separately, so
  that where one term crosses another is visible. — `make noise`
- A converter's output spectrum: the fundamental, the quantisation floor, and
  what a distortion term looks like against it.
