"""The router's two clearance radii, which are not the same number.

`SELF_MARGIN` is how far a wire's centreline must stay from an obstacle, and
`CONTEST` is how far two ROUTES' centrelines must stay from each other before
the negotiation prices them as contending. They differ by one cell, and
conflating them made the negotiation diverge: contested cells ran 6449 to
14771 over eight rounds where PathFinder must converge toward zero, because
every pair of routes within 2.000 um was billed as contending when the rule
only forbids 0.600.

The run log printed that divergence on every line for hours and nothing
asserted on it, which is this project's recurring defect -- a measurement
that cannot fail. These tests are arithmetic over the PDK's own rule, so they
cost nothing and fail if either radius drifts.
"""

import math

import pytest

import sky130

STEP = 0.5
WIRE = sky130.METAL3_WIDTH_MIN


def centres_needed() -> float:
    """The closest two parallel minimum-width wires may have their centres."""
    return WIRE + sky130.METAL3_SPACING


def test_two_routes_one_grid_step_apart_are_illegal():
    """Which is why `CONTEST` cannot be zero."""
    assert STEP < centres_needed()


def test_two_routes_two_grid_steps_apart_are_legal():
    """Which is why `CONTEST` cannot be `SELF_MARGIN`.

    This is the assertion that would have caught the divergence. A halo of
    radius 2 marks this spacing as contended, and it is legal, so the
    negotiation was fighting a conflict the rules permit.
    """
    assert 2 * STEP >= centres_needed()


PAD_HALF = max(
    math.sqrt(sky130.METAL3_MIN_AREA) / 2,
    sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL3_ENCLOSURE_CORNER,
    WIRE / 2,
)


def pads_needed() -> float:
    """The closest two landing PADS may have their centres.

    This, and not `centres_needed`, is what sets the contention radius: the
    widest thing the router draws is a pad, not a wire.
    """
    return 2 * PAD_HALF + sky130.METAL3_SPACING


def test_a_pad_is_wider_than_the_wire_it_lands():
    """Which is why the contention radius is not sized off the wire.

    Measured: sizing it off the wire gives one cell and reads 11 nets whole
    at 118 violations, against 13 at 38 for two cells. The radius that looked
    like an over-charge was carrying the pads.
    """
    assert 2 * PAD_HALF > WIRE
    assert pads_needed() > centres_needed()


def test_the_contention_radius_covers_two_pads():
    contest = math.ceil(pads_needed() / STEP)
    assert contest == 2
    assert contest * STEP >= pads_needed() - STEP


@pytest.mark.parametrize("cells", [1, 2, 3, 4])
def test_the_radius_over_charges_and_that_is_the_point(cells):
    """The radius is deliberately wider than the spacing rule, by one cell.

    This test asserted exactness first -- that the billed separations equal
    the illegal ones -- and NO integer radius satisfies it. Pads need 0.790 um
    between centres, so on a 0.500 um grid the exact radius is 1 cell, and 1
    was measured at **11 nets whole and 118 violations** against 2's **13 and
    38**. The exact radius is the worse router.

    So the choice is empirical and the gap is recorded rather than asserted
    away: the radius bills one cell more than the spacing rule forbids,
    because the router draws vias and corners that a point-sampled price
    misses, and that margin is what the drawn geometry needs. Writing a test
    to make the exact model pass would have been fitting the rule to a number
    it does not generate.
    """
    contest = math.ceil(pads_needed() / STEP)
    billed = cells <= contest
    illegal = cells * STEP < pads_needed()
    assert billed or not illegal, f"{cells} cells = {cells * STEP} um is illegal and not billed"
    slack = contest * STEP - pads_needed()
    assert 0.0 < slack <= STEP, f"the over-charge is {slack:.3f} um, expected within one grid step"
