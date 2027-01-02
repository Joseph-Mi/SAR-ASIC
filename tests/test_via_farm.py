"""The supply taps carry their current, which is a count and not a width.

A via's area is fixed by the process, so current between two metal layers is
decided by how many cuts there are -- and a cut is both an electromigration
limit (0.48 mA) and a resistance (8 ohm). The single via3 these stripes used
to land on was 41.7x over the first and 1.60x over this project's whole
`V_PDN_DROP` budget on the second.

Geometry tests read the built tile and skip without it, so `import klayout.db`
stays out of module scope -- at module scope a missing package turns a skip
into a collection error and takes the file with it.
"""

from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "layout")]

import pdn  # noqa: E402
import power_stripes  # noqa: E402
import sky130  # noqa: E402
import stripe_lanes  # noqa: E402
import template  # noqa: E402
import tinytapeout as tt  # noqa: E402

DRAFT = ROOT / "build" / "tile" / "sar_tile_draft.gds"
ROUTED = ROOT / "build" / "tile" / "sar_tile_routed.gds"


@pytest.fixture(scope="module")
def feet():
    return power_stripes.foot(template.die_area()[1])


# --- the sizing ------------------------------------------------------------


def test_the_farm_is_as_wide_as_the_stripe_allows():
    """Width is free of crowding and length is not (`pdn.via_ladder_length`),
    so a farm takes every cut its stripe can cover before it grows a row."""
    cols = power_stripes.foot_columns()
    pitch = sky130.VIA3_SIDE + sky130.VIA3_SPACING
    span = sky130.VIA3_SIDE * cols + sky130.VIA3_SPACING * (cols - 1)
    room = stripe_lanes.STRIPE_WIDTH - 2 * sky130.VIA3_METAL4_ENCLOSURE
    assert span <= room + 1e-9, "the cuts do not fit inside the metal4 enclosure"
    assert span + pitch > room, f"another cut fits across the stripe: {span} of {room}"
    assert cols == power_stripes.FOOT_COLS


def test_the_farm_is_measured_against_the_width_it_is_drawn_at():
    """`tt.POWER_STRIPE_WIDTH_DRAWN` is the platform init script's 2.0 um and
    these stripes are drawn at 2.940 by electromigration. Reading the first
    gives 5 cuts across where 7 fit -- and a narrower farm does not fail, it
    needs 105 cuts instead of 56, because crowding grows as it lengthens. A
    figure correct for the layer it came from and wrong for the one it was
    read into, which is this project's most repeated mistake.
    """
    assert stripe_lanes.STRIPE_WIDTH > tt.POWER_STRIPE_WIDTH_DRAWN
    narrow = int(
        (tt.POWER_STRIPE_WIDTH_DRAWN - 2 * sky130.VIA3_METAL4_ENCLOSURE + sky130.VIA3_SPACING)
        // (sky130.VIA3_SIDE + sky130.VIA3_SPACING)
    )
    assert narrow < power_stripes.foot_columns(), "the two widths give the same answer"


def test_the_worst_cut_is_inside_its_limit(feet):
    """The whole point, stated as the quantity the process constrains: not the
    average cut, the worst one. `vias_for_current`'s 42 fails this by 11%."""
    limit = sky130.via_current_limit("via3")
    for net, spec in feet.items():
        cuts = len(spec["cuts"])
        worst = tt.I_PDN_DROP * 1e3 * spec["crowding"] / cuts
        assert worst <= limit, f"{net}: worst cut {worst:.4f} mA of {limit}"
        assert cuts > pdn.vias_for_current(tt.I_PDN_DROP, limit), (
            f"{net} has {cuts} cuts, which is not more than the uniform count -- "
            "either crowding stopped being modelled or the stripe got wider"
        )


def test_the_tap_is_inside_the_ir_budget(feet):
    """A cut has resistance as well as a current limit, and one cut alone
    breaks this budget outright at 160 mV. Checked because nothing had read a
    via's resistance until the farm needed it."""
    each = sky130.via_resistance("via3")
    assert each * tt.I_PDN_DROP > tt.V_PDN_DROP, (
        "a single cut no longer breaks the budget, so this test has stopped "
        "being a comparison against the thing the farm replaced"
    )
    for net, spec in feet.items():
        drop = each / len(spec["cuts"]) * tt.I_PDN_DROP
        assert drop < tt.V_PDN_DROP / 10, f"{net}: {drop * 1e3:.3f} mV"


