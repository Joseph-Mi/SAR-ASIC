"""The router: that it joins what the netlist joins, and bridges nothing.

The hard-won test here is the last one. A short merges two shapes into
a single polygon, so it is not a DRC error and never will be: five
decks reported zero on a block whose two guard rings had become one
net. The only instrument that can see it is a count of nets, and
`phase_gen_route.shorts` is that count -- but its first version watched
only the signal pads, so it reported "none" on exactly the short it had
been written for. A check that cannot fail is the defect this project
keeps paying for, so the supplies being *named* is asserted here rather
than assumed.
"""

import itertools
import os
import pathlib
import sys

import pytest

sys.path.insert(0, "layout")
sys.path.insert(0, "tech")

gdspy = pytest.importorskip("gdspy")

import phase_gen_route  # noqa: E402
import sky130  # noqa: E402

needs_pdk = pytest.mark.skipif(
    not os.environ.get("PDK_ROOT") or not pathlib.Path(os.environ["PDK_ROOT"]).exists(),
    reason="the PDK is not installed here",
)

#: The written block this file reads back, from `make phase-gen-layout`.
#: In the guard and not assumed: `build/` is regenerated, so a fresh
#: checkout has the process but not the GDS, and an unguarded read ERRORS
#: where it should skip -- an absent prerequisite wearing the look of a
#: defect. This was found on a clean branch off main and could not have
#: shown up in a worktree that has always built the block, which is the
#: whole reason it survived: a test that reads an artifact it does not
#: require is green exactly where the artifact is never missing.
BUILT = pathlib.Path("build/layout/phase_gen.gds")

needs_block = pytest.mark.skipif(
    not BUILT.exists(),
    reason="the block is not built here: run `make phase-gen-layout`",
)

ROW = "n"
#: Two devices, the second of which has the guard ring beyond it.
PLACED = {"left": (ROW, 0.0), "right": (ROW, 10.0)}
STRAPPED = {
    "left": {"drain": {"x": (0.0, 2.0), "y": 1.0}, "source": {"x": (0.5, 1.5), "y": 0.0}},
    "right": {"drain": {"x": (8.0, 10.0), "y": 1.0}, "source": {"x": (8.5, 9.5), "y": 0.0}},
}
RING_AT = 10.613


def test_the_last_landing_in_a_row_is_bounded_by_the_ring_and_not_by_empty_space():
    """The vdd/vss short, as a one-line regression.

    A row of n devices has n gaps, so the last device's landing has the
    ring beyond it rather than a neighbour. Told only how much room a
    gap holds, the window ran straight through the ring -- and a gate
    landing is metal1 exactly as the ring is, so the two merged.
    """
    loose = phase_gen_route.gate_windows(PLACED, STRAPPED, edge_room=3.2)
    assert loose["right"][1] > RING_AT, (
        "without the ring this window has to overrun it, or the test is not "
        "measuring the thing that broke"
    )

    bounded = phase_gen_route.gate_windows(PLACED, STRAPPED, edge_room=3.2, limits={ROW: RING_AT})
    assert bounded["right"][1] == RING_AT
    assert bounded["left"] == loose["left"], "only the last device in a row faces the ring"


def test_a_landing_sits_on_the_layout_grid():
    """Snapped, and judged after snapping.

    The midpoint of a window whose ends are not both grid multiples is
    not one either, and Magic snaps what it is given: the first landing
    bounded by the ring came out on a half-grid x and left a 5 nm notch
    against on-grid metal -- one DRC error, in a block that had just
    stopped reporting a short.
    """
    windows = {"odd": (0.0, RING_AT)}
    x = phase_gen_route.gate_landing_x("odd", windows, half=0.185, spacing=0.14)
    steps = x / sky130.LAYOUT_GRID
    assert abs(steps - round(steps)) < 1e-6, f"{x} is not a multiple of the grid"
    assert (0.0 + RING_AT) / 2 != x, "the window's own midpoint was already on grid"


def test_a_landing_that_cannot_clear_its_window_is_refused_not_clamped():
    """Refused, either by the gap or by the grid -- never clamped."""
    with pytest.raises(SystemExit, match="too narrow for the metal"):
        phase_gen_route.gate_landing_x("tight", {"tight": (0.0, 0.2)}, half=0.185, spacing=0.14)


_PROBE = itertools.count()


def _block(bridge: bool):
    """Two metal1 shapes, optionally bridged.

    Named uniquely rather than built in a fresh library: gdspy keeps
    **one global cell registry**, so replacing `current_library` here
    threw away the cached extraction another test file had already
    built, and the next copy of it collided on its own name.
    """
    cell = gdspy.Cell(f"probe{next(_PROBE)}")
    right = 1.0 if not bridge else 0.1
    cell.add(gdspy.Rectangle((-1.0, 0.0), (-0.1, 0.5), *sky130.METAL1_GDS))
    cell.add(gdspy.Rectangle((right, 0.0), (2.0, 0.5), *sky130.METAL1_GDS))
    if bridge:
        cell.add(gdspy.Rectangle((-0.15, 0.1), (0.15, 0.4), *sky130.METAL1_GDS))
    return cell


def test_shorts_cannot_see_a_supply_short_until_the_supplies_are_named():
    """The check's own blind spot, asserted so it cannot come back.

    `boxes` is the signal pads. A block whose two guard rings are one
    net has no *pad* in common, so a check against pads alone reports
    nothing -- which is what the first version of this did, on the one
    short it existed to find.
    """
    cell = _block(bridge=True)
    anchors = [
        ("vss", "METAL1_GDS", (-0.9, -0.2, 0.1, 0.4)),
        ("vdd", "METAL1_GDS", (1.1, 1.9, 0.1, 0.4)),
    ]
    assert phase_gen_route.shorts(cell, boxes=[]) == [], (
        "unnamed, the two rails are invisible -- this is the blind spot"
    )
    found = phase_gen_route.shorts(cell, boxes=[], anchors=anchors)
    assert [sorted(group) for group in found] == [["vdd", "vss"]]


def test_shorts_calls_a_block_with_nothing_bridged_clean():
    """The control: the same instrument reading the other answer."""
    cell = _block(bridge=False)
    anchors = [
        ("vss", "METAL1_GDS", (-0.9, -0.2, 0.1, 0.4)),
        ("vdd", "METAL1_GDS", (1.1, 1.9, 0.1, 0.4)),
    ]
    assert phase_gen_route.shorts(cell, boxes=[], anchors=anchors) == []


@needs_block
@needs_pdk
def test_the_built_block_joins_every_net_and_bridges_none():
    """What the generator wrote, read back.

    Both figures come from the netlist rather than from this file: the
    fingers its devices fold into, and the nets they touch. They were
    written here as 98 and 30, and both went stale in one commit -- the
    forced-input mode added `force_en` and a third input on `nor_bot`,
    taking the block to 102 fingers and 33 nets -- with nothing able to
    disagree, since a literal is not a second measurement. Two guard rings
    means the supplies are still two things.
    """
    sys.path.insert(0, "tests")
    import test_phase_gen_strap

    devices = test_phase_gen_strap.extracted()
    assert len(devices) == test_phase_gen_strap.folded_fingers()
    bulk = {line.split()[4] for line in devices}
    nets = {terminal for line in devices for terminal in line.split()[1:5]}
    assert len(bulk) == 2, f"the guard rings are one net: {bulk}"
    expected = test_phase_gen_strap.netlist_nets()
    assert len(nets) == expected, f"{len(nets)} nets where the netlist touches {expected}"
