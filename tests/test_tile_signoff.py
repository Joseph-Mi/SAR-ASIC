"""The tile's gates, asserted rather than remembered.

DD-20 says a tile candidate is accepted by DRC AND LVS together, never by
one, because a short is legal geometry: it merges two nets into a single
polygon that breaks no width or spacing rule, so every deck calls it clean.
That was paid for three times -- repairs scoring Magic COUNT 0 on five decks
while LVS reported ten bit lines welded into one net.

For a long time the Makefile could reach only ONE half of that pair. There
was no `drc-tile` target at all, and the DRC side existed as a hand-typed
command in `docs/tile-routing.md` which named the wrong top cell -- so a
reader following it graded the unrouted draft and got a clean report on an
artifact holding none of the geometry under test.

These tests are structural on purpose. The gates themselves need the PDK and
a built tile, so they cannot run on a CI runner; what CI can hold is that
nobody quietly takes the pair apart again.
"""

import os
import pathlib
import re
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAKEFILE = ROOT / "Makefile"


def prerequisites(target: str) -> set[str]:
    """What a target depends on, read out of the Makefile."""
    for line in MAKEFILE.read_text().splitlines():
        if line.startswith(f"{target}:"):
            return set(line.split(":", 1)[1].split())
    raise AssertionError(f"no target named {target!r} in the Makefile")


def test_the_tile_signoff_runs_both_halves_of_dd20():
    """A tile is accepted by DRC AND LVS together, never by one."""
    needs = prerequisites("tile-signoff")
    assert {"drc-tile", "tile-lvs"} <= needs, (
        "tile-signoff does not depend on both drc-tile and tile-lvs, so "
        "DD-20's pair can be satisfied by half of itself -- which is how "
        "three DRC-perfect candidates with ten welded bit lines got called "
        f"clean. It depends on: {sorted(needs)}"
    )


def test_the_tile_signoff_covers_what_neither_deck_nor_lvs_can_see():
    """Two defect classes have exactly one instrument each.

    `tile-lvs.sh` drops `sar_top` by cell selection, so the macro-facing
    nets are graded only by `route-connected`; and metal above a MiM plate
    is a coupling rule no deck codes, seen only by `route-quality`.
    """
    needs = prerequisites("tile-signoff")
    assert {"route-connected", "route-quality"} <= needs, (
        "tile-signoff omits a check that is the only one of its kind: "
        "route-connected is the only thing grading the macro-facing nets, "
        "and route-quality the only thing seeing metal over a MiM plate"
    )


def test_every_tile_target_is_phony():
    """A file named like the target would otherwise shadow it."""
    phony = set()
    for line in MAKEFILE.read_text().splitlines():
        if line.startswith(".PHONY:"):
            phony |= set(line.split(":", 1)[1].split())
    for target in ("drc-tile", "tile-signoff", "tile-lvs", "tile-picture"):
        assert target in phony, f"{target} is missing from .PHONY"


def test_the_routing_doc_names_the_top_cell_the_router_actually_writes():
    """A doc that names the wrong cell sends a reader to DRC the draft.

    Magic skips a GDS whose filename does not match its top cell -- and the
    summary still prints, so four decks get quoted as five. The router
    renames the top cell to the output file's stem for exactly that reason.
    The doc said `sar_tile_draft`, which is the UNROUTED artifact: following
    it yields zero violations because there are no routes in it, and that
    satisfies DD-20's DRC half on paper.
    """
    doc = (ROOT / "docs/tile-routing.md").read_text()
    router = (ROOT / "scripts/route-two-layer.py").read_text()
    assert "top_cell().name = out.stem" in router, (
        "the router no longer renames its top cell to the output stem, so "
        "this test is checking a mechanism that has moved"
    )
    written = re.search(r'out\s*=\s*ROOT\s*/\s*"([^"]*sar_tile_[a-z]+)\.gds"', router)
    stem = written.group(1).rsplit("/", 1)[-1] if written else "sar_tile_routed"
    assert f"`{stem}`" in doc, (
        f"docs/tile-routing.md does not name `{stem}`, the top cell the "
        "router writes, in its instructions for running the decks by hand"
    )


@pytest.mark.parametrize("missing", ["TILE", "DRAFT"])
def test_the_connectivity_gate_fails_when_its_artifact_is_absent(missing, tmp_path):
    """An absent artifact used to print a line and exit 0.

    Every verdict in that script is keyed off a dict entry that only exists
    once the artifact has been read, so a missing tile left all of them
    falsy and the process exited 0 -- indistinguishable from 47 of 47 whole.
    The draft is no more optional than the tile: it is the positive control,
    the only thing establishing that the check can tell a route from no
    route, and waiving it waives the evidence that any other number means
    anything.
    """
    pytest.importorskip("klayout.db")
    env = dict(os.environ)
    env[missing] = str(tmp_path / "nothing-here.gds")
    env["PYTHONPATH"] = os.pathsep.join(
        str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")
    )
    done = subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts/route-connected.py")],
        capture_output=True,
        text=True,
        env=env,
        cwd=ROOT,
    )
    assert done.returncode != 0, (
        f"the gate exited 0 with {missing} pointing at a file that does not "
        f"exist, so 'not built' and 'all nets whole' are the same verdict.\n"
        f"stdout:\n{done.stdout[-2000:]}"
    )
    assert "is not built" in done.stdout + done.stderr
