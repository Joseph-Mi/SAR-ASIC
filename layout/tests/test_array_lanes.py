"""The row pitch is routing, and how many lanes it reserves is a fixed point.

Contract: `ROW_LANES` is at least what the busiest row demands, and the demand
is measured from the placement that lane count produces -- not assumed, and
not read from a comment.

Why this file exists. `pitch_y` is `max(mim_pitch(side), lanes *
track_pitch())`, and the plate term loses at every drawable unit size, so the
array's height is *entirely* routing. The lane count was `n_bits + 1` -- one
track per electrical owner, handed to every row whether or not that row held
a unit of that branch -- and nothing measured what the rows actually needed.
Three lanes a row were reserved and never used, which was 18% of the array's
height and 7,023 um2.

What makes it a fixed point rather than a setting: fewer lanes give a smaller
pitch, which gives more rows, which gives fewer columns a row, which changes
how many branches land in one row. The demand is therefore a function of the
answer. A test that asserted a demand computed at one lane count while the
array was placed at another would be checking arithmetic against itself, which
is the failure this repository catalogues; so every number here is read back
from a placement built at the lane count under test.
"""

from __future__ import annotations

import pytest

import array_geometry
import array_place
import sky130
from array_geometry import ROW_LANES, pitch_y, track_pitch
from array_place import lane_demand, lane_ranks, placement
from interface import N_BITS


def placed_at(lanes: int):
    """A placement built with `lanes` reserved, and told that it has them.

    Both modules are rebound because the constant is read at call time in one
    and defaulted in the other; a test that moved only one would place the
    plates on one pitch and route them on another.
    """
    before = array_geometry.ROW_LANES, array_place.ROW_LANES
    array_geometry.ROW_LANES = array_place.ROW_LANES = lanes
    try:
        drawn = placement()
        return type(drawn)(
            drawn.n_bits,
            drawn.side,
            drawn.columns,
            drawn.rows,
            drawn.pitch_x,
            drawn.pitch_y,
            drawn.units,
            lanes,
        )
    finally:
        array_geometry.ROW_LANES, array_place.ROW_LANES = before


def test_the_committed_lane_count_covers_what_the_busiest_row_demands():
    drawn = placed_at(ROW_LANES)
    assert lane_demand(drawn) <= ROW_LANES
    lane_ranks(drawn)  # raises if any single row disagrees


def test_the_committed_lane_count_keeps_a_lane_in_hand():
    """At least one spare, measured.

    This is the whole reason the committed value is 8 and not the smallest
    that draws clean: with no spare, any change to the placement -- a
    different `PLACEMENT_BLOCK`, a resolution, a wider unit, or a different
    digital/analog split -- has nowhere to put the extra track and fails
    rather than degrades.

    A *bound* and not an equality, because the demand depends on the strip the
    array is placed in, and the strip depends on `template.DIGITAL_HEIGHT`.
    This asserted `== 1` for one commit and broke the moment the digital half
    came down from 130 um to 70: a taller strip gives more rows, fewer columns
    a row, and so fewer branches sharing a row. The quantity that has to hold
    is the margin, not its size.
    """
    assert ROW_LANES - lane_demand(placed_at(ROW_LANES)) >= 1


def test_fewer_lanes_than_the_busiest_row_needs_is_refused_and_not_drawn():
    """The mutation. One lane short of the measured demand, and it must raise.

    A lane index equal to the reserved count lands on the next row's lane
    zero -- same layer, same y, no gap -- which shorts dummies to branches and
    is DRC-clean, because two metal1 wires of equal width at one y merge
    rather than violate a spacing. So the refusal is the only thing standing
    between a too-small lane count and a silently wrong array.
    """
    short = lane_demand(placed_at(ROW_LANES)) - 1
    with pytest.raises(ValueError, match=f"reserves {short}"):
        lane_ranks(placed_at(short))


def test_the_demand_is_a_function_of_the_lane_count_and_not_a_constant():
    """The fixed point, demonstrated rather than described.

    If the demand were independent of the lane count there would be nothing to
    solve and this file could be a constant. Eleven lanes gives 71 columns a
    row and lands 8 branches in the busiest; eight gives 51 columns and lands
    7. The demand moving when the reservation moves is what makes this a fixed
    point, and a test that can tell the two apart has to read both.
    """
    wide, narrow = placed_at(11), placed_at(ROW_LANES)
    assert wide.columns > narrow.columns
    assert wide.rows < narrow.rows
    assert lane_demand(wide) > lane_demand(narrow)


def test_the_row_pitch_is_routing_and_not_the_plate():
    """Which is why lanes are the lever and the unit size is not.

    At every lane count in the usable range the routing term wins, so the
    pitch is `lanes * track_pitch()` rounded to grid and the capacitor's own
    pitch never binds. A reader who assumes a smaller plate gives a shorter
    row picks the wrong lever -- the array's height does not contain the
    plate at all.
    """
    side = sky130.mim_side()
    assert sky130.mim_pitch(side) < ROW_LANES * track_pitch()
    for lanes in range(ROW_LANES, 12):
        assert pitch_y(lanes, side) > sky130.mim_pitch(side)


def test_cutting_lanes_shortens_the_row_pitch_and_buys_rows():
    """The saving, read from the placement rather than from a changelog.

    Stated as pitch and rows rather than as a footprint, because what the
    footprint does with the saving depends on the strip: in a short strip the
    rows the lanes give back are spent on width, and in a tall one the array
    simply fills the height it is given. The invariant under both is that a
    lane costs a track pitch of every row.
    """
    wide, narrow = placed_at(11), placed_at(ROW_LANES)
    assert narrow.pitch_y < wide.pitch_y
    assert narrow.rows > wide.rows
    # Exactly the lanes removed, times the track pitch, up to the grid the
    # pitch is rounded onto. This is the whole mechanism in one line.
    assert wide.pitch_y - narrow.pitch_y == pytest.approx(
        (11 - ROW_LANES) * track_pitch(), abs=sky130.LAYOUT_GRID
    )


@pytest.mark.parametrize("n_bits", (1, 4, N_BITS))
def test_every_resolution_places_with_a_lane_for_each_of_its_rows(n_bits):
    """The lane count must hold at the resolutions the generator supports."""
    before = array_geometry.ROW_LANES, array_place.ROW_LANES
    array_geometry.ROW_LANES = array_place.ROW_LANES = ROW_LANES
    try:
        drawn = placement(n_bits)
        drawn = type(drawn)(
            drawn.n_bits,
            drawn.side,
            drawn.columns,
            drawn.rows,
            drawn.pitch_x,
            drawn.pitch_y,
            drawn.units,
            ROW_LANES,
        )
        lane_ranks(drawn)
        assert lane_demand(drawn) <= ROW_LANES
    finally:
        array_geometry.ROW_LANES, array_place.ROW_LANES = before
