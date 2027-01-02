# The tile's power delivery

What connects the shuttle's supply to the two halves of this tile, why none of
it existed until M9, and what each claim was measured with.

## The gap, and why every gate was green

Measured on the routed tile at the start of M9, before any of this:

| | state |
|---|---|
| analog `vdd` / `vss` | routed across 5 and 7 blocks; `crossing_nets` reported `elsewhere = ()` for both, so neither had a party outside the analog strip |
| the macro's grid | four metal4 straps at x 21.96–23.56, 25.26–26.86, 175.56–177.16, 178.86–180.46, each the macro's whole height, labelled `VPWR` and `VGND`, tied to the tile by nothing |
| the tile's supply pins | none at all |

Three electrically separate things. Ground was **one name on two disjoint
conductors**, which an extraction reads as an open; supply was **two names on
two disjoint conductors**, which reads as two unrelated nets. The tile passed
DRC on five decks, LVS uniquely, the boundary grader, connectivity, quality
and a 90-minute antenna run in that state, because **no gate asked whether a
supply reaches a pin**.

## Why nobody had drawn them

The record said the platform paints the stripes at submission. It does not.
The specification offers `magic_init_project.tcl` as "a quick way to get
started" and then has the project save "the resulting GDS file in the gds
folder, and the LEF file in the lef folder" — it is an **init** script, run
once by a designer to draw and label the stripes, which are then built on.

Nothing at submission could do it instead, because nothing at submission knows
where a project's own supplies are. Three facts already measured in this
repository point the same way and had been read the other way round: all four
analog templates declare `SPECIALNETS 2` with **no geometry** and no supply
among their pins, the LEF the shuttle reads is the project's own, and the
extent rule exists so the tiles above and below can join.

A template that names power without drawing it is a template expecting the
geometry from the project.

## What is drawn

```
  VDPWR   x 191.000 .. 193.940   y 5.000 .. 220.760   2.940 x 215.760 um
  VGND    x 195.000 .. 197.940   y 5.000 .. 220.760   2.940 x 215.760 um
```

Every figure is derived rather than typed:

* **x** from `stripe_lanes.STRIPE_X`, the corridor the DAC's metal4 lanes were
  cut to open, so moving a stripe moves the lane and the gate with it.
* **width** from this project's own electromigration budget
  (`model/pdn.width_for_current`), 2.940 um against the platform's 1.2 minimum
  and the script's 2.0 — so the drawn figure is wider than both and the
  narrower two are what a gate holds it against.
* **y** from the die: 5 um clear at each end against a bound of 10.
* **which net on which stripe** follows the platform's own example,
  `POWER_STRIPES { VDPWR 1um  VGND 4um }` — supply at the lower x. A
  convention and not a rule, and worth following so a reader comparing this
  tile against the example does not have to notice a swap.

**The pin rectangle is the whole stripe.** The specification allows the drawn
metal to be any shape and holds the *pin* to the extent rules, so a pin that
is a small square complies with none of them — which is what a signal port
gets here, and is wrong for these.

## How each half reaches them

Both joins are the tile router's, not hand-drawn metal. The analog supplies
were already whole, so each needed exactly one join, and the measurement said
where from: the nearest metal4 on those nets sat **41.725 um** and
**62.935 um** east of the lane, behind **56 metal4 routes that all stop dead
at x 198.240** — the lane's edge plus metal4's spacing. Drawing that by hand
is a collision search, which is what the router already is; DD-20 is in
`CLAUDE.md` because three hand-drawn repairs shorted ten bit lines to a trunk
while reporting COUNT 0 on five decks.

```
  analog half   a drawn via farm per stripe, 8 rows x 7 cuts = 56 cuts:
                  VDPWR  pad x 191.080..193.860  y 110.690..113.810
                  VGND   pad x 195.080..197.860  y  59.940.. 63.060
                0.000 um2 of metal4 joined outside either stripe, and
                0.000 um2 of via3 under either stripe OUTSIDE its farm
  digital half  route metal4 over y 160.760 .. 161.150 on each strap
                VPWR's polygon and VGND's share 0.000000 um2
```

**The analog routes land on the farm's metal3 pad, not on the stripe.** That
is what puts the farm in the current's path by construction rather than by
hoping the router chose the same spot: since no via3 sits under a stripe
outside its farm, the 56 cuts are the only way between the two layers there.

It also means the route puts **no metal4 in the lane at all** — 1268.6688 um2
of metal4 in the lane, and 1268.6688 of it the stripes. The lane check used to
need an exemption for the two via3 pads a supply landed with, and recorded a
soft spot it could not close: geometry cannot tell a pad carrying `vdd` inside
the `VDPWR` stripe from one inside `VGND`'s, and the second is a dead chip. The
farm closes it by removing the case, so that check is an equality now.

