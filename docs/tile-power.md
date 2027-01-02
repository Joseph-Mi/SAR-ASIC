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
  analog half   one via3 per stripe:  VDPWR (193.480, 21.000)
                                      VGND  (197.400, 12.880)
                0.000 um2 of metal4 joined outside either stripe
  digital half  route metal4 over y 160.760 .. 161.150 on each strap
                VPWR's polygon and VGND's share 0.000000 um2
```

The analog routes **approach on metal3 and come up through the stripe**, so
each stripe's merged polygon is still exactly the stripe — which is why the
short check below stays a real check rather than being relaxed to accommodate
the fix.

The straps were measured to be reachable before any of this was written: each
runs down to exactly y 160.760, the macro's own edge, with **0.000 um2 of
metal4 in the 6 um below it**. That is the same fact `macro_shapes` already
records for the macro's sixteen signal stubs.

## Two rules that had to learn whose net they protect

**The lane ban.** `_bar_the_supply_lane` makes the whole corridor an obstacle
on metal4 for every net, so applied to a supply it seals that supply away from
its own pin: the two nets that *must* land in the lane were the two that could
not. `_free_a_supply_its_own_stripe` gives back that net's own landing window
and nothing wider — not the whole lane, which would let `vdd` run metal4
alongside `VGND`'s stripe, and not the part above the strip, which crosses the
hardened macro. One rectangle serves the terminal, the cells given back and the
shapes a route may stand on, because three that can disagree is how a net gets
a terminal it is not allowed to reach.

This is DD-13 applied to the top plate all over again, in the same file: a rule
protecting a net from everything else, turned on the net it protects.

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
| `tests/test_power_stripes.py` | 13 tests: extent, width, spacing, labels, the pin, the short check, the rail tables |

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
* **The taps are one via3 each, against 42 the budget asks for.** Read from
  the PDK's own technology LEF: `sky130.via_current_limit("via3")` is
  **0.48 mA a cut**, so `pdn.vias_for_current(20 mA, 0.48)` is **42**. Each
  stripe presently brings the analog half down on a single cut — which is
  word for word the failure `pdn.vias_for_current`'s own docstring names:
  "a wide stripe landing on a single via is the usual way a compliant width
  still fails". No DRC deck states a current rule, so all five call it clean,
  and this is the same shape as the electromigration finding that sized the
  stripe in the first place.

  What it needs is a via farm at each landing rather than a cut: 7 cuts fit
  across a 2.940 um stripe at a 0.400 um pitch inside via3's 0.065 um metal4
  enclosure, so 42 cuts is 6 rows and a foot about 2.940 x 2.600 um. The
  room exists -- the router found a clear via3 site at each stripe already.

  **The figure to size against is a judgement and is stated rather than
  derived.** `I_PDN_DROP` is "a budget for everything the project switches at
  once", which is dominated by the digital half, and nobody has measured how
  that 20 mA divides between the two halves. Sizing each tap for the whole
  budget needs no such measurement and is the conservative reading; using a
  smaller figure for the cuts than for the width the stripe was drawn to
  would be incoherent.
