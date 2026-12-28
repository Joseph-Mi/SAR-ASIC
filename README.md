# SAR-ASIC

A charge-redistribution successive-approximation ADC for a Tiny Tapeout analog
tile, in sky130. A binary-weighted capacitor array is both the sample-and-hold
and the internal DAC; a StrongARM latch makes each bit decision; a Verilog
state machine runs the binary search and hands the result out on the digital
pins. This repository is the whole of it -- the golden model, the RTL and its
verification, the circuit harness, the schematics, and the layout generators.

**The tile is submitted as finished GDS.** TinyTapeout hardens nothing on our
behalf for an analog submission, so the merged layout is ours to produce and to
prove:

```
hdl/      --LibreLane-->  macro.gds + macro.lef  --+
                                                    +--> tile GDS --> DRC/LVS --> submit
xschem/   --Magic-->      analog GDS             --+
```

Two things shape everything else. The converter is **single-ended**, so there
is one node -- the top plate, floating between the sample and the result --
that turns any coupled charge into a threshold shift, and it is protected by
layout, supplies and timing rather than by symmetry ([DD-13](.claude/CLAUDE.md),
[docs/topology.md](docs/topology.md)). And the array is a **passive divider
whose ratios are areas**, so accuracy is decided by matching, placement and
drawing rules, not by any active circuit.

The working rule for every number here is that **a measurement has to be able
to fail**. The measurements in this project that could not have each reported
a pass instead, and every conclusion the record has had to withdraw traces to
one of them. What they are and what each cost is the longest section of
[.claude/CLAUDE.md](.claude/CLAUDE.md) -- a table rather than a count, because
a count in prose is the kind of number this project keeps catching -- and it
is the part worth reading first.

## What it does, and how well

Four figures, each drawn from a committed artifact rather than from a run
nobody kept. `make readme-figures` redraws these and the ones the documents
show; `make readme-figures-check` fails when anything any of them was drawn
from has moved since, so a stale picture is reported rather than noticed.

### One conversion

![One conversion, cycle by cycle](docs/img/conversion.png)

The sequence the rest of the project is written against -- every testbench
compares waveforms to it, so this is what "correct" looks like. The top plate
is sampled to the common mode, then each trial moves it by a weighted fraction
of the reference and the comparator reports which side of Vcm it landed on. The
middle panel carries the contract from [DD-08](.claude/CLAUDE.md): leaving the
sample, the bottom plates go straight to the first trial word and never through
all-ground, which would drag the floating node below the rail and leak the
charge being held.

### What mismatch costs

![Transfer curve, DNL and INL](docs/img/linearity.png)

Drawn at the unit size the design actually keeps rather than at one that would
make the curve interesting -- and the answer is that it is not interesting,
which is the result. The worst step sits thirteen standard deviations from
where a code would go missing. A figure that had to exaggerate the mismatch to
show something would be drawing a different converter.

### Why the array is scattered, and why not all the way

![Placement against a gradient](docs/img/placement.png)

The evidence behind [DD-17](.claude/CLAUDE.md), over ten thousand arrays a
point. A process gradient is not random, so it does not average out and
Pelgrom says nothing about it; what decides how much of it reaches the worst
transition is which physical positions each branch owns. Grouped placement
scraps 62 % of parts at a gradient of -0.4 % across the array and **every**
part past -0.5 %. Interleaved holds flat across the whole sweep. The sign
matters and a one-sided sweep measures the gentle half: only the slope that
narrows the top branch closes a code.

This is one of two terms, and it is the one that could be computed before
anything was drawn. The other is the wire that collects each branch, which
has no capacitance until a layout exists -- and when the array was extracted,
the *full* interleave this figure argues for turned out to lose two codes,
because the smallest branch needs a whole trunk just as the largest one does.
The array is scattered in chunks of sixteen slots: far enough to divide the
gradient by thirty, not so far that every branch has to cross the die. The
measurement and the sweep behind the number are in
[`docs/system-primer.md`](docs/system-primer.md).

