"""The supply stripe: its resistance, its current limit, and whether the
width the platform permits is a width this project can use.

The answer is no, and that is the reason this module exists. TinyTapeout
states one number about supply stripes -- 1.2 um minimum -- and it is a
drawing rule: what the process will etch, not what a wire will survive. Read
as permission to draw 1.2 um, it is a melted stripe.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

import pdn
import sky130
import template
import tinytapeout

#: A convenient stripe to reason about: 100 squares of 1 ohm each.
LENGTH, WIDTH, SHEET = 100.0, 1.0, 1.0
TOTAL = 100.0


def _ladder(total_current: float, total_resistance: float, feeds: int, spread: bool) -> float:
    """The worst drop on a discretised line, solved rather than asserted.

    A test model, because the factors in `pdn.FEED` are the output of four
    integrals and a factor that is wrong by two is not visible by reading.
    The line is cut into segments, each carrying whatever current passes it,
    and the drop is accumulated; `spread` draws the load evenly along the
    line and otherwise it is drawn at one point -- the far end for a single
    feed, the centre for two.
    """
    n = 20000
    dr = total_resistance / n
    if feeds == 1:
        draw = np.full(n, total_current / n) if spread else np.zeros(n)
        if not spread:
            draw[-1] = total_current
        # Current in segment i is everything still to be drawn at or past it.
        carried = np.cumsum(draw[::-1])[::-1]
        return float(np.sum(carried * dr))
    # Two feeds: by symmetry each end supplies half the line.
    half = _ladder(total_current / 2, total_resistance / 2, 1, spread)
    return half


@pytest.mark.parametrize(
    ("feed", "spread", "feeds"),
    [
        (("one", "end"), False, 1),
        (("one", "spread"), True, 1),
        (("both", "centre"), False, 2),
        (("both", "spread"), True, 2),
    ],
)
def test_each_feed_factor_matches_a_solved_ladder(feed, spread, feeds):
    """1, 1/2, 1/4, 1/8 are integrals, and this is the integral."""
    modelled = pdn.drop(1.0, LENGTH, WIDTH, SHEET, feed)
    solved = _ladder(1.0, TOTAL, feeds, spread)
    assert modelled == pytest.approx(solved, rel=1e-3), (
        f"{feed} is {pdn.FEED[feed]} of I*R in the model and {solved / TOTAL:.4f} solved"
    )


def test_the_ladder_distinguishes_the_four_cases():
    """The control. If it returned the same number for every arrangement, the
    test above would pass by comparing a constant with a constant."""
    solved = {
        (f, s): _ladder(1.0, TOTAL, n, s)
        for f, s, n in [("one", False, 1), ("one", True, 1), ("both", False, 2), ("both", True, 2)]
    }
    assert len(set(round(v, 6) for v in solved.values())) == 4, solved


def test_resistance_is_squares_times_the_sheet():
    assert pdn.resistance(200.0, 2.0, 0.056) == pytest.approx(100 * 0.056)


def test_the_width_a_drop_needs_inverts_the_drop_it_causes():
    """`R` goes as `1/W`, so the inverse is exact rather than a search."""
    want = 0.05
    width = pdn.width_for_drop(20e-3, 205.76, 0.056, want)
    assert pdn.drop(20e-3, 205.76, width, 0.056) == pytest.approx(want)


def test_the_width_electromigration_needs_carries_exactly_that_current():
    width = pdn.width_for_current(20e-3, 6.8)
    assert width * 6.8e-3 == pytest.approx(20e-3)
    assert pdn.stripes_for_current(20e-3, width, 6.8) == 1


def test_stripes_and_vias_round_up_because_half_a_conductor_carries_nothing():
    assert pdn.stripes_for_current(20e-3, 1.2, 6.8) == 3
    assert pdn.vias_for_current(20e-3, 0.48) == 42


@pytest.mark.parametrize(
    ("call", "args"),
    [
        (pdn.squares, (100.0, 0.0)),
        (pdn.squares, (0.0, 1.0)),
        (pdn.width_for_current, (1e-3, 0.0)),
        (pdn.stripes_for_current, (1e-3, 0.0, 6.8)),
        (pdn.vias_for_current, (1e-3, 0.0)),
    ],
)
def test_a_conductor_that_cannot_carry_anything_is_refused(call, args):
    """Each of these would otherwise divide by zero and answer `inf`, which
    reads as a stripe of unlimited capacity."""
    with pytest.raises(ValueError):
        call(*args)


def test_an_unknown_feed_arrangement_is_refused():
    with pytest.raises(KeyError):
        pdn.drop(1e-3, 100.0, 1.0, 1.0, ("three", "ends"))


# --- what the two laws say about this project, at the width the platform
# --- permits. Needs the process, because both numbers are read from it.

needs_pdk = pytest.mark.skipif(not sky130.pdk().is_dir(), reason="no process tree")


@needs_pdk
def test_the_permitted_minimum_width_does_not_carry_this_projects_own_budget():
    """The finding, and the reason `POWER_STRIPE_WIDTH_MIN` is not a target.

    Electromigration binds and it binds by a wide margin: met4 averages
    6.8 mA per micrometre of width at 90 C, so the 1.2 um the specification
    permits carries 8.16 mA, against the 20 mA this project has already
    budgeted for everything it switches at once. That is 2.45x over, and it
    is the one of the two laws that no floorplan decision can soften -- the
    whole current passes the narrowest point whatever the feed looks like.

    Resistance agrees but is weaker evidence, because its answer depends on
    where the platform's grid lands: 192 mV on a single feed, 2x the allowed
    droop, and 24 mV once both ends feed a spread load.

    So the stripe must be at least 2.94 um, or there must be three of them.
    Stated as a test because the specification states only the minimum, and a
    minimum read as a recommendation is how this one would be drawn.
    """
    layer = tinytapeout.POWER_STRIPE_LAYER
    current = tinytapeout.I_PDN_DROP
    limit = sky130.current_limit(layer)

    carried = tinytapeout.POWER_STRIPE_WIDTH_MIN * limit * 1e-3
    assert carried < current, (
        f"{layer} now carries {carried * 1e3:.2f} mA at the permitted minimum "
        f"width against a {current * 1e3:.0f} mA budget. If the process or the "
        "budget moved, this finding is stale and docs/floorplan.md says so too"
    )
    assert pdn.width_for_current(current, limit) == pytest.approx(2.94, abs=0.01)
    assert pdn.stripes_for_current(current, tinytapeout.POWER_STRIPE_WIDTH_MIN, limit) == 3


@needs_pdk
def test_electromigration_is_the_binding_law_and_not_the_drop():
    """Which of the two decides is the actionable part.

    If the drop bound were the larger, the answer would be a floorplan
    question -- feed the stripe from both ends and it goes away. It is not:
    the current limit asks for more width than the droop budget does, on the
    pessimistic feed and a fortiori on any other.
    """
    layer = tinytapeout.POWER_STRIPE_LAYER
    span = template.die_area()[1] - 2 * tinytapeout.POWER_STRIPE_INSET_MAX
    by_current = pdn.width_for_current(tinytapeout.I_PDN_DROP, sky130.current_limit(layer))
    by_drop = pdn.width_for_drop(
        tinytapeout.I_PDN_DROP,
        span,
        sky130.sheet_resistance(layer),
        tinytapeout.V_PDN_DROP,
    )
    assert by_current > by_drop, (
        f"the droop budget now asks for {by_drop:.2f} um against "
        f"electromigration's {by_current:.2f} um, so the binding law has "
        "changed and the advice in docs/floorplan.md with it"
    )


@needs_pdk
def test_the_process_states_no_current_rule_in_any_drc_deck():
    """Why these numbers come from the technology LEF at all.

    A stripe too narrow for its current is DRC clean on all five decks -- the
    rule simply is not there -- so this is the one place in the tree that can
    refuse it. The control for reading an unusual file is that the usual ones
    really are silent.
    """
    for deck in (sky130.drc_magic(), sky130.drc_klayout()):
        text = deck.read_text(errors="ignore").lower()
        assert "electromigration" not in text
        assert "currentdensity" not in text
    assert sky130.current_limit("met4") > 0, "and the LEF is not silent"


@needs_pdk
def test_the_floorplan_document_states_the_widths_the_laws_give():
    """The document explains the finding and the laws own the numbers.

    A budget checked against a number in prose is checked against nothing --
    the standing finding this repository keeps against its own documents --
    and this one now carries four figures that are outputs of `pdn` and
    `sky130`. So they are read back out of it.
    """
    import pathlib
    import re

    root = next(
        p for p in pathlib.Path(__file__).resolve().parents if (p / "pyproject.toml").exists()
    )
    text = (root / "docs" / "floorplan.md").read_text()

    layer = tinytapeout.POWER_STRIPE_LAYER
    current = tinytapeout.I_PDN_DROP
    limit = sky130.current_limit(layer)
    span = template.die_area()[1] - 2 * tinytapeout.POWER_STRIPE_INSET_MAX

    stated = {
        "electromigration width": pdn.width_for_current(current, limit),
        "drop width": pdn.width_for_drop(
            current, span, sky130.sheet_resistance(layer), tinytapeout.V_PDN_DROP
        ),
        "carried at the minimum": tinytapeout.POWER_STRIPE_WIDTH_MIN * limit,
        "drop at the minimum": pdn.drop(
            current, span, tinytapeout.POWER_STRIPE_WIDTH_MIN, sky130.sheet_resistance(layer)
        )
        * 1e3,
    }
    # Checked as "the document states this figure, correctly rounded".
    # Comparing strings fails because the document writes 192 mV and 2.94 um,
    # so no single number of decimals matches both; comparing with a fixed
    # tolerance fails too, because 2.30 against 2.3045 is a fifty-times
    # coarser agreement than 192 against 192.04. Rounding each written figure
    # to its own precision is the only rule that fits every row, and it is
    # also the honest claim: prose is allowed to round and not to differ.
    written = re.findall(r"\d+(?:\.\d+)?", text)
    for what, value in stated.items():
        assert any(
            round(value, len(n.split(".")[1]) if "." in n else 0) == float(n) for n in written
        ), f"{what} is {value:.4f} and no figure in the document rounds to it"

    assert f"{limit} mA per micrometre" in text


# --- via arrays ------------------------------------------------------------

VIA_OHM = 8.0  # sky130 via3 at the high-resistance corner, LEF and Magic agree
#: met3/met4 at the same corner. NOT `SHEET` above, which is a unit sheet the
#: feed-factor tests use to make `I*R` equal 1 -- a via ladder's lambda is a
#: ratio of real resistances and a unit sheet makes it 2 rungs instead of 8.4.
VIA_SHEET = 0.056
CUTS = 7  # what fits across a 2.940 um stripe
VIA_PITCH = 0.4


def _rung_and_rail(cuts: int = CUTS, pitch: float = VIA_PITCH, sheet: float = VIA_SHEET):
    """One row of cuts as a rung, and one row-pitch of metal as a rail."""
    return VIA_OHM / cuts, sheet * pitch / (cuts * pitch)


def _nodal(rungs: int, rung_ohm: float, rail_ohm: float, feed: str):
    """Per-rung current fraction, solved as a circuit rather than integrated.

    A test model for the same reason `_ladder` is one: `via_crowding` is the
    continuum limit of this, and a `coth` that is inverted or off by a factor
    of two reads perfectly well. Nodes 0..n-1 are the upper rail, n..2n-1 the
    lower; current enters upper 0 and leaves lower 0 or lower n-1.
    """
    n = rungs
    size = 2 * n
    g = np.zeros((size, size))

    def join(a: int, b: int, r: float) -> None:
        y = 1.0 / r
        g[a, a] += y
        g[b, b] += y
        g[a, b] -= y
        g[b, a] -= y

    for k in range(n - 1):
        join(k, k + 1, rail_ohm)
        join(n + k, n + k + 1, rail_ohm)
    for k in range(n):
        join(k, n + k, rung_ohm)
    inject = np.zeros(size)
    inject[0] = 1.0
    sink = n if feed == "same" else size - 1
    inject[sink] -= 1.0
    keep = [i for i in range(size) if i != sink]
    v = np.zeros(size)
    v[keep] = np.linalg.solve(g[np.ix_(keep, keep)], inject[keep])
    return np.array([(v[k] - v[n + k]) / rung_ohm for k in range(n)])


@pytest.mark.parametrize("feed", ["same", "opposite"])
@pytest.mark.parametrize("rungs", [2, 4, 6, 8, 12, 20])
def test_via_crowding_bounds_a_solved_ladder(feed, rungs):
    """The closed form must be conservative, and not by a silly margin.

    Conservative because a continuum collects each rung's current at a point
    where a real rung collects it over its own width. If this ever comes out
    BELOW the solve, the array is undersized and every gate still passes.
    """
    rung, rail = _rung_and_rail()
    share = _nodal(rungs, rung, rail, feed)
    solved = float(share.max() / share.mean())
    closed = pdn.via_crowding(rungs, pdn.via_ladder_length(rung, rail), feed)
    assert closed >= solved - 1e-9, f"{closed} under-reports the solved {solved}"
    assert closed <= solved * 1.25, f"{closed} is far above the solved {solved}"


def test_a_short_array_shares_its_current():
    """`u * coth(u)` is 1 in the limit, which is what makes the term safe to
    ignore on a small array -- and the reason it cannot be ignored here is
    that this one is not small against its own lambda."""
    rung, rail = _rung_and_rail()
    lam = pdn.via_ladder_length(rung, rail)
    assert pdn.via_crowding(1, lam) == pytest.approx(1.0, abs=0.01)
    assert pdn.via_crowding(2, lam) == pytest.approx(1.0, abs=0.02)
    assert pdn.via_crowding(20, lam) > 1.3


def test_lambda_does_not_move_with_the_pitch_or_the_width():
    """The cancellation the docstring claims, asserted rather than described:
    widening a row divides the rung and the rail by the same factor, so only
    the via's own resistance and the sheet decide how long an array may be.
    """
    base = pdn.via_ladder_length(*_rung_and_rail())
    for cuts in (1, 3, 7, 20):
        for pitch in (0.3, 0.4, 1.0):
            assert pdn.via_ladder_length(*_rung_and_rail(cuts=cuts, pitch=pitch)) == pytest.approx(
                base, rel=1e-12
            )
    assert base == pytest.approx(math.sqrt(VIA_OHM / (2 * VIA_SHEET)), rel=1e-12)


def test_the_uniform_count_is_not_enough_for_this_stripe():
    """The finding this exists for. `vias_for_current` divides, which assumes
    every cut carries the mean -- and at 6 rows of 7 the worst cut carries
    0.53 mA against a 0.48 limit. The array has to be longer than the
    division says, which is the opposite of the usual rounding direction.
    """
    rung, rail = _rung_and_rail()
    uniform = pdn.vias_for_current(20e-3, 0.48)
    assert uniform == 42
    rungs, crowd = pdn.via_array_for_current(20e-3, 0.48, CUTS, rung, rail, "same")
    assert rungs * CUTS > uniform, "crowding has to cost cuts or it is not modelled"
    assert rungs == 8 and crowd == pytest.approx(1.2822, abs=5e-4)
    assert 20e-3 * 1e3 * crowd / (rungs * CUTS) <= 0.48


def test_crossing_the_array_needs_fewer_cuts_than_turning_back():
    """Each half of a crossed array is its own ladder, so `u` halves -- the
    same saving `FEED` records for a centre-fed stripe."""
    rung, rail = _rung_and_rail()
    same, _ = pdn.via_array_for_current(20e-3, 0.48, CUTS, rung, rail, "same")
    opposite, _ = pdn.via_array_for_current(20e-3, 0.48, CUTS, rung, rail, "opposite")
    assert opposite < same


def test_a_narrow_array_cannot_be_made_long_enough():
    """Past lambda the cuts stop helping, so the answer is a wider array and
    the model says so rather than returning a number that does not work."""
    rung, rail = _rung_and_rail(cuts=1)
    with pytest.raises(ValueError, match="widen the array or add a tap"):
        pdn.via_array_for_current(20e-3, 0.48, 1, rung, rail, "same", max_rungs=200)


@pytest.mark.parametrize(
    "call",
    [
        (pdn.via_ladder_length, (0.0, 1.0)),
        (pdn.via_ladder_length, (1.0, 0.0)),
        (pdn.via_crowding, (0, 8.0)),
        (pdn.via_crowding, (4, 0.0)),
    ],
)
def test_a_degenerate_array_is_refused(call):
    fn, args = call
    with pytest.raises((ValueError, KeyError)):
        fn(*args)


def test_an_unknown_via_feed_is_refused():
    with pytest.raises(KeyError):
        pdn.via_crowding(4, 8.0, "sideways")
