"""The running total the analog half never had, and what it currently says.

Four blocks are drawn and each checked that it fits before writing itself --
against the *whole* strip, which is why four passing checks sum to 119% of it.
This file is the check none of them could be: one total, against one box.

**It pins the overrun rather than demanding it close.** 1.190 is where the half
stands today, and a gate asserting 1.0 would be red on arrival and would hold
every other branch hostage to a floorplan decision nobody has made yet. So the
figure is recorded the way `threshold_baseline.txt` records an expensive
measurement: asserted as what it is, with a bound that fails if it gets worse.
Closing it is then a deliberate edit that makes this test fail and get updated,
which is the behaviour wanted -- the number moving silently is not.
"""

from __future__ import annotations

import itertools
import math
import pathlib
import sys

import pytest

sys.path[:0] = ["tech", "reference"]

import floorplan  # noqa: E402
import template  # noqa: E402

#: Where the half stands at the declared split, and the direction that is
#: allowed to move.
#:
#: **1.190 sat here first and was too low, in two ways at once.** It read the
#: phase generator at 159.74 x 16.43 -- the generator's own reported extent,
#: which leaves out the outermost ring allowance and understates that block by
#: 1,096 um2, 42% of what it prints -- and it omitted the top switch entirely,
#: which is drawn, is 39.1 um2, and had no row. Both are now read as the
#: written GDS's bounding box, which is the only figure a floorplan question
#: can use.
UTILISATION = 0.891


def test_the_analog_half_holds_the_blocks_now_drawn_again():
    """The statement the per-block checks could not make.

    Not a prediction and not a budget: the sum of **seven** measured bounding
    boxes against one measured strip.

    **This assertion has now run both ways twice, and the direction is the
    result rather than the bug.** It began as "does not fit" at 122.5%, was
    inverted when two measured changes closed it -- the array's rows stopped
    reserving a metal1 lane per branch (-7,023 um2) and the digital half came
    down from an unmeasured 130 um to a measured 70 (+20,093 um2) -- and is
    inverted back here, because the sixth block is drawn now and the half
    does not hold it. 122.5% -> 61.9% -> 100.9%.

    What moved is not a block growing unnoticed, which is what this file
    exists to catch. The DAC switches were `None` in the ledger while they
    had no layout and are 19,093.1 um2 now that they do, which is the row
    arriving rather than creeping. The next test says what that figure was
    estimated at and by how much the estimate was wrong.

    **Inverted a third time, and the block that shrank is the DAC**: its pfet
    switch rows now sit under one guard ring instead of two, which is 3.950 um
    off its height and 1,260.4 um2 off the total -- 20,353.5 to 19,093.1.
    100.9% -> 98.5%. The note the previous version left is honoured here in
    the same terms it asked for.

    **And a seventh block arrived, which is the +0.7 point here**: the
    forced-input glue, 18.180 x 20.240 = 368.0 um2, drawn and placed. It is
    0.68% of the strip, so 88.4% -> 89.1%, and nothing else moved -- the sum
    of the other six is unchanged to the square micrometre. That is the row
    arriving rather than creeping, the same distinction the DAC's note draws,
    and it is the last of the analog half's blocks: `floorplan.BLOCKS` and
    `PLACEMENT` now hold every block the strip is made of.

    **What this does NOT say is that the half closes.** Area is a lower bound
    no packing can beat, so clearing it is necessary and not sufficient: the
    band reasoning in CLAUDE.md's open finding charges guard-ring clearance
    between rows and arrives at 66.510 um, which still binds, and no legal
    placement of the six blocks has been demonstrated at any split. Quoting
    this percentage as a fit would be the necessary-against-sufficient error
    this project has already made once with the array's per-layer occupancy.
    """
    assert floorplan.utilisation() == pytest.approx(UTILISATION, abs=0.001), (
        f"the analog half is at {floorplan.utilisation():.3f} of its strip against a "
        f"recorded {UTILISATION:.3f}. If a block shrank, update this and say which; "
        "if one grew, it grew without anything noticing, which is the whole reason "
        "this file exists"
    )
    assert floorplan.utilisation() < 1.0, (
        "the half is over its strip again. Record which block grew -- the same "
        "note this test has now left in both directions three times"
    )