### What stops it going finer

![The three error terms against resolution](docs/img/limits.png)

Three error terms, each in the least-significant step it has to hide under.
Sampling noise never reaches a fifth of one, and the process's own matching
floor is still under one well past the resolution being built. The comparator
is the term that crosses: its volts are fixed, the step halves with every bit
added, so its cost doubles. The right panel is what trying anyway would cost --
four times the area and four times the settling for every two bits, at the
smallest unit sky130 will draw.

## Layout

Deliberately not listed here. Paths change, and a layout table is the first
thing to go stale without anyone noticing. The layers and which may import
which are declared in a test that `make lint` runs;
[docs/architecture.md](docs/architecture.md) explains them.

Coding rules live in [STYLE.md](STYLE.md). Read it before writing RTL.

Order of work is golden model -> tests -> RTL, and it is not optional.
STYLE.md's "Order of work" explains why.

## Setup

Everything runs in the **IIC-OSIC-TOOLS** container, pinned by dated tag in
`versions.env` — never `latest`. It ships the sky130A PDK plus Verilator,
cocotb, Yosys, xschem, ngspice, magic, KLayout, and netgen, so there is no venv
and no per-tool install.

On a machine that already has Docker, `make`, and git:

```bash
make designinit   # point the container's startup hook at pdk.env (once)
make doctor       # is this host ready? names what is missing if not
make container    # clone helpers at the pinned tag, then start the container
make shell        # bash inside it, at this design
```

