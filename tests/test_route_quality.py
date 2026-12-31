"""The route-quality gate, and whether it can report a defect.

`scripts/route-quality.py` grades the inter-block routing on three things no
other gate here asks: every via cut covered above and below, no pair of edges
on a layer closer than that layer's own width rule, and nothing off the
manufacturing grid. A gate for drawing quality is only worth having if it
fails on bad drawing, so the tests below build layouts that are wrong in each
of those ways and require it to say so.

The reason it exists is the measurement it was written to hold: the router
works on a 0.28 um cell while every port sits where its block put it, so a
landing's edges and its pad's edges are a few nanometres apart -- the
committed route carries notches of 5, 20, 25, 30 and 45 nm, which is grid
residual and not a drawing decision anyone made.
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


def _quality():
    """`scripts/route-quality.py`, whose file name is not an identifier."""
    spec = importlib.util.spec_from_file_location(
        "route_quality", ROOT / "scripts" / "route-quality.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tile(tmp_path, draw) -> pathlib.Path:
    """A layout with a route cell in a top cell, for `draw` to fill."""
    import klayout.db as db

    layout = db.Layout()
    layout.dbu = 0.001
    top = layout.create_cell("tile")
    route = layout.create_cell("inter_block_routes")
    top.insert(db.CellInstArray(route.cell_index(), db.Trans()))
    draw(layout, route)
    out = tmp_path / "tile.gds"
    layout.write(str(out))
    return out


def _box(layout, cell, spec, x0, y0, x1, y1) -> None:
    import klayout.db as db

    cell.shapes(layout.layer(*spec)).insert(db.Box(x0, y0, x1, y1))


def test_a_clean_route_passes(tmp_path):
    """Two wires a whole cut apart, every layer covering it."""
    quality = _quality()

    def draw(layout, cell):
        _box(layout, cell, (70, 20), 0, 0, 2000, 400)
        _box(layout, cell, (71, 20), 1600, 0, 3600, 400)
        _box(layout, cell, (70, 44), 1700, 100, 1900, 300)

    assert quality.report(_tile(tmp_path, draw)) == 0


def test_a_cut_the_metal_above_does_not_cover_is_reported(tmp_path, capsys):
    """The defect no DRC deck here grades as a connectivity failure: a via
    with metal on one side only is legal geometry and an open circuit."""
    quality = _quality()

    def draw(layout, cell):
        _box(layout, cell, (70, 20), 0, 0, 2000, 400)
        _box(layout, cell, (71, 20), 3000, 0, 3600, 400)
        _box(layout, cell, (70, 44), 1700, 100, 1900, 300)

    assert quality.report(_tile(tmp_path, draw)) == 1
    assert "uncovered below   0 | above   1" in capsys.readouterr().out


def test_a_spur_narrower_than_the_rule_is_reported(tmp_path, capsys):
    """A 130 nm spur off a wide wire -- the committed route's own defect.

    The geometry here was arrived at by measuring rather than by reasoning,
    and four plausible guesses were wrong first: two rectangles offset by
    20 nm, a tab on a wire's side, and two corners overlapping in a narrow
    strip are all *clean*, because a width rule needs two boundary edges
    facing each other and in each of those the inner edge is interior to the
    merged polygon. What the committed route carries is spurs and bridges
    bounded on both sides, which is what this draws.
    """
    quality = _quality()

    def draw(layout, cell):
        _box(layout, cell, (71, 20), 0, 0, 1000, 500)
        _box(layout, cell, (71, 20), 435, 500, 565, 1500)

    assert quality.report(_tile(tmp_path, draw)) == 1
    out = capsys.readouterr().out
    assert "met4" in out
    assert "0.130" in out, out


def test_geometry_that_is_merely_offset_is_not_called_a_defect(tmp_path):
    """The control for the test above, and the reason it exists.

    Two segments whose edges miss each other by 20 nm look wrong and are
    legal: the union is a staircase, not a neck. A gate that failed this
    would flag most of a routed tile and teach a reader to ignore it.
    """
    quality = _quality()

    def draw(layout, cell):
        _box(layout, cell, (71, 20), 0, 0, 1000, 400)
        _box(layout, cell, (71, 20), 900, 20, 2000, 420)

    assert quality.report(_tile(tmp_path, draw)) == 0


def test_geometry_off_the_manufacturing_grid_is_reported(tmp_path, capsys):
    """Seen by one of five decks on the comparator, so cheap to ask here."""
    quality = _quality()

    def draw(layout, cell):
        _box(layout, cell, (70, 20), 0, 0, 2003, 400)

    # the RETURN VALUE, not just the print: this was the one test in the file
    # that discarded it, and it is the test for the one term the verdict had
    # dropped -- so the gate could print "met3 1" and exit 0 forever.
    assert quality.report(_tile(tmp_path, draw)) == 1
    assert "met3 1" in capsys.readouterr().out


def test_a_layout_with_no_route_cell_is_refused(tmp_path):
    """Not reported as clean: a tile with nothing routed in it would other-
    wise score perfectly on every axis above, which is the shape of every
    instrument this repository has had to withdraw."""
    import klayout.db as db

    quality = _quality()
    layout = db.Layout()
    layout.dbu = 0.001
    layout.create_cell("tile")
    out = tmp_path / "bare.gds"
    layout.write(str(out))
    assert quality.report(out) == 1


def test_a_via_to_the_wrong_layer_is_reported(tmp_path, capsys):
    """A via2 with met4 over it and no met3 is an open circuit that reads as
    a connection, and every DRC deck here calls it clean: each shape is legal
    on its own, and `width`, `spacing` and `area` have nothing to say about a
    cut whose partner is one layer too high."""
    quality = _quality()

    def draw(layout, cell):
        _box(layout, cell, (69, 20), 0, 0, 2000, 400)
        _box(layout, cell, (71, 20), 1600, 0, 3600, 400)
        _box(layout, cell, (69, 44), 1700, 100, 1900, 300)

    assert quality.report(_tile(tmp_path, draw)) == 1
    out = capsys.readouterr().out
    assert "0/1 properly sandwiched" in out, out
    assert "under a foreign layer   1" in out, out


def test_a_via_between_its_own_two_layers_is_accepted(tmp_path, capsys):
    """The control: the same cut with met3 instead of met4 is the via it is
    named for, so the check must not simply dislike cuts."""
    quality = _quality()

    def draw(layout, cell):
        _box(layout, cell, (69, 20), 0, 0, 2000, 400)
        _box(layout, cell, (70, 20), 1600, 0, 3600, 400)
        _box(layout, cell, (69, 44), 1700, 100, 1900, 300)

    assert quality.report(_tile(tmp_path, draw)) == 0
    assert "1/1 properly sandwiched" in capsys.readouterr().out


def test_enclosure_discriminates_a_tight_cut_from_a_generous_one(tmp_path):
    """The control the first version of `enclosure` could not have passed.

    It asked `not_outside` -- which polygons TOUCH the shrunken metal --
    where the question is which lie WHOLLY within it, so every cut answered
    yes at every probe depth and the column came back 61 of 61 out to
    0.2 um. A perfectly flat column is this repository's own tell for an
    instrument reporting itself, and the fix is only worth anything if a
    thin cut and a fat one read differently.

    So: two via1 cuts the same size, one with 0.25 um of met1 around it and
    one with 0.05 um. At a 0.12 um probe the generous one must survive and
    the tight one must not.
    """
    import klayout.db as db

    quality = _quality()

    def draw(layout, route):
        # Generous: 0.25 um of metal on every side of a 0.15 um cut.
        _box(layout, route, (68, 20), 0, 0, 650, 650)
        _box(layout, route, (69, 20), 0, 0, 650, 650)
        _box(layout, route, (68, 44), 250, 250, 400, 400)
        # Tight: 0.05 um of metal on every side of the same cut.
        _box(layout, route, (68, 20), 2000, 2000, 2250, 2250)
        _box(layout, route, (69, 20), 2000, 2000, 2250, 2250)
        _box(layout, route, (68, 44), 2050, 2050, 2200, 2200)

    path = _tile(tmp_path, draw)
    layout = db.Layout()
    layout.read(str(path))
    cell = next(c for c in layout.each_cell() if c.name == quality.ROUTE_CELL)
    rows = {
        (n, side): dict(d) for n, side, _, _, d in quality.enclosure(quality.regions(layout, cell))
    }

    for side in ("met1", "met2"):
        depths = rows[("via1", side)]
        assert depths[0.0] == 2, f"{side}: both cuts start inside their own metal"
        assert depths[0.03] == 2, f"{side}: 0.05 um survives a 0.03 um probe"
        assert depths[0.12] == 1, (
            f"{side}: at a 0.12 um probe only the generous cut may remain. "
            "Two is the `not_outside` defect back -- the instrument "
            "reporting its own bracket; zero means the probe ate the cut "
            "it was meant to keep."
        )


def test_a_diagonal_pinch_at_a_jog_is_reported(tmp_path):
    """A 90 degree jog narrower than the wire, which projection cannot see.

    Where a route steps sideways by less than its own width, the two inner
    corners of the step come closer than the width rule -- diagonally. The
    deck asks `m4.width(0.3, euclidian)` and catches it; this gate asked
    for projection metrics and did not, so it reported 0 notches on a tile
    the deck gave `m3.1 x2` and `m4.1 x2`. Those four are exactly this
    shape, at 0.2830 and 0.2740 um.

    Two edges facing each other squarely is the case projection is for,
    and it is the case that does not arise here.
    """
    quality = _quality()

    def draw(layout, route):
        # One polygon: a horizontal met4 bar and a vertical one overlapping
        # at a corner, so the union staircases and its two concave corners
        # sit a diagonal apart that is under the 0.30 um rule.
        _box(layout, route, (71, 20), 0, 485, 1220, 785)
        _box(layout, route, (71, 20), 1050, 0, 1350, 570)

    import klayout.db as db

    path = _tile(tmp_path, draw)
    layout = db.Layout()
    layout.read(str(path))
    cell = next(c for c in layout.each_cell() if c.name == quality.ROUTE_CELL)
    found = quality.regions(layout, cell)

    region = found["met4"]
    rule = int(round(quality.WIRES["met4"][1] * 1000))
    assert not list(region.width_check(rule, False, db.Region.Projection, 90)), (
        "the control: projection metrics must MISS this, or the geometry "
        "is not the one the deck caught and the test proves nothing"
    )

    gaps = quality.notches(found).get("met4")
    assert gaps, "euclidian metrics must report the diagonal pinch"
    assert all(0 < g < quality.WIRES["met4"][1] for g in gaps), gaps


def test_each_metal_is_graded_by_its_own_enclosure_rule():
    """Not by the smaller of the two, which is what this did.

    A cut owes the metal below and the metal above DIFFERENT enclosures, and
    `rule = min(ENCLOSURE[name])` applied the smaller to both -- so met3's
    via2 enclosure was graded at 0.040 where the PDK says 0.065, and met4's
    via3 at 0.060 where it says 0.065. Three of six (cut, metal) pairs.

    Nothing escaped: every cut in the committed tile measures 0.085 or
    better, so the verdict was right. What was wrong is the MARGIN it
    implies -- the report printed `rule 0.040` beside a cut the deck would
    judge at 0.065, which is this repository's own rule about an artifact
    stating the condition it was taken at rather than the name of the
    policy that chose it.
    """
    quality = _quality()
    for name, (_spec, below, above) in quality.CUTS.items():
        rules = quality.ENCLOSURE[name]
        assert len(rules) == 2, f"{name}: expected one rule per metal, got {rules}"
        assert (below, above) != (None, None)

    # The discriminating pair: via2's two rules DIFFER, so grading by the
    # minimum cannot agree with grading by each. Without a pair that differs
    # this test would pass on a reverted fix.
    lo, hi = quality.ENCLOSURE["via2"]
    assert lo != hi, (
        "via2's two enclosures are now equal, so this test can no longer "
        "tell per-metal grading from grading by the minimum"
    )

    # Behaviour, not source text. The first version of this grepped for
    # `min(ENCLOSURE[name])` and failed on the COMMENT that explains the
    # fix -- a source assertion matches prose about the code as readily as
    # the code, so it reported a reverted fix where there was none.
    import klayout.db as db

    found = {
        name: db.Region()
        for name in (*quality.CUTS, *{s for c in quality.CUTS.values() for s in c[1:]})
    }
    found["via2"].insert(db.Box(0, 0, 200, 200))
    found["met2"].insert(db.Box(-40, -40, 240, 240))
    found["met3"].insert(db.Box(-65, -65, 265, 265))
    rules = {side: rule for name, side, rule, _n, _d in quality.enclosure(found) if name == "via2"}
    assert rules == {"met2": lo, "met3": hi}, (
        f"via2 is graded {rules}, not each metal by its own rule {{'met2': {lo}, "
        f"'met3': {hi}}} -- the smaller rule applied to both under-states "
        f"met3 by {abs(hi - lo):.3f} um"
    )
