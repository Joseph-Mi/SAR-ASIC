# Design for test: what this chip has, and what it could learn

This is a list of routes, not a decision. Nothing here is a DD yet, and the
point of writing it down is that the choice between these is currently being
made by not thinking about it.

## Two different things are called DFT, and this chip only has one of them

What `.claude/CLAUDE.md` calls "Design for test (non-negotiable)" -- raw DAC
mode, the comparator output exposed, SAR state exposed, forced input, a
programmable clock, single-shot with a ready flag -- is **characterization
DFT**. Its job is to let a person on a bench measure INL, DNL and comparator
offset on a part that already works, and to let firmware calibrate offset in
the field. It is observability for *measurement*.

**Manufacturing DFT** is a different discipline with the same initials. Its
job is to prove a *fabricated die* carries no fabrication defect, in
milliseconds, on automated test equipment, across a volume large enough that
the test time per part is a line on the cost sheet. Scan chains, ATPG,
compression and MBIST all exist to serve that economics.

This project has none of the second kind. Grepping the tree finds no scan,
no ATPG, no MBIST, no JTAG and no boundary scan; the only `stuck at` in the
repository is `tb_sar_fsm` driving a *stuck comparator*, which is a
functional robustness test and not a stuck-at fault model. The words collide
and the concepts do not.

**And the economics genuinely do not apply here.** Tiny Tapeout returns a
handful of dies to a bench, not a wafer to a tester. Nothing below is
justified by test cost, because there is no test cost. Each route is worth
doing only if it is *useful on the bench* or *worth knowing*, and the honest
grading below says which.

## The chip as a test problem

Measured rather than recalled -- `yosys -p "...; proc; opt; techmap; opt;
stat"` on `tt_um_josephmi_sar_adc`:

```
  1885 cells total
   245 flops          (7 + 135 + 11 $_DFFE_*, 74 + 18 $_DFF_*)
  1006 muxes
     - memories       none, anywhere
```

Two facts in there decide most of what follows.

**There are no memories at all**, so MBIST has nothing to test. The register
file is flops, not an SRAM macro, which means scan covers it and a BIST
engine would be inventing a problem.

**`sar_regfile` is 1251 of the 1885 cells** -- two thirds of the digital half
is the register file and its read mux. That is the part a functional test
reaches worst: every bit of it is behind an SPI transaction, so covering it
functionally costs thousands of cycles of shifting, while scan reaches all of
it in a handful of patterns. If any part of this design argues for scan, it
is that one, and it argues on *observability* rather than on test cost.

Pin budget, counted out of `pins.py` rather than estimated, and it comes out
better than expected:

```
  ui_in   hold, start, single_shot, edge_capture        4 of 8 used
  uo_out  code[2..9]                                    8 of 8 used
  uio     spi x4, code[0..1], done                      7 of 8 used
  ua      vin, vref, vcm                                3 of 6 used
```

So there are **four free dedicated inputs, one free bidirectional pin and
three free analog pins**. Scan wants an input, an output and an enable:
`scan_in` and `scan_en` fit on two of the four spare `ui_in` pins and
`scan_out` on the spare `uio`, with two inputs still left over. It needs no
multiplexing onto SPI and no test-mode encoding at all, which removes the
usual reason scan insertion is invasive and removes the usual hazard with
it -- a test mode that can be entered by accident.

The three free analog pins are the more interesting half of that table, and
one of them is already spoken for in spirit: DD-10 notes that a settable
`vcm` is a zero-area DFT knob, because sweeping it measures comparator
offset against common mode and finds where the top plate starts to leak.
That is analog DFT already in the design and not labelled as such.

Area: the LibreLane run hardened `sar_top` into 334.88 x 80 um at 61.2%
utilisation against a declared budget of 130, so there is roughly 50 um of
tile height in reserve. A scan flop is about one mux more than a plain one,
so scanning 245 flops adds ~245 cells to 1885 -- order 13% -- which this
floorplan absorbs without a conversation.

---

## Route A -- fault coverage as a committed number

**Cost: no silicon at all. Learning: the highest here.**

Synthesise to gates, insert a scan chain *in the netlist only*, run ATPG, and
commit the coverage figure as an artifact the way `threshold_baseline.txt` and
`offset_baseline.txt` are committed. Never tape the chain out; never apply a
pattern to silicon. The deliverable is the number and the flow.

This is worth more than it sounds, because **fault coverage is the number the
discipline actually runs on**, and producing one teaches what no reading
does: which faults are untestable and why, what a test point is for, why
coverage saturates short of 100%, and how much of a design a functional suite
genuinely misses. The repository already has the adjacent habit -- Verilator
toggle coverage, which is a direct cousin, since a node that never toggles
cannot be tested.

It also fits the house discipline without bending it. A committed coverage
number with a test that reads it is exactly the pattern in the Verification
section: the expensive derivation runs on a schedule, the cheap artifact
gates every PR.

**Open question: the tooling.** Yosys has no ATPG. The open-source route is
**Fault** (AUCOHL / Cloud V), which wraps scan insertion with Atalanta and
HOPE for sky130 OpenLane designs. Whether it still builds against a current
LibreLane is unverified and is the first thing to check.

**The alternative is better for learning and worse for the CV**: write a
stuck-at fault simulator here, in Python, against the yosys gate-level
netlist. It is a weekend of work -- walk the netlist, stick each net to 0 and
to 1, resimulate the existing cocotb vectors, count detections -- and it
answers the one question a borrowed tool hides, which is what the existing
functional suite already covers. Given this project's record of learning more
from building the instrument than from running one, that is the route that
fits it.

