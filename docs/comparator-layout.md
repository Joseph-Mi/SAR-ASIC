# Comparator layout

The StrongARM latch drawn as geometry, generated rather than hand-placed, and
held to the same netlist the benches measure.

```
make comparator-layout   # place, ring, route -> build/layout/strongarm.gds
make drc-comparator      # all five decks
make lvs-comparator      # Magic extracts, xschem netlists, netgen compares
```

19 devices in 25.77 x 16.12 um. All five DRC decks clean; LVS matches
uniquely at 17 devices and 14 nets with no property errors.

## What is generated, and from what

`scripts/comparator-layout.py` is the driver. It takes
`strongarm.subckt(strongarm.DESIGNED, devices.Sky130("tt"))` -- the same
netlist `sim/` measures -- and never a second description of the circuit.
So the thing DRC checks and the thing M5 sized cannot be two circuits, which
is the guarantee `xschem/strongarm.sch` already carries for the schematic.

| Stage | Module | What it decides |
|---|---|---|
| placement | `layout/comparator_layout.py` | two rows by flavour, devices abutted, `inp`/`inn` split into two segments each and interleaved ABBA |
| wells and rings | `layout/comparator_guard.py` | one shared ring per row, built from the centres Magic *reports* |
| wiring | `layout/comparator_route.py` | supply ties on metal1, access vias, metal2 stubs, metal3 trunks, port pins |

Ring geometry itself lives in `layout/rings.py`, shared with the array, so
there is one definition of a guard ring and not two.

## The routing, in one paragraph

Each signal terminal gets a metal1 landing patch and a via1 up to metal2.
Each net gets one metal3 trunk: in the channel between the rows if it has
terminals in both, outside its own row if it does not -- which keeps a
row-local net's stubs travelling away from the channel. Every stub runs
vertically on metal2 at a column drawn from a grid of `STUB_PITCH`, jogging
horizontally at its own via's height to reach it, and meets its trunk through
a via2. `assign_columns` picks the columns, longest span first, nearest free
column; it refuses rather than overlapping.

## Three things only one instrument saw

Worth recording because each was clean everywhere else.

**A short is not a DRC error.** Overlapping metal merges into one polygon, so
all five decks called the block clean while three pairs of nets were joined.
What saw it was the extraction's net count: 11 where the schematic has 14.
The cause was a metal2 jog running at the pad's own height, which is where
every *other* device's access landing sits, so a long jog crossed them. The
assigner checked the column as a point and never the jog as a span.

**Off-grid geometry is seen by one deck of five.** 44 `m1_OFFGRID` plus 2
`m3_OFFGRID`, from two midpoint divisions -- the channel lane between two
devices, and a trunk extended to `m3.6`'s minimum area. Magic and the BEOL
deck both passed it. Every coordinate now goes through `rings.snap`.

**A pin that hangs off its own metal is seen by the pin deck alone.** The port
pins were placed at each net's leftmost *via*, and the trunk spans its
leftmost *column*; those differ whenever a stub jogged. `label_block_ports`
reads the trunk as drawn.

## The LVS comparison, and what it is not

The sheet carries five capacitors, and **two of them are loads while three
are circuit.** This paragraph said all five were loads, on the grounds that
"none of them is drawn", and that sentence was how a layout missing 510 fF of
its own filter capacitance passed this gate for as long as it did. The
distinction is ownership, not spelling:

* `Coutp`, `Coutn` -- 10 fF each, the digital half's input. Not this block's,
  not drawn here, and `EXTERNAL_CAPACITORS` removes them. PEX confirms what
  the outputs actually see; LVS never can.
* `Cxp`, `Cxn`, `Cbias` -- 200, 200 and 100 fF, `ONCHIP_CAPACITORS`. These are
  the latch's noise budget (DD-19: four sigma is 0.41 LSB at this value and
  0.58 at half of it), so they stay in the comparison and the layout has to
  contain them. It does, as five MiM plates in a band below the devices --
  see `layout/comparator_caps.py` for the construction and why the flavour,
  the orientation and the column order are all forced rather than chosen.

A capacitor the block declares as neither fails the run instead of being
dropped by it, and the script refuses to write the netlist at all if the
drawn plates do not add up to the value they replace.

`inp` and `inn` are drawn as two half-width segments each. The sheet states
one device of twice the width, so the match depends on netgen's parallel
reduction summing them: 24 drawn devices against the schematic's 22 -- 19 transistors and 5
plates against 17 and 5 -- both reducing to 20, with `pfet 10->8` in the
report. That is a property of the comparison and is
asserted by the device counts the script prints.

**The gate can fail**, which is the only reason a clean verdict means
anything. `build/cmp/mutate.py` injects two defects and both are caught: a
metal3 bar bridging two trunks gives 13 nets against 14 and fails pin
matching; a deleted via2 gives a property error on `bref/G`. The first
version of the short mutation bridged at a fixed x where only one of the two
trunks existed, drew a bar that shorted nothing, and got a clean verdict that
was *correct* -- a mutation that does not mutate tests nothing, so it now
picks two trunks that overlap in x and reports the bar's length.

## Parasitic extraction

