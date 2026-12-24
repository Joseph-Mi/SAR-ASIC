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
    """Two source/drain nodes per segment, and no more.

    The whole claim in one number. `nf` fingers in parallel share exactly
    one drain node and one source node, so a block of `s` segments has
    `2 * s` of them; the same fingers in series have one node per
    diffusion, which is `s + sum(nf)` -- here 2092 against 88, so the two
    answers cannot be confused for one another by any tolerance.
    """
    import comparator_layout
    import input_switch_place
    import switch_study

    found = comparator_layout.devices_from("\n".join(switch_study.block_devices()))
    segments = len(input_switch_place.fold(found))
    devices = extracted()
    nodes = collections.Counter()
    for line in devices:
        field = line.split()
        nodes[field[1]] += 1
        nodes[field[3]] += 1
    assert len(nodes) == 2 * segments, (
        f"{len(nodes)} source/drain nodes over {len(devices)} fingers in "
        f"{segments} segments; parallel is {2 * segments}, series would be "
        f"{segments + len(devices)}"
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
