"""The extracted-capacitance tables, and that they can report a failure.

These exist to make a layout change measurable. The two figures pull
opposite ways -- shorter wires lower `worst_net`, closer tracks raise
`worst_pair` -- so what is tested is that both are read off the same
extraction and that neither quietly includes the supplies, where
ring-to-ring coupling would swamp both and read as a catastrophe that
is actually decoupling.

**Every block, not one.** All five have a `pex-*` target, and for a
while exactly one committed its numbers. An extraction that is not a
committed artifact cannot notice that a device model, a netlister fix
or a sizing change moved it -- including the array's, which is the
extraction that found codes 510 and 511 missing.
"""

import os
import pathlib
import re
import sys

import pytest

sys.path.insert(
    0,
    str(
        next(p for p in pathlib.Path(__file__).resolve().parents if (p / "pyproject.toml").exists())
        / "studies"
    ),
)

import pex_table  # noqa: E402

#: `<a> <-> <b>   123.456 fF`, the control row, whatever it is named.
_CONTROL = re.compile(r"^(\S+)\s*<->\s*(\S+)\s+([0-9.]+)\s*fF\s*$")


def _figure(block, name: str) -> tuple[float, str]:
    for line in block.baseline.read_text().splitlines():
        if line.startswith(name):
            rest = line[len(name) :].split()
            return float(rest[0]), " ".join(rest[2:])
    raise AssertionError(f"{name} is not in {block.baseline}")


def _control(block) -> tuple[float, str]:
    for line in block.baseline.read_text().splitlines():
        match = _CONTROL.match(line)
        if match:
            return float(match.group(3)), f"{match.group(1)} <-> {match.group(2)}"
    raise AssertionError(f"{block.baseline} has no control row")


def _figure_in(text: str, name: str) -> tuple[float, str]:
    """`_figure`, against text rather than a committed file."""
    for line in text.splitlines():
        if line.startswith(name):
            rest = line[len(name) :].split()
            return float(rest[0]), " ".join(rest[2:])
    raise AssertionError(f"{name} is not in the table")


BLOCKS = sorted(pex_table.BLOCKS.values(), key=lambda b: b.name)
COMMITTED = [b for b in BLOCKS if b.baseline.exists()]


def test_every_block_with_a_pex_target_commits_a_table():
    """Otherwise the parametrised tests below are a silent pass.

    A block that extracts and does not commit its numbers is not
    covered by anything, and an empty parametrisation reports green.
    """
    missing = [b.name for b in BLOCKS if not b.baseline.exists()]
    assert not missing, f"these blocks extract but commit no table: {missing}"


@pytest.mark.parametrize("block", COMMITTED, ids=lambda b: b.name)
def test_neither_figure_of_merit_names_a_rail(block):
    """Both are about signals; coupling to a rail is decoupling."""
    for name in ("worst_net", "worst_pair"):
        _value, where = _figure(block, name)
        named = set(where.replace("<->", " ").split())
        assert not (named & pex_table.RAILS), (
            f"{block.name}'s {name} is {where}, which names a rail -- the "
            "figure a layout change is judged on would then be measuring the "
            "guard rings"
        )


@pytest.mark.parametrize("block", COMMITTED, ids=lambda b: b.name)
def test_the_control_row_is_larger_than_the_figure_it_is_excluded_from(block):
    """The control, and the reason a table prints what it leaves out.

    A small `worst_pair` is only meaningful beside a row where the same
    instrument reads a large number. The excluded pair is that row: if
    the exclusion were an instrument blind to big couplings, the
    control would come back at nothing.

    **The bar is an order of magnitude, not `>`, and the array is why.**
    This first asserted that the control exceeds `worst_pair`, which is
    true of the phase generator by a factor of 17 and is not a law. The
    capacitor array couples 356.380 fF between `b8` and `b9` against
    306.930 fF from `b9` to `vss` -- adjacent binary branches really do
    couple harder to each other than to the rail, and that is the
    circuit rather than a defect. Generalising one block's ratio into a
    universal property is the failure this repository keeps finding, so
    what is asserted is the thing the control is actually for: the
    instrument reads a large excluded number, within an order of
    magnitude of the largest signal pair.
    """
    rails, where = _control(block)
    pair, _ = _figure(block, "worst_pair")
    assert rails >= pair / 10, (
        f"{block.name}: the excluded {where} couples only {rails} fF against "
        f"the worst signal pair's {pair} -- the control is meant to prove the "
        "instrument is not blind to rail coupling, and at this size it proves "
        "nothing"
    )


