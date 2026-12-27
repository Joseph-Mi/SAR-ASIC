# Forced-input glue layout

The block between the two halves of the tile. The commands:

```
make glue-layout    # draw it
make drc-glue       # Magic and the four KLayout decks
```

## Why it is the routing blocker

`analog.dac_switch_nets` renames two things at the DAC switches' boundary:
`phi_conv` arrives as `phi_dac`, and `dac_b[k]` arrives as `bit_dac[k]`. The
gates that perform the rename are DFT mode 4's -- `phi_dac = phi_conv OR
force_en`, and `bit_dac[k] = (force_en AND NOT phi_conv) ? force_hi :
dac_b[k]` -- and they were devices in `analog.force_glue_devices`, verified in
simulation, with no sheet, no symbol and no layout.

So `crossing_nets.boundary()` carried `dac_b[9:0]` from the digital half while
every analog-side port was called `bit_dac[9:0]`: **ten of the sixteen
digital-to-analog nets had an output port and no input port**, and the tile
router had nowhere to land them. That is what this block ends.

## What is drawn

| | |
|---|---|
| devices | 148, in 51 columns |
| nets | 87 non-rail, 26 terminals |
| footprint | 276.240 x 20.770 um |
| arrangement | two rows, nfets below, pfets above, one column a gate |

The machinery is the phase generator's -- `layout/phase_gen_place.py` and
`layout/phase_gen_route.py` -- reused rather than copied: metal1 strap rails
per device, one guard ring per row, a metal3 landing per gate in the gap
beside its cell, signal rails raised to metal3, and metal4 lanes above the
block with a riser per (net, column).

`layout/glue_place.py` is what this block adds, and it is two things.

**A column rule.** `phase_gen_place.gate_of` drops one character from each
end, so `Xfor_a0p0` and `Xfor_a0n0` read as `for_a0p` and `for_a0n` -- two
columns with one row empty in each. The DAC switches paid 37.5 um of width
for exactly that. `column_of` strips the flavour letter *and* its leg index,
which puts a NOR's four devices in one column. On this block that is 51
columns against 74 -- the inverters are unaffected, so what the rule saves is
the twenty-three NORs.

**A gate order, searched and controlled.** The block is ten copies of one
slice plus eleven shared gates, so the structural sort that beat the anneal
on the DAC switches is a live candidate here. Four orders are scored on
`span_of`, the wire's own unit, and the cheapest is taken:

| order | um of wire |
|---|---|
| netlist | 376.10 <- taken |
| slice | 403.21 |
| annealed | 620.89 |
| alphabetical | 1706.43 |

The anneal **loses**, by 1.65x, which is the second block where
`ANNEAL_STEPS = 60_000` and `ANNEAL_SEED = 7` -- tuned on the generator's 26
gates -- do not reach the optimum at twice that size. And `slice_order` loses
to the netlist's own order by 7%, which is worth recording because the
argument for it was wrong in an instructive way: it puts the shared gates in
the *middle* so `sel` and `sel_hi` reach five slices each way instead of ten
in one. `span_of` is `max - min` over a net's columns, so moving a driver to
the middle of the gates that read it does not shorten that span at all. The
argument was about a quantity the figure of merit does not measure.
`alphabetical` is kept as the control that reads large: it interleaves the
ten slices by letter, so every slice's internal nets cross the block.

## The gate gap is a routing dimension, and here it is the block's width

`GLUE_GAP = 2.6`, measured. Each 0.6 um of gap is one more metal3 column in
every gap, and at 51 gaps the gap *is* the width: the devices themselves are
115.82 um and the packed block is `115.82 + 50 * gap`.

| gap um | devices wide | router |
|---|---|---|
| 1.4 (the generator's) | 185.82 | fails: `for_y8` finds no column after 600 rip-ups |
| 2.0 | 229.62 | fails: `for_a7` finds no column after 600 rip-ups |
| 2.2 | 244.22 | fails: `for_y6` finds no column after 600 rip-ups |
| 2.4 | 258.82 | fails: `for_y8` finds no column after 600 rip-ups |
| **2.6** | **273.42** | **closes: 87 nets, 217 via3 landings** |
| 3.2 (`phase_gen_place.GATE_GAP`) | 317.22 | closes |

Why the generator's 1.4 does not transfer is density rather than size: this
block puts **319 metal3 pads** (148 gate landings and 171 signal rails) in
185.82 um, which is 1.72 a micrometre against the generator's 0.99. A riser
runs from its pad past the ceiling, so it must find an x clear of every pad
in **both** row bands, and at twice the pad density those columns do not
exist. The gap is what spreads the pads apart.

**The sweep is one-sided on purpose, and 2.5 is unmeasured.** A riser column
is `METAL3_WIDTH_MIN + METAL3_SPACING` = 0.6 um wide, so a step finer than
that adds nowhere for a riser to go and only slides the pads about -- which
is what the four failing rows show: they differ in *which* pad fails, not in
whether one does. A finer sweep would be measuring the wrong quantity. It is
also one-sided in cost: a gap that fails takes about ten times the wall clock
of one that closes, because `plan_risers` rips up 600 times and each attempt
rescans every candidate column against every pad.

## What the gates say

Four checks, and the pair that matters is the last two together -- all five
decks *and* the port probe, because neither half is evidence without the
other. A short merges two shapes into one polygon and every deck reports it
clean; a label beside its wire rather than on it is seen by the pin deck
alone.

* `phase_gen_route.shorts` over the geometry as drawn, supplies anchored:
  none.
* DRC, all five decks, on the written file -- 15,558 shapes in
  276.240 x 20.770 um, which is what makes a zero a measurement rather than a
  verdict about an empty cell. The FEOL run reports `feol: true` and
  `offgrid: true` over 164 rule categories, the BEOL run `beol: true` over
  92, the pin deck 33 checks, and Magic's own `drc(full)` style `COUNT: 0`.
  A raw `klayout -b -r sky130A_mr.drc` call with neither switch set leaves
  every section off and returns zero on anything, so the switches are read
  back out of the logs rather than assumed.
* `crossing_nets.ports("glue", ...)` probes the net under each label through
  a klayout extraction and raises on a label that is on no metal. All 26
  terminals present, each once.
* Every signal terminal has at least one clear face to leave the block by.

## What is not done

* **No sheet and no symbol.** `xschem/sar_analog.sch` has no instance of this
  block and `crossing_nets.INSTANCES` is the sheet's, so the glue is reached
  through `crossing_nets.UNSHEETED` instead -- a registry of blocks that are
  drawn ahead of the drawing. Each terminal is named after the tile net it
  carries, so that wiring is the identity and there is no table to disagree
  with.
* **No device LVS and no extraction.** Both want Magic, and
  `scripts/*-lvs.sh` clear `./*.mag` and `./*.ext` from the repository root,
  so two of them cannot run at once (see the open finding). The geometric
  short check and the port probe are what stand in the meantime, and they are
  not a substitute: only an extraction counts nets.
* **The floorplan.** At 276.240 x 20.770 um this is 5,737 um2 against a strip
  already measured at 100.9% utilisation with six blocks. Where it goes, and
  what gives way for it, is `tech/floorplan.py`'s question and not this
  block's.
