"""The post-route repair pass, and whether each of its guards can refuse.

`scripts/route-repair.py` adds and removes metal, which is the most dangerous
thing any script here does: a short is legal geometry, so a repair that joins
two nets passes every DRC deck and is caught only by LVS. DD-20 exists because
three such repairs were written in one session, each of them DRC-perfect.

This pass has already made that mistake once. Its first collision guard asked
whether a candidate patch could reach a "stranger", where a stranger was
anything the patch did not already touch -- so a patch spanning the gap
between two conductors counted BOTH as its own and the guard passed, exactly
in the case it existed to refuse. It drew one, at the glue port: all five DRC
decks called the tile clean and LVS went from 234 nets matching uniquely to
233 and a failed pin match.

So the tests that matter here are the refusals. Each one builds geometry the
pass must decline to touch, and each was checked by mutation -- restoring the
guard it replaces makes it fail.
"""

from __future__ import annotations

import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


# Every test here builds geometry, so the whole module needs the layout
# library. The guard is at MODULE level rather than inside the loader below,
# because a test that imports `klayout.db` itself reaches its own import first
# -- four did, and they FAILED on the runner that has no klayout while their
# neighbours skipped, which is one suite disagreeing with itself about whether
# the same missing library is fatal.
pytest.importorskip("klayout.db")


