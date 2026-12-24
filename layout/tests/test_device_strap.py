"""Fingers are in series until something straps them, and DRC cannot say so.

A gencell asked for `nf` fingers draws one transistor per gate sharing a
diffusion with each neighbour, so the cell is `nf` devices in **series**. It
is also perfectly legal geometry, so every DRC deck passes it: the only
instrument that sees the defect is the extraction's device count, which is
why both mutations below are measured against netgen and not against a deck.

The numbers here were taken from a generated four-finger device rather than
assumed -- `build/strap/look.py` and `bars.py` read them out of the cell.
"""

from __future__ import annotations

import pytest

gdspy = pytest.importorskip("gdspy")

import device_strap  # noqa: E402
import sky130  # noqa: E402

#: A four-finger device as the gencell draws one: five metal1 bars at the
#: measured 0.48 um pitch, 0.23 um wide, spanning the finger's whole height,
#: plus a gate stub on the same layer that is not a bar. Inline because the
#: geometry and what it should be read as are one fact.
PITCH, BAR_W, HALF_H = 0.48, 0.23, 2.0


def device(fingers: int, half_height: float = HALF_H):
    cell = gdspy.Cell(f"probe{fingers}x{half_height}", exclude_from_current=True)
    first = -PITCH * fingers / 2
    for i in range(fingers + 1):
        x = first + i * PITCH
        cell.add(
            gdspy.Rectangle(
                (x - BAR_W / 2, -half_height),
                (x + BAR_W / 2, half_height),
                *sky130.METAL1_GDS,
            )
        )
    # The gate strapping, which is metal1 too and must not be read as a bar.
    cell.add(
        gdspy.Rectangle(
            (first, half_height + 0.19),
            (first + PITCH * fingers, half_height + 0.22),
            *sky130.METAL1_GDS,
        )
    )
    return cell


def test_every_diffusion_is_strapped_including_the_unported_one() -> None:
    """`nf` fingers leave `nf + 1` diffusions and the gencell ports only `nf`.

    For four fingers the labels are `D0 S1 D2 S3` and the fifth bar carries
    none at all -- it is what the extraction reports as a dangling internal
    node. A strap working from the ports would leave a finger out, so this
    one works from the geometry, and the count is what says it did.
    """
    bars = device_strap.diffusion_bars(device(4))
    assert len(bars) == 5, "four fingers have five diffusions"
    drawn = {}
    device_strap.strap(
        gdspy.Cell("sink", exclude_from_current=True),
        device(4),
        (0.0, 0.0),
        lambda cell, lo, hi, layer: drawn.setdefault(layer, []).append((lo, hi)),
    )
    vias = drawn[sky130.VIA1_GDS]
    assert len(vias) == 5, f"every bar needs a via, got {len(vias)}"


def test_the_gate_strapping_is_not_read_as_a_diffusion() -> None:
    """The control: the cell's other metal1 must not be counted.

    Without it the bar count would be right for the wrong reason, and a
    device whose gate stub happened to be tall would strap the gate to the
    drain -- which is what the first version of this module did on metal1,
    and the extraction read one net for drain, gate and source.
    """
    assert len(device(4).get_polygons(by_spec=True)[sky130.METAL1_GDS]) == 6
    assert len(device_strap.diffusion_bars(device(4))) == 5


def test_the_two_rails_never_overlap() -> None:
    """Drawn overlapping they would be one net, and pass every deck."""
    for fingers in (2, 4, 8, 16):
        bars = device_strap.diffusion_bars(device(fingers))
        drain, source = device_strap.rail_heights(bars)
        gap = abs(drain - source) - device_strap.RAIL_WIDTH
        assert gap >= device_strap.RAIL_GAP - 1e-9, f"{fingers} fingers: {gap:.4f} um"