The straps were measured to be reachable before any of this was written: each
runs down to exactly y 160.760, the macro's own edge, with **0.000 um2 of
metal4 in the 6 um below it**. That is the same fact `macro_shapes` already
records for the macro's sixteen signal stubs.

## The via farm

A cut is fixed in size — the process etches one geometry and fills it, so a
wider hole is not an option and only the count varies. Current between two
layers is therefore a **count**, not a width, and the 2.940 um the stripe was
sized to says nothing about what gets down off it.

```
  one via3 cut    0.48 mA   electromigration, PDK technology LEF
                  8.0 ohm   LEF `RESISTANCE 8.0`, Magic `contact via3 8000`
  one cut at 20 mA          41.7x the current limit
                            160 mV, 1.60x this project's whole V_PDN_DROP
  56 cuts at 20 mA          0.4579 mA worst cut, 2.857 mV
```

So the single via3 the first routed tile landed with failed **both** laws
independently, and the IR half was new — nothing had read a via's resistance
until the farm needed it.

**Why 56 and not 42.** `pdn.vias_for_current` divides the current by a cut's
limit, which assumes every cut carries the same. A via array does not: it is a
ladder, the two metal layers its rails and each row of cuts a rung, and current
entering the upper rail prefers the first rung it meets because every later one
costs two traverses of sheet metal. The closed form is `u * coth(u)` with `u`
the array's length in units of

    lambda = sqrt(via_ohm / (2 * sheet)) = sqrt(8.0 / 0.112) = 8.4515 rungs