def test_the_split_the_area_alone_would_need():
    """How short the digital half has to be for the area to close at all.

    Area is a lower bound no packing can beat, so this is the first thing any
    floorplan scheme has to clear and the cheapest to check. The drawn blocks
    need 143.273 um of strip height, which leaves **82.487 um** for the
    digital half against a declared 70.00 -- clear by 12.487 um. The glue's
    393.1 um2 is 1.174 um of that height (393.1 / 334.880, the die's width),
    which is the whole of the 1.174 this figure moved by. It was 368.0 um2
    and 1.099 um before the block grew to carry its antenna islands, so the
    repair cost this bound 0.075 um of strip height.

    **That figure is not a split the tile closes at**, and the distinction is
    the whole reason this test says "area alone". A corner-point search over
    every arrangement of the six drawn blocks closes at 70 and fails at 75
    and 80, so the packing needs 14.5 um more height than the area does.
    Area is a lower bound no packing can beat; it is not a packing.

    That search was over **six**, and there are seven. The seventh was not
    added to it: the glue was placed by ranking the free positions the six
    leave -- 67 of them hold the box at the full implant clearance -- which
    says the committed arrangement is legal and says nothing about whether a
    different one would be better. `test_no_two_placed_blocks_overlap_or_
    crowd_each_other` is what holds the legality.

    It was short by 1.372 um until the DAC's pfet switch rows went under one
    guard ring, which took it to 153.368 and 72.392; filling the input
    switches' column -- 111.935 x 80.320 becoming 135.495 x 62.940 -- is the
    1.386 um since. So the declared split clears the area bound, and the sign
    of this test flips with it: what it guards now is the margin going away
    again rather than arriving.

    It is deliberately a weaker bound than the band reasoning in CLAUDE.md's
    open finding, which charges guard-ring clearance between rows and arrives
    at 66.510 um. A scheme has to satisfy both and the band figure is the one
    that binds; this one is here because it needs no placement argument at
    all, so it cannot be wrong about the packing the way an inferred band can.
    **Clearing the weaker bound is not closing the half** -- the band figure
    is 3.49 um under the declared split and nothing has moved it.
    """
    die_width, die_height = template.die_area()
    need = floorplan.drawn_area() / die_width
    assert need == pytest.approx(143.273, abs=0.01)
    assert die_height - need == pytest.approx(82.487, abs=0.01)
    assert die_height - need > template.DIGITAL_HEIGHT, (
        "the declared split no longer clears even the area bound, which is "
        "the weakest of the three -- say which block grew"
    )
    # The control: the bound is a real function of the blocks and not a
    # constant, so a strip with nothing in it must clear any split.
    assert floorplan.strip_area_at(template.DIGITAL_HEIGHT) > 0


def test_the_drawn_total_is_not_allowed_to_grow():
    """A bound in the direction that matters, now that the half fits.

    What this guards is the drawn total creeping while attention is on the
    block that is not in it.
    """
    assert floorplan.utilisation() < UTILISATION + 0.05, (
        f"the drawn blocks have grown to {floorplan.utilisation():.3f} of the strip"
    )


def test_both_borrowed_estimates_were_low_against_the_drawn_block():
    """What the density extrapolations were worth, now that there is a block.

    `DAC_ESTIMATE_UM2` is a pair because its two metrics disagreed -- per
    switch finger and per micrometre of channel width, both carried from the
    drawn input-switch row -- and the ledger's own note says the honest
    reading is "somewhere in here, and nothing says it fits until it is
    drawn", not the midpoint and not the lower figure.

    Drawn, it is **outside the range entirely**: 16,847.4 um2 against 10,148
    to 15,857, so the optimistic metric is out by 1.66x and even the
    pessimistic one by 1.06x. The caution was right and this is its size.

    The pessimistic metric has nearly caught up, and not by getting better: the
    block came down from 19,093.1 um2 when each NOR's two halves were merged
    into one column. A borrowed estimate that is within 6% of a block it was
    never measured from is a coincidence, not a validation.

    The ratios were 1.90x and 1.22x against a 20,353.5 um2 block, before the
    pfet switch rows went under one guard ring, and 1.78x and 1.14x after.
    Both halves of the comparison have moved since, in opposite directions and
    for unrelated reasons: the block came down 1,260.4 um2 by its own redraw,
    and then the *estimates* came down when the input switches were rebuilt at
    a wider row, because the density they borrow is that block's. So the gap
    has reopened without the DAC changing at all -- which is the sharpest
    statement available of what a borrowed figure is worth.

    Kept rather than deleted because it is the measured verdict on borrowing a
    density from another block, which `test_no_blocks_density_transfers_to_
    another_blocks_density` argues from the two blocks' own figures. This is
    the same claim checked from the other end, against an outcome.
    """
    low, high = floorplan.DAC_ESTIMATE_UM2
    dac = next(b for b in floorplan.BLOCKS if b.name == "dac_switches")
    assert dac.area is not None, "the block is drawn; the ledger should carry its box"
    assert dac.area > high, (
        f"the DAC measures {dac.area:.1f} um2, inside the {low:.0f} to {high:.0f} "
        "estimate. If a redraw brought it under, say so here -- the finding is "
        "that a borrowed density underestimated, and it would have stopped being true"
    )
    assert dac.area / high == pytest.approx(1.06, abs=0.01)
    assert dac.area / low == pytest.approx(1.66, abs=0.01)