def test_a_blocks_paths_are_derived_from_its_identity():
    """One fact per block, so a netlist and a table cannot disagree."""
    for block in BLOCKS:
        assert block.netlist.name == f"{block.name}.pex.spice"
        assert block.baseline == pex_table.ROOT / f"studies/output/{block.name}_pex_baseline.txt"
        assert block.gds == pex_table.ROOT / f"build/layout/{block.name}.gds"


def test_every_path_is_absolute_and_does_not_follow_the_working_directory(tmp_path, monkeypatch):
    """The defect this branch exists to fix.

    The paths were bare and relative, so the registry was a function
    of where pytest happened to be started. From `tests/` the
    committed tables were invisible: `COMMITTED` came back empty, the
    parametrised suites quietly shrank from 32 tests to 16, and
    `test_every_block_with_a_pex_target_commits_a_table` -- written to
    notice exactly that -- was the one thing that failed. Reading the
    Makefile was worse, raising `FileNotFoundError` at import, which
    pytest reports as a collection error and which interrupts the
    whole run rather than failing one test. CLAUDE.md names that
    distinction: a skip turned into a collection error "took the whole
    target with it".
    """
    monkeypatch.chdir(tmp_path)
    for block in BLOCKS:
        for path in (block.netlist, block.baseline, block.gds):
            assert path.is_absolute(), f"{block.name}: {path} is relative"
            assert pex_table.ROOT in path.parents
    assert [b.name for b in BLOCKS if b.baseline.exists()] == sorted(pex_table.BLOCKS), (
        "a committed table went missing merely by changing directory"
    )


@pytest.mark.parametrize(
    ("text", "want"),
    [("1.5f", 1.5), ("2p", 2000.0), ("500a", 0.5), ("3", 3.0), ("1.2e-1f", 0.12)],
)
def test_a_capacitance_is_read_in_whatever_unit_magic_wrote_it(text, want):
    assert pex_table.femtofarads(text) == pytest.approx(want)


def test_a_device_only_netlist_is_refused(tmp_path):
    """`ext2spice lvs` drops every capacitance.

    A PEX run that forgets to restore `cthresh` writes a netlist that
    parses, simulates and reports the ideal circuit. The extraction
    script checks for this; so does the reader, because a table would
    otherwise be built from it without complaint.
    """
    path = tmp_path / "devices_only.spice"
    path.write_text(".subckt phase_gen vdd vss sample\nX0 a b c d nfet\n.ends\n")
    with pytest.raises(SystemExit, match="device-only"):
        pex_table.capacitances(pex_table.body(path, "phase_gen"))


def test_an_empty_subcircuit_is_refused(tmp_path):
    path = tmp_path / "empty.spice"
    path.write_text("* nothing here\n")
    with pytest.raises(SystemExit, match="no phase_gen subcircuit"):
        pex_table.body(path, "phase_gen")


def test_the_control_is_computed_and_not_named(tmp_path):
    """It used to be the literal `vdd <-> vss`, which is a guess.

    A control that is not the largest excluded pair proves nothing, so
    the reader computes it. Here the largest excluded pair is on `0`,
    and naming vdd/vss would have reported the smaller one.
    """
    path = tmp_path / "net.spice"
    path.write_text(".subckt blk vdd vss\nC0 vdd vss 10f\nC1 sig 0 90f\nC2 sig other 1f\n.ends\n")
    _per_net, per_pair = pex_table.capacitances(pex_table.body(path, "blk"))
    (one, two), value = pex_table.control(per_pair)
    assert value == pytest.approx(90.0), "the control took the named pair, not the largest"
    assert {one, two} == {"sig", "0"}