def test_a_finger_too_short_for_two_rails_is_refused() -> None:
    """Refused at the bound rather than drawn as a short.

    The rails sit inside the device's own height, so a narrow finger runs
    out of room for them. The input switches' units are half a micrometre
    wide, which is exactly this case, so it is a real geometry and not a
    hypothetical -- and it has to raise rather than silently merge.
    """
    needed = 2 * device_strap.RAIL_WIDTH + device_strap.RAIL_GAP
    with pytest.raises(ValueError, match="cannot hold two rails"):
        device_strap.rail_heights(device_strap.diffusion_bars(device(4, needed / 4)))
    # And a finger with room must not raise, or the test above passes for
    # every input and says nothing.
    device_strap.rail_heights(device_strap.diffusion_bars(device(4, needed)))


def test_a_device_with_one_diffusion_is_not_fingered() -> None:
    with pytest.raises(ValueError, match="not a fingered device"):
        device_strap.strap(None, device(0), (0.0, 0.0), None)


#: The width the DAC switches' unit is netlisted at, and the input switches'
#: nfet unit with it (`analog.MosSwitches.w_unit`, `.w_dac_n`). Written here
#: as the number rather than imported because what this pins is that *this*
#: width has a construction, and importing it would let the two move together
#: and still agree.
NARROW_FINGER = 0.5


def test_the_switch_unit_width_has_a_drawable_construction() -> None:
    """Half a micrometre is under `strap`'s floor and is drawn anyway.

    The record carried this the other way round for a while -- that 2,048 of
    the DAC switches' fingers "have no drawable construction today", which was
    true of `strap` alone and stopped being true when `strap_outside` arrived.
    The input switch block draws 1,024 fingers at exactly this width, five
    decks clean and matching uniquely, so the claim is refuted by a block in
    the tree; this is the test that would have noticed.
    """
    bars = device_strap.diffusion_bars(device(4, NARROW_FINGER / 2))

    # The floor is real, and it is `strap`'s alone.
    with pytest.raises(ValueError, match="cannot hold two rails"):
        device_strap.rail_heights(bars)

    drawn = {}
    rails = device_strap.strap_outside(
        gdspy.Cell("narrow", exclude_from_current=True),
        device(4, NARROW_FINGER / 2),
        (0.0, 0.0),
        lambda cell, lo, hi, layer: drawn.setdefault(layer, []).append((lo, hi)),
    )
    assert rails["drain"]["bars"] + rails["source"]["bars"] == len(bars), (
        "the two rails do not account for every diffusion, so a finger is "
        f"left out of the device: {rails}"
    )
    assert len(drawn[sky130.VIA1_GDS]) == len(bars), "every bar needs its own via1"

    # The one way this can go wrong is the two rails meeting, which is a short
    # no deck reports -- the same defect the comparator's capacitor straps had.
    apart = abs(rails["drain"]["y"] - rails["source"]["y"])
    assert apart >= device_strap.RAIL_WIDTH + device_strap.RAIL_GAP - 1e-9, (
        f"the outside rails are {apart:.4f} um apart, closer than they may be drawn"
    )


def test_the_outside_rails_leave_the_device_rather_than_shrinking_to_fit() -> None:
    """The control for the test above: it must be the *reach* that gives way.

    If `outside_rail_offsets` ever came back inside the finger it would still
    satisfy a spacing check between the two rails while being the construction
    that cannot be drawn. So the rails are asserted to sit outside the bars,
    and the margin is asserted to grow as the finger narrows -- the opposite
    of what a fit-inside scheme does.
    """
    reaches = {}
    for width in (NARROW_FINGER, 1.0, 4.0):
        bars = device_strap.diffusion_bars(device(4, width / 2))
        drain, source = device_strap.outside_rail_offsets(bars)
        assert drain > width / 2 and source < -width / 2, (
            f"a {width} um finger puts a rail inside the device: {drain}, {source}"
        )
        reaches[width] = abs(drain - source) - width

    assert len(set(round(r, 9) for r in reaches.values())) == 1, (
        f"the reach past the device is not the same at every width: {reaches} -- "
        "so this is not a constant clearance and the mechanism has changed"
    )