def test_no_block_is_carrying_an_unallocated_budget_as_though_it_were_allocated():
    """The control on this file's own honesty.

    `Block.budget` is `None` everywhere on purpose -- allocations wait on the
    floor measurements. The failure this prevents is a budget appearing for one
    block and the arithmetic below then reading as though the half were
    budgeted. When allocations land, this test is what has to be rewritten,
    deliberately, with every block given a row at once.
    """
    allocated = [b.name for b in floorplan.BLOCKS if b.budget is not None]
    assert not allocated, (
        f"{allocated} carry a budget while the rest do not. Allocate all of them or "
        "none: a partly budgeted floorplan reports the part that was easy"
    )


def test_every_drawn_footprint_names_what_produced_it():
    """A footprint with no command behind it is prose.

    This project has now withdrawn three figures that lived only in a document
    -- 4,095 fingers, 4,498 um2 and a 0.780 um construction floor. The cheap
    guard is that each row says which command prints it, so the next reader can
    re-measure instead of believing.
    """
    for b in floorplan.BLOCKS:
        assert b.source, f"{b.name} states no source"
        if b.drawn is not None:
            assert ".gds" in b.source, (
                f"{b.name}'s source is {b.source!r}, which does not name a written GDS. "
                "A generator's reported extent is not the block: the phase generator's "
                "own `block` line understates it by 42%, which is how this ledger's "
                "first total came out 1.190 instead of 1.225"
            )


def test_every_block_in_the_ledger_is_drawn_now():
    """Absent and zero are the same number and very different claims.

    For two milestones the DAC's row was `None` to keep it out of the total
    rather than in it as a zero. There is nothing absent any more, so the
    distinction this guarded has no instance -- and the test that replaces it
    is the one that notices if a row ever goes back to `None`, which would
    mean a block had been withdrawn from the ledger rather than measured.
    """
    assert len(floorplan.drawn()) == len(floorplan.BLOCKS)
    assert all(b.drawn is not None and b.area is not None for b in floorplan.BLOCKS)


def test_the_split_is_the_lever_it_is_claimed_to_be():
    """What the digital half's reserve is worth, in analog area.

    It closed at 80 um against a declared 130, so this is the arithmetic that
    turns that reserve into strip. Asserted because the figure is quoted when
    the split is discussed and would otherwise be another number in prose.
    """
    assert floorplan.strip_area_at(template.DIGITAL_HEIGHT) == pytest.approx(
        floorplan.strip_area()
    ), "the hypothetical and the declared split disagree at the declared value"

    at_130 = floorplan.strip_area_at(130.0)
    at_110 = floorplan.strip_area_at(110.0)
    at_80 = floorplan.strip_area_at(80.0)
    assert at_110 - at_130 == pytest.approx(6697.6, abs=1.0), "20 um is about 6,700 um2"
    # The blocks now fit by **area** even at the split the digital half
    # actually hardened at, which they did not two redraws ago. That does not
    # make 80 the answer: a corner-point search over every arrangement of the
    # six closes at 70 and fails at 75 and 80, so the packing wants 14.5 um
    # more height than the area does. Keeping both numbers is the point --
    # this file is where the difference between a bound and a placement has
    # been confused twice, and an area figure that fits is exactly when the
    # confusion is cheapest to make.
    assert at_80 > floorplan.drawn_area() > at_130, (
        f"the drawn blocks are {floorplan.drawn_area():,.0f} um2 against "
        f"{at_80:,.0f} at an 80 um digital half and {at_130:,.0f} at 130. If "
        "they no longer sit between these two, say which way: below 130's "
        "strip means the reserve is not needed at all, above 80's means no "
        "split closes it -- see test_the_split_the_area_alone_would_need"
    )
    # 1,226.0 until the glue was drawn and its area joined the ledger, which
    # is the entire difference: 1,226.0 - 393.1 = 832.9. The glue was 368.0
    # um2 (leaving 858.1) before it grew a band of antenna islands.
    assert at_80 - floorplan.drawn_area() == pytest.approx(832.9, abs=5.0), (
        "the area margin at the hardened split has moved; it is the figure a "
        "reader will weigh against the packing's needing 70"
    )

    with pytest.raises(ValueError):
        floorplan.strip_area_at(0.0)