## Route B -- IDDQ, which this chip is unusually well placed to teach

**Cost: close to zero. Learning: high, and specific to what is already here.**

An IDDQ test puts the part in a quiescent state and measures supply current.
A healthy CMOS gate at rest draws almost nothing, so a bridging defect shows
up as current that logic testing never sees. It is the one classical fault
model that catches defects the Boolean models miss.

What makes it interesting *here* rather than generically: this repository has
already measured why IDDQ stopped working in modern processes, and did not
know that was what it was measuring. The off-switch leakage study reads
**1.4489 pA at tt/27 C against 649.5692 pA at ff/125 C** -- a factor of 448
on one device. That ratio is the whole story of IDDQ's decline: the defect
current you are trying to see has to stand out against a leakage floor that
moves by hundreds of times across process and temperature, so the pass/fail
threshold either passes bad parts cold or fails good parts hot.

So the exercise is: define a quiescent state (DFT mode 4's forced input, the
FSM idle, the clock stopped), predict the leakage at each corner from the
existing data, and state what defect current would be distinguishable. The
likely answer is "very little, at the hot corner", and arriving at that from
your own measurements is the point. It also needs the chip to *have* a
guaranteed-quiescent state, which is a real design requirement and currently
not specified anywhere.

The repository's own rule applies directly: a measurement has to be able to
fail. An IDDQ limit set without knowing the leakage spread is a test that
cannot fail, and this project has a table of exactly the spread.

## Route C -- an actual scan chain on `sar_top`

**Cost: ~245 cells, three pins or a test-mode mux, LibreLane config work.
Learning: the real thing.**

Insert muxed-D scan, chain the 245 flops, bring `scan_in`, `scan_out` and
`scan_en` out on spare bidirectional pins or multiplex them onto the SPI
pins. On the bench you can then shift a known pattern in and read it back
out, which is a real, self-contained bring-up check: it proves the clock
reaches every flop and that the die is alive below the level any functional
test operates at.

What it teaches that Route A cannot: the things that only bite in hardware.
`scan_en` must be glitch-free or the chain captures mid-shift. The chain
order is a physical decision and a badly ordered one creates hold violations
that CTS will not fix. A scan chain crossing into the analog half would be a
DD-13 problem, so it must not. And a test mode that can be entered
accidentally is a functional hazard, so entering it has to be hard.

That last point is the one worth dwelling on here, because this chip's
analog half is single-ended and DD-13 protects its top plate by layout,
supplies and timing. A scan chain is a long, fast-switching shift register,
and where it runs matters.

## Route D -- the converter testing itself

**Cost: RTL only. Learning: the mixed-signal one, which is the rarest.**

This is the analog answer to BIST, and the pieces are already specified. DFT
mode 1 drives the array's bottom plates from a register, bypassing the FSM.
Mode 2 exposes the comparator output. Together those are a complete
measurement loop that needs no external instrument: put a code on the array,
read what the comparator says about it, and you have probed one point of the
DAC's transfer function with the chip's own hardware.

From that, two classical self-tests follow:

- **Code-density (histogram) testing.** Drive a ramp, count how often each
  code appears, and the histogram *is* the DNL. The standard way converters
  are characterised in production, and it needs only a monotone input and a
  counter.
- **A self-contained linearity probe.** The array can be driven to a code and
  the comparator asked about it directly, so the DAC's own ratios can be
  compared against each other without a reference instrument -- which is what
  `threshold_study` does today in simulation, with ngspice standing in for
  the chip.

The honest caveat is that a converter testing itself with its own comparator
cannot see an error common to both, which is the same limitation the bench
has and is worth being able to state.

## Ruled out, and why

Writing these down matters as much as the routes, because each is a thing a
reader might otherwise assume was an oversight.

**Scan compression** -- meaningless at 245 flops. Compression exists to stop
test *data volume* from dominating ATE time on designs with hundreds of
thousands of flops across dozens of chains. One chain of 245 shifts in 245
cycles. There is nothing to compress and the decompressor would be larger
than the thing it serves.

**MBIST** -- there are no memories. The register file is flops.

**A JTAG TAP** -- four or five pins for a standardised interface this chip
has no second user for. The SPI port already exists and already carries
configuration. A TAP would be learning the standard rather than solving a
problem, and the pin budget is the binding constraint on this tile.

**At-speed / transition-delay testing** -- the launch-capture machinery
assumes an ATE that can place two edges at functional speed. The programmable
clock divider (DFT mode 5) makes a crude version possible -- run the same
functional test at two clock rates and compare -- which is worth knowing as
the shape of a TDF test, but it is not one.

---

## How to choose

Ordered by learning per unit of risk to the chip:

1. **Route A**, because it costs the silicon nothing and produces the number
   the discipline is organised around. Do the Python fault simulator rather
   than the borrowed tool if the aim is to understand it.
2. **Route B**, because it is nearly free and because the leakage data that
   makes it interesting is already measured and sitting in an open finding.
3. **Route D**, because it is the mixed-signal skill and the DFT modes it
   needs are already specified, so it is RTL work and not a new interface.
4. **Route C** last, because it is the only one that changes the die, and the
   first three are worth more per hour.

The through-line is the house rule, which transfers to this subject without
modification: **a test that cannot report a failure is not a test.** A scan
chain nobody has shifted a known-wrong pattern through, a coverage number
with no untestable faults identified, an IDDQ limit set without the leakage
spread -- each of those is the same defect this project has caught ten times
in its own measurements, wearing test engineering's clothes.
