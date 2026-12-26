"""The channel planner's arithmetic, which needs no PDK and no Magic.

What is checked here is the part of `join_in_channels` that decides *where*
a lane goes, because that is the part the block failed on: the geometry it
draws is `phase_gen_route`'s, already held by that block's own gates, and
the planning is new.
"""

from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / part) for part in ("tech", "reference", "model", "layout")]

import dac_switch_route as route  # noqa: E402
import input_switch_route as wire  # noqa: E402
import sky130  # noqa: E402

#: Four bands an arbitrary distance apart, which is all the planner reads of
#: a row: where it starts and where it ends.
BANDS = [("a", 0.0, 2.0), ("b", 8.0, 10.0), ("c", 16.0, 18.0), ("d", 24.0, 26.0)]


def test_the_gaps_are_between_the_bands_and_the_last_one_is_the_ceiling():
    assert route.channels(BANDS) == [(2.0, 8.0), (10.0, 16.0), (18.0, 24.0)]
    assert route.channels(BANDS, 34.0) == [(2.0, 8.0), (10.0, 16.0), (18.0, 24.0), (26.0, 34.0)]
    # A ceiling at or under the top band is no channel at all rather than a
    # negative one, because the caller computes it from whatever metal4 is
    # above the block and a block with none is not an error.
    assert route.channels(BANDS, 26.0) == route.channels(BANDS)
    assert route.channels(BANDS, 20.0) == route.channels(BANDS)


def test_a_pad_is_only_ever_seated_in_a_gap_beside_its_own_band():
    assert route.seat_options({0}, 3) == [((0, 0),)]
    assert route.seat_options({1}, 3) == [((1, 0),), ((1, 1),)]
    # Two bands with a shared gap: the one-lane seatings come first, because
    # `plan_lanes` starts from the fewest lanes a net can have.
    pairs = route.seat_options({1, 2}, 3)
    assert pairs[0] == ((1, 1), (2, 1))
    assert {len({c for _b, c in seats}) for seats in pairs[1:]} == {2}
    # Every seating is adjacent to its own band, which is the invariant the
    # whole scheme rests on and the one `join_in_channels` asserts again.
    for seats in pairs:
        for band, channel in seats:
            assert route.bands_crossed(band, channel) == 0


def test_a_band_with_no_gap_beside_it_is_refused_rather_than_defaulted():
    with pytest.raises(ValueError, match="no gap beside"):
        route.seat_options({0}, 0)


def test_the_track_count_is_the_most_lanes_crossing_any_one_x():
    assert route.tracks_for([]) == 0
    assert route.tracks_for([(0.0, 1.0), (2.0, 3.0)]) == 1
    assert route.tracks_for([(0.0, 1.0), (0.5, 3.0)]) == 2
    assert route.tracks_for([(0.0, 1.0), (0.5, 3.0), (0.9, 1.2)]) == 3
    # The spacing is charged, so two lanes that merely abut still need two
    # tracks -- which is the difference between this and a plain overlap
    # count, and what `met4.2` asks for.
    gap = sky130.METAL4_SPACING
    assert route.tracks_for([(0.0, 1.0), (1.0 + gap / 2, 2.0)]) == 2
    assert route.tracks_for([(0.0, 1.0), (1.0 + gap, 2.0)]) == 1


def test_the_packing_attains_the_count_and_refuses_what_a_channel_cannot_hold():
    gap = sky130.METAL4_SPACING
    spans = {
        ("a", 0): (0.0, 1.0),
        ("b", 0): (0.5, 3.0),
        ("c", 0): (1.0 + gap, 2.0),
    }
    tracks = route.pack_channels(spans, BANDS)
    # Three lanes, two tracks: `a` and `c` are clear of each other and share.
    assert route.tracks_for(list(spans.values())) == 2
    assert len(set(tracks.values())) == 2
    assert tracks[("a", 0)] == tracks[("c", 0)]
    assert tracks[("b", 0)] != tracks[("a", 0)]


