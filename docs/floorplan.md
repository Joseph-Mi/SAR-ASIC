# Floorplan budget

How the tile is divided between the two halves, decided before either is drawn.

The digital macro's size is not discovered, it is *assigned*: LibreLane is given
a hard `DIE_AREA` and has to fit. The alternative is finding out at M8 how large
it grew, by which point the analog layout it has to share a tile with has been
hand-drawn for weeks. That is the whole reason this is an M2 artifact and not an
M8 one.

![The tile's area, by half and by block](img/floorplan.png)

Every quantity in that figure is read at draw time from whatever measured it
-- the die and the pins from the vendored DEF, each analog block's size from
the bounding box of the GDS that block writes, the digital shares from a
hardened run -- because this document has twice carried a number that nothing
could contradict. Two things it deliberately does not claim: the arrangement
inside the strip is a shelf pack drawn for scale and not a placement, and the
digital segments are synthesis shares scaled onto the measured placed total,
which is a proportion and not a footprint. Redraw it with
`make readme-figures`; `make readme-figures-check` says when it has gone
stale.

---

## What the tile actually is

From the vendored template, `layout/tt_analog_2x2.def`:

    DIEAREA ( 0 0 ) ( 334880 225760 )        units: 1/1000 um

so **334.88 x 225.76 um**, and every pin in it sits on one of two edges:

| Edge | Pins | Layer |
|---|---|---|
| top | `clk`, `ena`, `rst_n`, `ui_in`, `uio_in`, `uio_out`, `uio_oe`, `uo_out` | met4 |
| bottom | `ua[0..7]`, of which the first six are usable | met4 |

That decides the orientation before any area is counted: **digital at the top,
analog at the bottom**, because each half's pins are on its own edge and routing
one half's signals across the other is how both halves get worse.

Power is not in the template. It is ours to draw, as vertical met4 stripes at
least 1.2 um wide running from 10 um above the bottom to 10 um below the top, so
the stripes cross *both* regions and neither half may treat met4 as its own.
Met5 is forbidden to the whole project, not only to the analog half: the
platform's own wording is "you are not allowed to use the metal 5 layer in
your design, as it's used by Tiny Tapeout's power grid". This document said
"analog may not use met5 at all", which reads as a constraint on one half and
let a LibreLane run put two horizontal met5 straps in the digital macro's
PDN. Signals never reached met5 at that utilisation, so the cost was entirely
in the power grid -- `PDN_MULTILAYER: false` and `RT_MAX_LAYER: met4` are
what make a run compliant.

### The permitted minimum width is not a width this project can use

1.2 um is a *drawing* rule: it says what the process will etch, not what a
wire will survive. Two laws decide the second question and the process states
both -- in the technology LEF, because **no DRC deck states a current rule at
all**, so a stripe too narrow for its current is clean on all five decks.

At `max`, met4 is 0.056 ohm/sq and averages 6.8 mA per micrometre of width at
a junction temperature of 90 C. Against this project's own declared budget --
`I_PDN_DROP` 20 mA, `V_PDN_DROP` 100 mV:

| | at 1.2 um | width 20 mA needs |
|---|---|---|
| electromigration | carries **8.16 mA**, 2.45x over | **2.94 um** |
| IR drop, fed one end | **192 mV**, 1.92x over | 2.30 um |
| IR drop, fed both ends, spread load | 24 mV, inside | -- |

**Electromigration binds, and it is the one of the two that no floorplan
decision can soften:** the whole current passes the narrowest point whatever
the feed looks like, while the drop figure moves by eight times depending on
where the platform's grid lands on the tile -- which is not a fact this
project has. So the stripes are **at least 2.94 um**, or there are three of
them per net; and bringing 20 mA down from met4 takes **42 via3 cuts**, at
0.48 mA a cut, which is the usual way a compliant width still fails.

The laws are `model/pdn.py`, their four feed factors checked against a solved
ladder rather than asserted, and the numbers are read from the process by
`sky130.conductor()`. The LEF's unit is established rather than assumed: it
states `RPERSQ 0.056` where Magic states `resist (allm4)/metal4 56`, and the
two agree across all three corners, which one number alone could not show.

---

### What the supplies are called, which looked like a contradiction

The stripes above carry three names and the platform states them twice,
differently. The analog specification, the shuttle's Verilog template and the
Magic script that draws the stripes all say `VGND`, `VDPWR` and -- on the
3.3 V templates -- `VAPWR`. The vendored DEF says `VGND` and `VPWR`. This was
recorded as two upstream repositories disagreeing, to be settled against
whichever shuttle was targeted, and it was treated as an M9 blocker.

It is not a disagreement, because **the DEF does not place power.** All four
analog templates, 1x2 and 2x2 and both `_3v3` variants, carry the identical
block

    SPECIALNETS 2 ;
        - VGND + USE GROUND ;
        - VPWR + USE POWER ;
    END SPECIALNETS

with no geometry under either name, and none of the 51 `PINS` is a supply.
The names are declared and nothing is drawn beneath them, which is the same
thing this document says one paragraph above: power is not in the template.
What the platform's Magic script does is read the file for -- its own comment
-- "the pin positions", and then paint and label met4 itself, from

    set POWER_STRIPES {
        VDPWR 1um
        VGND  4um
    }

with `VAPWR` on a commented line for the 3.3 V templates. So `VPWR` never
reaches a submitted layout, and there is nothing for a project to choose
between: the Verilog ports, the specification's pin list and the labels on
the drawn metal are one set of names.

`VPWR` is the sky130 standard cells' own rail name -- what a digital tile's
PDN is built out of -- inherited by an analog template that places no PDN. It
is the error shape this project keeps meeting: a name read out of the
authoritative-looking file, correct for the layer it came from and wrong for
the one it was read into, exactly like `capm.11`'s three values and the MiM's
absent area rule. What makes it stay resolved is that the claim it rests on
is a reading rather than a memory -- `template.special_nets()` parses the
block and `tech/tests/test_template.py` asserts both that the entries carry no
geometry and that a refresh adding geometry would be noticed.

---

## The split

    digital   334.88 x 65.00   at the top
    analog    334.88 x 160.76  at the bottom

`DIE_AREA` for the digital macro is therefore `0 0 334.88 65.00`.

### Why 65

**This was 130 um, and 130 was never measured.** It came from the table below,
whose "digital used" column is a *synthesis estimate* inflated by a guessed
placement factor -- and the inflation was guessed at 1.4x where the hardened
design measures 1.57x, so the one column the split turned on was both
estimated and wrong. The table is kept because its analog half is sound and is
still the reason the array's shape is what it is; its digital column is not a
measurement and should not be read as one.

| Digital height | Digital used (ESTIMATE) | Analog left | Array rows it holds | Width they need |
|---|---|---|---|---|
| 110 um | 91% | 115.8 um | 39 grouped / 32 interleaved | 88 / 130 um |
| 130 um | 77% | 95.8 um | 32 grouped / 27 interleaved | 108 / 151 um |
| 140 um | 72% | 85.8 um | 29 grouped / 24 interleaved | 117 / 172 um |

What replaced it is ten compliant hardens of `sar_top`, from 80 um down to
60, measured rather than estimated, in `hdl/openlane/height_baseline.txt`.
Every height from 80 down to **60.96** closes on all six signoff gates; 60
fails global routing, twice, because the floor is a standard-cell row quantum
-- `floor((H - 12) / 2.72)` rows of sky130_fd_sc_hd's site, so 60.96 is the
smallest die holding 18 rows.

**65 and not the 60.96 floor**, because M2's rule is to over-budget this half
deliberately: 65 holds 19 rows (`floor((65 - 12) / 2.72)`) and leaves one for
the RTL to grow into, which is the only margin the digital half has. Going
lower than the floor is not possible, and going higher is capped by the
channel above the macro: the DAC switches end at y 153.855, so the band
between them and the macro is 160.76 - 153.855 = **6.905 um** at 65, where at
70 it would have been 155.76 - 153.855 = 1.905 um, too narrow for the sixteen
nets that cross it. The seven drawn analog blocks are 99.0% of the strip at 65
(the figure `tech/template.py` records for that split; it was not recomputed
for this document). The 61.9% this paragraph used to quote, at 70, was already
stale there.

**The array does not grow into the taller strip**, and that is a decision
rather than an oversight: `array_place.placement` maximises rows to minimise
columns, so an unbounded array fills whatever the split leaves it, and at
the 70 um split's 155.76 um it came out 124.17 x 154.84 -- 99.4% of the strip height, 0.92 um of
vertical margin, where DD-13 requires a double guard ring. The taller array is
arguably better *placed*, since 124 x 155 is nearly square and DD-17 says a
square array makes a gradient shortest in both directions; it is not taken,
because changing the array's shape re-opens the DRC, the conductor extraction
and the PEX that DD-17's amendment was settled on, to buy gradient margin
nothing has asked for -- and that amendment's own finding is that routing
bound and the gradient did not. `template.ARRAY_HEIGHT_BUDGET` holds the array
at the height it was verified at.

The analog column is rows rather than a percentage of area, because area was
never what bound: the strip is three times as wide as it is tall, so the height
decides how many rows the array gets and the width then has room to spare at
every split in the table. Grouped and interleaved are the two placements, and
they differ because the pitch does -- see the array's shape below.

These two are the bounds, not the drawn array: DD-17's amendment scatters in
chunks of sixteen slots, which sits between them. It needs no separate column
because `array_place` sizes the field from `pitch_x`/`pitch_y`, which take the
unit's side and not the permutation -- so every placement is laid out on the
conservative pitch, the one that assumes a branch boundary at every step.
Drawn, the array comes to 71 columns by 17 rows **at every block size**, which
is why changing the placement cost no area.

The headroom belongs on the digital side because that is the side whose
requirement is a guess. The analog requirement is arithmetic once the unit's
size is settled: the count is fixed by resolution and the pitch by the
process. The digital requirement is an estimate built on an estimate, and it
is the one that will move.

The unit's size is the caveat, and it is not settled. It was written down as
the smallest the process would draw and it is not that: no rule either DRC
deck runs states a minimum *area* for the MiM, the only size rule is a
minimum width, and the device's own model defaults to a micrometre each way.
A smaller unit matches worse, so it is a matching decision with an area
consequence rather than the other way round, and until it is made
deliberately this table's analog column moves with it.

---

## Where the numbers come from

Everything below is either **measured** or **assumed**, and the difference
matters when re-checking this.

**Measured.** The synthesized cell area of the one module that exists:

```bash
LIB=$PDK_ROOT/$PDK/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib
yosys -p "read_verilog hdl/rtl/sar_fsm.v; synth -top sar_fsm; \
          dfflibmap -liberty $LIB; abc -liberty $LIB; stat -liberty $LIB"
```

Over half of it is sequential, which is the part that will not shrink: the
conversion result, the settled word and the index counter all have to be held.

**Assumed, and still to re-check:**

- *The whole digital half costs several times the FSM.* Still to come are the
  register file, the clock divider, the DFT multiplexing and the TinyTapeout
  wrapper. The multiplier used here is deliberately pessimistic.

**Measured, and not assumed.** Place-and-route's utilisation is read per die
height out of the committed harden baseline, which sits beside the config that
produced it, so it is a measurement of this macro rather than a guess about
small macros in general.

What the array asks the floorplan for is 2.43 times its plate area with each
branch grouped and 3.49 times with the branches interleaved. Dummy ring,
inter-cell spacing and the keep-away a power stripe needs account for all of
it, which is why both figures are quoted off the keep-out rather than off the
block. `docs/model.md` has the raw figure.

## The array's shape, which is what binds

Not its area. And the number here was an estimate until the process's own rules
were read: it said a square array plus a dummy ring came to roughly 76 um on a
side, and the rules say **97.00 um**, or 99.68 um once unrelated metal is held
off the plates. Against a 95.8 um strip that does not fit, so the estimate was
wrong by twenty-three micrometres in the direction that does not announce
itself.

What fits is the same array not drawn square -- 30 rows of 35 columns inside
its ring rather than 32 of 32, 108 um wide in a strip with 334.88 um of width
to give. The cost is not area. It is that a gradient across the die is no
longer the same length in both directions, so a placement scheme cancelling it
has a long axis and a short one to treat differently.

Both figures above are bounds on the compact side, not layouts. The narrow
pitch is what two units of one branch get, so claiming it for a whole row
claims that no branch boundary falls on that row -- which no placement of ten
branches manages. The dummy ring never gets it at all: a dummy carries no
charge, so it is tied off on its own, its bottom plate is a separate polygon,
and the step across it is the wider one however the branches inside are
placed. That ring is the whole of the 3.9 um by which the compact square
array misses.

Two numbers rather than one throughout, because the pitch depends on something
that is not a property of the capacitors: units of one branch sit on a single
bottom plate and step at the plate-to-plate spacing, 2.84 um; units of
different branches are different nets, so the metal under them is two polygons
that must be apart *as metal*, and the step is 3.48 um. Grouping each branch is
therefore the compact array and interleaving them is the matched one. A
common-centroid scheme interleaves on purpose -- so the gradient it cancels is
paid for in rows, and at this split it costs six of them.

`tech/sky130.py` declares the rules and the arithmetic, `tech/tests/test_drc.py`
holds them to the two decks the DRC script runs, and
`model/tests/test_footprint.py` holds the array to this strip. Nothing above is
restated in either.

---

## When to re-derive this

- LibreLane reports a utilisation far from the committed baseline's
- A digital block lands that is not small next to the FSM
- The resolution changes, which moves both the array's area and its side
- A capacitor rule changes under a PDK bump, which the rule tests report as a
  disagreement with what `tech/` declares rather than as a DRC failure weeks later
- The vendored template moves, which is visible as a diff in `layout/`

Re-deriving is cheap. Discovering at M8 that the macro does not fit is not.
