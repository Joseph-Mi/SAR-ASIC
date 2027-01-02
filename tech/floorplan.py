"""What each analog block occupies, as one ledger rather than four sentences.

Every block in the analog half checks that it fits before it writes itself --
`input-switch-layout.py` "refuses to write a block that does not fit the analog
strip", and the others say the same. Each of those checks compares **one block
against the whole strip**, so four blocks each passed and together they come to
119% of it. Nobody was wrong; there was no running total.

This is the running total. It exists because the digital half has had one since
M2 -- a hard `DIE_AREA` it was told to over-budget and then closed 50 um inside
-- and the analog half never did. `template.DIGITAL_HEIGHT` records the split
for exactly the reason given there, that a budget checked against a number in
prose is checked against nothing; the same argument applies one level down.

**Budgets are deliberately absent.** A ledger wants an allocation per block,
and allocating one before each block's floor is known is how a budget nobody
can hit gets written down. The floors are being measured; until then this file
records what is *drawn*, with the command each figure came out of, and the
overrun that follows. `budget` is here so the column exists, and is `None`
everywhere, which a test asserts is still true rather than letting an
unallocated block read as a satisfied one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import template


@dataclass(frozen=True)
class Block:
    """One block's row: what it occupies, where that figure came from.

    `drawn` is a bounding box and is the honest quantity for a floorplan
    question, because the array is a solid rectangle across 82% of the strip's
    width -- so what is left is a single column and an L-shaped reading of the
    free space would be the "a free area is not a free rectangle" error this
    project has now made three times.
    """

    name: str
    #: Width and height as drawn, micrometres; `None` until the block exists.
    #: The written GDS's bounding box -- see `BLOCKS` for why not the
    #: generator's own reported extent.
    drawn: tuple[float, float] | None
    #: What produces that figure, so the row can be re-measured rather than
    #: trusted. A footprint with no command behind it is prose.
    source: str
    #: Allocated area, micrometres squared. See the module docstring: `None`
    #: everywhere on purpose until the floors are measured.
    budget: float | None = None

    @property
    def area(self) -> float | None:
        if self.drawn is None:
            return None
        return self.drawn[0] * self.drawn[1]


#: The analog half, every block that is drawn plus the one that is not.
#:
#: The DAC switches carry no footprint because they carry no layout. Their
#: estimates -- 10,699 um2 per drawn finger and 16,718 um2 per micrometre of
#: channel width -- are in `tests/test_dac_switch_area.py`, which is where an
#: estimate belongs: beside the two metrics it came from and the disagreement
#: between them, rather than as a number in a table that reads like a
#: measurement.
#: Every footprint is the bounding box of the **written GDS**, not a generator's
#: reported extent. The two are not the same and the difference is not small: a
#: generator prints `input_switch_place.extent()`, which by construction leaves
#: out the outermost ring allowance on all four sides. For the input switches
#: the two coincide; for the phase generator they differ by 1,096 um2, which is
#: 42% of what its `block` line reports. A ledger that reads generator output
#: therefore understates the half, and understates it unevenly.
BLOCKS: tuple[Block, ...] = (
    Block("cap_array", (199.170, 93.640), "build/layout/cap_array.gds bounding box"),
    Block("input_switches", (135.495, 62.940), "build/layout/input_switches.gds bounding box"),
    Block("phase_gen", (112.900, 23.520), "build/layout/phase_gen.gds bounding box"),
    Block("comparator", (25.770, 33.595), "build/layout/strongarm.gds bounding box"),
    Block("top_switch", (3.440, 11.380), "build/layout/top_switch.gds bounding box"),
    # Routed, DRC clean on all five decks, LVS clean at 205 devices and 117
    # nets matching uniquely, and extracted.
    #
    # `drawn` was held at None on the grounds that recording the box would
    # assert a fit the strip does not have. The concern is right and the
    # remedy inverted it: a row kept out of the total makes `utilisation()`
    # under-report, which is the absent-against-zero confusion this ledger
    # exists to prevent. What asserts the fit is the gate, so the gate is
    # where it is denied -- `tests/test_floorplan_budget.py` now measures
    # 100.9% and fails if the half ever closes without someone saying which
    # block shrank.
    #
    # Leaving it None also left the figure unchecked, because the test that
    # reads a footprint back out of the GDS skips a row without one. It had
    # gone stale at 315.175 um against a block that measures 319.070.
    #
    # 63.785 until the pfet switch rows were put under one guard ring: the
    # allowance a shared pair stops paying twice, less the 1.060 um their
    # rails still need between them, is 3.950 um off the height. The nfet
    # pair could share too and does not -- the gap a ring gives back is also
    # a metal4 routing channel, and sharing both takes the ladder's three
    # channels from 6, 6, 8 tracks to 2, 6, 2 where 13 nets want one.
    Block(
        "dac_switches",
        (281.565, 59.835),
        "build/layout/dac_switches.gds bounding box; make dac-switch-layout",
    ),
    # The rename between the two halves: `dac_b[k]` -> `bit_dac[k]` and
    # `phi_conv` -> `phi_dac`, forced under DFT mode 4. Drawn as two-rail
    # cells rather than a gencell a device, which is what took it from
    # 114.355 x 80.160 to this; DRC clean on five decks, LVS clean at 148
    # devices and 89 nets matching uniquely, extracted, and clean on antenna,
    # maximum density and the floating-metal rules.
    Block(
        "glue",
        (18.180, 21.625),
        "build/layout/glue.gds bounding box; make glue-layout. The height "
        "carries a 1.545 um band of antenna islands above the bus ports: the "
        "twelve nets the macro drives reach their only junction by climbing "
        "to met4, so their gates are unprotected while met3 is etched",
    ),
)


#: What the undrawn DAC switch block is estimated to need, micrometres
#: squared: (per-finger, per-channel-width).
#:
#: Declared here because every floorplan question wants it and this layer
#: cannot compute it -- the figure comes from the drawn input-switch row
#: against the netlisted DAC block, which lives in `sim/`, two layers up. So
#: it is stated here and `tests/test_dac_switch_area.py` asserts the pair
#: against what it measures, which is the arrangement
#: `plates.TIED_DUMMY_UNITS` already uses: a number stated twice is a number
#: that drifts, so the second statement is a test rather than prose.
#:
#: **It is a range because the two metrics disagree, and that disagreement is
#: the result.** Both are densities borrowed from a different block, and
#: `test_no_blocks_density_transfers_to_another_blocks_density` measures that
#: the two blocks in question differ by more than a factor of two on exactly
#: this quantity. An estimate built by borrowing one describes the lender. So
#: the honest reading is "somewhere in here, and nothing says it fits until
#: it is drawn" -- not the midpoint, and not the lower figure.
#:
#: It moved from (10698.788, 16717.682) when the input switches were rebuilt
#: at a wider row -- 111.935 x 80.320 becoming 135.495 x 62.940, which is 462
#: um2 less drawn area for the same devices, so the density it lends fell with
#: it. That the estimate for one block moves when a *different* block is
#: redrawn is the clearest statement of why it is a borrowed figure and not a
#: measurement.
DAC_ESTIMATE_UM2: tuple[float, float] = (10147.886, 15856.856)


def strip_area() -> float:
    """The analog half's area at the declared split, micrometres squared."""
    width, height = template.analog_strip()
    return width * height