**`lambda` does not depend on the pitch or on how many cuts are in a row** —
widening a row divides the rung and the rail resistance by the same factor — so
widening an array is free of crowding and lengthening it is not. That is the
whole design rule, and it is why the farm takes every cut its stripe can cover
(7, from via3's 0.065 metal4 enclosure) before it grows an eighth row.

At 6 rows of 7 the worst cut carries 0.535 mA against 0.48, 11% over. The count
is a fixed point rather than a division, because adding rungs adds crowding, and
it solves at 8 rows — 56 cuts, crowding 1.2822, foot 2.780 x 3.120 um.

**Two things this cost, both the recurring shape.** `foot_columns` first read
`tt.POWER_STRIPE_WIDTH_DRAWN`, the platform init script's 2.0 um, instead of the
2.940 these stripes are drawn at. That gives 5 cuts across where 7 fit, and a
narrower farm does not fail — it needs **105** cuts instead of 56, because
crowding grows as it lengthens. A figure correct for the layer it came from and
wrong for the one it was read into, for the sixth time in this project.

And the metal3 enclosure is stated as **two** numbers, not one: 0.06 all round
and 0.09 in one direction (`ENCLOSURE BELOW 0.06 0.09`; `via3.4` and `via3.5`).
Grown by 0.06 both ways the pad draws perfectly well and fires sixteen
`via3.5` violations, four at each corner of each farm, each exactly the missing
0.03 um. `VIA3_METAL3_ENCLOSURE_CORNER` had been declared in `tech` and asked of
nothing until this.

**Where a farm may sit is not free.** Searched over the drawn tile for a band of
each stripe clear of every other net's metal3 and via3: `VGND` has 64.5 um of
clear band through the analog strip, and **`VDPWR` has none at all below
y 110**, because the capacitor array's twelve metal3 trunks run under its x
range. Its widest band in reach is 4.63 um between the DAC's metal3 crossings,
which takes a 3.12 um foot with 1.5 um to spare. `FOOT_Y` is the measurement;
`tests/test_via_farm.py` re-runs the constraint.

**Gated, and mutation-checked both ways.** A second via3 on a stripe away from
its farm fails `test_the_farm_is_the_only_path_between_the_stripe_and_metal3` —
the defect that matters, because drawing 56 cuts proves nothing if the current
found one cut of its own elsewhere. A deleted cut fails
`test_every_planned_cut_is_drawn`. The tile was restored byte-identical after
each.

## Two rules that had to learn whose net they protect

**The lane ban.** `_bar_the_supply_lane` makes the whole corridor an obstacle
on metal4 for every net, so applied to a supply it sealed that supply away
from its own pin: the two nets that *must* reach into the lane were the two
that could not. That is DD-13 applied to the top plate all over again, in the
same file — a rule protecting a net from everything else, turned on the net it
protects.

It was first fixed with a waiver, `_free_a_supply_its_own_stripe`, giving back
that net's own landing window and nothing wider — not the whole lane, which
would let `vdd` run metal4 alongside `VGND`'s stripe, and not the part above
the strip, which crosses the hardened macro.

**The via farm retired the waiver rather than tuning it**, and that was not
why the farm was built. A supply lands on the farm's metal3 pad now, so it
does not want metal4 in the lane at all: the ban needs no exception and the
two nets reach in on a layer nothing is painted on. A rule that needs an
exemption for the one case it was aimed at is a rule aimed one layer too high.

**The boundary grader.** With the straps joined it reported two welds,
`macro:VPWR = vdd` and `macro:VGND = vss`, each being the macro's rail on the
same node as every analog block's terminal — the connection the tile exists to
make. Folding the supplies into `carries` **renames** them rather than waiving
them, so a signal welded to a supply is still caught and now reads under the
right name.

## The three vocabularies

The tile holds all three at once and nothing else can see all three: `tech/`
knows what the shuttle bonds but not what this project calls its nets,
`layout/` may not import `sim/` and `sim/` may not import `layout/`, and the
macro's rail names come from the sky130 standard cells. `reference` is the one
layer both halves may read, so `interface.PLATFORM_RAIL` and
`interface.MACRO_RAIL` live there.

| this project | the shuttle bonds | the macro calls it |
|---|---|---|
| `vdd` | `VDPWR` | `VPWR` |
| `vss` | `VGND` | `VGND` |

A table and not a rule. `VGND` and `vss` are the same rail spelled
differently; `VPWR` and `VDPWR` differ by one letter and are the standard
cells' rail and the platform's pin. Anything deriving one name from another
gets supply right by luck and is one rename away from tying the analog half to
ground — a dead chip that passes DRC, because merged metal of two supplies is
one legal polygon.

## Gates, and what each is evidence of

| gate | result |
|---|---|
| `make drc-tile` | clean on all five decks |
| `make tile-lvs` | 466 devices / 234 nets, unique, 0 opens, 0 shorts |
| `make tile-boundary` | 0 opens, 0 welds, macro identity matches, 0 um2 foreign metal |
| `make route-connected` / `route-quality` | both pass |
| `make tile-density` | metal4 6.25% -> 7.87% against a 60% rule |
| `make tile-antenna` | 2 known, none new, none worse; both controls identical to six digits |
| `tests/test_power_stripes.py` | 13 tests: extent, width, spacing, labels, the pin, the short check, the rail tables |
| `tests/test_via_farm.py` | 10 tests: the sizing from the model, the worst cut, the IR, where a farm may sit, every cut drawn, the farm being the only path, the route reaching the pad |

Two mutations, because both of these gates were written or changed in the same
sitting as the thing they grade:

* A metal4 bar laid across **both** stripes must fail the short check. It
  reports 636.206 um2 of foreign metal. `build/pwr/mutate.py`.
* A metal4 bar welding a signal to the macro's ground strap must fail the
  boundary grader. It reports `dac_b[1] (...) = vss (sar_top.VGND,...)` —
  `sar_top.VGND` inside `vss`'s party list, which is the rename working, and
  the weld reported. `build/pwr/weldmutate.py`.

**The first version of the short check could not fail.** It asked whether
`(met4 & window) - window` was empty, which is empty for every input there is
— arithmetic on its own argument. A bar across both supplies passed all ten
tests. It asks the merged metal now, via `interacting`, so metal joined to a
stripe comes back as part of its polygon.

## What is still open

* **The stripes are fed at one end.** `model/pdn.py` puts a stripe fed from
  one end at 192 mV of IR drop against a 100 mV budget and both ends spread at
  24 mV, so where the shuttle's grid lands on the tile decides this and that
  is not a fact this project has. The electromigration figure — the one that
  binds, since the whole current passes the narrowest point whatever the feed
  does — is already met by the 2.940 um width.
* **The macro is fed on one strap per rail.** Its four straps are tied by its
  own internal grid, so one is electrically sufficient; feeding both ends
  would halve the drop across that grid and has not been measured.
* **Both stripes are fed at one end.** `model/pdn.py` puts a stripe fed from
  one end at 192 mV of IR drop against a 100 mV budget and both ends spread at
  24 mV, so where the shuttle's grid lands on the tile decides this and that
  is not a fact this project has. The electromigration figure — the one that
  binds, since the whole current passes the narrowest point whatever the feed
  does — is already met by the 2.940 um width.
* **The macro is fed on one strap per rail.** Its four straps are tied by its
  own internal grid, so one is electrically sufficient; feeding both ends
  would halve the drop across that grid and has not been measured.
