"""Reaching a gate, which this block cannot do inside its own cells.

The strap rails overhang the gate strap by half a rail width at both
ends of every cell, so a via1 on the gate is always under a rail. The
landings therefore sit in the gaps, and these tests are about the one
thing that went wrong there: a gap sized by arithmetic rather than
read off the metal that got drawn.
"""

from __future__ import annotations

import pytest

import phase_gen_route
import sky130

HALF = (sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL2_ENCLOSURE_ADJACENT) / 2
SPACING = sky130.METAL2_SPACING
NEEDED = 2 * (SPACING + HALF)


def laid(spans, row="n"):
    """A placement and its straps, from bar-centre spans alone."""
    placed, strapped = {}, {}
    for name, (lo, hi) in spans.items():
        placed[name] = (row, lo, hi - lo, 1.0, "cell")
        strapped[name] = {"drain": {"y": 0.0, "x": (lo, hi), "bars": 2}}
    return placed, strapped


def test_a_landing_sits_in_the_middle_of_what_is_actually_clear() -> None:
    """The window is the measured gap, not the nominal one.

    Two devices whose rails leave 2 um between them put the landing at
    the middle of that 2 um -- which is what the first version did not
    do, because it measured from cell widths rather than from rails and
    landed seven of 54 inside the rule.
    """
    placed, strapped = laid({"a": (0.0, 1.0), "b": (3.0, 4.0)})
    windows = phase_gen_route.gate_windows(placed, strapped, edge_room=1.0)
    half_rail = 0.16
    assert windows["a"] == pytest.approx((1.0 + half_rail, 3.0 - half_rail))
    assert phase_gen_route.gate_landing_x("a", windows, HALF, SPACING) == pytest.approx(2.0)


def test_a_window_too_narrow_is_refused_and_not_squeezed() -> None:
    """Refused, because the alternative failure is invisible.

    A landing nudged into its neighbour is a spacing error if you are
    lucky and a **short** if you are not -- and a short is not a DRC
    error: the two shapes merge into one polygon and every deck calls
    it clean. This project has shipped that mistake twice and caught it
    both times only at extraction, so the refusal belongs here, at the
    point where the geometry is still legible.
    """
    tight = NEEDED - 2 * sky130.LAYOUT_GRID
    placed, strapped = laid({"a": (0.0, 1.0), "b": (1.0 + 0.32 + tight, 5.0)})
    windows = phase_gen_route.gate_windows(placed, strapped, edge_room=1.0)
    assert windows["a"][1] - windows["a"][0] < NEEDED
    with pytest.raises(SystemExit, match="gate landing needs"):
        phase_gen_route.gate_landing_x("a", windows, HALF, SPACING)


def test_the_window_just_wide_enough_is_allowed() -> None:
    """The control for the refusal above.

    A check that refuses everything passes the test that it refuses
    something, so the boundary is asserted from both sides: one grid
    step under the requirement is refused, and the requirement itself
    is not.
    """
    placed, strapped = laid({"a": (0.0, 1.0), "b": (1.0 + 0.32 + NEEDED, 5.0)})
    windows = phase_gen_route.gate_windows(placed, strapped, edge_room=1.0)
    assert windows["a"][1] - windows["a"][0] == pytest.approx(NEEDED)
    phase_gen_route.gate_landing_x("a", windows, HALF, SPACING)


def test_the_last_device_in_a_row_is_given_room_rather_than_a_neighbour() -> None:
    """There are n devices and n gaps between them, so one landing is
    always at an end of the row with the guard ring beyond it.

    That is not an edge case to handle later: it is one landing in
    every row, and in the run that found it the ring was 0.125 um from
    a feeder bar against a 0.140 rule. `edge_room` is what the end of a
    row gets instead of a neighbour.
    """
    placed, strapped = laid({"a": (0.0, 1.0), "b": (3.0, 4.0)})
    windows = phase_gen_route.gate_windows(placed, strapped, edge_room=2.5)
    assert windows["b"][1] - windows["b"][0] == pytest.approx(2.5)
    assert windows["b"][0] == pytest.approx(4.0 + 0.16)


def test_each_row_is_measured_on_its_own() -> None:
    """A device is never given its window by a device in the other row.

    The two rows sit at different y and their gaps do not line up, so
    taking the next device by x across both rows would hand a landing a
    window that belongs to a cell it will never touch -- and it would
    usually be *narrower*, so the error would show up as a refusal
    rather than a short, which is the harmless direction and therefore
    the one that hides.
    """
    placed, strapped = laid({"a": (0.0, 1.0), "far": (3.0, 4.0)})
    other_placed, other_strapped = laid({"mid": (1.5, 2.0)}, row="p")
    placed.update(other_placed)
    strapped.update(other_strapped)
    windows = phase_gen_route.gate_windows(placed, strapped, edge_room=1.0)
    assert windows["a"][1] == pytest.approx(3.0 - 0.16), (
        "the p-row device between them has taken the n-row device's window"
    )