`make pex-comparator` runs `scripts/comparator-pex.sh`: Magic extracts the
layout with its capacitances kept, and the result is a netlist the offset
bench runs on in place of `strongarm.subckt`. Thirty seconds, not a
simulation -- the hours in this block belong to ngspice and not to the
extractor.

**What it reads, and the control that makes it a reading.** 24 devices, which
is the generator's 19 transistors and DD-19's five plates, and 59 coupling
capacitances totalling 48.153 fF. Of that, 17.276 fF is `vdd` to `vss`:
decoupling rather than signal, and the single largest element.

The plates come back at 200.5, 200.5 and 100.3 fF against the 200, 200 and
100 the generator asks for -- DD-19 confirmed against geometry rather than
against intent, which it had never been.

The threshold is swept rather than trusted, because `cthresh` is the whole
difference between a parasitic netlist and a device-only one:

```
  cthresh fF   capacitors   total fF
      0.5          24        42.862
      0.1          48        47.794
      0.01         59        48.153      <- what the script uses
      0.001        65        48.177
```

Ten times finer than the setting adds six elements and 0.024 fF, 0.05%, so
the figure is converged. At 0.5 it would have missed 11%. This is the `gmin`
sweep's rule applied to an extractor: when a measurement sits near a tool's
floor, vary the floor and show the answer does not follow it.

**How it can fail, and it is checked.** `ext2spice lvs` sets `cthresh` to
infinity -- that is how `comparator-lvs.sh` gets a device-only netlist out of
the same command -- so forgetting to restore it yields a netlist that parses,
simulates, and reports the ideal circuit under the extracted one's name. A
device-only extraction therefore runs alongside as the control: the parasitic
count must be positive and the device count must agree. Mutation-checked,
`CTHRESH=infinite` gives 0 capacitors and exits 1.

## What the layout costs the comparator

Measured through `strongarm.offset(netlist=..., mismatch=False)`, which is
the layout's own asymmetry: the ideal netlist is symmetric by construction,
so whatever the extracted one reads is what the layout put there.

```
  ideal netlist        +0.002999 mV     the control: symmetric reads symmetric
  extracted layout     -1.599719 mV
```

**Do not quote the second number yet.** The search that produced it steps
1.6 mV, and -1.599719 is one of its nodes to within 0.28 uV. It is the
clearest possible instance of the defect recorded against
`strongarm.boundary`: a latch read after it has regenerated reports the sign
of its answer and not the distance, so the interpolation returns the midpoint
of its bracket and the answer is the grid. The first real measurement of
layout-induced offset in this project came back as exactly one step of the
ruler. Re-run it at `OFFSET_RESOLUTION` before believing any digit of it.

What can be said is the shape. **The asymmetry is in the wiring and not in the
devices**, which is actionable in a way device mismatch is not. Comparing
mirror pairs -- and only the labelled ones, for the reason below:

```
  imbalance    this   mirror   pair
   1.344 fF   1.712    0.368   outn/outp to prxp/G   (precharge gate net)
   1.196 fF   0.034    1.230   outn/outp to tail/G   (tail gate net)
   0.983 fF   1.215    0.233   inp/inn   to tail/D   (the pair's own node)
   ...
   4.215 fF total over 14 comparable pairs
```

All three are couplings to nodes the two halves *share*. The input pair's own
matching -- split into two segments each and interleaved ABBA, so netgen's
parallel reduction sums them back -- is intact and is not what is unbalanced.
What is unbalanced is how the two halves' routing approaches `tail` and the
precharge net. And it compounds past plain offset: `c_node` sets `t_int` in
`sigma = sqrt(4kT/(gm*t_int))`, so a capacitive imbalance on the integration
nodes makes the halves integrate for different effective times rather than
merely start from different charge.

**Two things that read as tool or PDK problems and were neither.** An
extracted netlist spliced into a deck gave `unknown subckt:
sky130_fd_pr__pfet_01v8_zcjlga`, which looks like a naming or PDK-version
fault and is a slice taken at the wrong boundary: `ext2spice` writes one
`.subckt` per cell, the transistors here are Magic gencells, and their
geometry lives in seven `sky130_fd_pr__*_XXXXXX` definitions that the top
block only references. Pass the whole file. And three capacitances to `vss`
come out **negative** (`inn-vss` -0.434 fF, `inp-vss` -0.382 fF), which is
Magic subtracting coupled charge from the ground terms and not a component;
ngspice accepts them and converges, so this is a thing to recognise rather
than to fix.

**The mirror comparison had to be built twice**, and the first version
reported 11.892 fF of imbalance that does not exist. Magic names an
unlabelled net after one arbitrary device terminal it touches, so `prxp/G`
has no counterpart: `prxn/G` is not a node, and a comparison that constructs
it reads "no such node" as "no capacitance". Only `inp/inn` and `outp/outn`
are labelled pairs and may be swapped; a shared third node stays itself,
which is what makes a pair comparable at all.

## Still layout work

Resistance (`PEX_R=1` turns it on; nothing yet needs it, and the open
findings this extraction serves are capacitance questions), the tile-level
assembly, and the comparator's own supply decoupling (DD-13). Nothing here
places the block in the tile.
