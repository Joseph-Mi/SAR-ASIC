"""The phase generator's gate order, and that it was chosen by measuring.

In `tests/` and not `layout/tests/` because it reads `analog`, which is
`sim`, and `tests/test_layers.py` allows `layout` only `tech`,
`reference` and `model`. A cross-layer test belongs to neither layer.
"""

from __future__ import annotations

import analog
import phase_gen_place


def devices() -> list:
    return [line for line in analog.generator_devices() if line.strip()]


def test_every_device_lands_in_a_gate_with_a_partner() -> None:
    """Twenty-six gates, and not one of them half a gate.

    `gate_of` strips the last character of a device's name, which is `p`
    or `n` on a buffer and a leg number on a NOR. Both spellings have to
    strip the same way, and a device whose name did not follow either
    would land in a gate of its own -- a gate of one, which is the shape
    this asserts against rather than against a count, so adding a gate
    does not fail it.
    """
    found = phase_gen_place.gates(devices())
    assert sum(len(lines) for lines in found.values()) == len(devices())
    lonely = {gate: lines for gate, lines in found.items() if len(lines) < 2}
    assert not lonely, (
        f"gates with a single device: {sorted(lonely)} -- `gate_of` did not "
        "strip these names the way it strips the others"
    )


def test_the_order_holds_every_gate_exactly_once() -> None:
    """A permutation, which an anneal that drops a gate would not be."""
    found = phase_gen_place.gates(devices())
    order, _ = phase_gen_place.annealed_order(devices(), phase_gen_place.finger_widths(devices()))
    assert sorted(order) == sorted(found)
    assert len(order) == len(set(order))


def test_the_order_is_the_same_on_every_machine() -> None:
    """Deterministic, which a wall-clock budget would not be.

    `ANNEAL_STEPS` is a step count and `ANNEAL_SEED` is stated, because a
    layout that depends on how busy the host was is not a layout, and a
    result from an unstated seed is one nobody else can reproduce.
    """
    widths = phase_gen_place.finger_widths(devices())
    first, cost = phase_gen_place.annealed_order(devices(), widths)
    second, again = phase_gen_place.annealed_order(devices(), widths)
    assert first == second
    assert cost == again


def test_the_order_beats_the_three_it_was_measured_against() -> None:
    """The controls, kept because a search's number needs a large one.

    Two things this records that the module's prose cannot prove on its
    own. **Signal order loses** -- walking out from `sample` so a gate
    sits beside the gate it listens to is the obvious heuristic, and the
    anneal beats it, which is why the order is annealed rather than
    sorted. Which control is the *worst* is not a fixed fact: it moved
    when the phase generator grew its `force_en` port, so the test pins
    the current ranking and says so when it changes. And **the margin is
    real**: a bounded search reporting a small improvement over its start
    is indistinguishable from a search that did nothing, so the bar here
    is a factor and not an epsilon.
    """
    found = phase_gen_place.gates(devices())
    widths = phase_gen_place.finger_widths(devices())
    touching = phase_gen_place.nets(devices())
    order, cost = phase_gen_place.annealed_order(devices(), widths)
    controls = {
        "netlist": list(found),
        "alphabetical": sorted(found),
        "signal": phase_gen_place.signal_order(devices()),
    }
    scores = {
        name: phase_gen_place.span_of(candidate, widths, touching)
        for name, candidate in controls.items()
    }
    assert cost == phase_gen_place.span_of(order, widths, touching)
    for name, score in scores.items():
        assert score > 1.5 * cost, (
            f"the anneal beats {name} by only {score / cost:.2f}x "
            f"({score:.1f} against {cost:.1f}); a search that barely beats "
            "its own starting point has not been shown to be searching"
        )
    assert scores["signal"] < scores["netlist"], (
        "the netlist order is no longer the worse of the two: the finding in "
        "the module docstring ranks signal order as the worst candidate, and "
        "that is stale"
    )
    assert max(scores, key=scores.get) == "netlist", (
        f"the worst control is now {max(scores, key=scores.get)!r} "
        f"({scores}); the module docstring's ranking needs updating"
    )
    assert cost < min(scores.values()) / 1.5, (
        "the anneal no longer beats every control by the margin the docstring states"
    )


def test_both_netlists_describe_the_same_block() -> None:
    """Generic and PDK models, one block.

    The benches build this generator with generic models and the layout
    builds it with sky130's, and the gate grouping and the net map have
    to come out the same from both -- because the order is measured on
    one and drawn from the other. A helper that understood only one
    dialect would order a block it was not drawing, and nothing else
    here would notice.
    """
    import devices as device_models

    generic = devices()
    pdk = [
        line
        for line in analog.generator_devices(
            scheme=analog.NonOverlap(devices=device_models.Sky130("tt"))
        )
        if line.strip()
    ]
    assert len(generic) == len(pdk)
    assert set(phase_gen_place.gates(generic)) == set(phase_gen_place.gates(pdk))
    assert phase_gen_place.nets(generic) == phase_gen_place.nets(pdk)


def test_both_netlists_fold_into_the_same_fingers() -> None:
    """The same block drawn the same way, counted the same.

    Separate from the net-map test above because that one passed while
    this was wrong. The benches write a wide device as one `W=64u` and
    `devices.Sky130` writes it as `W=4.92308 m=13`; a fold that reads
    only the width returns 13 for the first and 1 for the second, and
    nothing about either number looks wrong on its own. It said the
    block had 54 fingers where it has 98, and the extraction was the
    only thing that disagreed.
    """
    import devices as device_models

    generic = devices()
    pdk = [
        line
        for line in analog.generator_devices(
            scheme=analog.NonOverlap(devices=device_models.Sky130("tt"))
        )
        if line.strip()
    ]
    one = phase_gen_place.folded(generic)
    two = phase_gen_place.folded(pdk)
    assert one == two, {
        name: (one[name], two[name]) for name in one if one.get(name) != two.get(name)
    }
    assert sum(one.values()) > len(generic), (
        "no device folds at all, so this test is not testing folding -- the "
        "block has two 64 um buffers and they are thirteen fingers each"
    )
