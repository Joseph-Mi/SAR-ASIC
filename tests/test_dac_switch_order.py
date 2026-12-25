"""The DAC logic's gate order, graded on the committed annealer's objective.

This exists because the alternative is a number in a docstring, which is how
`RISER_COLUMNS` came to carry arithmetic for 2 while being set to 4 with the
test it names as "what holds it" absent from the tree.

Fabricated cell sizes and the real netlist: the comparison is of two
*orderings* over the real connectivity, so the widths only have to be
consistent between them. That also keeps this off the PDK.
"""

from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]


def _body_and_widths():
    import analog
    import comparator_layout
    import dac_switch_place as place
    import devices

    scheme = analog.NonOverlap(devices=devices.Sky130("tt"))
    netlist = (
        f".subckt dac_switches {' '.join(analog.dac_switch_terminals())}\n"
        + "\n".join(analog.dac_switch_devices(scheme=scheme))
        + "\n.ends\n"
    )
    found = comparator_layout.devices_from(netlist)
    _, logic = place.split(found)
    body = [place._line_of(d) for d in logic]
    widths = {name: 1.0 for name in {place.logic.gate_of(ln.split()[0]) for ln in body}}
    return body, widths


def test_the_slice_order_beats_the_anneal_on_the_anneals_own_objective() -> None:
    """Measured 926.42 um against 1788.51 at the real cell widths, 1.93x.

    Graded with `span_of`, which is what `annealed_order` minimises, so
    neither order is scored on a metric chosen to favour it. Quoted as a
    ratio and asserted loosely: the figure moves with the cell widths, and
    what the block rests on is that a sort key beats a 60,000-step search at
    this size -- `ANNEAL_STEPS` and `ANNEAL_SEED` were tuned on 26 gates and
    this block has 92.
    """
    import dac_switch_place as place
    import phase_gen_place as pgp

    body, widths = _body_and_widths()
    touching = pgp.nets(body)
    sliced = pgp.span_of(place.slice_order(widths), widths, touching)
    _, annealed = pgp.annealed_order(body, widths)
    assert sliced < annealed, (
        f"the slice order spans {sliced:.2f} um against the anneal's {annealed:.2f}: "
        "the ordering this block is drawn with is no longer the better one"
    )


def test_the_anneal_is_the_control_and_sees_a_span_the_slices_do_not() -> None:
    """A ratio needs a denominator that is not also small.

    If both orders came back near the same span the comparison would be
    reporting the netlist's locality rather than either ordering, and the
    conclusion -- that the search is what fails at this size -- would not
    follow. So the gap itself is asserted.
    """
    import dac_switch_place as place
    import phase_gen_place as pgp

    body, widths = _body_and_widths()
    touching = pgp.nets(body)
    sliced = pgp.span_of(place.slice_order(widths), widths, touching)
    _, annealed = pgp.annealed_order(body, widths)
    assert annealed / sliced > 1.3, (
        f"{annealed / sliced:.3f}x is too close to call: at this margin the two "
        "orderings are not distinguishable and the 1.93x finding does not hold"
    )


def test_a_greedy_branch_match_would_lose_the_comparison() -> None:
    """The mutation that made this measurement report the opposite answer.

    Reading the whole digit run as the branch puts `tp10` in branch ten, and
    with the taper stages scattered the slice order measured *worse* than the
    anneal. It is kept as a test because the bug produced a plausible number
    rather than an error.
    """
    import re

    import dac_switch_place as place
    import phase_gen_place as pgp

    body, widths = _body_and_widths()
    touching = pgp.nets(body)

    def greedy(gate: str) -> tuple:
        digits = re.search(r"(\d+)", gate)
        return (int(digits.group(1)) if digits else 99, gate)

    scattered = pgp.span_of(sorted(widths, key=greedy), widths, touching)
    proper = pgp.span_of(place.slice_order(widths), widths, touching)
    assert proper < scattered, (
        f"the greedy parse spans {scattered:.2f} um and the correct one {proper:.2f}: "
        "if these agree then the branch digit no longer decides the order"
    )