def test_each_ledger_footprint_is_the_bounding_box_of_the_gds_it_names():
    """The ledger says "bounding box of the written GDS"; this reads the GDS.

    Until this existed the provenance test checked only that the *string* said
    ".gds", so a block could be regenerated at a new size and the ledger would
    go on reporting the old one with its claim of provenance intact. That is
    exactly what happened when the array's row pitch changed: its footprint
    went 274.170 -> 199.170 um and every gate in the repository stayed green,
    because the one number that moved was a literal nobody read back.

    Skips per block when the GDS has not been built, so a bare runner still
    checks whatever is on disk rather than nothing. That makes it weaker than
    a gate and stronger than the comment it replaces.
    """
    gdspy = pytest.importorskip("gdspy")
    root = pathlib.Path(__file__).resolve().parents[1]
    checked = 0
    for block in floorplan.BLOCKS:
        if block.drawn is None or "bounding box" not in block.source:
            continue
        path = root / block.source.split()[0]
        if not path.exists():
            continue
        library = gdspy.GdsLibrary(infile=str(path))
        # The GDS's own top cell, not a lookup by block name: the two agree
        # for the array and not for every block, and a KeyError here would
        # read as "the ledger is wrong" when it means "the cell is called
        # something else".
        cell = library.cells.get(block.name) or library.top_level()[0]
        (x0, y0), (x1, y1) = cell.get_bounding_box()
        assert (x1 - x0, y1 - y0) == pytest.approx(block.drawn, abs=0.001), (
            f"{block.name}: the ledger records {block.drawn} but "
            f"{path.name} measures {(round(x1 - x0, 3), round(y1 - y0, 3))}"
        )
        checked += 1
    if not checked:
        pytest.skip("no block GDS is built in this tree")


def test_the_committed_config_uses_the_declared_digital_height():
    """The split is declared in one place and the flow is given a DIE_AREA.

    Those are two statements of one number, so they drift -- and this one
    drifted for a day: the config was committed at 70 um while
    `template.DIGITAL_HEIGHT` still said 130, which meant the analog budget
    was graded against a strip 60 um taller than the one the design has.
    Nothing could notice, because each file was internally consistent.

    Also checks the core box, because that is where the row quantum lives: a
    die height is free to be anything, but the core has to be a whole number
    of 2.72 um standard-cell rows or the floorplanner silently rounds and the
    height stops meaning what the baseline says it means.
    """
    import json

    root = pathlib.Path(__file__).resolve().parents[1]
    config = json.loads((root / "hdl/openlane/config.json").read_text())
    _, _, _, die_height = config["DIE_AREA"]
    assert die_height == pytest.approx(template.DIGITAL_HEIGHT), (
        f"hdl/openlane/config.json hardens a {die_height} um die but "
        f"template.DIGITAL_HEIGHT declares {template.DIGITAL_HEIGHT}"
    )
    _, y0, _, y1 = config["CORE_AREA"]
    rows = (y1 - y0) / 2.72
    assert rows == pytest.approx(round(rows), abs=1e-6), (
        f"the core is {y1 - y0:.3f} um tall, which is {rows:.3f} standard-cell "
        "rows; it has to be a whole number of them"
    )
    assert y1 <= die_height, "the core box reaches past the die"


#: The one pair allowed under the implant rule, and the figure it is allowed
#: at. Measured rather than reasoned: the two blocks abutted at 0.215 are
#: clean on Magic and all four KLayout decks, and a 1.5 um overlap of the
#: same pair fires 617 FEOL and 429 BEOL errors. Forced to 0.380 the strip
#: does not close at any height, which the corner-point search twice
#: reported as "nothing fits".
MEASURED_CLEARANCE = {("cap_array", "input_switches"): 0.215}

#: Between two p-ringed cells, the figure `docs/tile-fit.md` applies.
IMPLANT_CLEARANCE = 0.380


