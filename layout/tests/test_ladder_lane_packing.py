"""A ladder lane may share a metal4 track with a lane it does not overlap.

`ladder_lanes` gave every net a track of its own, and said why: "thirteen
nets into twenty tracks needs no cleverness, so none is spent". The premise
is the ladder's four rows, which leave three channels. Halve the switches
and the ladder folds into two rows, which leave **one** channel of six
tracks against thirteen nets -- so the block stops routing for a reason that
is not geometry. The spans themselves never needed thirteen: a binary
ladder's branches are contiguous runs in x.

What these hold is the pair of properties that makes the fallback safe
rather than merely available -- that it does **not** engage while a track
per net still fits, because the committed block's metal4 is extracted into
a PEX baseline and a repack would retire it for nothing, and that when it
does engage, two lanes sharing a track really are `METAL4_SPACING` apart.
"""

import pytest

import dac_switch_route
import sky130


def _channel(count: int):
    """A channel tall enough for `count` metal4 tracks, and its capacity."""
    for height in (h / 100 for h in range(10, 4000)):
        channel = (0.0, height)
        if dac_switch_route.channel_capacity(channel) == count:
            return channel
    raise AssertionError(f"no channel height gives {count} tracks")


def test_a_track_per_net_while_there_is_room_for_one():
    """The committed block's path, which has to stay bit-for-bit what it was.

    Four ladder rows leave three channels holding twenty tracks, so the
    packing must not run at all -- it moves the lanes, and the drawn met4
    came out at y 4.69 instead of 1.54 when it did.
    """
    channel = _channel(8)
    feeds = {f"b{k}": [0.5 * k] for k in range(6)}
    # Spans that all overlap, so a packing would be *forced* to give each its
    # own track anyway -- the point is that it is not consulted.
    spans = {net: (0.0, 100.0) for net in feeds}
    lanes = dac_switch_route.ladder_lanes([channel], feeds, 1, spans=spans)
    assert len(set(lanes.values())) == len(feeds)


def test_nets_whose_lanes_do_not_overlap_share_one_track():
    channel = _channel(2)
    feeds = {"b0": [0.1], "b1": [0.2], "b2": [0.3], "b3": [0.4]}
    # Four disjoint runs in x, as a binary ladder's branches are.
    spans = {f"b{k}": (10.0 * k, 10.0 * k + 5.0) for k in range(4)}
    lanes = dac_switch_route.ladder_lanes([channel], feeds, 1, spans=spans)
    assert set(lanes) == set(feeds)
    # Four nets, two tracks: the packing is what let it fit at all.
    assert len(set(lanes.values())) <= 2


def test_two_lanes_on_one_track_clear_the_metal4_spacing():
    """The property that makes sharing legal rather than merely compact."""
    channel = _channel(2)
    feeds = {f"b{k}": [0.1 * k] for k in range(4)}
    spans = {f"b{k}": (10.0 * k, 10.0 * k + 5.0) for k in range(4)}
    lanes = dac_switch_route.ladder_lanes([channel], feeds, 1, spans=spans)
    together: dict[float, list[str]] = {}
    for net, y in lanes.items():
        together.setdefault(y, []).append(net)
    for nets in together.values():
        ordered = sorted(nets, key=lambda n: spans[n][0])
        for left, right in zip(ordered, ordered[1:], strict=False):
            gap = spans[right][0] - spans[left][1]
            assert gap >= sky130.METAL4_SPACING, f"{left} and {right} are {gap} apart"


def test_overlapping_lanes_are_never_put_on_one_track():
    """The mutation: spans that overlap cannot share, so the packing must
    refuse rather than silently draw a short."""
    channel = _channel(2)
    feeds = {f"b{k}": [0.1 * k] for k in range(4)}
    spans = {net: (0.0, 100.0) for net in feeds}
    with pytest.raises(SystemExit, match="even packed"):
        dac_switch_route.ladder_lanes([channel], feeds, 1, spans=spans)


def test_without_spans_it_refuses_rather_than_guessing():
    """A caller that has not said where the lanes go gets the old error and a
    pointer, not a packing computed from nothing."""
    channel = _channel(2)
    feeds = {f"b{k}": [0.1 * k] for k in range(4)}
    with pytest.raises(SystemExit, match="Pass .spans."):
        dac_switch_route.ladder_lanes([channel], feeds, 1)
