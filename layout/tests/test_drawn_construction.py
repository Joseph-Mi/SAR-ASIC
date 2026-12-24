"""Which construction each block is *drawn* as, held to the junction it buys.

This test exists because its absence let a number go stale in a way nothing
could report. `.claude/CLAUDE.md` carried "the gap is 1.33x at the top
switch" for weeks while the top switch was drawn `nf=1`, where the gap is
exactly 1.0000 -- because 1.33x came from `test_finger_split.as_drawn`,
which takes `ceil(W / W_FINGER_MAX)` fingers and therefore answers for a
construction the layout rejected on three on-resistance measurements.

Neither document was wrong about its own subject. What was missing is a
statement, anywhere, of what the block is drawn as. A figure computed for
one construction could sit beside a block built as another and the two
could never meet.

So: read the drawing policy from the one place that sets it, compute what
it implies, and fail if either moves.
"""

from __future__ import annotations

import ast
import pathlib

import pytest

import sky130

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
SCRIPT = ROOT / "scripts" / "top-switch-layout.py"

#: The top switch's total channel, and what the netlister splits it into.
#: Both read from the netlist in the circuit test; restated here only as the
#: arithmetic's inputs, and `test_the_netlist_still_splits_the_top_switch`
#: is what stops them drifting from it.
TOTAL_UM = 8.0
LENGTH_UM = 0.15


def drawing_policy() -> dict[str, int]:
    """`FINGERS` out of the generator, without importing it.

    Parsed rather than imported because the module's name is not an
    identifier and importing it would want the PDK. A test that needs the
    PDK to state a *policy* would skip in CI, which is where this one has
    to run.
    """
    tree = ast.parse(SCRIPT.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "FINGERS" for t in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{SCRIPT} declares no FINGERS, so nothing states the drawing")


def junction(w: float, nf: int) -> float:
    """The PDK's own expression for a device's source and drain area."""
    g = sky130.mosfet(w=w, length=LENGTH_UM, nf=nf)
    return g["ad"] + g["as"]


def test_the_generator_still_states_which_construction_it_draws():
    """If `FINGERS` goes away, every figure below is about nothing."""
    assert drawing_policy() == {"top": 1}, (
        f"the top switch's drawing policy is {drawing_policy()}, not one finger. "
        "docs/switch-layout.md has the three measurements behind nf=1; change them "
        "and this test together, never one alone"
    )


def test_the_benches_carry_exactly_the_junction_the_top_switch_is_drawn_with():
    """1.0000x, and it is 1.0000x *because* the block is drawn `nf=1`.

    The netlister emits `W=4 nf=1 mult=2 m=2`, i.e. 2 x (1.16 + 1.16) =
    4.64 um2. One undivided 8 um finger is 2.32 + 2.32 = the same. So the
    "twice the junction a drawn device would have" finding does not reach
    this block, and `.claude/CLAUDE.md` says so now.
    """
    drawn = junction(TOTAL_UM, drawing_policy()["top"])
    split = sky130.W_FINGER_MAX  # only to make the next line's premise explicit
    copies = 2
    netlisted = copies * junction(TOTAL_UM / copies, 1)
    assert TOTAL_UM / copies < split, "the netlister would not split into two copies"
    assert netlisted == pytest.approx(drawn), (
        f"the benches carry {netlisted:.4f} um2 against the drawn {drawn:.4f}, "
        f"a ratio of {netlisted / drawn:.4f}x. At nf=1 these are the same quantity; "
        "if they have parted, either the drawing or sky130.mosfet has moved"
    )


def test_the_ratio_moves_with_the_construction():
    """The control, and the reason the figure above is a measurement.

    A ratio of exactly 1.0000 is the shape this project has twice mistaken
    for a result -- a spread of zero, a perfectly flat column. It is only
    meaningful if the same arithmetic reads something else for a different
    drawing. It does, and `nf=2` is the 1.3333 that was quoted at this
    block.
    """
    ratios = {nf: 2 * junction(TOTAL_UM / 2, 1) / junction(TOTAL_UM, nf) for nf in (1, 2, 4, 8)}
    assert ratios[1] == pytest.approx(1.0)
    assert ratios[2] == pytest.approx(4 / 3), (
        f"nf=2 reads {ratios[2]:.4f}, not the 1.3333 test_finger_split asserts: "
        "the two instruments have parted and one of them is wrong"
    )
    assert len(set(round(r, 6) for r in ratios.values())) == len(ratios), (
        f"every finger count gives the same ratio ({ratios}), so this arithmetic "
        "is not reading nf at all and the 1.0000 above is its own constant"
    )
    assert ratios[1] < ratios[2] < ratios[4] < ratios[8], (
        f"the ratio does not grow with fingers: {ratios}"
    )
