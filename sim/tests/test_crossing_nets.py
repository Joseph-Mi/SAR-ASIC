"""The list of nets to be routed, against the sheet and the drawn blocks."""

from __future__ import annotations

import pathlib
import re
import shutil

import pytest

import analog
import crossing_nets as crossing
import sheet
from interface import N_BITS

needs_xschem = pytest.mark.skipif(shutil.which("xschem") is None, reason="xschem not on PATH")

REPO = pathlib.Path(__file__).resolve().parents[2]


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
def test_every_port_of_the_tile_reaches_a_block_on_the_sheet(tile):
    """Nothing the tile declares arrives at a block that is not drawn.

    This test used to assert the opposite of its own name's successor:
    `force_hi` and the ten bus bits reached nothing on the sheet, because the
    glue had no instance there. That was a statement about the drawing and it
    was true; what it hid is that the tile router skips a net it cannot give
    two endpoints, so twelve nets wholly inside the strip -- with geometry at
    both ends -- were unroutable by construction and reported only as having
    "fewer than two drawn terminals".

    With the glue an instance, the difference is empty, which is a stronger
    claim than the set this once compared against and the reason to keep the
    test rather than delete it with the finding.
    """
    header, instances = tile
    on_blocks = {net for nets in instances.values() for net in nets}
    assert set(header) - on_blocks == set()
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


def test_the_macro_port_name_is_derived_from_the_direction_it_has_there():
    """`_o` for what the analog half takes in, `_i` for what it drives.

    Derived rather than tabulated on purpose: sixteen rows of a table are
    sixteen chances to write one that agrees with a mistake, and this
    project has shipped exactly that twice (the symbol's port order, the
    comparator's net table). Held against both authorities rather than
    against itself -- the hardened GDS's own labels, and the port
    declarations in the RTL.
    """
    assert crossing.macro_port("dac_b[3]") == "dac_b_o[3]"
    assert crossing.macro_port("cmp_out") == "cmp_out_i"
    assert crossing.macro_port("cmp_out_n") == "cmp_out_n_i"
    assert crossing.macro_port("sample") == "sample_o"

    rtl = (REPO / "hdl/rtl/sar_top.v").read_text()
    for net, party in crossing.boundary().items():
        if party != crossing.DIGITAL:
            continue
        base = crossing.macro_port(net).partition("[")[0]
        assert re.search(rf"\b{re.escape(base)}\b", rtl), (
            f"{base}, derived for {net}, is declared by no port of sar_top.v"
        )


def test_every_analog_facing_pin_is_on_the_face_the_strip_is_on():
    """All sixteen sit on the macro's bottom edge, facing the analog half.

    `macro_ports` reads labels instead of extracting, and what makes that
    enough is this: there is no face question to answer, because there is
    only one face in play. Asserted rather than assumed -- it is a property
    of how LibreLane was asked to place these pins, not a law.

    Read from the **template the macro was hardened from** rather than from
    the hardened GDS, and the swap is the point. That GDS is a LibreLane run
    under gitignored `build/` -- hours to produce, present on one machine --
    so this test used to open it, find nothing, and skip, which under
    `SAR_REQUIRE_TOOLS` is a failed job naming an artifact CI can never
    build. A check that cannot run in the environment that requires it grades
    nothing, and the repository already knows what a measurement that cannot
    fail is worth.

    Nothing is given up by reading the request instead of the result,
    because `macro_ports` holds the result to the request every time it
    reads it, which is at every caller that routes against the macro. The
    two were measured against each other on the 65 um run: all sixteen pins
    agree to 5.7e-14 um, which is float noise against a 0.001 um database
    unit.
    """
    import template

    asked = template.macro_pins(REPO)
    want = {net for net, party in crossing.boundary().items() if party == crossing.DIGITAL}
    facing = {crossing.macro_port(net) for net in want}
    assert facing <= {pin.declaration for pin in asked}, (
        f"{template.macro_pin_template(REPO)} places no pin for "
        f"{sorted(facing - {pin.declaration for pin in asked})}"
    )
    bottom = {pin.declaration for pin in asked if pin.y == 0.5}
    assert bottom == facing, (
        "the bottom edge and the analog-facing set are not the same sixteen pins: "
        f"{sorted(bottom ^ facing)}"
    )
    elsewhere = {pin.declaration: pin.y for pin in asked if pin.declaration in facing}
    assert set(elsewhere.values()) == {0.5}, (
        f"not every analog-facing pin is on the bottom edge: {sorted(set(elsewhere.values()))}"
    )
    assert {pin.layer for pin in asked if pin.declaration in facing} == {"met4"}


def test_a_hardened_macro_whose_pins_moved_is_refused_rather_than_routed(tmp_path):
    """The control for the check above, since the cheap half cannot see it.

    The template is the request and this is what makes reading it safe: a
    macro that does not honour it is refused at the read, so the router
    cannot be handed a pin position no config asked for. Mutation-checked
    rather than argued -- one label is moved by a single database unit, the
    smallest disagreement a GDS can express, and the read has to refuse it.
    """
    db = pytest.importorskip("klayout.db")
    import template

    asked = {pin.declaration: pin for pin in template.macro_pins(REPO)}
    facing = [
        crossing.macro_port(net)
        for net, party in crossing.boundary().items()
        if party == crossing.DIGITAL
    ]

    def written(path, moved=None):
        layout = db.Layout()
        layout.dbu = 0.001
        top = layout.create_cell(crossing.MACRO)
        layer = layout.layer(*crossing.METALS["met4"][1])
        for name in facing:
            pin = asked[name]
            dx = 0.001 if name == moved else 0.0
            top.shapes(layer).insert(
                db.Text(
                    name,
                    db.Trans(
                        db.Vector(round((pin.x + dx) / layout.dbu), round(pin.y / layout.dbu))
                    ),
                )
            )
        layout.write(str(path))
        return path

    whole = written(tmp_path / "whole.gds")
    assert len(crossing.macro_ports(whole)) == len(facing), (
        "the control cannot pass the macro it was asked for, so refusing one proves nothing"
    )
    with pytest.raises(ValueError, match="asked for"):
        crossing.macro_ports(written(tmp_path / "moved.gds", moved=facing[0]))