def test_a_channel_too_small_for_its_lanes_is_refused_and_says_so():
    # One band pair with a gap one track tall, and two lanes that overlap.
    bands = [("a", 0.0, 2.0), ("b", 2.0 + 0.4, 4.0)]
    assert route.channel_capacity(route.channels(bands)[0]) == 1
    with pytest.raises(SystemExit, match="packs its 2 lanes into 2 tracks and holds 1"):
        route.pack_channels({("a", 0): (0.0, 1.0), ("b", 0): (0.5, 2.0)}, bands)


def test_every_track_a_channel_offers_lands_on_the_manufacturing_grid():
    # Three of this block's eight channels are an odd number of grid steps
    # tall, so a stack centred in the gap puts every lane and every via3 on
    # it half a step off -- 612 of the 634 errors the first complete route
    # drew, under `met4.3`, `via3.4` and `via3.5`, because Magic rounds each
    # edge of an off-grid shape independently and the two edges go opposite
    # ways. Only the BEOL and FEOL decks saw them; Magic's own did not.
    step = sky130.LAYOUT_GRID
    for channel in [(1.400, 5.160), (12.365, 17.375), (50.170, 55.195), (0.0, 5.005)]:
        for count in range(1, route.channel_capacity(channel) + 1):
            for height in route.track_heights(channel, count):
                assert abs(height / step - round(height / step)) < 1e-6, (channel, count, height)


def test_a_grown_lane_keeps_both_edges_on_the_grid():
    step = sky130.LAYOUT_GRID
    # A lane under the minimum area is grown; one over it is left alone.
    assert wire.grown_span(0.0, 2.0) == (0.0, 2.0)
    for lo, hi in [(0.165, 0.495), (10.932, 11.262), (3.005, 3.335), (0.0, 0.33)]:
        a, b = wire.grown_span(lo, hi)
        assert b - a >= wire.LANE_LEAST - 1e-9
        assert (b - a) * wire.BUS_WIDTH >= sky130.METAL4_MIN_AREA - 1e-9
        for edge in (a, b):
            assert abs(edge / step - round(edge / step)) < 1e-6, (lo, hi, edge)
        # And it still covers what it was grown around.
        assert a <= lo + 1e-9 and hi - 1e-9 <= b


def test_thinning_the_via3_can_only_drop_one_from_a_shape_that_merged():
    # `join_in_channels` draws one via3 per lane per *column*, thinned by
    # `one_via_each`, because two shapes of one net on one lane can be one
    # shape: a stitch and a riser 0.365 um apart merged and their via3 were
    # 0.165 apart against `via3.2`'s 0.200. What makes the thinning safe
    # rather than merely convenient is that the gap it thins at falls
    # strictly between the two separations `phase_gen_route._clear` permits
    # two same-net shapes -- overlapping, or a full spacing clear -- so
    # every via it drops is on a shape that merged and no via it drops was
    # anything's only connection.
    merged = 2 * wire.RISER_REACH
    apart = merged + sky130.METAL3_SPACING
    assert merged < wire.VIA3_APART < apart
    # And the thinning really does keep the ends: two columns a merged
    # distance apart give one via, two a clear distance apart give two.
    assert len(wire.one_via_each([0.0, merged - sky130.LAYOUT_GRID])) == 1
    assert len(wire.one_via_each([0.0, apart])) == 2


def test_the_ladder_takes_only_the_channels_below_the_seam():
    # The whole point of the scheme: a branch or bulk lane that sat above the
    # block made its riser cross all four logic bands, and fourteen of the
    # sixty-eight had no column there at all. Every ladder lane must land
    # under the seam channel, whatever the feed heights ask for.
    rails = route.channels(BANDS, 34.0)
    seam = 2
    feeds = {f"b{k}": [1.0 + k] for k in range(9)}
    lanes = route.ladder_lanes(rails, feeds, seam)
    assert set(lanes) == set(feeds)
    for net, y in lanes.items():
        assert y < rails[seam][0], (net, y)
    # Refused by name rather than spilling over when the channels are full.
    with pytest.raises(SystemExit, match="metal4 tracks"):
        route.ladder_lanes(rails, {f"n{k}": [1.0] for k in range(60)}, seam)