def test_the_declared_rows_are_what_the_model_asks_for():
    """`FOOT_ROWS` is a constant and the model is the authority, so they are
    compared rather than one being written from the other once."""
    rows, _crowd = power_stripes.foot_rows()
    assert rows == power_stripes.FOOT_ROWS


def test_the_farm_sits_where_a_via3_may_land(feet):
    """`landing` bars a via3 from the part of the stripe that crosses the
    hardened macro, whose internals this project does not own. The farm is a
    via3 and the constraint applies to it."""
    width, strip_top = template.analog_strip()
    windows = power_stripes.landing(template.die_area()[1], strip_top)
    for supply, spec in feet.items():
        lo, hi = windows[power_stripes.ANALOG[supply]][1::2]
        _x0, y0, _x1, y1 = spec["pad"]
        assert lo <= y0 and y1 <= hi, f"{supply}'s farm at y {y0}..{y1} is outside {lo}..{hi}"


# --- the drawn geometry ----------------------------------------------------


def _region(db, layout, cell, gds):
    idx = layout.find_layer(*gds)
    region = db.Region()
    if idx is not None:
        region.insert(cell.begin_shapes_rec(idx))
    return region.merged()


def _open(path):
    db = pytest.importorskip("klayout.db")
    if not path.exists():
        pytest.skip(f"{path} is not built")
    layout = db.Layout()
    layout.read(str(path))
    cell = next(c for c in layout.top_cells() if c.name.startswith("sar_tile"))
    return db, layout, cell


def _box(db, dbu, rect):
    x0, y0, x1, y1 = rect
    return db.Region(db.Box(int(x0 / dbu), int(y0 / dbu), int(x1 / dbu), int(y1 / dbu)))


@pytest.mark.parametrize("path", [DRAFT, ROUTED])
def test_every_planned_cut_is_drawn(path, feet):
    """Counted out of the layout, not out of the plan that made it."""
    db, layout, cell = _open(path)
    via3 = _region(db, layout, cell, sky130.VIA3_GDS)
    for net, spec in feet.items():
        pad = _box(db, layout.dbu, spec["pad"])
        area = (via3 & pad).area() * layout.dbu * layout.dbu
        assert area == pytest.approx(len(spec["cuts"]) * sky130.VIA3_SIDE**2, rel=1e-6), (
            f"{net}: {area:.4f} um2 of cut against {len(spec['cuts'])} planned in {path.name}"
        )


def test_the_farm_is_the_only_path_between_the_stripe_and_metal3(feet):
    """The test this file exists for, and the one a drawn farm can still fail.

    Drawing 56 cuts proves nothing if the route brought the current down
    through a single cut of its own somewhere else on the stripe: the farm
    would then be a decoration on a net that still melts. So no via3 may sit
    under a stripe outside its farm, which is also what makes the landing
    layer metal3 rather than metal4.
    """
    db, layout, cell = _open(ROUTED)
    via3 = _region(db, layout, cell, sky130.VIA3_GDS)
    stripes = power_stripes.geometry(template.die_area()[1])
    for net, spec in feet.items():
        stripe = _box(db, layout.dbu, stripes[net])
        stray = (via3 & stripe) - _box(db, layout.dbu, spec["pad"])
        assert stray.area() == 0, (
            f"{net} has {stray.area() * layout.dbu * layout.dbu:.4f} um2 of via3 "
            f"under its stripe outside the farm, in {stray.count()} piece(s): "
            "the current has a second path and it is one cut wide"
        )


def test_the_route_reaches_the_pad(feet):
    """And the other half of it: a farm joined to nothing carries nothing.

    `interacting` returns whole merged polygons, so what this measures is the
    metal3 polygon the pad belongs to being bigger than the pad.
    """
    db, layout, cell = _open(ROUTED)
    met3 = _region(db, layout, cell, sky130.METAL3_GDS)
    dbu = layout.dbu
    for net, spec in feet.items():
        pad = _box(db, dbu, spec["pad"])
        beyond = (met3.interacting(pad).area() - pad.area()) * dbu * dbu
        assert beyond > 0, (
            f"{net}'s pad is a stub: no metal3 joins it, so the farm is drawn and carries nothing"
        )
