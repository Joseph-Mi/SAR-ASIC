# The DAC switches

The last undrawn block of the analog half, and the first that is two blocks.
DD-18 puts a per-branch driver behind every switch, so this block is a binary
switch ladder *and* the logic that drives it, where the three drawn before it
are each one kind of thing.

**State: drawn, routed, clean on all five DRC decks, and LVS clean -- netgen
matches uniquely at 205 devices and 117 nets with no property error. No PEX
yet.** What is left is at the bottom.

## Commands

| | |
|---|---|
| `make dac-switch-layout` | draw it -- `build/layout/dac_switches.gds` |
| `make drc-dac-switch` | all five decks |
| `make lvs-dac-switch` | device LVS -- 205 devices, 117 nets, unique match |

There is no `pex-dac-switch` yet: `tests/test_pex_registry.py` holds the
Makefile and `studies/pex_table.BLOCKS` to one set of blocks, and a registry
row asserts a committed baseline, which needs LVS first. The target, the row
and the table land together.

The output name is `dac_switches.gds` and not something tidier because
`sak-drc.sh` refuses a layout whose file name and top cell disagree.

## Two placers, because the block is two blocks

Measured, which is the whole argument:

```
  everything through phase_gen_place.pack_columns
      1689.08 x 16.78 = 28,343 um2, five times the strip's width
  ladder through input_switch_place.pack, logic through pack_columns
      312.66 x 61.13 = 19,112.9 um2 placed, 315.175 x 63.785 = 20,103.4 drawn
```

The 73.33 um this read until the row cap was swept is the figure at
`LADDER_ROW_WIDTH` 250, where the ladder takes ten rows; at the committed 280
it takes eight and the block is 61.13 um. Both are in `dac_switch_place`'s own
table, and quoting the wrong row of it overstated the block by 20%.

The difference is `GATE_GAP`. A logic gate must be reachable, so the phase
generator's placer leaves a routing gap beside every gate; a switch finger
must only be *parallel*, so the input switches' placer spaces them at the
device pitch -- 0.270 um between nfets, 1.270 between pfets where `nwell.2a`
governs. Not abutted, which this said first and is worth correcting rather
than softening: the ladder's rows have real gaps, and that they do is what
made the twenty-one gate nets routable at all.
Gate-gapping 2,047 switch fingers spends that gap on devices with one gate net
between them, and abutting logic gates makes them unroutable. So the kind of
device picks the placer and `layout/dac_switch_place.py` is the seam.

Both placers already converge on `{name: (row, x)}` plus `{row: y}`, so the
seam is a merge rather than a translation. Row keys keep `n`/`p` as their
first character because `input_switch_guard.flavour_of` reads that one
character to choose a row's implant, and a row ringed in the wrong implant is
a short that no DRC deck reports.

## The gates are ordered by branch and not by search

`phase_gen_place.annealed_order` is not used here. On its own objective, at
this block's 92 gates:

```
  annealed         1788.51 um of span
  slice-grouped     926.42 um          1.93x
```

`ANNEAL_STEPS = 60_000` and `ANNEAL_SEED = 7` were tuned on a 26-gate block
and the search does not reach the optimum at three and a half times that size.
This block does not need a search: the circuit is ten copies of one slice, so
the order that puts each branch's gates together is a property of the netlist.

`annealed_order` is left alone deliberately -- changing it would regenerate the
phase generator, which is drawn, clean on five decks, LVS clean and extracted,
to improve a block that is not it.

## What it costs, measured rather than extrapolated

```
  free in the strip at the 70 um digital split   19,894.1 um2
  packed                                         19,112.9 um2    0.96x, inside
  drawn, before any routing                      20,103.4 um2    1.01x
  device cells inside that                        2,853.1 um2    14.9% density
```

**That the placed block fits this budget is not the floorplan question**, and
reading it as one is the error this document made at 73.33. The budget above
is *area* in the strip; what the DAC is actually short of is **height in the
array's y-complement**, where it has 39.230 um and eight guard-ringed rows
need 55.600. Area and height are not the same constraint and the block passes
one while failing the other.

**The logic half is the overrun and the switch half is not**, which is two
routes to one number. The DAC's switch cells come to 1,729.1 um2 against the
drawn input switches' 1,731.3 (within 0.1%, same flavours, same unit widths,
same fold), and those drew at 8,990.6 um2. The logic's 1,124.0 um2 at the
phase generator's measured 12.720x burden gives about 14,300. The sum agrees
with the packing.

**The diagnosis is the guard rings.** Their allowance is charged per row and
paid across that row's entire width, so ten rows of 3.38 um across 312 um is
roughly 10,500 um2 -- about 45% of the block. It is also why the row-width
ranking inverts once the inter-group gap is legal: fewer wide rows beat more
narrow ones, where against an illegal 2.0 um seam the opposite held.

