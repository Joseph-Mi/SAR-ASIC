"""The capacitor band's arithmetic, and the checks that keep it honest.

No geometry here: every one of these is a statement about sizes and
positions, which is what the band gets wrong when it gets anything wrong.
The two defects this module actually shipped were a plate whose contact came
out a grid step too wide and three capacitors shorted onto one net, and both
are pinned below.
"""

import pytest

import comparator_caps as caps
import sky130

TARGETS = {"xp": 200e-15, "xn": 200e-15, "bias": 100e-15}


def test_a_plate_is_an_even_number_of_grid_steps() -> None:
    """Because everything on it is drawn as centre plus and minus a half.

    An odd side puts the centre on a half-grid point, and the two edges of a
    centred shape then snap in opposite directions: the first version drew a
    6.925 um plate and got a 0.205 um via3 against the exact 0.2 the process
    allows. Only the BEOL deck saw it.
    """
    side = caps.plate_side(caps.SEGMENT)
    steps = round(side / sky130.LAYOUT_GRID)
    assert steps % 2 == 0, f"{side} um is {steps} grid steps, so its centre is off grid"


def test_an_odd_side_really_would_land_off_grid() -> None:
    """The control: the rule above is guarding against something real."""
    odd = 6.925
    assert round(odd / sky130.LAYOUT_GRID) % 2 == 1
    half_steps = (odd / 2) / sky130.LAYOUT_GRID
    assert abs(half_steps - round(half_steps)) == pytest.approx(0.5, abs=1e-6)


def test_every_capacitor_reaches_the_value_it_stands_for() -> None:
    plan = caps.geometry(TARGETS)
    for net, want in TARGETS.items():
        assert plan["farads"][net] == pytest.approx(want, rel=0.02)


def test_the_plates_are_one_shape_so_the_matched_pair_matches() -> None:
    """`mim_unit` warns that the bias acts on both dimensions, so equal area
    is not equal value. `xp` and `xn` face each other across the latch and
    any difference between them is offset, so they are the same square."""
    plan = caps.geometry(TARGETS)
    sides = {p["side"] for p in plan["plates"]}
    assert len(sides) == 1
    assert plan["farads"]["xp"] == plan["farads"]["xn"]


def test_a_target_that_is_not_whole_plates_is_refused() -> None:
    with pytest.raises(ValueError, match="whole number"):
        caps.segments({**TARGETS, "bias": 137e-15})


def test_a_capacitor_the_band_does_not_draw_is_refused() -> None:
    with pytest.raises(ValueError, match="not capacitors"):
        caps.segments({**TARGETS, "cxx": 100e-15})


def test_the_band_fits_the_width_of_the_block_it_sits_under() -> None:
    plan = caps.geometry(TARGETS)
    assert plan["width"] <= 25.77


def test_every_column_rises_into_its_own_trunk() -> None:
    """The whole reason `ORDER` is what it is."""
    plan = caps.geometry(TARGETS)
    trunks = {
        "bias": (2.040, 3.270, 6.630),
        "xn": (7.140, 7.290, 23.460),
        "xp": (9.690, 7.960, 20.400),
    }
    ox = caps.band_origin_x(plan, trunks, -1.41)
    margin = sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL3_ENCLOSURE
    for index, net in enumerate(caps.ORDER):
        centre = caps.column_centre(plan, index, ox)
        left, _, right = trunks[net]
        assert left + margin <= centre <= right - margin, f"{net} at {centre}"


def test_trunks_that_cannot_all_be_reached_are_refused_not_jogged() -> None:
    """A jog on met4 is a short, because met4 is one layer and the risers
    cross it. The band refuses to place itself rather than drawing one."""
    plan = caps.geometry(TARGETS)
    # bias wants the band far left and xp wants it far right, by more than
    # the two columns are apart. Checked to be genuinely unsatisfiable
    # rather than merely awkward: the band is 15.58 um across its outer
    # columns and these trunks are 20 um apart.
    impossible = {
        "bias": (0.0, 3.270, 1.0),
        "xn": (7.140, 7.290, 23.460),
        "xp": (24.000, 7.960, 25.000),
    }
    with pytest.raises(ValueError, match="no x places every capacitor"):
        caps.band_origin_x(plan, impossible, -1.41)


def test_a_plate_larger_than_the_process_draws_is_refused() -> None:
    with pytest.raises(ValueError, match="largest the process draws"):
        caps.plate_side(sky130.mim_capacitance(sky130.MIM_SIDE_MAX, sky130.MIM_SIDE_MAX) * 2)
