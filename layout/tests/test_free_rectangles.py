"""The one definition of free space every fit study is graded against.

Five times this project has totalled a free *area*, found it sufficient and
discovered the space was bands or slivers nothing fits in. The fix is not
care; it is having one function that returns rectangles and one that refuses
to count a rectangle no remaining block fits.

These hold the instrument rather than the floorplan: a decomposition that
missed a rectangle, counted an occupied one, or double-counted the overlap
between two maximal ones would all read as a comfortable answer.
"""

import pytest

import tile_draft


def test_an_empty_strip_is_one_rectangle():
    got = tile_draft.maximal_free_rectangles((100.0, 50.0), {})
    assert got == [(0.0, 0.0, 100.0, 50.0)]


def test_a_block_in_a_corner_leaves_two_maximal_rectangles():
    """Two, and they overlap -- which is the property `usable_area` has to
    cope with and a naive sum does not."""
    placed = {"a": ((0.0, 0.0), (40.0, 20.0))}
    got = tile_draft.maximal_free_rectangles((100.0, 50.0), placed)
    assert (40.0, 0.0, 100.0, 50.0) in got
    assert (0.0, 20.0, 100.0, 50.0) in got
    assert len(got) == 2


def test_the_union_is_taken_rather_than_the_sum():
    """The two rectangles above are 3,000 um2 each and overlap in 60 x 30, so
    counts 1,800 um2."""
    strip, placed = (100.0, 50.0), {"a": ((0.0, 0.0), (40.0, 20.0))}
    rects = tile_draft.maximal_free_rectangles(strip, placed)
    assert sum((r[2] - r[0]) * (r[3] - r[1]) for r in rects) == pytest.approx(6000.0)
    # The truth is 100*50 - 40*20 = 4,200.
    everything = {"tiny": (1.0, 1.0)}
    assert tile_draft.usable_area(rects, everything) == pytest.approx(4200.0)


def test_a_sliver_no_block_fits_is_not_counted():
    """The failure this exists to prevent, in miniature.

    A strip with a block leaving a 5 um sliver down one side: the free area
    is 2,500 um2 and a block 10 um wide can reach only 2,000 of it. An
    instrument that reports 2,500 says the floorplan closes.
    """
    strip = (100.0, 50.0)
    placed = {"a": ((0.0, 0.0), (95.0, 25.0))}
    rects = tile_draft.maximal_free_rectangles(strip, placed)
    wide = {"b": (10.0, 10.0)}
    narrow = {"c": (4.0, 4.0)}
    assert tile_draft.usable_area(rects, narrow) == pytest.approx(2625.0)
    # The 5 x 25 sliver beside the block is unreachable by a 10 um block.
    assert tile_draft.usable_area(rects, wide) == pytest.approx(2500.0)


def test_keepout_shrinks_the_free_space_it_is_charged_against():
    strip, placed = (100.0, 50.0), {"a": ((20.0, 10.0), (40.0, 30.0))}
    loose = tile_draft.maximal_free_rectangles(strip, placed)
    tight = tile_draft.maximal_free_rectangles(strip, placed, keepout=2.0)
    everything = {"tiny": (0.5, 0.5)}
    assert tile_draft.usable_area(tight, everything) < tile_draft.usable_area(loose, everything)


def test_the_analog_strip_reproduces_the_sliver_the_floorplan_is_short_by():
    """The real case, which is what the shared definition is for.

    Array bottom-left and input switches bottom-right leave an L of 22,610
    um2 plus a sliver 23.775 um wide that only `top_switch` fits. The DAC,
    phase generator and comparator need 23,678 -- so the arrangement is
    short on area and not merely on shape, which is the finding that
    reordered the whole plan.
    """
    strip = (334.880, 155.760)
    placed = {
        "cap_array": ((0.0, 0.0), (199.170, 93.640)),
        "input_switches": ((199.170, 0.0), (311.105, 80.320)),
    }
    rects = tile_draft.maximal_free_rectangles(strip, placed)

    remaining = {
        "dac_switches": (319.070, 59.835),
        "phase_gen": (162.560, 22.890),
        "strongarm": (25.770, 33.595),
    }
    usable = tile_draft.usable_area(rects, remaining)
    need = sum(w * h for w, h in remaining.values())
    assert need == pytest.approx(23678.3, abs=1.0)
    assert usable < need, (
        f"the arrangement now has {usable:.0f} um2 usable against {need:.0f} needed, so "
        "it is no longer short on area -- the floorplan finding should be re-read"
    )

    # The control: a block small enough to use the sliver sees more space,
    # which is what proves the shortfall is the sliver's shape and not a
    # bug in the decomposition.
    with_tiny = tile_draft.usable_area(rects, {**remaining, "top_switch": (3.440, 11.380)})
    assert with_tiny > usable
    assert with_tiny - usable == pytest.approx(23.775 * 80.320, abs=5.0)