`floorplan.DAC_ESTIMATE_UM2` (10,698.788 to 16,717.682) is a density
extrapolation and the real placement exceeds its upper bound. The ledger's
`dac_switches` row stays at `drawn = None` until the block routes, because a
bounding box that will still grow is not a footprint.

## What was left, and what it turned into

**Routing is done, and the plan below is kept because the decision it argues
for is not the one that was taken.** It proposed one branch per ladder row,
at eleven rows and about 7 um of ring allowance each. What was built instead
keeps four ladder rows and escapes each gate net at a *gate-net boundary*
inside the row -- `dac_switch_place.gate_escape` and the script's own guard
-- with the lanes running in the channels between the rows rather than above
the block. `dac_switch_route.join_in_channels` says why the obvious scheme
could not route at all: with every lane above the block every riser crosses
every row, and on four rows and 388 pads the column grid saturates. The row
count the plan would have spent is the whole of what that bought.

*The plan as it stood before the block routed, kept verbatim:*

**Routing, and it needs one architectural decision first.** Every other stage
reuses a drawn block's router; this one cannot reuse the gate stage.

`input_switch_route.tie_gates` draws **one metal1 bar per row**, at the gate
strap's own height so it merges with every cell's strap without a via, and
takes that row out to a phase line in a reserved channel. It is one bar
because every input switch shares `phi_bot`. Here every branch's switch gate
is a different net behind that branch's own taper, so a row holding segments
of several branches needs a bar per branch *and* a channel per branch to
escape -- a via1 inside the row would sit under the strap rail and tie the
gate to the drain or the source, which is the reason that router goes out in
a channel at all.

The structurally right answer is **one branch per ladder row**, which makes
the existing gate stage correct unchanged, `branch_of` already returns the
net name the netlist uses, and `route_drains` already carries per-branch
drains -- the input switches' drains are `b0..b9` exactly as these are. The
cost is rows: eleven of them against the two or three the current packing
uses, at about 7 um of ring allowance each.

*And where it ended up:*

Done, in the order that list proposed and not by the means it proposed:
the sources (`tie_ladder_sources`, two spines because there are two source
nets), the logic's nets, the two groups joined across the seam, the 25 ports
labelled in `analog.dac_switch_terminals()` order, the `shorts` check before
writing -- 0 of 497 metal3 shapes -- and LVS, mutation-checked both ways.

**Two supply nets were drawn in pieces and nothing could see it but the
extraction.** `vdd` came out in three nodes and `vss` in two, because no ring
of one row was joined to a ring of another and the ladder's nfet source spine
was joined to neither the substrate nor the rings. An open is an absence, so
all five decks called it clean; the net count is the only instrument that
reports one. `dac_switch_route.tie_rings_to_spine` and `tie_sources_to_rings`
close them -- a metal1 spine outside the rows, and a via1 where the source
bar already crosses its own ring -- and `scripts/dac-switch-lvs.sh`'s header
carries the figures either side of the fix.

Not done:

1. PEX, then a committed baseline and the `pex-dac-switch` target and
   registry row that go with it;
2. the ledger's `dac_switches` row, which stays at `drawn = None` until a
   footprint is worth recording.

## Findings this block produced

* **`group_gap` was guessed at 2.0 um** where the rings need 5.010, and the
  first written block reported **6,526** errors led by `nwell.2a`, `nwell.1`
  and `diff/tap.11` -- two guard rings standing on each other. Deriving it
  from the allowances both existing placers already use fixed every one.
* **A row-width sweep could not move its own variable.**
  `input_switch_place.pack` binds `row_width` as a default at definition
  time, so assigning the module attribute did nothing and four configurations
  returned identical rows. It also ranked an illegal block, and the ranking
  inverts at the legal gap.
* **The fit check compared against the strip's bounding box**, which the five
  drawn blocks already fill 32,266.8 um2 of, so it passed a block with
  nowhere to go. It reports the overrun against what is left now, rather than
  enforcing a floorplan decision that is not the generator's to take.
* **A greedy branch match reported the opposite answer.** `tp10` is branch 1
  stage 0, and `(\d+)` reads it as branch ten, so the first run of the
  ordering comparison scattered the taper stages it was gathering and made
  the slice order look 1.28x *worse*. It did not look like a bug; it looked
  like a result. Kept as a test.
* **An ordering was claimed not to change packed area, and it does** -- by
  about a thousand square micrometres. `pack_columns` lays out gate count
  times width plus gap, which is order-independent, but `wrap` cuts that
  order into rows by width, so which gates land in which row and how the last
  row fills both follow the order.
