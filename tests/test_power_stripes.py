"""The tile's supply stripes, graded against the platform's own rules.

Two halves, deliberately split the way `test_stripe_lane.py` splits: the
arithmetic runs anywhere, and the geometry needs a built tile and skips
without one. Putting an `import klayout.db` at module scope would turn a skip
into a collection error and take the whole target with it, which CLAUDE.md
records happening once.

What this does NOT claim is that a supply is delivered. Every assertion here
is about a rectangle -- where it is, how wide, how far it reaches, what it is
called and what it touches. Whether the analog blocks' `vdd`/`vss` and the
macro's straps are actually on it is connectivity, which merged metal hides
from every DRC deck (DD-20) and which only extraction can answer.
"""

from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / part) for part in ("tech", "reference", "model", "layout")]

import power_stripes  # noqa: E402
import sky130  # noqa: E402
import stripe_lanes  # noqa: E402
import template  # noqa: E402
import tinytapeout as tt  # noqa: E402

TILE = ROOT / "build" / "tile" / "sar_tile_draft.gds"


@pytest.fixture(scope="module")
def die():
    return template.die_area()


@pytest.fixture(scope="module")
def boxes(die):
    return power_stripes.geometry(die[1])


# --- arithmetic on the declarations ----------------------------------------


def test_every_supply_the_platform_names_gets_a_stripe(boxes):
    """Both 1.8 V rails, and not the 3.3 V one this project does not ask for.

    `VAPWR` needs a different template and every device here is a core
    device, so a stripe for it would be a pin the shuttle does not bond --
    the same class of error as claiming an analog pin that is never wired.
    """
    assert set(boxes) == {tt.SUPPLY, tt.GROUND}
    assert tt.SUPPLY_ANALOG not in boxes


def test_each_stripe_is_wider_than_the_process_and_the_platform_ask(boxes):
    for net, (x0, _y0, x1, _y1) in boxes.items():
        width = x1 - x0
        assert width >= tt.POWER_STRIPE_WIDTH_MIN, f"{net} is {width:.3f} um wide"
        assert width >= sky130.METAL4_WIDTH_MIN, f"{net} is {width:.3f} um wide"


def test_each_stripe_starts_and_ends_inside_the_platforms_inset(boxes, die):
    """The rule is stated as a bound at both ends: start within the bottom
    10 um of the tile and reach within 10 um of its top, so the tiles above
    and below can join. Held against the specification's figure and not
    against the 5 um the platform's own script happens to draw -- a project
    that matched the script exactly would pass a test of the script rather
    than of the rule.
    """
    _width, height = die
    for net, (_x0, y0, _x1, y1) in boxes.items():
        assert y0 <= tt.POWER_STRIPE_INSET_MAX, f"{net} starts at y {y0:.3f}"
        assert height - y1 <= tt.POWER_STRIPE_INSET_MAX, f"{net} ends at y {y1:.3f}"
        assert y0 >= 0.0 and y1 <= height, f"{net} leaves the die"


def test_the_stripes_clear_each_other_by_more_than_the_spacing_rule(die):
    """Two supplies merging is a dead chip and a clean DRC run, so the gap is
    checked here as well as by the deck. Metal4 this wide is subject to the
    wide-metal figure rather than the ordinary one, which is why both are
    compared.
    """
    gap = power_stripes.spacing(die[1])
    assert gap >= sky130.METAL4_SPACING, f"{gap:.3f} um between stripes"
    assert gap >= sky130.METAL4_WIDE_SPACING, f"{gap:.3f} um between wide stripes"


def test_the_stripes_sit_in_the_lane_the_blocks_were_opened_for(boxes):
    """One declaration, checked from the other end. `stripe_lanes` cuts the
    DAC's metal4 lanes for these exact positions; a stripe drawn anywhere
    else would be a stripe through a block's own metal, which is a short that
    reads clean.
    """
    left = min(x0 for x0, _, _, _ in boxes.values())
    right = max(x1 for _, _, x1, _ in boxes.values())
    assert left == stripe_lanes.STRIPE_X[0]
    assert right == stripe_lanes.STRIPE_X[-1] + stripe_lanes.STRIPE_WIDTH


