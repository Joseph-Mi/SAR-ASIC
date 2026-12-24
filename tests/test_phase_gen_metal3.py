"""Metal3 crowding, which is what sizes the gap between gate columns.

Every terminal of this block arrives on metal3: 54 gate landings in the
gaps and 58 rail risers on the rails. They sit 0.02 um apart in y --
the gate strap and the strap rail are at almost the same height -- so
they share a band and compete for x, and the gap is as wide as that
competition needs rather than as wide as a spacing rule says.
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
#: 54 gates and 58 signal rails.
TERMINALS = 112


@needs_pdk
def test_every_terminal_of_the_block_is_on_metal3() -> None:
    """112 pads: 54 gates and 58 signal rails.

    Asserted before anything about their spacing, because a check on
    how far apart the pads are is satisfied best by a block with no
    pads at all.
    """
    boxes = pads()
    landings = [box for box in boxes if abs((box[3] - box[2]) - LANDING_HEIGHT) < 1e-6]
    # The router draws two more shapes on metal3 per terminal: a riser
    # up to the net's lane, and a hop across to the riser's column at
    # the landing's own height. So a terminal is three shapes, and
    # counting them by role still says every terminal arrived.
    assert len(landings) == 2 * TERMINALS, (
        f"{len(landings)} shapes at the landing height, expected a pad and a "
        f"hop for each of {TERMINALS} terminals"
    )
    assert len(boxes) == 3 * TERMINALS, (
        f"{len(boxes)} metal3 shapes, expected a pad, a hop and a riser for "
        f"each of {TERMINALS} terminals"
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
