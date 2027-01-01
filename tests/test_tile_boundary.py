"""The boundary check, and the two ways it could pass while blind.

`tile-lvs.sh` drops `sar_top` by cell selection and says so itself: it
reports sixteen nets as "not checkable here", because each has one
terminal among the analog blocks and the other inside a macro it has
removed. `tile-boundary.sh` grades exactly those, as conductors rather
than as a circuit, which is what lets it work with no netlist for the
far side.

Most of this file needs the built tile and so skips in CI. `ext_nodes`
does not -- it is text in, verdict out -- so the grader itself is tested
everywhere, which is the half most likely to break silently.
"""

import pathlib

import pytest

import ext_nodes
import macro_blackbox

ROOT = pathlib.Path(__file__).resolve().parent.parent
TILE = ROOT / "build" / "tile" / "sar_tile_routed.gds"


# ---------------------------------------------------------------- the grader


def test_two_labels_joined_by_an_equiv_line_are_one_node():
    nodes = ext_nodes.Nodes('node "a" 0 0\nnode "b" 0 0\nequiv "a" "b"\n')
    assert nodes.find("a") == nodes.find("b")
    assert len(nodes) == 1


def test_a_net_on_two_nodes_is_an_open_and_a_node_with_two_nets_is_a_weld():
    nodes = ext_nodes.Nodes('node "p" 0 0\nnode "q" 0 0\nnode "r" 0 0\nequiv "q" "r"\n')
    _, _, opens, welds = ext_nodes.grade([("p", "sig", "a.p"), ("q", "sig", "b.q")], nodes)
    assert opens == ["sig"], "two pieces of one net did not read as an open"
    assert not welds

    _, _, opens, welds = ext_nodes.grade([("q", "one", "a.q"), ("r", "two", "b.r")], nodes)
    assert not opens
    assert len(welds) == 1, "two nets on one node did not read as a weld"


def test_a_net_with_one_terminal_is_neither_open_nor_welded():
    """It has nothing here to be open against, and saying so beats guessing."""
    nodes = ext_nodes.Nodes('node "solo" 0 0\n')
    nets, _, opens, welds = ext_nodes.grade([("solo", "lonely", "a.solo")], nodes)
    assert not opens and not welds
    assert "lonely" in nets


def test_an_assumed_net_loses_its_uniquifier_and_an_ordinary_one_does_not():
    nodes = ext_nodes.Nodes('node "top_uq1" 0 0\nnode "other_uq1" 0 0\n', {"top"})
    assert "top" in nodes
    assert "other_uq1" in nodes


# ------------------------------------------------------------ the black box


def test_no_layer_is_both_interconnect_and_a_device_layer():
    assert not (macro_blackbox.INTERCONNECT & macro_blackbox.DEVICE_LAYERS)


def test_the_label_purpose_survives_the_strip():
    """Without it a weld collides with nothing and the check reports clean.

    The macro names all sixty of its pins on the met4 label purpose,
    supplies included -- and `crossing_nets.macro_ports` knows only the
    sixteen signals that cross, so the power grid is labelled from here
    or not at all. Dropping this purpose does not fail the boundary
    check; it makes it pass while blind, which is why it is asserted
    rather than left to the run.
    """
    met4_label = (71, macro_blackbox.LABEL_PURPOSE)
    assert met4_label in macro_blackbox.INTERCONNECT


@pytest.mark.parametrize("layer", sorted(macro_blackbox.DEVICE_LAYERS))
def test_every_named_device_layer_is_actually_in_the_macro(layer):
    """Otherwise the list is commentary and the strip removes nothing.

    A layer named here that the macro does not carry would make this
    file's claim -- that dropping these is what kills the transistors --
    unfalsifiable. Each must be present before the strip to be worth
    removing.
    """
    db = pytest.importorskip("klayout.db")
    if not TILE.exists():
        pytest.skip(f"{TILE.name} is not built; run `make route-two-layer`")
    layout = db.Layout()
    layout.read(str(TILE))
    macro = layout.cell("sar_top")
    assert macro is not None
    index = layout.find_layer(*layer)
    assert index is not None, f"{layer} is not in the tile at all"
    found = sum(
        layout.cell(ci).shapes(index).size() for ci in [macro.cell_index(), *macro.called_cells()]
    )
    assert found > 0, f"{layer} is named as a device layer and the macro has none"


def test_the_strip_leaves_no_device_layer_and_keeps_the_conductors():
    db = pytest.importorskip("klayout.db")
    if not TILE.exists():
        pytest.skip(f"{TILE.name} is not built; run `make route-two-layer`")
    layout = db.Layout()
    layout.read(str(TILE))
    _, before, after, left = macro_blackbox.strip(layout)
    assert left == 0, f"{left} device-layer shapes survived: not a black box"
    assert after > 0, "the strip kept no conductor: a weld would reach no pin"
    assert after < before, "the strip removed nothing"


def test_the_macro_still_names_its_supplies_after_the_strip():
    """The power grid is the largest thing a stray route can weld to."""
    db = pytest.importorskip("klayout.db")
    if not TILE.exists():
        pytest.skip(f"{TILE.name} is not built; run `make route-two-layer`")
    layout = db.Layout()
    layout.read(str(TILE))
    macro_blackbox.strip(layout)
    macro = layout.cell("sar_top")
    names = {
        shape.text.string
        for li in layout.layer_indexes()
        for shape in macro.shapes(li).each()
        if shape.is_text()
    }
    assert {"VGND", "VPWR"} <= names, f"supplies lost in the strip; kept {sorted(names)[:6]}"