def _repair():
    """`scripts/route-repair.py`, whose file name is not an identifier."""
    spec = importlib.util.spec_from_file_location(
        "route_repair", ROOT / "scripts" / "route-repair.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _layout(draw):
    """A top cell holding a block cell and the route cell, for `draw` to fill."""
    import klayout.db as db

    layout = db.Layout()
    layout.dbu = 0.001
    top = layout.create_cell("tile")
    route = layout.create_cell("inter_block_routes")
    block = layout.create_cell("a_block")
    top.insert(db.CellInstArray(route.cell_index(), db.Trans()))
    top.insert(db.CellInstArray(block.cell_index(), db.Trans()))
    draw(layout, route, block)
    return layout


def _box(layout, cell, spec, x0, y0, x1, y1):
    import klayout.db as db

    cell.shapes(layout.layer(*spec)).insert(db.Box(x0, y0, x1, y1))


def _area(layout, spec):
    import klayout.db as db

    repair = _repair()
    region = db.Region()
    for poly, _cell in repair._flat(layout, spec):
        region.insert(poly)
    return region.merged().area()


MET1 = (68, 20)
MET2 = (69, 20)
MET3 = (70, 20)
VIA2 = (69, 44)


def test_a_notch_in_one_conductor_is_filled():
    """Route metal overlapping a port, with a sub-rule step, gets its corner."""
    repair = _repair()

    def draw(layout, route, block):
        # A port bar and a route bar that overlap, offset so the union steps by
        # 0.08 um -- under met1's 0.14 um rule.
        _box(layout, block, MET1, 0, 0, 1000, 400)
        _box(layout, route, MET1, 920, 320, 2000, 1000)

    layout = _layout(draw)
    before = _area(layout, MET1)
    drawn, trimmed, refused = repair.fill_notches(layout)
    assert drawn >= 1, f"the notch was not filled: {drawn} drawn, {refused} refused"
    assert _area(layout, MET1) > before, "a fill that adds no metal is not a fill"


def test_a_gap_between_two_conductors_is_never_bridged():
    """The control for the short that got through: two nets, 0.06 um apart.

    This is the glue port in miniature. A fill here is DRC-perfect and is a
    short. Mutation-checked: with the old `strangers` guard -- anything the
    candidate does not already touch -- the pass bridges these two and this
    test fails.
    """
    repair = _repair()

    def draw(layout, route, block):
        _box(layout, route, MET1, 0, 0, 1000, 1000)
        _box(layout, block, MET1, 1060, 0, 2000, 1000)

    layout = _layout(draw)
    before = _area(layout, MET1)
    drawn, trimmed, refused = repair.fill_notches(layout)
    assert drawn == 0, "a gap between two conductors must never be filled"
    joined = _area(layout, MET1) > before + 1
    assert not joined, "the pass added metal between two separate conductors"


def test_every_patch_lands_on_the_manufacturing_grid():
    """Off-grid metal is seen by the FEOL deck alone, and by nothing else.

    A patch inherits the deck's reported edge coordinates, and those are not
    on the 5 nm grid. An earlier version cleared eighteen BEOL violations and
    drew twenty FEOL ones that four other decks called clean.
    """
    import klayout.db as db

    repair = _repair()

    def draw(layout, route, block):
        _box(layout, block, MET1, 0, 0, 1003, 401)
        _box(layout, route, MET1, 921, 317, 2000, 1000)

    layout = _layout(draw)
    idx = layout.layer(*MET1)
    route = layout.cell("inter_block_routes")
    # Only the PATCHES are under test. The route shape above is deliberately
    # off-grid, because that is what pushes the deck's reported edges off it.
    before = {str(s.polygon or db.Polygon(s.box)) for s in route.shapes(idx).each()}
    drawn, _trimmed, _refused = repair.fill_notches(layout)
    assert drawn >= 1, "nothing was patched, so the grid is not under test"
    grid = int(repair.GRID)
    checked = 0
    for shape in route.shapes(idx).each():
        poly = shape.polygon or db.Polygon(shape.box)
        if str(poly) in before:
            continue
        checked += 1
        for pt in poly.each_point_hull():
            assert pt.x % grid == 0 and pt.y % grid == 0, f"off-grid patch vertex {pt}"
    assert checked >= 1, "no new shape was found to check"


def _tight_via2(repair, neighbour):
    """A via2 whose metal encloses it EXACTLY, so no slide can keep enclosure.

    The metal is the cut plus the larger of the two enclosures on every side.
    Shrunk by (half the cut + its enclosure) that leaves nothing on the upper
    metal, so the set of legal centres is empty and the only honest answers
    are "drop it" or "leave it".
    """
    spec, side, _space, _below, _above, enc_b, enc_a = repair.CUTS["via2"]
    s = int(side * 1000)
    pad = int((side + 2 * max(enc_b, enc_a)) * 1000)
    off = int((s - pad) / 2)

    def draw(layout, route, block):
        _box(layout, route, VIA2, 0, 0, s, s)
        _box(layout, route, MET2, off, off, off + pad, off + pad)
        _box(layout, route, MET3, off, off, off + pad, off + pad)
        _box(layout, block, VIA2, *neighbour)

    return _layout(draw), s


def test_a_cut_is_not_slid_out_of_its_own_enclosure():
    """Fixing cut spacing by leaving the metal is a worse tile, not a repair.

    The first version slid a via2 by 0.180 um, cleared one BEOL violation and
    drew fifteen in Magic -- three enclosure rules across two metals. Here the
    enclosing metal is exactly tight and the neighbour sits clear of it, so no
    slide is legal and nothing else joins the two metals: the only correct
    answer is to leave the cut where it is and say so.
    """
    repair = _repair()
    # Clear of the route's metal (which ends at 265) but inside the 0.37 um
    # pitch the rule demands, so it is a genuine clash.
    layout, s = _tight_via2(repair, (270, 0, 270 + 200, 200))
    idx = layout.layer(*VIA2)
    before = {str(sh.box) for sh in layout.cell("inter_block_routes").shapes(idx).each()}
    moved, dropped, refused = repair.declash_cuts(layout)
    after = {str(sh.box) for sh in layout.cell("inter_block_routes").shapes(idx).each()}
    assert moved == 0, "no slide keeps this cut enclosed, so none may be made"
    assert dropped == 0, "nothing else joins these metals, so the cut is needed"
    assert refused == 1, "the pass must report the cut it could not repair"
    assert after == before, "the cut was moved out of the metal that encloses it"


def test_a_redundant_cut_is_dropped_only_when_another_joins_the_same_metals():
    """Dropping a via is safe only if the connection it made still exists.

    The router drew a via2 onto a connection strongarm had already made, and
    there the drop is free. This is that case: same tight metal as the test
    above, but the neighbour now touches both of the route's metals, so it
    already joins them and the route's own cut is redundant. The two tests
    differ in nothing but where the neighbour sits, which is the whole claim.
    """
    repair = _repair()
    # Overlapping the route's metal (which spans -65..265) on both layers.
    layout, s = _tight_via2(repair, (0, 250, 200, 450))
    idx = layout.layer(*VIA2)
    moved, dropped, refused = repair.declash_cuts(layout)
    assert moved == 0, "the metal is tight, so no slide is legal here either"
    assert dropped == 1, "a cut whose job another cut already does must go"
    assert refused == 0
    assert layout.cell("inter_block_routes").shapes(idx).size() == 0, (
        "the redundant cut is still drawn"
    )


def test_a_trim_is_a_straight_cut_and_not_a_grown_outline():
    """Pulling a route back must not trade a spacing error for a width one.

    Where the two sides of a defect are different conductors the pass trims
    the route instead of filling. The first version removed the OTHER
    conductor's outline grown by the spacing rule -- the same shape a fill is
    bounded by, and the wrong shape here, because a grown outline follows
    every jog and gouges an L or a sliver out of the route. At the glue port
    it drew four new m2.1 width defects, 0.1150 um twice and 0.0300 um twice,
    so the pass refused its own repair and the site read as unfixable.

    The geometry here is that site's shape: a landing pad overlapping the
    port it belongs to, with a NARROW neck of a different conductor passing
    0.065 um off its far edge. A straight cut clears it and leaves nothing.
    """
    import klayout.db as db

    repair = _repair()
    met2 = (69, 20)

    def draw(layout, route, block):
        # The port the pad belongs to, and the pad overlapping it.
        _box(layout, block, met2, 0, 0, 600, 2000)
        _box(layout, route, met2, 400, 800, 1000, 1400)
        # A different conductor's neck, 0.065 um off the pad's right edge.
        _box(layout, block, met2, 1065, 200, 1235, 1800)

    layout = _layout(draw)
    before = repair._flat(layout, met2)
    assert before, "fixture drew nothing"

    repair.fill_notches(layout)

    whole = db.Region()
    for poly, _cell in repair._flat(layout, met2):
        whole.insert(poly)
    whole = whole.merged()

    # No spacing defect left, and -- the point of the test -- no width defect
    # invented in its place.
    space = whole.edges().space_check(140, False, db.Region.Euclidian, 90)
    width = whole.width_check(140, False, db.Region.Euclidian, 90)
    assert space.count() == 0, "the trim did not clear the spacing defect"
    assert width.count() == 0, "the trim gouged the route and made a width defect"

    # And it must not have joined the pad to the neck, which is the short.
    neck = whole.interacting(db.Region(db.Box(1100, 900, 1200, 1000)))
    pad = whole.interacting(db.Region(db.Box(700, 900, 800, 1000)))
    assert (neck & pad).is_empty(), "the trim bridged two conductors"
