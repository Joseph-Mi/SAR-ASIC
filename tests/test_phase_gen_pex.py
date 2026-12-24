"""The extracted-capacitance table, and that it can report a failure.

The table exists to make a repack of the router measurable. Its two
figures pull opposite ways -- shorter wires lower `worst_net`, closer
tracks raise `worst_pair` -- so the thing being tested is that both are
read off the same extraction and that neither quietly includes the
supplies, where 163.6 fF of ring-to-ring coupling would swamp both and
read as a catastrophe that is actually decoupling.
"""

import pathlib
import sys

import pytest

sys.path.insert(0, "studies")

import phase_gen_pex  # noqa: E402

BASELINE = pathlib.Path("studies/phase_gen_pex_baseline.txt")


def _figure(name: str) -> tuple[float, str]:
    for line in BASELINE.read_text().splitlines():
        if line.startswith(name):
            rest = line[len(name) :].split()
            return float(rest[0]), " ".join(rest[2:])
    raise AssertionError(f"{name} is not in the committed table")


def test_neither_figure_of_merit_names_a_rail():
    """Both are about signals; coupling to a rail is decoupling."""
    for name in ("worst_net", "worst_pair"):
        _value, where = _figure(name)
        named = {token for token in where.replace("<->", " ").split()}
        assert not (named & phase_gen_pex.RAILS), (
            f"{name} is {where}, which names a rail -- the figure a repack is "
            "judged on would then be measuring the guard rings"
        )


def test_the_control_row_is_larger_than_the_figure_it_is_excluded_from():
    """The control, and the reason the table prints what it leaves out.

    A small `worst_pair` is only meaningful beside a row where the same
    instrument reads a large number. The rails are that row: if the
    exclusion were instead an instrument blind to big couplings, this
    would fail.
    """
    rails, _ = _figure("vdd <-> vss")
    pair, _ = _figure("worst_pair")
    assert rails > pair * 10, (
        f"the rails couple {rails} fF against the worst signal pair's {pair}: "
        "the control is meant to be the large number that proves the "
        "instrument is not simply blind"
    )


@pytest.mark.parametrize(
    ("text", "want"),
    [("1.5f", 1.5), ("2p", 2000.0), ("500a", 0.5), ("3", 3.0), ("1.2e-1f", 0.12)],
)
def test_a_capacitance_is_read_in_whatever_unit_magic_wrote_it(text, want):
    assert phase_gen_pex.femtofarads(text) == pytest.approx(want)


def test_a_device_only_netlist_is_refused(tmp_path):
    """`ext2spice lvs` drops every capacitance.

    A PEX run that forgets to restore `cthresh` writes a netlist that
    parses, simulates and reports the ideal circuit. The extraction
    script checks for this; so does the reader, because the table would
    otherwise be built from it without complaint.
    """
    path = tmp_path / "devices_only.spice"
    path.write_text(".subckt phase_gen vdd vss sample\nX0 a b c d nfet\n.ends\n")
    with pytest.raises(SystemExit, match="device-only"):
        phase_gen_pex.capacitances(phase_gen_pex.body(path))


def test_an_empty_subcircuit_is_refused(tmp_path):
    path = tmp_path / "empty.spice"
    path.write_text("* nothing here\n")
    with pytest.raises(SystemExit, match="no phase_gen subcircuit"):
        phase_gen_pex.body(path)
