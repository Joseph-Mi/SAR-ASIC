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


def test_the_constant_is_held_against_the_dac_as_well_as_the_generator() -> None:
    """`GATE_GAP` has two consumers and was validated against one.

    `RISER_COLUMNS` sets `phase_gen_place.GATE_GAP`, which
    `dac_switch_place` imports and spends on 94 gate gaps -- and the test
    above asks only the phase generator, whose demand is the smaller of the
    two. So the constant that decides the DAC's logic width has been graded
    by a block that is not the DAC.

    Measured, per gate gap:

        phase generator    64 over 26 gaps = 2.462
        DAC switches      287 over 94 gaps = 3.053

    **Which settles a lever CLAUDE.md's open finding proposes and this test
    refuses.** That finding says collapsing the logic into one row-pair
    needs `GATE_GAP` at 2.600 -- `RISER_COLUMNS` of 3, since the constant is
    `METAL3_CROWDING` 0.800 plus 0.600 a column -- and that 3 "still holds
    three riser columns against a measured demand of 2.65". 2.65 is neither
    block's number. At 3 columns the DAC gets 282 against 287 wanted, so the
    lever is short by five risers and the finding's arithmetic rests on a
    demand nobody measured.

    So 4 is not over-provisioning, it is what the DAC needs, and the
    docstring's own argument for fewer was made about the wrong block. The
    slack is +89 on the DAC and +40 on the generator, which is why this
    asserts the binding one.
    """
    import analog
    import dac_switch_place  # noqa: F401  -- the second consumer of GATE_GAP
    import devices
    import phase_gen_place as place
    import phase_gen_route as route

    scheme = analog.NonOverlap(devices=devices.Sky130("tt"))
    body = list(analog.dac_switch_devices(scheme=scheme))
    demand = route.riser_demand(body)["per_net_and_gate"]
    gaps = len(place.gates(body))
    available = place.RISER_COLUMNS * gaps

    assert available >= demand, (
        f"{available} columns reserved ({place.RISER_COLUMNS} x {gaps} gaps) against "
        f"{demand} wanted by the DAC's logic: the channel does not carry the nets"
    )
    # The DAC is the binding consumer, which is the whole point of this test
    # existing beside the one above.
    generator = route.riser_demand(_phase_gen_body())["per_net_and_gate"]
    assert demand / gaps > generator / len(place.gates(_phase_gen_body())), (
        "the generator now wants more per gap than the DAC, so the test above "
        "is the binding one and this one has stopped being the control"
    )
    # And the lever the open finding proposes does not fit, which is the
    # result worth having: one column fewer is 2.600 um of gate gap and five
    # risers short.
    assert (place.RISER_COLUMNS - 1) * gaps < demand, (
        "three riser columns now carry the DAC, so GATE_GAP can come down to "
        "2.600 um and the open finding's one-row-pair lever is available -- "
        "say what changed, because this is a floorplan lever"
    )
