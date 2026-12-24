"""The 50 supply rails, and whether they reached their guard ring.

No DRC deck can answer that. A rail that stops short of the ring is
not an error in any deck -- nothing overlaps wrongly, nothing is too
close -- and a rail that lands *through* it is a merged polygon, which
is also not an error. So this is extraction or it is nothing.
"""

from __future__ import annotations

import collections
import os
import pathlib
import sys

import pytest

import analog
import devices as device_models
import phase_gen_place

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

ROOT = pathlib.Path(__file__).resolve().parents[1]
GDS = ROOT / "build" / "layout" / "phase_gen.gds"

#: A local `skipif`, not `@needs_pdk`. That mark is not
#: registered anywhere in this repository -- every file that wants it
#: builds its own `skipif` -- so writing it as a mark does **nothing**
#: but emit a warning, and the tests run unguarded. Here they passed,
#: because this machine has the process; in CI, which has neither the
#: PDK nor a generated layout, they would have failed rather than
#: skipped. The same defect this project has already shipped once, as a
#: decorator separated from the function it guarded.
needs_pdk = pytest.mark.skipif(
    not (os.environ.get("PDK_ROOT") and GDS.exists()),
    reason="the extraction needs the process and a generated layout",
)


def extracted():
    import test_phase_gen_strap

    return test_phase_gen_strap.extracted()


def netlist_supply_fingers() -> int:
    """Fingers the netlist puts a supply on, counted the netlist's way."""
    body = [
        line
        for line in analog.generator_devices(
            scheme=analog.NonOverlap(devices=device_models.Sky130("tt"))
        )
        if line.strip()
    ]
    fingers = phase_gen_place.folded(body)
    total = 0
    for line in body:
        drain, _gate, source = phase_gen_place.terminals_of(line)
        if source in phase_gen_place.RAILS or drain in phase_gen_place.RAILS:
            total += fingers[phase_gen_place.device_name(line)]
    return total


@needs_pdk
def test_the_block_has_exactly_two_supply_nets() -> None:
    """Two rings, two nets, and nothing else carrying a body.

    A third would mean a ring broken into pieces, which is the failure
    this cannot see any other way: a gap in a guard ring leaves every
    device still tied to *something*, so the block extracts, converts
    and passes every deck with half its bodies floating.
    """
    bodies = collections.Counter(line.split()[4] for line in extracted())
    assert len(bodies) == 2, f"bodies land on {len(bodies)} nets: {dict(bodies)}"
    assert all(count > 1 for count in bodies.values())


@needs_pdk
def test_every_supply_finger_has_one_diffusion_on_a_rail_and_not_two() -> None:
    """The invariant that holds, after the obvious one turned out not to.

    The netlist puts a supply on the **source** of 94 fingers and on no
    drain at all. The extraction reports it on 24 sources and 70
    drains. That reads like a miswiring and is not one: 24 + 70 is
    exactly 94, and source and drain are the same physical thing to a
    MOSFET -- `strap_outside` splits bars by parity and Magic names the
    two sides by its own convention, so which of them is called the
    source is a label and not a connection.

    What a miswiring would actually look like is a diffusion on the
    wrong net, and that shows up here in two ways this does check: a
    finger with **both** diffusions on a supply is a transistor shorted
    out of the circuit, and a finger with **neither**, where the
    netlist says one, is a rail that never arrived. Counting only the
    total would miss both, since one of each cancels.
    """
    lines = extracted()
    supplies = set(collections.Counter(line.split()[4] for line in lines))
    tally = collections.Counter()
    for line in lines:
        field = line.split()
        tally[sum(1 for side in (field[1], field[3]) if side in supplies)] += 1

    assert tally[2] == 0, f"{tally[2]} fingers are shorted across a supply"
    assert tally[1] == netlist_supply_fingers(), (
        f"{tally[1]} fingers reach a supply where the netlist asks for {netlist_supply_fingers()}"
    )
    assert tally[0] == len(lines) - netlist_supply_fingers()


@needs_pdk
def test_the_signal_terminals_are_still_separate() -> None:
    """The control for the test above, and it is the one that matters.

    "Every finger reaches a supply" is satisfied just as well by a
    block where *everything* reaches a supply, which is what a tie
    drawn across a signal rail would produce -- and that is a short, so
    no deck would report it. What distinguishes the two is how much is
    still isolated: the router has not run, so each signal terminal
    should be its own net and the count should be large. It is 96.
    """
    lines = extracted()
    touched = collections.Counter()
    for line in lines:
        field = line.split()
        for net in (field[1], field[2], field[3]):
            touched[net] += 1
    alone = sum(1 for count in touched.values() if count == 1)
    assert alone > 80, (
        f"only {alone} terminals are still isolated -- the supply ties have "
        "swallowed signal nets, which is a short and which no deck reports"
    )
