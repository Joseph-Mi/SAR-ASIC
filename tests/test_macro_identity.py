"""The two boundary checks that need no netlist and no labels.

`tile-boundary` grades the macro boundary three ways, and these are the
two that are pure geometry: whether the tile holds the macro LibreLane
verified, and whether any foreign metal lies on the macro's own metal
away from its pins.

The synthetic cases are the valuable ones here. They need klayout and
nothing else -- no PDK, no built tile -- so they run in CI, and each is
built to fail for one reason.
"""

import pathlib

import pytest

import macro_identity
import macro_trespass

ROOT = pathlib.Path(__file__).resolve().parent.parent
TILE = ROOT / "build" / "tile" / "sar_tile_routed.gds"

UM = 1000  # database units per micrometre at dbu 0.001


def _synthetic(db, *, foreign_layer, pin_layer, internal_layer=(69, 20)):
    """A macro with one internal wire and one pin, and a foreign wire on it.

    The foreign wire overlaps the macro's INTERNAL metal. Whether that is
    excused depends on which layer the pin is drawn on, which is the whole
    question: a pin invites contact on its own layer and on no other.
    """
    layout = db.Layout()
    layout.dbu = 0.001
    top = layout.create_cell("tile")
    macro = layout.create_cell("sar_top")
    router = layout.create_cell("inter_block_routes")

    macro.shapes(layout.layer(*internal_layer)).insert(db.Box(0, 0, 10 * UM, 10 * UM))
    macro.shapes(layout.layer(*pin_layer)).insert(db.Box(0, 0, 10 * UM, 10 * UM))
    router.shapes(layout.layer(*foreign_layer)).insert(db.Box(5 * UM, 5 * UM, 15 * UM, 15 * UM))
    top.insert(db.CellInstArray(macro.cell_index(), db.Trans()))
    top.insert(db.CellInstArray(router.cell_index(), db.Trans()))
    return layout


def test_metal_on_the_macros_internal_metal_is_reported():
    db = pytest.importorskip("klayout.db")
    layout = _synthetic(db, foreign_layer=(69, 20), pin_layer=(71, 16))
    found = macro_trespass.trespasses(layout)
    assert [name for name, *_ in found] == ["met2"]
    assert found[0][1] == pytest.approx(25.0), "the 5x5 um overlap was not measured"


def test_a_pin_on_another_layer_does_not_excuse_a_trespass():
    """The control on the test above, and on a bug this file had.

    `pins()` unioned every layer's pin shapes into one region and
    subtracted it from every layer's overlap, so a met2 trespass lying
    under a met4 pin was excused by a shape it cannot touch. The two
    cases differ only in which layer the pin is on, and the met2 one --
    where contact really is invited -- must come back clean.
    """
    db = pytest.importorskip("klayout.db")
    elsewhere = macro_trespass.trespasses(
        _synthetic(db, foreign_layer=(69, 20), pin_layer=(71, 16))
    )
    same_layer = macro_trespass.trespasses(
        _synthetic(db, foreign_layer=(69, 20), pin_layer=(69, 16))
    )
    assert elsewhere, "a met4 pin excused a met2 trespass"
    assert not same_layer, "a met2 pin did not invite contact on met2"


def test_a_digest_does_not_depend_on_how_the_hierarchy_is_written():
    """What the first version of this got wrong, asserted.

    It hashed `str(shape)` and called the tile's macro and the macro on
    disk DIFFERENT while all 34 layers carried identical shape counts. A
    guard that fires on every run gets switched off, so the robustness is
    the property under test: the same geometry nested two ways is one
    digest.
    """
    db = pytest.importorskip("klayout.db")

    flat = db.Layout()
    flat.dbu = 0.001
    cell = flat.create_cell("sar_top")
    for x in (0, 4):
        cell.shapes(flat.layer(69, 20)).insert(db.Box(x * UM, 0, (x + 2) * UM, 2 * UM))

    nested = db.Layout()
    nested.dbu = 0.001
    outer = nested.create_cell("sar_top")
    leaf = nested.create_cell("a_leaf_named_nothing_alike")
    leaf.shapes(nested.layer(69, 20)).insert(db.Box(0, 0, 2 * UM, 2 * UM))
    for x in (0, 4):
        outer.insert(db.CellInstArray(leaf.cell_index(), db.Trans(db.Vector(x * UM, 0))))

    assert macro_identity.digest(flat) == macro_identity.digest(nested)


def test_moving_one_shape_changes_the_digest():
    """The control on the test above: robust is not the same as blind."""
    db = pytest.importorskip("klayout.db")
    one = db.Layout()
    one.dbu = 0.001
    one.create_cell("sar_top").shapes(one.layer(69, 20)).insert(db.Box(0, 0, UM, UM))
    two = db.Layout()
    two.dbu = 0.001
    two.create_cell("sar_top").shapes(two.layer(69, 20)).insert(db.Box(5, 0, UM + 5, UM))
    assert macro_identity.digest(one) != macro_identity.digest(two), (
        "a 5 nm move of the only shape left the digest unchanged"
    )


def test_the_built_tile_holds_the_macro_that_was_verified():
    """The gate itself, where the tile and a hardened run are both here."""
    pytest.importorskip("klayout.db")
    import template

    if not TILE.exists():
        pytest.skip(f"{TILE.name} is not built; run `make route-two-layer`")
    macro = template.macro_gds_if_built(ROOT)
    if macro is None:
        pytest.skip("no hardened macro run is built here")
    same, here, there, differing = macro_identity.compare(TILE, macro)
    assert same, f"tile {here[:16]} against disk {there[:16]}, layers: {differing[:4]}"
