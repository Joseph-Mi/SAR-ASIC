"""The array's net names, held to being one set of names and not two.

`sim/analog.py` netlists the array and `layout/` streams it, in layers that
cannot import each other. Before `plates` each named its own nets, and they
disagreed on the one net the array has that is not a branch: the schematic's
`top` against the layout's `TOP_PLATE`. That is a top-level port mismatch --
what LVS exists to catch -- and nothing in the repository caught it, because
every check compared a side against itself.

These tests are deliberately about the *names* and not about the geometry or
the netlist, so they fail in seconds on a machine with no tools at all. The
geometry is held to the golden permutation by `layout/tests/`, and the netlist
to the sheet by `sim/tests/test_cap_array.py`; neither can see this.
"""

from __future__ import annotations

import pytest

import plates
from interface import N_BITS


def test_the_upper_plate_is_the_first_terminal():
    """Port order is electrical: a SPICE instance wires by position."""
    assert plates.terminals()[0] == plates.TOP_PLATE


def test_every_branch_has_a_name_and_the_dummy_is_last():
    assert plates.terminals() == (
        [plates.TOP_PLATE]
        + [plates.branch_label(k) for k in range(N_BITS + 1)]
        + [plates.DUMMY_TIE]
    )
    assert plates.branch_label(N_BITS).endswith(plates.DUMMY_TAG)


def test_the_dummies_tie_is_a_rail_and_not_a_plate():
    """It carries no charge and is named for the net, so it must not collide
    with any plate's name -- a tie that answered to `branch_label` would be
    wired by weight and reach a live branch."""
    assert plates.DUMMY_TIE not in {plates.branch_label(k) for k in range(N_BITS + 1)} | {
        plates.TOP_PLATE
    }
    assert plates.terminals()[-1] == plates.DUMMY_TIE


def test_the_terminating_unit_is_not_branch_n_bits():
    """A tag rather than an index, so it cannot be read as a branch that does
    not exist -- the layout counts it one past the weighted branches."""
    assert plates.branch_label(N_BITS) not in {plates.branch_label(k) for k in range(N_BITS)}


def test_no_two_terminals_share_a_name():
    """Two nets with one name is a short that draws and netlists correctly."""
    names = plates.terminals()
    assert len(set(names)) == len(names)


@pytest.mark.parametrize("n_bits", [4, 8, 10, 12])
def test_the_boundary_is_one_wider_than_the_resolution(n_bits):
    """Every bit's branch, the terminating unit, the upper plate, the tie."""
    assert len(plates.terminals(n_bits)) == n_bits + 3


def test_the_layout_and_the_schematic_name_the_same_nets():
    """The check that did not exist, and the reason this module does.

    Imported here rather than asserted against literals, so that renaming a
    net in one place and not the other fails instead of needing this test
    updated to agree with the mistake. Skips where the layout's dependencies
    are absent, which is the bare CI runner.
    """
    analog = pytest.importorskip("analog")
    array_bottom = pytest.importorskip("array_bottom")
    array_gds = pytest.importorskip("array_gds")

    assert analog.array_terminals() == plates.terminals()
    assert array_gds.UPPER_NET_LABEL == plates.TOP_PLATE
    assert array_gds.UPPER_NET_LABEL == analog.array_terminals()[0]
    assert [array_bottom.branch_label(k, N_BITS) for k in range(N_BITS + 1)] == [
        plates.branch_label(k) for k in range(N_BITS + 1)
    ]


def test_the_schematic_counts_the_dummies_the_layout_draws():
    """The one number this module states that geometry decides.

    `TIED_DUMMY_UNITS` is the multiplier on the schematic's tie element, so it
    is what LVS compares a device count against: if the placement ever draws a
    different number of dummies, the schematic says 149 and the layout says
    something else, and the only symptom is a netgen property error. Imported
    and compared rather than asserted against a literal, for the reason the net
    names are.
    """
    array_place = pytest.importorskip("array_place")
    drawn = array_place.placement()
    assert sum(unit.slot is None for unit in drawn.units) == plates.TIED_DUMMY_UNITS


def test_the_tie_is_not_counted_among_the_electrical_units():
    """149 dummies and 1024 live units, and the total is the placement's.

    Guards the arithmetic the count above could satisfy while being wrong --
    a placement that drew fewer live units and more dummies would keep the
    dummy count right and the array broken.
    """
    array_place = pytest.importorskip("array_place")
    drawn = array_place.placement()
    live = sum(unit.slot is not None for unit in drawn.units)
    assert live == 2**N_BITS
    assert live + plates.TIED_DUMMY_UNITS == len(drawn.units)


def test_no_document_states_a_dummy_census_that_has_gone_stale():
    """The count is quoted in prose, and prose cannot be regenerated.

    `TIED_DUMMY_UNITS` moved 183 -> 149 when the row pitch stopped reserving a
    metal1 lane per branch in the whole array. The constant was held by a test
    and the schematic by LVS, so both were caught -- but ten further
    statements of the same number sat in two documents and four modules, and
    nothing could disagree with any of them. One of those documents is the
    reference for how the dummies are tied.

    So: any three- or four-digit number sitting next to the word "dumm" in a
    tracked document has to be the current census. Deliberately narrow -- it
    reads documents, not code, and only near that word -- because a guard that
    sweeps every integer in the tree is one that gets suppressed.
    """
    import pathlib
    import re
    import subprocess

    root = pathlib.Path(__file__).resolve().parents[2]
    tracked = subprocess.run(
        ["git", "ls-files", "docs/*.md"], cwd=root, capture_output=True, text=True, check=True
    ).stdout.split()
    assert tracked, "no documents found to check"

    allowed = {plates.TIED_DUMMY_UNITS, 2**N_BITS, plates.TIED_DUMMY_UNITS + 2**N_BITS}
    near = re.compile(r"(\d{3,4})(?=[^.\n]{0,40}dumm)|dumm[^.\n]{0,40}?(\d{3,4})", re.I)
    stale = []
    for name in tracked:
        for line_no, line in enumerate((root / name).read_text().splitlines(), start=1):
            for found in near.finditer(line):
                value = int(found.group(1) or found.group(2))
                if value not in allowed:
                    stale.append(f"{name}:{line_no}: {value} ({line.strip()[:70]})")
    assert not stale, (
        "a document states a dummy census that is not the current one "
        f"({sorted(allowed)}):\n  " + "\n  ".join(stale)
    )