def test_the_supply_is_the_lower_stripe_as_the_platforms_example_has_it(boxes):
    """A convention, not a rule -- and swapping it silently is how a tile
    gets ground on its supply pin. `POWER_STRIPES { VDPWR 1um  VGND 4um }`
    is the platform's own ordering.
    """
    assert boxes[tt.SUPPLY][0] < boxes[tt.GROUND][0]


def test_a_narrower_stripe_than_the_platform_allows_is_refused(monkeypatch, die):
    """The mutation for the width check above: the guard is in `geometry`,
    so a future edit to `STRIPE_WIDTH` fails the build rather than drawing a
    stripe the shuttle rejects.
    """
    monkeypatch.setattr(stripe_lanes, "STRIPE_WIDTH", tt.POWER_STRIPE_WIDTH_MIN - 0.1)
    with pytest.raises(ValueError, match="against the platform"):
        power_stripes.geometry(die[1])


# --- geometry, from the tile that was built --------------------------------


@pytest.fixture(scope="module")
def drawn():
    db = pytest.importorskip("klayout.db", reason="klayout is needed to read the tile")
    if not TILE.exists():
        pytest.skip(f"{TILE.relative_to(ROOT)} is not built; run `make tile-draft`")
    layout = db.Layout()
    layout.read(str(TILE))
    return db, layout, layout.top_cell()


def _region(db, layout, cell, gds):
    return db.Region(cell.begin_shapes_rec(layout.layer(*gds)))


def test_the_written_tile_carries_a_labelled_stripe_for_each_supply(drawn, boxes):
    """The file is what is submitted, so the file is what is read. A
    generator that prints a stripe and writes a tile without one is not a
    hypothetical: it is what the glue's antenna islands did, and a ledger
    test is what caught it.
    """
    db, layout, cell = drawn
    dbu = layout.dbu
    found: dict[str, list] = {}
    it = cell.begin_shapes_rec(layout.layer(*sky130.METAL4_LABEL_GDS))
    while not it.at_end():
        if it.shape().is_text():
            text = it.shape().text.transformed(it.trans())
            found.setdefault(text.string, []).append((text.x * dbu, text.y * dbu))
        it.next()
    for net, (x0, y0, x1, y1) in boxes.items():
        assert net in found, f"no metal4 label reads {net}"
        on_it = [(x, y) for x, y in found[net] if x0 <= x <= x1 and y0 <= y <= y1]
        assert len(on_it) == 1, f"{net}'s own stripe carries {len(on_it)} label(s)"

    # `VGND` is not ours alone, and finding that out is what this test is
    # for. The hardened macro labels its own metal4 strap `VGND` at
    # (26.060, 193.260) -- the same name on a conductor that does not touch
    # this stripe, which an extraction reads as one net in two pieces, i.e.
    # an open. Its supply strap is labelled `VPWR`, the standard cells' rail
    # name, against the `VDPWR` the platform bonds. So the tile presently
    # holds three separate supply things and no two of them agree.
    #
    # Asserted rather than described, because the day the two are joined
    # this count changes and the connectivity gate should be what says so.
    assert len(found.get(tt.GROUND, ())) == 2, (
        "the macro used to label a second metal4 VGND; if that has changed, "
        "the connectivity gate's expectations change with it"
    )
    assert "VPWR" in found, "the macro's own supply strap label has moved"