def test_filling_the_column_closes_the_area_and_folding_a_block_does_not():
    """The ranking the floorplan plan now rests on, as arithmetic.

    At the declared split what binds is **area**, and folding a block
    conserves area -- so folding the phase generator narrow leaves the
    shortfall where it was, while widening the input switches to fill their
    column closes it. Folding attacks the three-block stack, which is a
    geometry constraint and only becomes the binding one once area closes.

    Picking the lever therefore depends on which constraint is active, and
    every study before this one attacked the block that was over rather than
    the block that was wasting the room.
    """
    strip = (334.880, 155.760)
    array = (199.170, 93.640)
    remaining_base = {"dac_switches": (319.070, 59.835), "strongarm": (25.770, 33.595)}

    def usable(input_switches, phase_gen):
        placed = {
            "cap_array": ((0.0, 0.0), array),
            "input_switches": (
                (array[0], 0.0),
                (array[0] + input_switches[0], input_switches[1]),
            ),
        }
        rects = tile_draft.maximal_free_rectangles(strip, placed)
        remaining = {**remaining_base, "phase_gen": phase_gen}
        return tile_draft.usable_area(rects, remaining) - sum(w * h for w, h in remaining.values())

    today = usable((111.935, 80.320), (162.560, 22.890))
    folded = usable((111.935, 80.320), (81.300, 45.800))
    filled = usable((135.590, 62.940), (162.560, 22.890))

    assert today < 0, "the declared split is no longer short on area"
    assert today == pytest.approx(-1068.0, abs=5.0)

    # Folding conserves area, so it cannot move an area shortfall.
    assert folded < 0
    assert abs(folded - today) < 10.0, (
        "folding the phase generator now moves the area verdict, which it should not "
        "-- a fold conserves area, so either its area changed or the instrument did"
    )

    # Filling the column does, and by more than the sliver alone.
    assert filled > 0
    assert filled == pytest.approx(1291.0, abs=5.0)


def test_the_two_gates_are_independent_and_each_lever_answers_only_one():
    """The result the floorplan plan now rests on.

    There are two gates and they are not the same quantity:

      STACK, geometry. No two of array, DAC and phase generator fit side by
      side, so all three stack to 176.365. It is over at **every** digital
      height down to 61 -- by 20.605, 15.605 and 11.605 -- so shrinking the
      digital half never fixes it. Only narrowing one of the three under
      135.710, so it can sit beside the array, does; and only the phase
      generator is near, over by 26.850 against the DAC's 183.360.

      AREA, usable free space. Folding conserves area, so the fold cannot
      answer this one, and at the declared split it is what binds.

    So the fold is **necessary at every height and sufficient for the
    stack**, and something else has to close the area. Two things do:
    widening the input switches to fill their column, which holds the
    declared 70 um split, or a digital half at 65, for which ten clean
    LibreLane runs exist between 61 and 80.

    What this kills is the assumption the whole night started from -- that
    the DAC switches have to be resized. They do not, at any height, which
    takes five corners of circuit re-verification off the path.
    """
    strip_w, die_h = 334.880, 225.760
    array, dac, strongarm = (199.170, 93.640), (319.070, 59.835), (25.770, 33.595)
    beside_limit = strip_w - array[0]

    flat, folded = (162.560, 22.890), (81.300, 45.800)
    assert flat[0] > beside_limit and folded[0] <= beside_limit

    def stack(phase_gen):
        in_stack = phase_gen[0] > beside_limit
        return array[1] + dac[1] + (phase_gen[1] if in_stack else 0.0)

    for digital in (70.0, 65.0, 61.0):
        strip_h = die_h - digital
        assert stack(flat) > strip_h, (
            f"the flat phase generator now fits the stack at a {digital:.0f} um digital "
            "half, so the fold may no longer be necessary"
        )
        assert stack(folded) <= strip_h

    def area_gap(input_switches, phase_gen, digital):
        placed = {
            "cap_array": ((0.0, 0.0), array),
            "input_switches": (
                (array[0], 0.0),
                (array[0] + input_switches[0], input_switches[1]),
            ),
        }
        rects = tile_draft.maximal_free_rectangles((strip_w, die_h - digital), placed)
        remaining = {"dac_switches": dac, "phase_gen": phase_gen, "strongarm": strongarm}
        return tile_draft.usable_area(rects, remaining) - sum(w * h for w, h in remaining.values())

    today, filled = (111.935, 80.320), (135.590, 62.940)
    # The fold alone leaves the declared split short: it is the stack's lever.
    assert area_gap(today, folded, 70.0) < 0
    # Either of the two area levers closes it alongside the fold.
    assert area_gap(filled, folded, 70.0) > 0
    assert area_gap(today, folded, 65.0) > 0