def test_two_overlapping_windows_are_fitted_by_search_and_not_by_a_single_pass():
    # Nine of the twenty-one seam windows overlap a neighbour's, because the
    # two rows of each flavour hold the branches in the same order. Seated
    # one at a time from the middle of each window outward -- fewest
    # candidates first, which puts the narrow window first -- the narrow one
    # takes its own middle and leaves the wide one nothing. The search has
    # to give that middle up, and this fails if it ever stops being one.
    rails = [(10.0, 20.0)]
    apart = 2 * wire.RISER_REACH + sky130.METAL3_SPACING
    spans = {
        ("gate", "r", "wide"): (0.0, 1.0, "wide"),
        ("gate", "r", "narrow"): (0.40, 0.95, "narrow"),
    }
    seated = route.gate_columns(spans, {"r": 0.0}, [], [], rails, {"wide": 0, "narrow": 0})
    assert set(seated) == set(spans)
    for key, (lo, hi, _net) in spans.items():
        assert lo - 1e-9 <= seated[key] <= hi + 1e-9
    assert abs(seated[("gate", "r", "wide")] - seated[("gate", "r", "narrow")]) >= apart - 1e-9
    # The control: a single pass takes the narrow window's own middle, and
    # taking it leaves the wide window with nothing anywhere.
    middle = (0.40 + 0.95) / 2
    assert not (middle - apart >= 0.0 or middle + apart <= 1.0)
    assert abs(seated[("gate", "r", "narrow")] - middle) > 1e-9


def test_a_seam_riser_stops_at_its_lane_and_keeps_the_vias_enclosure():
    """The riser reaches the lane it is met at, plus what a via3 needs under it.

    The defect this is the guard against: the riser used to be drawn to
    `riser_top`, the highest track its channel could give it, because the
    track was not yet chosen when it was drawn. That left 14 to 29 um of
    metal3 above the last via on every one of the twenty-one, which **no DRC
    deck forbids, LVS cannot see** (it sits on an already-connected net, so
    the net count is unchanged) **and `shorts_between` ignores** (it is not a
    different-net pair). It was found by looking at the layout.
    """
    cap = sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL3_ENCLOSURE_CORNER
    # Two nets, each anchored up to channel 2, with lanes in several channels.
    anchors = {"a": (10.0, 1.0, 50.0, 2), "b": (20.0, 1.0, 50.0, 1)}
    lanes = {
        ("a", 0): 10.0,
        ("a", 2): 30.0,  # the highest it is met at
        ("a", 5): 44.0,  # past its channel: a bar, not a via -- must not count
        ("b", 1): 21.0,
        ("b", 4): 40.0,  # past its channel
    }
    tops = route.met_riser_tops(lanes, anchors)
    assert tops == pytest.approx({"a": 30.0 + cap, "b": 21.0 + cap})

    # The control, and the whole point: trimming to the bare track centre
    # would leave a via3 hanging off the end of its own metal3, which is the
    # defect only the pincheck deck sees. The enclosure has to survive.
    assert tops["a"] - 30.0 == pytest.approx(cap)
    assert cap > 0


def test_a_lane_past_the_risers_own_channel_is_not_counted_as_met():
    """A net whose only lane is above its riser's channel gets no top at all.

    `stitch_windows` draws a bar for that step, so the riser is not what
    reaches it. Counting it would stretch the riser back to where it started.
    """
    anchors = {"a": (10.0, 1.0, 50.0, 1)}
    assert route.met_riser_tops({("a", 6): 48.0}, anchors) == {}
    # And the control: the same lane inside its channel IS counted, so the
    # emptiness above is the channel test and not a blanket refusal.
    assert route.met_riser_tops({("a", 1): 48.0}, anchors) != {}