`pdk.env` holds the sky130A selection and is the source of truth for it; the
image otherwise defaults to a different PDK. See
[docs/environment.md](docs/environment.md#pdk-selection).

`make container` clones `iic-osic-tools` beside this repo at the pinned tag if it
is missing, and verifies the tag if it is already there, so the helper scripts
and the image cannot drift apart unnoticed. Do not clone it by hand. That
checkout is read-only to us — make will refuse to move it and will print the
command instead.

From a bare machine, the one-time host bootstrap — WSL2, Docker Engine, `make` —
is in **[docs/environment.md](docs/environment.md)**. Those are the only steps
that are not a make target, because they need `sudo` and a restart.

Verilator has no native Windows build, so the container (or WSL2) is the only
place the suite actually runs. The Windows checkout is for editing and git.

The container already has the Python pins. `make image` builds the pinned tool
image plus `requirements.txt` and `make container` starts that, so the versions
in that file are installed rather than merely written down. `make check-tools`
fails if what is installed has drifted from it, and `make doctor` fails if the
running container was created from a different image.

Native tool versions are recorded in [docs/tool-versions.md](docs/tool-versions.md);
`make check-tools` enforces them.

How the Python models fit together, and the physics under them, is in
[docs/model.md](docs/model.md). How a SAR converts at the level of charge on a
capacitor, walked through by hand, is in [docs/sar-primer.md](docs/sar-primer.md).

How the tile is divided between the digital macro and the analog block, and the
`DIE_AREA` that follows from it, is in [docs/floorplan.md](docs/floorplan.md).
Why the converter is single-ended with conventional switching, what each analog
pin is for, and how the single-ended top plate is protected, is in
[docs/topology.md](docs/topology.md).

What the comparator is, why its tail is a mirror rather than the strobe
itself, and what its noise costs the converter, is in
[docs/comparator.md](docs/comparator.md).

Which description of a circuit is the authored one, which are produced from it,
and the three points where that moves, is in
[docs/authority.md](docs/authority.md).

What a licensed simulator would add to the digital half, why it gates nothing,
and the order to take it in, is in
[docs/verification-tools.md](docs/verification-tools.md).

The analog side of the workflow — reaching the noVNC desktop, xschem, ngspice,
and the disposable experiments under `sandbox/` — is in
[docs/sandbox.md](docs/sandbox.md). None of it is a make target.

## Running

`make` is the entry point. `make` alone prints the target list.

```bash
make container           # start the container; make shell to get into it
make model               # validate golden models -- do this first
make verify-unit         # cocotb unit tests
make show-loop           # run the closed loop and draw it -> build/show/
make verify              # model, then every verification level in order
make lint                # verilator + verible + yosys structural check + ruff + layers
make format              # rewrite Verilog and Python in canonical style
make format-check        # read-only; what CI runs
make clean
```

Flags: `WAVES=1 make verify-unit` dumps FST into `build/sim/<top>/`.

Hardening is ours. An analog tile is submitted as finished GDS, so TinyTapeout
synthesizes nothing on our behalf
([analog specs](https://tinytapeout.com/specs/analog/)): the digital macro is
hardened by LibreLane from the pinned container, and that run is what gets
fabricated. What is deterministic without placing anything -- inferred latches,
combinational loops, multiple drivers, undriven nets -- is a
`yosys check -assert` pass inside `make lint-rtl`.

Testbenches use cocotb's Python runner rather than cocotb Makefiles, so `make`
is not required. Each `test_*.py` holds both its `@cocotb.test()` coroutines and
a pytest entry point that builds the DUT.

`hdl/verification/unit/tb_smoke/` is a toolchain check, not part of the design —
delete it once real RTL has tests.

## Where it stands

Hand-maintained, and deliberately coarse: a per-block table with dates or
percentages in it is the first thing to go stale without anyone noticing.

| Block | Circuit | Schematic | Layout | DRC | LVS | PEX |
|---|---|---|---|---|---|---|
| Capacitor array | yes | yes | yes | yes | yes | yes |
| Comparator | yes | yes | yes | yes | yes | yes |
| Phase generator | yes | yes | yes | yes | yes | yes |
| Top switch | yes | yes | yes | yes | yes | yes |
| Input switches | yes | yes | yes | yes | yes | yes |
| DAC switches + drivers | yes | yes | yes | yes | yes | yes |

What each column has to mean, because a bare `yes` is where this table would
rot first. DRC is **all five decks** -- Magic plus KLayout's four -- because
they disagree about what is clean and this project has drawn geometry that
four of them passed. LVS is netgen matching uniquely with no property errors,
from a sheet the editor netlists rather than from the generator's own idea of
the circuit. PEX is a committed per-net and per-pair capacitance table under
`studies/`, written by one reader for every block so that two of them cannot
disagree about which block they describe.

The DAC switches were the last row to fill, and what filling it taught is
that a clean DRC is not evidence of connection. **An open is an absence, so
no deck reports one.** Routed, the block passed all five decks with `vdd`
drawn in three pieces and `vss` in two -- no guard ring of one row joined to
a ring of another -- and the only instrument that could see it was the
extraction's net count, which read three nets more than the sheet declares.
`scripts/dac-switch-lvs.sh` keeps both counts in its header, the before and
the after, because that pair is the only record of a defect every deck called
clean. The same block then produced the first finding here that no instrument
caught at all: dead metal on twenty-one risers, above the last via on each,
which no deck forbids, which LVS cannot see because it sits on a net that is
already connected, and which was what set the block's bounding box. It was
found by looking at the layout.

The sheet that integrates them, `xschem/sar_analog.sch`, keeps its own live
inventory: `test_nothing_floats_but_the_switches_that_are_not_drawn_yet` names
every net still reaching one thing, and a net leaves that list the moment a
block arrives to drive it. Its name is now behind the design: every switch
block is on the sheet, and what is left floating is the forced-input
multiplexer's node alone.

All six are extracted, so what they carry is level 3 of the fidelity ladder
in [.claude/MATH.md](.claude/MATH.md) -- the drawn interconnect, and not only
what the device models already know. That step is not a formality: the
array's first extraction came back with codes missing, which no
schematic-level run of it could have seen, and it is what sent the placement
above back for the chunked interleave. Nor is it done once. The array's
committed table described a layout that had since been redrawn, because the
staleness guard compares the extraction's timestamp against the layout's and
CI has neither file -- so a block can be regenerated and its parasitics left
behind with nothing to say so. Three controls, two blocks that re-extract
byte-identical among them, are what established that the difference was the
layout moving and not the reader.

What is still level 2 is the converter as a whole, because each block is
extracted on its own. The tile is now assembled, though -- `make tile-draft`
places every drawn block and the hardened macro on one die and writes a
picture of it -- and assembling it answered the question the arithmetic had
been circling.

**The analog half does not close at the declared split, and area alone says
so.** Six measured bounding boxes come to 100.9% of the strip. Area is a
lower bound no packing can beat, so this is not a packing problem to be
solved by reshaping: the drawn blocks need 157.1 um of strip height, which
leaves 68.6 um for the digital half against a declared 70.0.

That is worth separating from the band reasoning, which is stricter and
arrives at 66.5 um by charging guard-ring clearance between rows. A scheme
has to clear both, and the band figure binds; the area figure is here because
it needs no placement argument at all, so unlike an inferred band it cannot
be wrong about the packing. `tests/test_floorplan_budget.py` holds both, and
`tests/test_dac_floorplan.py` holds the notch beside the array that the band
reasoning turns on.

What makes this tractable rather than alarming is that the digital half
hardened at 80 um against a declared 130 and has compliant runs on disk at
61, 62, 63, 65 and 67 um. The reserve exists; what the assembly established
is that some of it now has to be spent, which was a judgement before and is
arithmetic now.

The supplies the tile runs on are sized but not yet drawn, and that is a
third thing the decks cannot check. TinyTapeout's analog template declares
supply names with no geometry under them, so the stripes are ours; the
specification states one number about them and it is a *drawing* rule, what
the process will etch rather than what a wire survives. The two laws that
decide the latter -- resistance into a drop budget, and the current per
micrometre of width that electromigration allows -- are in
[`model/pdn.py`](model/pdn.py), with the process figures read out of the
technology LEF rather than recalled, and the widths they give are in
[docs/floorplan.md](docs/floorplan.md). Electromigration is the one that
binds, and no DRC deck in the tree states a current rule at all, so a stripe
that melts is clean on all five. `model/tests/test_pdn.py` asserts each of
those three.

The digital half is complete and verified: cocotb benches, SymbiYosys proofs
mutation-checked against four known defects, and coverage. It hardens by
LibreLane into the committed 334.88 x 70 um with nothing on any of the six
signoff gates and positive setup and hold, and the run is reproducible now
rather than recounted -- `make harden` against a committed config, a committed
pin template and the project's own constraints, with
`hdl/openlane/height_baseline.txt` carrying every height that closes and the
row quantum that decides where the floor is. What that baseline is for is the
row it ends on: the honest output loads cost fifteen nanoseconds of setup
slack against the flow's blanket fallback, so most of the margin this half was
once credited with was margin the constraints invented.

## Design for test

Six modes, all in the digital half, at near-zero area. They exist so that a
person on a bench can measure linearity and comparator offset on a part that
already works, and so firmware can calibrate offset in the field:

1. **Raw DAC** -- drive the array's bottom plates from a register, bypass the
   state machine. Characterises the array independently of the comparator, and
   the highest-value item of the six.
2. Comparator output exposed on the dedicated pins.
3. The search's state and bit index exposed.
4. **Forced input** -- short the input to the reference and to ground on-chip,
   which is what makes the corner-dependent offset a field measurement rather
   than a factory one.
5. Programmable conversion clock.
6. Single-shot and continuous modes with a ready flag.

These are characterisation DFT. The initials are shared with manufacturing
DFT -- scan, ATPG, MBIST -- and this chip has none of that, for reasons and
with a cost table in [docs/dft.md](docs/dft.md).
