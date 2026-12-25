"""`RISER_COLUMNS` against the demand it is supposed to cover.

**This test is named in that constant's own docstring as "what holds it" and
did not exist.** `grep -rn test_the_block_has_the_riser_columns_it_needs`
returned exactly one line -- the docstring promising it. So the channel
reservation every logic block in this project is drawn with was held by
prose, which is the defect the CLAUDE.md record catalogues fourteen times.

What writing it found is that the prose and the constant disagree. The
docstring argues for **two** columns a gap, in three independent places:

    "Two per gap over 26 gaps is 52 against the 49 wanted."
    "It costs 26 gaps times 1.20 um"          -- 1.20 = 2 x 0.600
    "takes the block to about 112 um"         -- the width at two

and the constant is **4**. It was introduced at 4, so this is not a raise
that went unrecorded in prose; it is prose that was written for a value the
commit did not use. Whether the doubling is margin somebody measured or a
number somebody doubled is not recoverable from the tree, which is the cost
of not having had this test.

So what is asserted here is the direction the docstring's own accounting
supports -- that the reservation covers the demand -- plus the discrepancy
itself, so that closing it is a deliberate act and not a silent edit.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]


def _phase_gen_body() -> list[str]:
    import analog

    return list(analog.generator_devices())


def test_the_block_has_the_riser_columns_it_needs() -> None:
    """The reservation covers the per-net-and-gate demand, with slack.

    `per_net_and_gate` is the scheme the block is routed with -- a riser for
    each gate a net touches. `per_terminal` is the input switches' scheme
    and `riser_demand` keeps it as the control that does not fit.
    """
    import phase_gen_place as place
    import phase_gen_route as route

    body = _phase_gen_body()
    demand = route.riser_demand(body)
    gaps = len(place.gates(body))
    available = place.RISER_COLUMNS * gaps

    assert available >= demand["per_net_and_gate"], (
        f"{available} columns reserved ({place.RISER_COLUMNS} x {gaps} gaps) against "
        f"{demand['per_net_and_gate']} wanted: the channel does not carry the nets, "
        "which is the failure a comb on metal4 hit on its 28th net"
    )


def test_the_control_scheme_is_the_one_that_does_not_fit() -> None:
    """A reservation that covers every scheme is not evidence it is sized.

    `riser_demand` keeps `per_terminal` precisely so the fitting scheme can
    be told from a reservation large enough for anything. If this ever
    passes, the constant has grown past the point where it measures anything.
    """
    import phase_gen_place as place
    import phase_gen_route as route

    body = _phase_gen_body()
    demand = route.riser_demand(body)
    available = place.RISER_COLUMNS * len(place.gates(body))
    assert available < demand["per_terminal"], (
        f"{available} columns covers even the per-terminal scheme "
        f"({demand['per_terminal']}), so this reservation is not sized to a "
        "demand and the test above cannot fail"
    )


def test_the_constant_and_its_docstring_disagree() -> None:
    """Pinned so that reconciling them is deliberate.

    The docstring's accounting is for two columns a gap and the constant is
    four. Delete this test when one of the two is changed to match the other
    -- and when it is, the thing to record is which of them was right.
    """
    import phase_gen_place as place

    source = pathlib.Path(ROOT / "layout/phase_gen_place.py").read_text()
    assert "Two per gap over 26 gaps is 52" in source, (
        "the docstring's own arithmetic has changed; re-read it against the constant"
    )
    assert place.RISER_COLUMNS == 4, (
        f"RISER_COLUMNS is {place.RISER_COLUMNS}. If it was brought to the 2 its "
        "docstring argues for, or the docstring was corrected to 4, delete this test "
        "and record which was right in the commit."
    )
