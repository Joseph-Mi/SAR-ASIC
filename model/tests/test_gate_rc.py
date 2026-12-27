"""The gate's own poly RC, against the margins it could threaten."""

import pytest

import gate_rc

#: The smallest phase-ordering margin on record (DD-18, after the forced-input
#: glue took it from 92.5 ps). This is what a gate's own RC has to be small
#: against -- not the conversion clock, which is three orders larger.
SMALLEST_MARGIN_PS = 63.0


def test_the_oxide_density_agrees_with_the_figure_used_elsewhere():
    """A units slip here is silent, because it makes every tau *smaller*.

    The first version returned 8.3e-9 fF/um2 -- a factor of 1e-9 -- and every
    gate came out at 0.000 ps, which is the answer one hopes for. It was
    caught only because the reference figure was printed beside it.
    """
    assert gate_rc.cox_ff_per_um2() == pytest.approx(8.33, abs=0.01)


def test_the_law_is_the_elmore_one_and_improves_as_the_square_of_the_cuts():
    """Two cuts beat one by 4x, not 2x: each segment is half as long AND
    there are two of them, and R/3 becomes R/12 at the ends."""
    one = gate_rc.gate_resistance(8.0, gate_rc.L_UM, 1)
    two = gate_rc.gate_resistance(8.0, gate_rc.L_UM, 2)
    four = gate_rc.gate_resistance(8.0, gate_rc.L_UM, 4)
    assert two / four == pytest.approx(4.0)
    assert one > two


def test_the_top_switch_as_drawn_is_two_orders_inside_the_margin():
    """It has an 8 um gate and only two contacts, which is the case the
    contact-everything practice warns about. Measured, it is fine."""
    tau = gate_rc.top_switch_tau_ps(contacts=2)
    assert tau < SMALLEST_MARGIN_PS / 100, (
        f"the top switch's gate RC is {tau:.3f} ps against a {SMALLEST_MARGIN_PS} "
        "ps ordering margin, which is no longer negligible"
    )


def test_a_single_contact_on_the_top_switch_would_not_be_negligible():
    """Control: the test above is only worth having if the quantity can be
    large. One contact on the same gate is 16x worse and reaches a tenth of
    the margin, so the law is discriminating rather than always small."""
    one = gate_rc.gate_tau_ps(gate_rc.W_TOP_UM, gate_rc.L_UM, 1)
    two = gate_rc.top_switch_tau_ps(contacts=2)
    assert one / two == pytest.approx(16.0)
    assert one > SMALLEST_MARGIN_PS / 10


def test_the_widest_device_is_unusable_undivided_and_fine_as_fingered():
    """The MSB reference switch is 512 um of gate. In one piece its own poly
    would take 35 ns to turn on -- 500x the conversion clock's own margin --
    and fingering it is what makes it a transistor rather than a resistor.

    This is why the practice matters and why it is already satisfied: a
    finger carries a gate contact, so dividing for the models divides the
    gate resistance by the square of the same number.
    """
    undivided = gate_rc.gate_tau_ps(512.0, gate_rc.L_UM, 1)
    assert undivided > 1000.0
    fingered = gate_rc.gate_tau_ps(512.0, gate_rc.L_UM, 104)
    assert fingered < 1.0


def test_a_gate_with_no_contact_is_refused():
    with pytest.raises(ValueError):
        gate_rc.gate_resistance(8.0, gate_rc.L_UM, 0)
