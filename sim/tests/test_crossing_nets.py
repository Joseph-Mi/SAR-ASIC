"""The list of nets to be routed, against the sheet and the drawn blocks."""

from __future__ import annotations

import shutil

import pytest

import analog
import crossing_nets as crossing
import sheet
from interface import N_BITS

needs_xschem = pytest.mark.skipif(shutil.which("xschem") is None, reason="xschem not on PATH")


@pytest.fixture(scope="module")
def tile(tmp_path_factory) -> tuple[list[str], dict[str, list[str]]]:
    """The sheet's ports and its instances' nets, as the editor netlists it."""
    text = sheet.joined(sheet.netlist("sar_analog.sch", tmp_path_factory.mktemp("top")))
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("**.subckt"))
    end = next(i for i, line in enumerate(lines) if line.startswith("**.ends"))
    header = [bit for port in lines[start].split()[2:] for bit in port.split(",")]
    instances = {
        line.split()[0].lower(): line.split()[1:-1]
        for line in lines[start + 1 : end]
        if line[:1].lower() == "x"
    }
    return header, instances


@needs_xschem
def test_every_block_on_the_sheet_is_wired_as_declared(tile):
    _, instances = tile
    declared = {
        crossing.INSTANCES[block].lower(): list(nets.values())
        for block, nets in crossing.wiring().items()
    }
    assert instances == declared


@needs_xschem
def test_the_boundary_is_the_sheets_ports(tile):
    header, _ = tile
    supplies = {net for net in header if crossing.kind(net) == crossing.SUPPLY}
    assert set(header) == set(crossing.boundary()) | supplies


@needs_xschem
def test_what_the_forced_input_gates_reach_is_absent_from_the_sheet(tile):
    """`force_hi` and the DAC's bus reach nothing that is **on the sheet**.

    That is a statement about `xschem/sar_analog.sch`, where the glue has no
    instance, and it stays true. What it used to say as well -- that those
    nets reach nothing *drawn* -- stopped being true when the block was
    drawn, and the module said so by filing them under a party called
    `forced_input_mux`. The consequence was not cosmetic: the tile router
    skips a net it cannot give two endpoints, so twelve nets with geometry
    at both ends were unroutable by construction. They have terminals now,
    which is the assertion below.
    """
    header, instances = tile
    on_blocks = {net for nets in instances.values() for net in nets}
    assert set(header) - on_blocks == {"force_hi"} | {f"dac_b[{k}]" for k in range(N_BITS)}
    nets = crossing.crossing_nets()
    assert nets["vin"].blocks == ("input_switches",)
    assert "glue" in nets["force_en"].blocks


def test_the_drawn_glue_is_a_terminal_and_not_an_elsewhere():
    """Every net the glue touches holds a `("glue", terminal)`, and the
    twelve that are wholly inside the strip hold two drawn terminals."""
    nets = crossing.crossing_nets()
    for terminal in analog.force_glue_terminals():
        assert "glue" in nets[terminal].blocks, f"{terminal} does not reach the drawn glue"
    inside = [f"bit_dac[{k}]" for k in range(N_BITS)] + ["phi_conv", "phi_dac"]
    for net in inside:
        assert len(nets[net].terminals) == 2, (
            f"{net} has {len(nets[net].terminals)} drawn terminals; the tile "
            "router skips a net it cannot give two endpoints"
        )
        assert not nets[net].elsewhere, f"{net} still has an undrawn party: {nets[net].elsewhere}"


def test_the_bottom_plates_join_three_blocks():
    nets = crossing.crossing_nets()
    plates = set(analog.array_terminals()) - {"top", "vss"}
    for plate in plates:
        assert nets[plate].blocks == ("cap_array", "input_switches", "dac_switches")


@pytest.mark.parametrize("block", crossing.INSTANCES)
def test_every_terminal_of_a_block_is_labelled_on_its_metal_once(block):
    pytest.importorskip("klayout.db")
    path = sheet.REPO / "build" / "layout" / f"{block}.gds"
    if not path.exists():
        pytest.skip(f"{path.name} is not built")
    drawn = crossing.ports(block, path)
    assert sorted(p.terminal for p in drawn) == sorted(crossing.wiring()[block])


def test_a_blocked_face_is_not_reported_clear():
    """The control for the escape search: one wall, one face."""
    own, box = [(4.0, 4.0, 5.0, 5.0)], (0.0, 0.0, 10.0, 10.0)
    wall = [(2.0, 0.0, 3.0, 10.0)]
    assert not crossing._clear(own, wall, box, "left", 0.3, 0.3)
    for face in ("right", "bottom", "top"):
        assert crossing._clear(own, wall, box, face, 0.3, 0.3)