def test_no_two_placed_blocks_overlap_or_crowd_each_other():
    """The assertion `PLACEMENT` never had, and a block was just added to it.

    Nothing read the placement back: `placed()` is consumed by the DAC's own
    floorplan tests and by the tile draft, and neither asks whether the seven
    boxes are disjoint. A block dropped in at a position that overlaps
    another would be streamed into the tile and caught by DRC -- 617 FEOL
    errors, measured on exactly that mistake -- which is a late and expensive
    way to learn it, and a placement that merely *crowds* would not be caught
    even there if the overlap were of implant rather than metal.

    Separation is the box-to-box distance, which is `hypot(dx, dy)` and
    reduces to the one axis that separates when the boxes share the other.
    Every pair clears `IMPLANT_CLEARANCE` except the one declared above,
    which is where the strip's closure came from.
    """
    boxes = floorplan.placed()
    assert len(boxes) == len(floorplan.drawn()) == 7, "every drawn block is placed"
    for a, b in itertools.combinations(boxes, 2):
        dx = max(b[1] - a[3], a[1] - b[3], 0.0)
        dy = max(b[2] - a[4], a[2] - b[4], 0.0)
        apart = math.hypot(dx, dy)
        want = MEASURED_CLEARANCE.get((a[0], b[0]), IMPLANT_CLEARANCE)
        assert apart > 0.0, f"{a[0]} and {b[0]} overlap: {a} vs {b}"
        assert apart >= want - 1e-9, (
            f"{a[0]} and {b[0]} are {apart:.3f} um apart, under {want:.3f}. "
            "Either move one or declare the pair in MEASURED_CLEARANCE with the "
            "deck run that says the gap is clean"
        )


def test_every_placed_block_is_inside_the_analog_strip():
    """The other half of the same omission.

    A placement that hangs over the strip's top edge reaches into the digital
    macro, where nothing of ours is checked at all until the tile is
    assembled.
    """
    width, height = template.analog_strip()
    for name, x0, y0, x1, y1 in floorplan.placed():
        assert x0 >= -1e-9 and y0 >= -1e-9, f"{name} starts outside the strip at {x0}, {y0}"
        assert x1 <= width + 1e-9, f"{name} reaches x {x1:.3f} past the strip's {width:.3f}"
        assert y1 <= height + 1e-9, f"{name} reaches y {y1:.3f} past the strip's {height:.3f}"


def test_the_glue_keeps_a_routing_gap_above_and_below_it():
    """It was flush with the strip's top edge, and flush is not free.

    The first placement put the glue's top at exactly the strip's 160.760 on
    the argument that its twelve macro-bound nets would then pay nothing to
    cross. What that reasoning missed is that a net still has to *turn*: with
    a zero gap the only direction out of the top face is straight up, and
    there is no room to spread twelve nets onto a pitch, jog one around
    another, or land a via. A 0.380 gap is likewise not a channel -- measured
    on the DAC's stripe corridor, met4 at 0.30 wide with 0.30 spacing does not
    fit a lane in it.

    So the glue keeps a real channel on both sides. Below it is the
    comparator, topping out at 127.615; above is the strip's edge. It sits at
    134.070 with 6.455 um below and 5.065 above -- about eight met4 tracks on
    the thinner side -- and that costs the macro-bound nets 5.07 um each,
    which is the trade, taken deliberately.

    **Centring it was tried and is measured to be worse.** The two gaps were
    6.455 and 6.450 until the block grew 1.385 um for its antenna islands,
    which left 5.065 above. Moving it down 0.695 um to even them up routes --
    48 nets, 0 failed -- and the tile then FAILS DRC: four `met1.2` and two
    `via.4a` violations, where a met1 route passes 0.095 um from
    `dac_switches`' own met1 against a 0.140 rule, and `route-repair` refuses
    24 notch fills instead of 1 rather than risk a short for them. At 134.070
    the same tile is clean on all five decks.

    So this asserts a CHANNEL on each side and not symmetry. Symmetry was a
    means -- the docstring above says the point is room to turn -- and when
    the means costs six DRC violations and the end is already met, the end is
    what the test should hold. `tests/test_stripe_lane.py` carries the same
    placement and a guard that the two agree.
    """
    _, height = template.analog_strip()
    placed = dict((p[0], p) for p in floorplan.placed())
    _, _, y0, _, y1 = placed["glue"]
    below = max(
        (p[4] for name, p in placed.items() if name != "glue" and p[4] <= y0 + 1e-9), default=0.0
    )
    gap_below, gap_above = y0 - below, height - y1
    assert gap_below >= 1.0 and gap_above >= 1.0, (
        f"the glue has {gap_below:.3f} um below and {gap_above:.3f} above; "
        "under a micrometre is not a routing channel, it is a clearance"
    )
    # Four met4 tracks at the 0.60 um a lane needs, which the docstring's own
    # stripe-corridor measurement is where that figure comes from. Not
    # symmetry: see above, where symmetry is measured to cost six violations.
    assert min(gap_below, gap_above) >= 2.4, (
        f"the glue has {gap_below:.3f} um below and {gap_above:.3f} above; the "
        "thinner side no longer holds four met4 lanes, which is what the nets "
        "leaving the top face need to spread onto"
    )