def test_the_rails_are_excluded_from_the_pair_and_are_load_on_the_net(tmp_path):
    """The property every other test here reads off a committed file.

    Found by mutation, and it was the one mutation that got through:
    deleting the rail filter from `signals()` changed nothing any test
    could see, because the assertions above read the *committed* tables
    and a committed table was written before the mutation existed. The
    break would surface only on the run after `make pex-tables` had
    already overwritten all five good tables with rail-dominated
    figures -- a guard that fires one step late, after the artifact it
    protects is gone, which is the staleness defect wearing a different
    hat. So this computes the figures instead of reading them.

    **And writing it found that the two figures treat a rail
    differently, which nothing stated.** `worst_pair` drops any pair
    touching a rail, because coupling to a ring is decoupling rather
    than crosstalk. `worst_net` drops the rails as *nets* -- `vss`'s
    own total is meaningless -- but keeps what a signal couples *to*
    them, because that capacitance is load: it is what slows an edge,
    and it is the number `tests/test_phase_gen_wire.py` hangs on each
    generator line. On the phase generator the distinction is 36.262 fF
    against 32.016. The module's own prose said the supplies were
    excluded from both, which is true of one of them.
    """
    (tmp_path / "ext").mkdir()
    netlist = tmp_path / "ext/blk.pex.spice"
    netlist.write_text(
        ".subckt blk vdd vss\n"
        "C0 vdd vss 500f\n"  # the rails: the largest thing here
        "C1 sample vss 300f\n"  # a signal to a rail: load, not crosstalk
        "C2 sample phi_top 100f\n"
        "C3 phi_top phi_bot 40f\n"
        ".ends\n"
    )
    block = pex_table.Block("blk", "a fixture", "ext", "pex-blk", root=tmp_path)
    written = pex_table.table(block)

    pair_value, pair_where = _figure_in(written, "worst_pair")
    assert pair_where == "phi_top <-> sample", f"worst_pair is {pair_where}"
    assert pair_value == pytest.approx(100.0), (
        "the 500 fF rail pair or the 300 fF to a rail reached worst_pair"
    )

    net_value, net_where = _figure_in(written, "worst_net")
    assert net_where == "sample", f"worst_net is {net_where}"
    assert net_value == pytest.approx(400.0), (
        "worst_net is the net's load, so the 300 fF to vss belongs in it; "
        "dropping it would report crosstalk and call it load"
    )

    # The exclusion is visible rather than silent: the control reports
    # the large number the pair figure refused.
    assert "vdd <-> vss" in written and "500.000" in written


def test_one_refused_block_does_not_stop_the_others(tmp_path, monkeypatch):
    """A run that stops early looks exactly like a run that finished.

    The first version aborted on the first stale extraction, leaving
    the later blocks unwritten and exiting before it said so. The
    claim that it now reports and carries on was made in a commit
    message and asserted nowhere, which is how the figures in this
    repository's own record went stale.
    """
    (tmp_path / "studies").mkdir()
    (tmp_path / "ext").mkdir()
    (tmp_path / "build/layout").mkdir(parents=True)

    good = tmp_path / "ext/good.pex.spice"
    good.write_text(".subckt good vdd vss\nC0 a b 2f\nC1 vdd vss 9f\n.ends\n")
    stale = tmp_path / "ext/stale.pex.spice"
    stale.write_text(".subckt stale vdd vss\nC0 a b 2f\n.ends\n")
    drawn = tmp_path / "build/layout/stale.gds"
    drawn.write_text("* drawn after the extraction\n")
    os.utime(stale, (1, 1))
    os.utime(drawn, (2, 2))

    monkeypatch.setattr(
        pex_table,
        "BLOCKS",
        {
            "stale": pex_table.Block("stale", "stale", "ext", "pex-stale", root=tmp_path),
            "good": pex_table.Block("good", "good", "ext", "pex-good", root=tmp_path),
        },
    )

    assert pex_table.main([]) == 1, "a refused block must make the run fail"
    assert (tmp_path / "studies/output/good_pex_baseline.txt").exists(), (
        "the stale block stopped the sound one from being written"
    )
    assert not (tmp_path / "studies/output/stale_pex_baseline.txt").exists()


def test_a_cell_whose_name_merely_starts_the_same_is_not_read(tmp_path):
    """`.subckt` was matched as a prefix, so a neighbour leaked in.

    `.subckt phase_gen_helper` starts with `.subckt phase_gen`, so the
    reader opened the generator's body on another cell's header and
    summed that cell's capacitors into the generator's table. Nothing
    about the output would have looked wrong -- it is a plausible
    number, larger than the real one. Found by probing the parser
    rather than by a failing run, which is the only way a defect of
    this shape is ever found.
    """
    path = tmp_path / "two.spice"
    path.write_text(
        ".subckt phase_gen_helper a b\n"
        "C9 a b 999f\n"
        ".ends\n"
        ".subckt phase_gen vdd vss\n"
        "C0 sample phi_top 2f\n"
        ".ends\n"
    )
    assert pex_table.body(path, "phase_gen") == ["C0 sample phi_top 2f"]
    _per_net, per_pair = pex_table.capacitances(pex_table.body(path, "phase_gen"))
    assert sum(per_pair.values()) == pytest.approx(2.0), "the helper cell leaked in"


