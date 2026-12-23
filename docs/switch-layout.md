# Switch layout

What is drawn, what each gate checks, and what the measurements say. The
commands:

```
make top-switch-layout     # draw the sampling top switch
make drc-top-switch        # Magic and the four KLayout decks
make lvs-top-switch        # Magic extracts, xschem netlists, netgen compares
```

## The top switch

One nfet, 8 um of channel, drawn as **one finger** where the netlist states
two 4 um copies. The netlist says `m=2` because `W_FINGER_MAX` is 5.0, which
is the netlister's own rule and not the process's: the L=0.15 model cards bin
width at 0.42/1/3/5/7/1010 um, so one 8 um device sits inside a card.

How a device is split for the model's bins and how it is best drawn are
different questions, so `comparator_layout.Device.fingers` is a policy the
layout sets and the netlist does not, defaulting to the netlist's own
structure. `scripts/top-switch-layout.py` sets it for this device alone.

Three measurements say draw it whole, and none is the leakage figure the
record warns against spending:

| axis | one finger | two copies | eight fingers | budget |
|---|---|---|---|---|
| on-resistance at tt, passing Vcm | **173 ohm** | 181 | 204 | one pin, 500 |
| on-resistance at ss/125 | **330** | 344 | 419 | the same 500 |
| drawn area | 8.74 um2 | 7.38 | 7.18 | -- |

So the budget is what rules out *fine* fingering -- `nf=8` is 84% of it
before any wire -- and area is the one axis against one finger, worth 1.4 um2
in a strip with thousands. The junction it puts back on the top plate is
1.88 fF on a 9467 fF array, 0.02% of the swing divider.

Drawn: 3.44 x 11.38 um, 1 device, 4 nets. All five decks clean and the
extraction matches the sheet uniquely with no property errors.

**A one-device block has no trunks and needs none.** There is no channel
between rows to put them in, and each terminal is already a pad on a net of
its own, so each signal port is a pin and a label on its own pad and `vss` is
labelled on the guard ring, which is the body tie. Two things cost a run
each: `port_pads` is in the device cell's frame while `terminals` is
absolute, and labelling from the first put two ports a quarter of a
micrometre from the origin, four micrometres from the terminals they name --
netgen's pin matching caught it, nothing else could have. And `add_rings`
ringed a flavour the block does not have.

## Strapping a fingered device

`layout/device_strap.py`. Everything wider than one finger needs it, and the
MSB's reference switch is 512 um.

**A gencell asked for `nf` fingers draws `nf` transistors in series.** Each
gate gets its own transistor and shares a diffusion with its neighbours.
This is legal geometry, so every DRC deck passes it; the only instrument
that sees the defect is the extraction's device count. Four fingers with no
strap extract as 4 devices and 7 nets against the 1 and 4 the netlist asks
for.

Four things measured off a generated device, three of which contradicted
what was expected:

* **`nf` fingers leave `nf + 1` diffusions and only `nf` ports.** Four
  fingers label `D0 S1 D2 S3` and the fifth bar carries nothing -- it is the
  dangling internal node the extraction names. A strap working from the
  ports leaves a whole finger out, so this one works from the geometry.
* **Metal1 is already spoken for.** With `viasrc 100 viadrn 100` the gencell
  has carried every diffusion up to metal1 as a full-height bar 0.23 um
  wide. Rails on metal1 shorted all five together, extracted as
  `Xdev0 g g g VSUBS` -- one net for drain, gate and source. Met1 is one
  layer and a crossing is a short, the same sentence the comparator's
  capacitor straps learned about met4. The rails are metal2 over via1.
* **The device instance is not at the origin.** It sits at (1.105, 2.44), so
  the first rails were drawn a micrometre off their bars. DRC caught this
  one, as `via.4a_a`.
* **A square landing pad on a narrower bar is a notch.** via1 wants 0.055 um
  of metal1 around it and the bar gives 0.04, so each via needs a wider
  landing -- but a 0.29 um square leaves 0.03 um steps at its corners, which
  Magic reads as `via.5a - via.4a` while all four KLayout decks call the
  same shapes clean. Widening the bar over its whole height leaves one
  rectangle and no step, and still clears the next bar by 0.19 on the
  0.48 um pitch against a 0.14 minimum.

`rail_heights` refuses at its bound rather than drawing a short when the
finger is too short to hold both rails. Not hypothetical: an input switch
unit is half a micrometre wide, which is exactly that case.

### What it was checked against

Both halves of M7's gate at every size, both flavours. The four KLayout
decks read 0 throughout; Magic reads only its latch-up and well-tap rules,
which is a bare probe device drawn with `guard 0` and no tap at all -- a
real block takes those from its row's guard ring.

| device | fingers x width | extracted | netgen against |
|---|---|---|---|
| probe | 4 x 4.0 um | 4 -> 1 | W=16 and W=4 m=4 alike |
| branch 6 NMOS | 8 x 8.0 | 8 -> 1 | W=64 |
| branch 9 NMOS | 32 x 8.0 | 32 -> 1 | W=256 |
| branch 9 PMOS | 64 x 8.0 | 64 -> 1 | W=512, the widest in the block |

So netgen's parallel reduction sums the fingers back to the netlist's width,
which is the property LVS will rest on.

**Mutation-checked both ways, against netgen because no deck can see
either:** bridging the two rails gives 3 nets against 4, and removing the
strap gives 4 devices against 1.

## Not drawn yet

The input transmission gates, the DAC bottom-plate switches and their
per-branch drivers, and the phase generator. Two things they wait on:

* **The block does not fit at the current split.** The array leaves about
  60 um of width (roughly 5800 um2) against roughly 5200 um2 of drawn device
  and routing plus the comparator's 866 um2 -- near 90% before a supply
  rail. The digital macro hardened into 80 um against a declared 130, so the
  room exists; spending 10 um of it is worth about 65% more free area,
  because 19 array rows need only 63 columns. That is a floorplan decision
  and not this document's.
* **Where the array presents its terminals.** The bottom-plate trunks exit
  right on metal2 at x 268.095..273.195 on a 0.51 um pitch, while the
  top-plate met4 spine is on the left at x 4.62, inside the left dummy
  column. All the free area is on the right.