def drawn() -> tuple[Block, ...]:
    return tuple(b for b in BLOCKS if b.drawn is not None)


def drawn_area() -> float:
    """Every drawn block's bounding box, summed."""
    return sum(b.area for b in drawn())


def utilisation() -> float:
    """Drawn area over the strip. Above 1.0 the half does not hold its blocks."""
    return drawn_area() / strip_area()


def strip_area_at(digital_height: float) -> float:
    """What the analog half would be if the split moved, micrometres squared.

    The lever the digital half's reserve represents: it closed at 80 um against
    a declared 130, so this is the arithmetic that turns that reserve into
    analog area. Separate from `strip_area` because the declared split is a
    decision and a hypothetical must not be able to pass for it.
    """
    _, height = template.die_area()
    if not 0.0 < digital_height < height:
        raise ValueError(f"a {digital_height} um digital half does not divide a {height} um die")
    width, _ = template.die_area()
    return width * (height - digital_height)


#: Where each drawn block sits in the analog strip: lower-left of the turned
#: block, and its orientation, so a coordinate means the same thing at any
#: orientation.
#:
#: This lives here rather than in `scripts/tile-draft.py` because it is a
#: *result* that more than one thing has to agree with, and a script is not
#: importable. It was stated once in the script and the figure's own packer
#: was asserted against the strip instead -- a shelf packer, which cannot
#: find this arrangement and said the blocks did not fit when they do.
#:
#: Produced by a corner-point search over all 46,080 arrangements of the six
#: blocks, every permutation with and without a quarter turn. Corner-point
#: placement is exact for rectangle packing, since any packing slides down
#: and left until it touches, so that is a search space and not a heuristic.
#: Measured output: do not nudge a coordinate by hand.
PLACEMENT: dict[str, tuple[float, float, str]] = {
    # Chosen for wirelength over every crossing net **including the sixteen
    # that cross to the digital macro**, which the first search left out
    # entirely -- and that omission is what matters here. Weighed on the
    # analog nets alone, the best arrangement puts the DAC switches at the
    # bottom of the strip, some 126 um from the half that drives them, with
    # the array between: DD-13 forbids routing over the array, so `dac_b` --
    # ten of the sixteen -- would have had to go round it. Weighed with the
    # macro, the DAC sits against the strip's top edge, 1.9 um from the pins
    # that feed it, and the half-perimeter wirelength falls from 6850.7 to
    # 5503.8 um at the same height and the same width.
    #
    # The corner-point search cannot reach this arrangement, which is worth
    # knowing before trusting it again: it places each block at the lowest
    # free corner, so a block can only sit high if everything else is placed
    # below it first, and "DAC on top" is outside the class it enumerates.
    # Exact for the packing it explores is not exact for the problem.
    #
    # Clearances are per-pair and measured. The array-to-input-switches
    # 0.215 is a measured figure and is the gap, not a floor to raise: forced
    # to the 0.380 implant rule the strip does not close at all, which the
    # search twice reported as "nothing fits".
    # LIFTED 1.0 um OFF THE DIE EDGE, TO OPEN THE ANALOG PADS.
    #
    # `ua[0..2]` are met4 pads 0.9 x 1.0 um at y 0.5, at x 152.26, 132.94
    # and 113.62 -- all three inside this block's footprint, which nothing
    # noticed until a net was asked to reach one. The band under the array
    # is free of met4 for the whole width of the die, so a corridor along
    # the bottom edge is legal; what caps it is this block's own plates,
    # whose lowest `capm` sat at y 0.940. Three met4 wires at the minimum
    # rules need 3 x 0.300 of wire and 2 x 0.300 of space = 1.500 um, and
    # all three nets must run east past x 199.170 before they can turn,
    # because DD-13 forbids going north over the array. At 0.940 the band
    # held two of the three.
    #
    # One micrometre is what the third costs: the band becomes 1.940 and the
    # arrangement is otherwise untouched. The strip has 6.455 um of slack
    # above `glue`, so this spends about a sixth of it.
    #
    # Only this block and the DAC switches move. The band's ceiling is this
    # block's plates alone -- `input_switches` and `phase_gen` do not overlap
    # it in x, and their own met4 starts at 53.765 and 83.700 -- so lifting
    # them would buy nothing and cost the clearances they were measured at.
    "cap_array": (0.0, 1.0, "R0"),
    "input_switches": (199.385, 0.0, "R0"),  # 0.215; measured clean abutted
    "phase_gen": (199.845, 64.315, "R0"),  # clears the array by 0.380 in x
    # Follows the array up, to keep the 0.380 it was measured at: the array
    # now tops out at 94.640. Its own top edge goes to 154.855, still clear
    # of the strip's 160.760.
    "dac_switches": (0.0, 95.020, "R0"),  # top edge 1.9 um from the macro
    "comparator": (281.945, 94.020, "R0"),
    "top_switch": (308.095, 94.020, "R0"),
    # Ranked rather than chosen. Of the 67 positions that hold the box at the
    # 0.380 implant clearance -- both orientations, on the grid of every
    # block edge -- this is the cheapest by the block's own nets, and by a
    # factor of 25.6 over the worst: twelve go up to the macro (`dac_b[9:0]`,
    # `force_en`, `force_hi`), eleven go left to the DAC switches
    # (`bit_dac[9:0]`, `phi_dac`) and one goes to the phase generator.
    #
    # The ranking put it flush with the strip's top edge, at y 140.520, on
    # the argument that the twelve crossing to the digital half would then
    # pay nothing to reach it. That is a net-length argument and it ignores
    # that a net has to *turn*: with no gap, the only way out of the top face
    # is straight up, with nowhere to spread twelve onto a pitch, jog one
    # around another or land a via. A 0.380 gap is not a channel either --
    # measured on the DAC's stripe corridor, met4 at 0.30 wide with 0.30
    # spacing does not fit a lane in it.
    #
    # So it keeps a channel on both sides instead: the comparator tops out at
    # 127.615 and the strip ends at 160.760, which leaves 6.455 um below and
    # 5.065 above, about eight met4 tracks on the thinner side. It costs the
    # twelve macro-bound nets 5.07 um each, and it is the deliberate trade.
    #
    # The two were 6.455 and 6.450 until the block grew 1.385 um for its
    # antenna islands. Evening them up again -- y 133.375 -- routes and then
    # FAILS DRC, four met1.2 and two via.4a, because a met1 route then passes
    # 0.095 um from `dac_switches`' met1; at 134.070 the tile is clean on all
    # five decks. Symmetry was the means and a channel is the end, so the
    # block stays where the tile is clean.
    # Horizontally nothing moved: still 0.380 from the DAC switches' right
    # edge, so the eleven that leave pay one clearance, and `phi_conv` pays
    # 52.685 um and is one net.
    "glue": (281.945, 134.070, "R0"),
}


def gds_stem(block: Block) -> str:
    """The file a block's footprint was measured from, from its own `source`.

    The ledger calls the comparator `comparator` and its layout lives in
    `strongarm.gds`, so a placement keyed by one and a file named by the
    other is two names for one block -- which is how the witness test first
    failed with `KeyError: 'comparator'`. The ledger already records the
    path it measured, so the stem is read from there rather than mapped in a
    second table that can disagree.
    """
    match = re.search(r"([\w.]+)\.gds", block.source or "")
    if not match:
        raise ValueError(f"{block.name} has no .gds in its source: {block.source!r}")
    return match.group(1)


def placed() -> list[tuple[str, float, float, float, float]]:
    """Each drawn block as (name, x0, y0, x1, y1) in strip coordinates.

    A quarter turn swaps the footprint, which is why this is derived rather
    than written down a second time.
    """
    out = []
    for block in drawn():
        x, y, orientation = PLACEMENT[block.name]
        w, h = block.drawn
        if orientation in ("R90", "R270"):
            w, h = h, w
        out.append((block.name, x, y, x + w, y + h))
    return out
