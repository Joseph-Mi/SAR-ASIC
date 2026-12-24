"""The strap is the one thing no DRC deck can see.

A gencell asked for `nf` fingers draws them in **series**: `nf + 1`
diffusions, each shared between neighbours, and nothing tying alternate
ones together. That is not a geometry error -- no shape overlaps wrongly
and none is too close -- so all five decks call it clean and the circuit
is wrong by a factor of `nf` in both width and length. Only an extraction
can report it, which is why this test exists beside the DRC one rather
than inside it.
"""

from __future__ import annotations

import collections
import functools
import os
import pathlib
import subprocess

import pytest

import input_switch_route

ROOT = pathlib.Path(__file__).resolve().parents[1]
GDS = ROOT / "build" / "layout" / "input_switches.gds"
WORK = ROOT / "build" / "insw" / "ext"

needs_pdk = pytest.mark.skipif(
    not (os.environ.get("PDK_ROOT") and GDS.exists()),
    reason="the extraction needs the process and a generated layout",
)


@functools.cache
def extracted() -> tuple[str, ...]:
    """Flatten the block and extract it, returning its device lines.

    Flattened on purpose. A hierarchical extraction reads each gencell
    **in isolation**, where a strap drawn in the top cell does not exist,
    so it reports every multi-finger cell as a series chain whatever the
    top cell does -- which is what the first run of this measurement said,
    and it was the instrument and not the layout. `extract do local` does
    not fix it: it chooses where the `.ext` files are written and flattens
    nothing.
    """
    import gdspy

    # Cached, and returning a tuple, for two reasons: the extraction is ten
    # seconds, and gdspy keeps one global cell registry, so a second
    # `copy("insw_flat")` in the same process raises rather than
    # overwriting.
    WORK.mkdir(parents=True, exist_ok=True)
    lib = gdspy.GdsLibrary(infile=str(GDS))
    flat = lib.cells["input_switches"].copy("insw_flat", deep_copy=True).flatten()
    out = gdspy.GdsLibrary()
    out.add(flat)
    out.write_gds(str(WORK / "flat.gds"))
    (WORK / "exflat.tcl").write_text(
        f"gds read {WORK / 'flat.gds'}\nload insw_flat\nselect top cell\n"
        f"extract do local\nextract all\next2spice lvs\n"
        f"ext2spice -o {WORK / 'flat.spice'}\nquit -noprompt\n"
    )
    subprocess.run(
        [
            "magic",
            "-dnull",
            "-noconsole",
            "-rcfile",
            f"{os.environ['PDK_ROOT']}/{os.environ.get('PDK', 'sky130A')}"
            "/libs.tech/magic/sky130A.magicrc",
            str(WORK / "exflat.tcl"),
        ],
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    for stray in ROOT.glob("*.ext"):
        stray.unlink()
    return tuple(
        line
        for line in (WORK / "flat.spice").read_text().splitlines()
        if line.startswith("X") and "sky130_fd_pr__" in line
    )


@needs_pdk
def test_no_finger_is_in_series_with_another() -> None:
    """Every finger stands directly between `vs` and a branch.

    Magic's gencell puts `nf` fingers in a **row sharing diffusion**, so
    without a strap they are a series chain: finger 1's drain is finger
    2's source and the segment conducts like one long device of the unit
    width, not `nf` of them in parallel. `device_strap.strap_outside`
    parallels them with a rail above and a rail below.

    Asserted as "every finger touches `vs`" rather than by grouping
    fingers per segment, because the grouping this test used to do was by
    **gate node** -- which was one per segment until the gates were
    collected onto the two phase lines, and is now two for the block. A
    test keyed to an intermediate state of the routing is a test that
    fails when the routing finishes.

    This phrasing cannot be fooled by the routing, because a series chain
    is *defined* by the nodes between its links: they are the junctions
    that are neither the source rail nor the branch, and there is no way
    to have one and still have every finger on `vs`. Mutation-checked --
    `strap_outside` returning nothing gives 2092 source/drain nodes,
    which is exactly the series prediction, and this fails.
    """
    terminals = collections.Counter()
    for line in extracted():
        field = line.split()
        terminals[field[1]] += 1
        terminals[field[3]] += 1
    rail, touching = terminals.most_common(1)[0]
    assert touching == len(extracted()), (
        f"{len(extracted()) - touching} fingers do not touch `{rail}`: they "
        "sit between two branches, which is a series chain"
    )
    stranded = [line for line in extracted() if rail not in (line.split()[1], line.split()[3])]
    assert not stranded, f"{len(stranded)} fingers are off the source rail"


@needs_pdk
def test_every_source_terminal_reaches_one_net() -> None:
    """`vs` is one node and every device sits on it.

    The sampled input reaches all eleven branches, so every one of the
    block's devices has a terminal on it -- which makes the count exact
    rather than a bound, and makes a segment left off the net visible as
    a shortfall of its own finger count rather than as a node total that
    only a careful reader would question.
    """
    devices = extracted()
    terminals = collections.Counter()
    for line in devices:
        field = line.split()
        terminals[field[1]] += 1
        terminals[field[3]] += 1
    busiest, count = terminals.most_common(1)[0]
    assert count == len(devices), (
        f"the largest net carries {count} terminals and the block has "
        f"{len(devices)} fingers, each with exactly one on `vs`"
    )


@needs_pdk
def test_every_gate_in_the_block_reaches_one_of_two_phase_lines() -> None:
    """Two gate nodes, and the route to them is in three pieces.

    `sky130A.tcl` defaults `conn_gates` to 0, and then the fingers' gates
    are separate nets -- extraction reported 2048 of them, one per finger.
    With `conn_gates 1` the generator paints `li` and `m1` from each gate
    contact out to its neighbours, which gets it to 44: one a segment.
    A metal1 bar along each row at the strap's own height joins a row,
    and a riser in the channel the ring reserves takes the row to its
    lane, which gets it to 2.

    Two and not one, because the nfet and the pfet of a transmission gate
    are driven by complements. A block that extracted *one* gate node
    would be a short between the phase lines and would convert nothing.
    """
    gates = {line.split()[2] for line in extracted()}
    assert len(gates) == len(set(input_switch_route.GATE_NETS.values())), (
        f"{len(gates)} gate nodes: the block carries one phase line per "
        "flavour, so anything else is a row not collected or the two shorted"
    )


@needs_pdk
def test_every_body_reaches_one_of_two_rails() -> None:
    """Twelve rings, two bulk nodes, and half the fingers on each.

    The ring is the body tie -- `input_switch_guard` draws it for `LU.2`
    and `nwell.4` -- so an unrouted ring is a floating body and not a
    missing shield. Six rings of each flavour collapse to one node when
    each is tapped and taken to its rail, and the split is even because
    every switch is a transmission gate: one nfet in the substrate and
    one pfet in an n-well, for every unit.
    """
    bodies = collections.Counter(line.split()[4] for line in extracted())
    assert len(bodies) == len(set(input_switch_route.BULK_NETS.values())), (
        f"{len(bodies)} bulk nodes: twelve rings reach two rails, so more "
        "means a ring left floating and fewer means the wells are shorted"
    )
    assert sorted(bodies.values()) == [len(extracted()) // 2] * 2, (
        f"the bodies carry {sorted(bodies.values())}, where a transmission "
        "gate per unit puts half the fingers in each"
    )


@needs_pdk
def test_the_branch_nets_carry_their_binary_weights() -> None:
    """Twelve source/drain nodes, and each branch weighs what it should.

    A count alone would pass on twelve nets wired to the wrong segments.
    The weights are what make it a measurement: branch `k` is `2**k`
    units of each flavour, so its net carries `2 * 2**k` fingers, and the
    ladder 1024, 512, 256 ... 2 is visible in the extraction. `vs` is the
    one net every finger touches, and the terminating unit weighs the
    same as branch 0.
    """
    import interface

    terminals = collections.Counter()
    for line in extracted():
        field = line.split()
        terminals[field[1]] += 1
        terminals[field[3]] += 1
    fingers = len(extracted())
    assert len(terminals) == interface.N_BITS + 2, (
        f"{len(terminals)} source/drain nodes: `vs`, {interface.N_BITS} "
        "branches and the terminating unit is one more"
    )
    counts = sorted(terminals.values(), reverse=True)
    assert counts[0] == fingers, "`vs` is the net every finger sits on"
    want = [2 * 2**k for k in reversed(range(interface.N_BITS))] + [2]
    assert counts[1:] == want, (
        f"the branches weigh {counts[1:]} where the binary ladder and the "
        f"terminating unit want {want}"
    )
