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
def test_every_segment_has_its_fingers_in_parallel() -> None:
    """Each segment's fingers share one drain node and one source node.

    Stated per segment rather than as a total, because a total is a
    property of the routing as much as of the strap: tying `vs` merges 44
    source nodes into one and would move a global count without saying
    anything about whether a finger was left in series. Grouping by the
    gate node is what makes it routing-independent -- the fingers of one
    segment are exactly the devices sharing a gate, which the PDK's
    `conn_gates` guarantees and the test below asserts.

    In series the fingers of a segment form a chain, so consecutive ones
    share only one node and the pairs all differ; in parallel every
    finger carries the same pair. One segment failing is one entry here.
    """
    pairs = collections.defaultdict(set)
    for line in extracted():
        field = line.split()
        pairs[field[2]].add(frozenset((field[1], field[3])))
    chained = {gate: len(seen) for gate, seen in pairs.items() if len(seen) != 1}
    assert not chained, (
        f"{len(chained)} of {len(pairs)} segments carry fingers that do not "
        f"share one drain and one source: {dict(list(chained.items())[:4])}"
    )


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
def test_every_segment_has_its_gates_joined() -> None:
    """One gate node per segment, which the PDK's generator does for us.

    `sky130A.tcl` defaults `conn_gates` to 0, and then the fingers' gates
    are separate nets -- extraction reported 2048 of them, one per finger,
    and the gate pads alternate above and below the device, so joining
    them by hand is two straps and a tie per segment, 2048 connections
    over this block. With `conn_gates 1` the generator paints `li` and
    `m1` from each gate contact out to its neighbours and the count is
    44. Read out of the PDK rather than hand-drawn, and asserted here
    because it is a parameter that can be dropped silently.
    """
    import comparator_layout
    import input_switch_place
    import switch_study

    found = comparator_layout.devices_from("\n".join(switch_study.block_devices()))
    segments = len(input_switch_place.fold(found))
    gates = {line.split()[2] for line in extracted()}
    assert len(gates) == segments, (
        f"{len(gates)} gate nodes over {segments} segments: the generator is "
        "not joining each segment's fingers' gates"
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
