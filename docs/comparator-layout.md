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

The sheet carries five load capacitors -- `Cbias`, `Cxp`, `Cxn`, `Coutp`,
`Coutn`. They model what the block drives and none of them is drawn, so the
comparison is against the devices alone and `scripts/comparator-lvs.sh`
removes exactly the five `strongarm.LOAD_CAPACITORS` names. A capacitor the
block does not declare as a load fails the run instead of being dropped by
it. PEX confirms those values; LVS never can.

`inp` and `inn` are drawn as two half-width segments each. The sheet states
one device of twice the width, so the match depends on netgen's parallel
reduction summing them: 19 drawn devices against the schematic's 17, with
`pfet 10->8` in the report. That is a property of the comparison and is
asserted by the device counts the script prints.

**The gate can fail**, which is the only reason a clean verdict means
anything. `build/cmp/mutate.py` injects two defects and both are caught: a
metal3 bar bridging two trunks gives 13 nets against 14 and fails pin
matching; a deleted via2 gives a property error on `bref/G`. The first
version of the short mutation bridged at a fixed x where only one of the two
trunks existed, drew a bar that shorted nothing, and got a clean verdict that
was *correct* -- a mutation that does not mutate tests nothing, so it now
picks two trunks that overlap in x and reports the bar's length.

## Still layout work

Device-level parasitic extraction (`sak-pex.sh`), the tile-level assembly,
and the comparator's own supply decoupling (DD-13). Nothing here places the
block in the tile.
