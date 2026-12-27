"""Metal3 crowding, which is what sizes the gap between gate columns.

Every terminal of this block arrives on metal3: 58 gate landings in the
gaps and 64 rail risers on the rails. They sit 0.02 um apart in y --
the gate strap and the strap rail are at almost the same height -- so
they share a band and compete for x, and the gap is as wide as that
competition needs rather than as wide as a spacing rule says.

That split was 54 and 58 -- 112 terminals -- until the forced-input mode
was built out of transistors and `nor_bot` took a third input. The count
is read out of the netlist now rather than written down here, because a
number written down here is a number that goes stale silently: this
file said 112 through a generator change that made it 122, and the only
thing that disagreed was the geometry.
"""

from __future__ import annotations

import functools
import itertools
import os
import pathlib

import pytest

import sky130

ROOT = pathlib.Path(__file__).resolve().parents[1]
GDS = ROOT / "build" / "layout" / "phase_gen.gds"

needs_pdk = pytest.mark.skipif(
    not (
        os.environ.get("PDK_ROOT")
        and pathlib.Path(os.environ["PDK_ROOT"]).exists()
        and GDS.exists()
    ),
    reason="the geometry needs a generated layout",
)


@functools.cache
def pads() -> tuple:
    """Every metal3 shape in the flattened block, as a box.

    Cached, and returning a tuple, for the reason the extraction
    helper is: gdspy keeps **one global cell registry**, so a second
    `copy` under the same name in one process raises instead of
    overwriting. Two tests calling this uncached is a pytest failure
    that reads exactly like a geometry failure -- it reported crowding
    on a block whose closest metal3 pair is exactly on the rule.
    """
    import gdspy

    library = gdspy.GdsLibrary(infile=str(GDS))
    flat = library.cells["phase_gen"].copy("m3_check", deep_copy=True).flatten()
    return tuple(
        (poly[:, 0].min(), poly[:, 0].max(), poly[:, 1].min(), poly[:, 1].max())
        for poly in flat.get_polygons(by_spec=True)[sky130.METAL3_GDS]
    )


@functools.cache
def crowding() -> tuple:
    """Separations of every metal3 pair whose y ranges overlap.

    Overlap in y is the condition, and getting it wrong is how this was
    first measured as clean: grouping the pads into bands by a rounded
    y centre puts the gate landings and the rail risers in *different*
    bands, because they differ by 0.02 um -- so a per-band check sees
    no conflict and the 21 real ones were invisible to it while the
    deck reported every one.
    """
    boxes = pads()
    out = []
    for one, two in itertools.combinations(boxes, 2):
        if one[3] <= two[2] or two[3] <= one[2]:
            continue
        out.append(max(two[0] - one[1], one[0] - two[1]))
    return tuple(out)


#: A landing's height, and the hop beside it shares it by construction.
LANDING_HEIGHT = 0.65


@functools.cache
def terminals() -> int:
    """Non-rail terminals, counted from the netlist that is drawn.

    `phase_gen_route.riser_demand`'s `per_terminal` is the same quantity
    the router sizes itself against, so this is the netlist's side of the
    comparison and the geometry below is the layout's -- two different
    documents, which is what lets the assertion fail. Today it is 122: 58
    gate terminals and 64 signal rails over 58 device lines.
    """
    import analog
    import devices as device_models
    import phase_gen_route

    scheme = analog.NonOverlap(devices=device_models.Sky130("tt"))
    body = [line for line in analog.generator_devices(scheme=scheme) if line.strip()]
    return phase_gen_route.riser_demand(body)["per_terminal"]


@needs_pdk
def test_every_terminal_of_the_block_is_on_metal3() -> None:
    """A pad and a hop for every non-rail terminal the netlist declares.

    Asserted before anything about their spacing, because a check on
    how far apart the pads are is satisfied best by a block with no
    pads at all.
    """
    boxes = pads()
    count = terminals()
    landings = [box for box in boxes if abs((box[3] - box[2]) - LANDING_HEIGHT) < 1e-6]
    # The router adds a hop per terminal, at the landing's own height, and
    # then as few risers as it can: a terminal may share its net's column.
    assert len(landings) == 2 * count, (
        f"{len(landings)} shapes at the landing height, expected a pad and a "
        f"hop for each of {count} terminals"
    )
    risers = len(boxes) - len(landings)
    assert 0 < risers < count, (
        f"{risers} risers for {count} terminals: at one each, the gate gap "
        "this block is packed at has no room for them"
    )


@needs_pdk
def test_no_two_landings_crowd_on_metal3() -> None:
    """The rule itself, on the pairs that can violate it."""
    gaps = crowding()
    # Overlaps are excluded, and only overlaps. A riser is drawn to
    # merge with its own pad and the hop between them, so those pairs
    # come back negative by construction -- that is one polygon, not a
    # spacing error. What an overlap between *different* nets would be
    # is a short, which no spacing rule can see and which
    # `phase_gen_route.shorts` is there to catch instead.
    tight = [round(gap, 4) for gap in gaps if 0.0 < gap < sky130.METAL3_SPACING - 1e-9]
    assert not tight, (
        f"{len(tight)} metal3 pairs closer than {sky130.METAL3_SPACING}: {sorted(set(tight))}"
    )


@needs_pdk
def test_the_gap_is_not_wider_than_metal3_needs() -> None:
    """The control, and the reason `METAL3_CROWDING` is a measurement.

    A gap wide enough passes the test above however wide it is, so that
    test alone cannot tell a sized gap from a lavish one -- and a
    lavish one is a real cost, since it multiplies by 26. This asserts
    the constraint still **binds**: some pair sits within a rule's
    width of the limit, so the figure is the one metal3 asks for and
    not a round number someone liked.
    """
    gaps = [gap for gap in crowding() if gap < 4 * sky130.METAL3_SPACING]
    assert gaps, "no metal3 pair is anywhere near the rule, so the gap is guesswork"
    assert min(gaps) < 2 * sky130.METAL3_SPACING, (
        f"the closest metal3 pair is {min(gaps):.3f} um apart against a "
        f"{sky130.METAL3_SPACING} rule -- the gap has room to come back in"
    )
