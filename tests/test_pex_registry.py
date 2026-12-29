"""The registry and the Makefile must not drift apart.

`studies/pex_table.py` says which blocks extract and where their
extractions land; the Makefile says the same thing in its `pex-*`
targets. Two statements of one fact is the shape of defect this
repository fails tests over -- `pins.py` declares the pin map once and
a test fails if the RTL states it again -- so this is that test for
the extraction pipeline.

Without it, adding a sixth block to the Makefile and forgetting the
registry means the block extracts, commits nothing, and
`test_every_block_with_a_pex_target_commits_a_table` cannot see it,
because that test iterates the registry: the block would be missing
from the very list that is supposed to notice things are missing.
"""

import pathlib
import re
import sys

sys.path.insert(
    0,
    str(
        next(p for p in pathlib.Path(__file__).resolve().parents if (p / "pyproject.toml").exists())
        / "studies"
    ),
)

import pex_table  # noqa: E402

MAKEFILE = (pex_table.ROOT / "Makefile").read_text()

#: A real target, not a `.PHONY` listing or a `##` help line.
_TARGET = re.compile(r"^(pex-[a-z0-9-]+):", re.M)
_OUT = re.compile(r"OUT=\$\(BUILD_DIR\)/(\S+)")


def _recipe(target: str) -> str:
    """The lines of one target's recipe."""
    body, inside = [], False
    for line in MAKEFILE.splitlines():
        if line.startswith(f"{target}:"):
            inside = True
            continue
        if inside:
            if line.startswith("\t") or not line.strip():
                body.append(line)
                continue
            break
    return "\n".join(body)


def _extracting_targets() -> set[str]:
    """Targets that actually run an extraction, by what they do.

    Matching on the name alone was wrong and this test caught it on
    its first run: `pex-tables` is spelled like the others and writes
    the committed tables rather than extracting anything, so a
    name-based rule reported it as a block with no registry entry.
    What makes a target an extraction is that its recipe runs a
    `*-pex.sh` script.

    Scope is a second property and not a name either: this registry is about
    extractions that write a **committed baseline for a drawn block**, and
    what disqualifies one is extracting an *assembly* -- a layout under
    `build/tile/`, where blocks have been placed together. `pex-tile` is
    that case, a measurement taken on demand for the `set_load` the macro's
    SDC wants, with nothing to commit while the tile is unconnected and has
    no LVS of its own. Derived from what the recipe reads rather than from a
    list of names, so a per-block target added later is still caught and a
    second tile-scope one is still exempt.
    """
    return {
        name
        for name in _TARGET.findall(MAKEFILE)
        if "-pex.sh" in _recipe(name) and "$(BUILD_DIR)/tile/" not in _recipe(name)
    }


def test_the_tile_extraction_is_outside_the_registry_and_says_so():
    """The exclusion above, stated rather than silent.

    A scope rule that quietly drops a target looks exactly like a target
    nobody wrote, so the one exemption is asserted: `pex-tile` must exist,
    must run an extraction, and must not be a drawn block -- and the day the
    tile earns a committed baseline this test is what has to be deleted to
    give it one.
    """
    recipe = _recipe("pex-tile")
    assert "-pex.sh" in recipe, "pex-tile no longer extracts anything"
    assert "$(BUILD_DIR)/tile/" in recipe, (
        "pex-tile no longer extracts an assembly, so it belongs in the registry"
    )
    assert "pex-tile" not in {block.target for block in pex_table.BLOCKS.values()}


def test_the_registry_and_the_makefile_name_the_same_blocks():
    targets = _extracting_targets()
    declared = {block.target for block in pex_table.BLOCKS.values()}
    assert targets == declared, (
        f"the Makefile has {sorted(targets - declared)} with no entry in "
        f"pex_table.BLOCKS, and the registry has {sorted(declared - targets)} "
        "with no Makefile target -- a block in one and not the other either "
        "extracts and commits nothing, or commits from an extraction nothing "
        "produces"
    )


def test_where_a_target_states_its_output_the_registry_agrees():
    """Only where the Makefile says it.

    `pex-comparator` and `pex-array` take the script's defaults instead
    of passing OUT, so there is nothing to compare for them and this
    asserts nothing about them rather than inventing agreement.
    """
    checked = 0
    assert _extracting_targets(), "no target runs an extraction at all"
    for block in pex_table.BLOCKS.values():
        found = _OUT.search(_recipe(block.target))
        if not found:
            continue
        checked += 1
        assert f"build/{found.group(1)}" == block.out, (
            f"{block.target} writes to build/{found.group(1)} and the registry "
            f"reads {block.out}: the table would be built from another block's "
            "extraction, or from nothing"
        )
    assert checked >= 3, (
        f"only {checked} targets stated an output, so this test compared almost "
        "nothing -- if the Makefile stopped passing OUT, this would pass by "
        "having nothing to check"
    )


def test_an_extraction_older_than_its_layout_is_refused(tmp_path):
    """The defect this tool shipped on its first run.

    A worktree held an extraction copied in before a repack. The table
    writer read it, wrote a confident table, and replaced correct
    committed numbers with the previous layout's. A stale extraction
    parses perfectly, so nothing about the output looked wrong -- which
    is this repository's recurring failure, a measurement that cannot
    report failure.
    """
    import pytest

    gds = tmp_path / "blk.gds"
    netlist = tmp_path / "blk.pex.spice"
    netlist.write_text("* extracted earlier\n")
    gds.write_text("* drawn later\n")
    import os

    os.utime(netlist, (1, 1))
    os.utime(gds, (2, 2))
    with pytest.raises(SystemExit, match="older than"):
        pex_table.fresh(netlist, gds, "pex-blk")


def test_an_extraction_newer_than_its_layout_is_allowed(tmp_path):
    """The control. Without it the guard could refuse everything."""
    import os

    gds = tmp_path / "blk.gds"
    netlist = tmp_path / "blk.pex.spice"
    gds.write_text("* drawn\n")
    netlist.write_text("* extracted after\n")
    os.utime(gds, (1, 1))
    os.utime(netlist, (2, 2))
    pex_table.fresh(netlist, gds, "pex-blk")


def test_a_layout_that_was_never_built_does_not_trip_the_guard(tmp_path):
    """Nothing to be stale against, so this is not the guard's business."""
    netlist = tmp_path / "blk.pex.spice"
    netlist.write_text("* extracted\n")
    pex_table.fresh(netlist, tmp_path / "absent.gds", "pex-blk")
