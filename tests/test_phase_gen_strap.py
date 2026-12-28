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
    not (
        os.environ.get("PDK_ROOT")
        and pathlib.Path(os.environ["PDK_ROOT"]).exists()
        and GDS.exists()
    ),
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


def _netlist_lines():
    """The generator's device lines, which say what the block is."""
    import analog
    import devices as device_models

    scheme = analog.NonOverlap(devices=device_models.Sky130("tt"))
    return [line for line in analog.generator_devices(scheme=scheme) if line.strip()]


def netlist_nets() -> int:
    """How many nets the generator's device lines touch, supplies included.

    Lives beside `folded_fingers` because it is the same kind of thing: a
    population read out of the netlist for the extraction to be graded
    against. Two files wrote it down as **30** instead -- 28 signals plus
    `vdd` and `vss` -- and both went stale in the one commit that built the
    forced-input mode out of transistors, which added `force_en` and a third
    input on `nor_bot`: 31 signals, so 33. A literal is not a second
    measurement, so nothing could disagree.
    """
    return len({terminal for line in _netlist_lines() for terminal in line.split()[1:5]})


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

    Grouped by the gate node **and the bulk**. The gate alone was
    enough until the router joined one cell's gate to another's: an
    inverter's two halves share a gate net, so that key merged a pfet
    and an nfet into one "device" and reported the pair as a chain.
    The bulk separates them, because the two flavours sit in different
    guard rings -- and that the key is adequate is asserted below
    rather than assumed, by requiring it to find every device exactly
    once.

    A series chain shows up immediately: its fingers would carry
    `nf + 1` distinct drain/source nodes between them instead of two.

    Mutation-checked: `strap_outside` returning nothing leaves the
    thirteen-finger buffers as chains and this reports them.
    """
    by_gate = collections.defaultdict(set)
    for line in extracted():
        field = line.split()
        by_gate[(field[2], field[4])].add(frozenset((field[1], field[3])))
    # How many groups the key *should* make, from the netlist rather
    # than from the measurement: a gate net shared by two devices of
    # one flavour is one group, and six pairs here are. Reading the
    # number off the extraction instead would make this assert the
    # answer it was given.
    expected = len(
        {
            (phase_gen_place.terminals_of(line)[1], phase_gen_place.flavour_of(line))
            for line in _netlist_lines()
        }
    )
    assert len(by_gate) == expected, (
        f"{len(by_gate)} groups where the netlist's gate-and-flavour pairs "
        f"make {expected}: the key no longer identifies a device, so this "
        "test would be grading the key"
    )
    # A group may legitimately hold more than one device, because six
    # gate nets here drive two devices of the same flavour. So the test
    # is not "one pair per group" but that each group holds exactly as
    # many distinct drain/source pairs as the netlist puts devices in
    # it -- compared as a distribution, since the extraction's net
    # names are its own and cannot be matched to the netlist's.
    netlist_sizes = sorted(
        collections.Counter(
            (phase_gen_place.terminals_of(line)[1], phase_gen_place.flavour_of(line))
            for line in _netlist_lines()
        ).values()
    )
    drawn_sizes = sorted(len(pairs) for pairs in by_gate.values())
    assert drawn_sizes == netlist_sizes, (
        "the fingers of some device do not share one drain and one source: "
        f"groups hold {collections.Counter(drawn_sizes)} distinct pairs where "
        f"the netlist puts {collections.Counter(netlist_sizes)} devices in "
        "them -- the surplus is a series chain"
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
