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
to fail**. Ten measurements in this project could not, and each one reported a
pass; every conclusion the record has had to withdraw traces to one of them.
What they are and what they cost is the longest section of
[.claude/CLAUDE.md](.claude/CLAUDE.md), and it is the part worth reading first.

## What it does, and how well

Four figures, each drawn from a committed artifact rather than from a run
nobody kept. `make readme-figures` redraws them; `make readme-figures-check`
fails when anything one was drawn from has moved since, so a stale picture is
reported rather than noticed.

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
| DAC switches + drivers | yes | yes | placed, not routed | yes | no | - |

What each column has to mean, because a bare `yes` is where this table would
rot first. DRC is **all five decks** -- Magic plus KLayout's four -- because
they disagree about what is clean and this project has drawn geometry that
four of them passed. LVS is netgen matching uniquely with no property errors,
from a sheet the editor netlists rather than from the generator's own idea of
the circuit. PEX is a committed per-net and per-pair capacitance table under
`studies/`, written by one reader for every block so that two of them cannot
disagree about which block they describe.

The DAC switches are the row to read carefully, and `placed, not routed` is
the whole of it: their devices sit where they belong and the five decks pass,
but no wire is drawn between them. A clean DRC on an unrouted block says only
that the geometry is drawable -- a short in this process is not a DRC error
at all, it is two polygons merging into one -- and there is nothing yet for
LVS to compare, so `scripts/dac-switch-lvs.sh` refuses the block rather than
passing it: the extraction has no ports, because a label without routing is
not a pin.

The sheet that integrates them, `xschem/sar_analog.sch`, keeps its own live
inventory: `test_nothing_floats_but_the_switches_that_are_not_drawn_yet` names
every net still reaching one thing, and a net leaves that list the moment a
block arrives to drive it. Its name is now behind the design: every switch
block is on the sheet, and what is left floating is the forced-input
multiplexer's node alone.

Five of the six blocks are extracted, so what they carry is level 3 of the
fidelity ladder in [.claude/MATH.md](.claude/MATH.md) -- the drawn
interconnect, and not only what the device models already know. That step is
not a formality: the array's first extraction came back with codes missing,
which no schematic-level run of it could have seen, and it is what sent the
placement above back for the chunked interleave. What is still level 2 is the
converter as a whole, because each block is extracted on its own and the tile
is not assembled.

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
