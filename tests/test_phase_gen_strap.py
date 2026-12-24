"""The phase generator's fingers, paralleled, as only extraction can tell.

A gencell asked for `nf` fingers draws them in **series**: `nf + 1`
diffusions, each shared between neighbours, nothing tying alternate ones
together. No shape overlaps wrongly, so all five decks call it clean
while the circuit is wrong by a factor of `nf` in both width and length.

Here that is not a uniform error, which makes it worse rather than
better: the two 64 um buffers fold to thirteen fingers and the two 32 um
to seven, while most of the logic is one finger and is unaffected. An
unstrapped block would therefore be a *correct* logic function with its
four strongest drivers thirteen and seven times too weak -- a block that
converts, and misses timing at a corner.
"""

from __future__ import annotations

import collections
import functools
import os
import pathlib
import subprocess

import pytest

import analog
import phase_gen_place

ROOT = pathlib.Path(__file__).resolve().parents[1]
GDS = ROOT / "build" / "layout" / "phase_gen.gds"
WORK = ROOT / "build" / "phasegen" / "ext"

needs_pdk = pytest.mark.skipif(
    not (os.environ.get("PDK_ROOT") and GDS.exists()),
    reason="the extraction needs the process and a generated layout",
)


@functools.cache
def extracted() -> tuple[str, ...]:
    """Flatten the block and extract it, returning its device lines.

    Flattened on purpose. A hierarchical extraction reads each gencell
    **in isolation**, where a strap drawn in the top cell does not
    exist, so it reports every multi-finger cell as a series chain
    whatever the top cell does. `extract do local` does not fix it: it
    chooses where the `.ext` files go and flattens nothing.

    Cached and returning a tuple, because gdspy keeps one global cell
    registry and a second `copy` of the same name in one process raises
    rather than overwriting.
    """
    import gdspy

    WORK.mkdir(parents=True, exist_ok=True)
    lib = gdspy.GdsLibrary(infile=str(GDS))
    flat = lib.cells["phase_gen"].copy("pgen_flat", deep_copy=True).flatten()
    out = gdspy.GdsLibrary()
    out.add(flat)
    out.write_gds(str(WORK / "flat.gds"))
    (WORK / "exflat.tcl").write_text(
        f"gds read {WORK / 'flat.gds'}\nload pgen_flat\nselect top cell\n"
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


def folded_fingers() -> int:
    """How many fingers the netlist's devices fold into."""
    import devices as device_models

    body = [
        line
        for line in analog.generator_devices(
            scheme=analog.NonOverlap(devices=device_models.Sky130("tt"))
        )
        if line.strip()
    ]
    return sum(phase_gen_place.folded(body).values())


@needs_pdk
def test_the_block_extracts_as_many_fingers_as_it_folds_into() -> None:
    """The count first, because every claim below is about these lines.

    A measurement that silently read half the block would satisfy most
    of what follows -- a subset of paralleled fingers is still
    paralleled. So the population is asserted before anything is
    asserted about it.
    """
    assert len(extracted()) == folded_fingers(), (
        f"{len(extracted())} fingers extracted where the netlist folds into {folded_fingers()}"
    )


@needs_pdk
def test_no_finger_is_in_series_with_another() -> None:
    """Every finger of a device shares that device's two terminals.

    Grouped by the **gate** node, which is routing-independent here
    because `conn_gates` joins each cell's finger gates and nothing yet
    joins one cell's to another's. A series chain shows up immediately:
    its fingers would carry `nf + 1` distinct drain/source nodes between
    them instead of two.

    Mutation-checked: `strap_outside` returning nothing leaves the
    thirteen-finger buffers as chains and this reports them.
    """
    by_gate = collections.defaultdict(set)
    for line in extracted():
        field = line.split()
        by_gate[field[2]].add(frozenset((field[1], field[3])))
    chained = {gate: pairs for gate, pairs in by_gate.items() if len(pairs) != 1}
    assert not chained, (
        f"{len(chained)} devices whose fingers do not share one drain and "
        f"one source: {sorted(chained)[:4]} -- these are series chains"
    )


@needs_pdk
def test_the_bodies_reach_two_rails_and_no_more() -> None:
    """Two rings, two bulk nodes, and the fingers split between them.

    The ring is the body tie, so a third bulk node is a ring that did
    not take, and one is the two wells shorted. The split is by flavour
    and not even, because this block's two rows hold different numbers
    of fingers -- so it is compared against the netlist rather than
    against a half.
    """
    import devices as device_models

    body = [
        line
        for line in analog.generator_devices(
            scheme=analog.NonOverlap(devices=device_models.Sky130("tt"))
        )
        if line.strip()
    ]
    counts = phase_gen_place.folded(body)
    expected = collections.Counter()
    for line in body:
        expected[phase_gen_place.flavour_of(line)] += counts[phase_gen_place.device_name(line)]
    bodies = collections.Counter(line.split()[4] for line in extracted())
    assert len(bodies) == 2, (
        f"{len(bodies)} bulk nodes: two rings reach two rails, so more is a "
        "ring that did not take and fewer is the wells shorted"
    )
    assert sorted(bodies.values()) == sorted(expected.values()), (
        f"the bodies carry {sorted(bodies.values())} where the netlist puts "
        f"{sorted(expected.values())} fingers in the two rows"
    )
