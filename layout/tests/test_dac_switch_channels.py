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