@pytest.mark.parametrize("text", ["10n", "10u", "10m", "10F0"])
def test_an_unrecognised_capacitance_unit_is_refused(text):
    """Guessing would be wrong by orders of magnitude.

    The first version matched an optional `[fFpPaA]`, so any other
    suffix failed to match the group and the number was returned as
    femtofarads -- `10n` read as 10 fF, out by a factor of a million,
    and committed without complaint. Magic writes f, p and a today,
    which is the only reason it never fired: a parser that is correct
    because of what its input happens to contain is not a correct
    parser.
    """
    with pytest.raises(ValueError, match="unknown capacitance unit|not a capacitance"):
        pex_table.femtofarads(text)


@pytest.mark.parametrize("block", BLOCKS, ids=lambda b: b.name)
def test_an_extraction_implies_the_layout_it_is_guarded_against(block):
    """Otherwise the staleness guard is silently off for that block.

    `fresh()` returns without checking anything when the GDS is
    absent, which is right -- a block nobody has drawn cannot have a
    stale extraction. But the path is *derived* (`build/layout/<name>
    .gds`), and nothing held it to where the layout targets actually
    write. A block whose GDS moved would keep extracting, keep
    committing, and keep passing, with the one guard that protects its
    table quietly disabled: absent and never-built look identical from
    inside `fresh()`.

    So wherever an extraction exists, the layout it claims to describe
    must exist too. Skips where neither is built, which is CI.
    """
    if not block.netlist.exists():
        pytest.skip(f"{block.name} is not extracted here: run `make {block.target}`")
    assert block.gds.exists(), (
        f"{block.name} has an extraction at {block.netlist} but no layout at "
        f"{block.gds}, so fresh() checks nothing for it -- either the layout "
        "target writes somewhere else now, or the extraction outlived its GDS"
    )


def test_a_block_with_only_rail_capacitance_is_refused_by_name(tmp_path):
    """Both figures are undefined there, and `nets[0]` would crash.

    An `IndexError` out of a table writer names neither the block nor
    the reason, and this repository's rule is that a bounded search
    refuses at its bound rather than returning whatever it was holding.
    The same applies to a figure that does not exist.
    """
    (tmp_path / "ext").mkdir()
    (tmp_path / "ext/blk.pex.spice").write_text(
        ".subckt blk vdd vss\nC0 vdd vss 10f\nC1 vdd 0 5f\n.ends\n"
    )
    block = pex_table.Block("blk", "rails only", "ext", "pex-blk", root=tmp_path)
    with pytest.raises(SystemExit, match="no signal-to-signal capacitance"):
        pex_table.table(block)


@pytest.mark.parametrize("block", BLOCKS, ids=lambda b: b.name)
def test_a_committed_table_is_reproducible_from_its_extraction(block):
    """The gate the per-block tests above cannot be.

    Everything else here reads the committed text, so a reader that
    can no longer *produce* that text ships green. That is what
    happened: `.subckt` had been matched as a prefix, which was
    load-bearing for exactly one block -- the array is flattened
    before extraction and lands in `cap_array_flat` -- so tightening
    the match to an exact token refused the array outright and
    `make pex-tables` exited 1 for it, permanently. Every committed
    table still agreed with itself, because a refused block writes
    nothing: the refusal and the check cancelled, and even a manual
    `git diff` over the five tables came back clean *because* of the
    bug.

    So this regenerates and compares. Where an extraction is present
    the committed artifact must come back out of it byte for byte,
    which fails both if the reader breaks and if the circuit moves
    under the table -- the second being the whole reason the tables
    are committed.
    """
    if not block.netlist.exists():
        pytest.skip(f"{block.name} is not extracted here: run `make {block.target}`")
    assert block.baseline.read_text() == pex_table.table(block), (
        f"{block.name}'s committed table is not what its extraction now "
        f"produces. Either the reader changed, or the layout did -- run "
        f"`make {block.target} pex-tables` and read the diff before committing it"
    )