def test_the_pin_is_the_whole_stripe_and_not_a_square_on_it(drawn, boxes):
    """The specification allows the drawn metal to be any shape and holds the
    *pin* to the stripe rules, so a pin that is a small square complies with
    none of them. Magic's own `port make` takes the box it has just painted,
    which is the whole stripe; this asserts the GDS says the same.
    """
    db, layout, cell = drawn
    dbu = layout.dbu
    pins = _region(db, layout, cell, sky130.METAL4_PIN_GDS)
    assert not pins.is_empty(), "the tile declares no metal4 pin at all"
    for net, (x0, y0, x1, y1) in boxes.items():
        want = db.Region(db.Box(int(x0 / dbu), int(y0 / dbu), int(x1 / dbu), int(y1 / dbu)))
        assert (want - pins).is_empty(), f"{net}'s pin does not cover its stripe"


def test_no_other_metal4_touches_a_stripe(drawn, boxes):
    """The check a DRC deck cannot make. Two nets' metal4 overlapping is one
    legal polygon, so the question has to be asked of the MERGED metal: the
    polygon a stripe belongs to must be that stripe and nothing more.

    The first version of this asked whether `(met4 & window) - window` was
    empty, which is empty for every input there is -- arithmetic on its own
    argument, the shape CLAUDE.md lists fourteen times. It passed a tile with
    a metal4 bar laid across both supplies. The mutation that found it is
    `build/pwr/mutate.py` and it is the reason this test is written against
    `interacting` instead: that returns the whole merged polygon, so a bar
    joined to a stripe comes back as part of it and the area disagrees.
    """
    db, layout, cell = drawn
    dbu = layout.dbu
    met4 = _region(db, layout, cell, sky130.METAL4_GDS).merged()
    for net, (x0, y0, x1, y1) in boxes.items():
        window = db.Region(db.Box(int(x0 / dbu), int(y0 / dbu), int(x1 / dbu), int(y1 / dbu)))
        whole = met4.interacting(window)
        assert not whole.is_empty(), f"{net}'s stripe is not in the tile's metal4"
        grown = (whole - window).area() * dbu * dbu
        assert grown < 1e-6, (
            f"metal4 joined to {net}'s stripe runs {grown:.3f} um2 outside it -- "
            "a supply merged with something else reads clean on every deck"
        )
        missing = (window - whole).area() * dbu * dbu
        assert missing < 1e-6, f"{net}'s stripe is {missing:.3f} um2 short of solid"


# --- the three vocabularies ------------------------------------------------


def test_the_platform_rail_table_agrees_with_the_platform():
    """`interface.PLATFORM_RAIL` is read by `layout/` and the macro side is
    read by `sim/`, and neither may import the other, so the table sits in
    `reference` where both can see it. This is the check that the half
    `tinytapeout` owns has not drifted from the half written out there.
    """
    import interface

    assert interface.PLATFORM_RAIL["vdd"] == tt.SUPPLY
    assert interface.PLATFORM_RAIL["vss"] == tt.GROUND
    assert set(interface.PLATFORM_RAIL) == set(interface.MACRO_RAIL)


def test_the_two_rails_do_not_collapse_onto_one_name():
    """The failure this table exists to prevent: ground and supply landing on
    one net. `VGND` is BOTH the platform's ground and the macro's, and
    `VPWR`/`VDPWR` differ by one letter -- so the easy mistake is a mapping
    that sends both analog nets to the same rail.
    """
    import interface

    for table in (interface.PLATFORM_RAIL, interface.MACRO_RAIL):
        assert len(set(table.values())) == len(table), f"{table} names one rail twice"


def test_the_stripes_and_the_rail_table_name_the_same_supplies(boxes):
    """`NETS` comes from `tinytapeout` and `ANALOG` from `interface`, so they
    can disagree -- and a disagreement is a stripe with no net or a net with
    no stripe, either of which drops a supply in silence. `geometry` raises
    on it; this asserts the two as built.
    """
    assert set(power_stripes.ANALOG) == set(boxes)
    assert set(power_stripes.ANALOG.values()) == {"vdd", "vss"}
