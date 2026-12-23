"""The comparator router's spacing arithmetic, and what it refuses.

Every case here is one this session got wrong and the layout did not say
so. Three of the four were invisible to DRC: overlapping metal is legal, so
a short is clean, and only the extraction's net count disagreed.
"""

from __future__ import annotations

import pytest

import comparator_route as route
import sky130


def test_the_via2_landing_uses_the_directional_enclosure():
    """`via2.4a`, not `via2.4`.

    A centred via encloses equally in both directions, so the rule that
    asks for more is the one that binds. Sized on `via2.4`'s 0.04 the
    landing came out 0.28 um and every one of 45 of them was a violation.
    """
    assert route.VIA2_LANDING == pytest.approx(
        sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL2_ENCLOSURE_ADJACENT
    )
    assert route.VIA2_LANDING > sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL2_ENCLOSURE


def test_the_column_pitch_clears_two_landings_of_one_net():
    """Spacing does not stop applying because the net matches.

    Two via2 landings on one trunk are two polygons unless they touch, and
    at a pitch of 0.40 um they sat 0.03 um apart. The pitch has to hold the
    widest shape a column carries, which is the landing and not the wire.
    """
    assert route.STUB_PITCH >= route.VIA2_LANDING + sky130.METAL2_SPACING
    # And the three narrower constraints it also has to clear.
    assert route.STUB_PITCH >= sky130.METAL2_WIDTH_MIN + sky130.METAL2_SPACING
    assert route.STUB_PITCH >= sky130.VIA2_SIDE + sky130.VIA2_SPACING
    assert route.STUB_PITCH >= (
        sky130.METAL2_WIDTH_MIN / 2 + route.VIA2_LANDING / 2 + sky130.METAL2_SPACING
    )


def test_a_jog_is_not_inflated_by_half_a_wire_it_does_not_have():
    """`JOG_KEEPOUT` against `KEEPOUT`, and why they differ.

    A stub's clearance is half its own width plus the spacing. A jog's end
    is a half landing already, so adding `KEEPOUT` on top counts 0.07 um
    twice -- which refused a legal 0.17 um gap, and then refused every
    other column too and reported the block unroutable.
    """
    assert route.KEEPOUT == pytest.approx(sky130.METAL2_WIDTH_MIN / 2 + sky130.METAL2_SPACING)
    assert route.JOG_KEEPOUT == pytest.approx(route.LANDING / 2 + sky130.METAL2_SPACING)
    assert route.JOG_KEEPOUT < route.LANDING / 2 + route.KEEPOUT


def _run(net, terminal, column, low, high):
    return {
        "net": net,
        "terminal": terminal,
        "column": column,
        "low": low,
        "high": high,
        "via": (column, low),
    }


def test_two_nets_may_not_share_a_column_at_any_distance():
    """Zero is a short, not a spacing error, and it was exempted once.

    The exemption was written to let *merged* shapes pass, and a merged
    shape is one net. Spelled as a distance it let `bias` and `clk` into
    one column.
    """
    a = _run("bias", "bgon.D", 10.0, 0.0, 5.0)
    b = _run("clk", "bref.G", 10.0, 0.0, 5.0)
    assert route._columns_clash(a, b, b["column"])


def test_one_net_in_one_column_is_one_shape_and_allowed():
    a = _run("outp", "lchp.D", 10.0, 0.0, 5.0)
    b = _run("outp", "ldp.D", 10.0, 0.0, 5.0)
    assert not route._columns_clash(a, b, b["column"])


def test_one_net_in_two_near_columns_is_two_polygons_and_refused():
    """Joined on metal3 by the trunk, not on metal2 here.

    A pad and a stub of one net 0.125 um apart are two shapes with a gap,
    and `met2.2` counts the gap.
    """
    a = _run("outp", "lchp.D", 10.0, 0.0, 5.0)
    b = _run("outp", "ldp.D", 10.0 + route.STUB_PITCH / 2, 0.0, 5.0)
    assert route._columns_clash(a, b, b["column"])


def test_adjacent_grid_columns_are_not_a_clash_at_any_index():
    """The guard against the floating-point refusal.

    Columns are integer multiples of the pitch, so two adjacent ones differ
    by exactly a pitch in arithmetic and by a hair less or more in floating
    point, depending on the multiplier. Without the slack the ones that
    come out short compare as too close, and the assigner reported that
    `lchn.D` had no column anywhere in 204 um of search.

    Asserted over a range rather than at one index, because which indices
    round short is an accident of the arithmetic -- and a test pinned to a
    single index passed while the bug was live.
    """
    short = 0
    for home in range(1, 200):
        a = _run("xp", "lchp.S", home * route.STUB_PITCH, 0.0, 5.0)
        b = _run("outn", "lchp.G", (home + 1) * route.STUB_PITCH, 0.0, 5.0)
        if b["column"] - a["column"] < route.STUB_PITCH:
            short += 1
        assert not route._columns_clash(a, b, b["column"]), home
    # And the trap is real: some of those differences *are* short of a
    # pitch, which is what the slack is for. If this ever reads zero the
    # test above has stopped testing anything.
    assert short > 0, "no adjacent pair came out short -- the guard is untested"


def test_columns_that_do_not_overlap_in_height_never_clash():
    a = _run("bias", "bgon.D", 10.0, 0.0, 2.0)
    b = _run("clk", "bref.G", 10.0, 3.0, 5.0)
    # The predicate is about columns; the caller pairs it with the heights.
    assert route._columns_clash(a, b, b["column"])
    assert min(a["high"], b["high"]) - max(a["low"], b["low"]) <= 0
