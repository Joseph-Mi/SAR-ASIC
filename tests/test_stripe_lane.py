"""The lane the platform's supply stripes cross the analog strip in.

Tiny Tapeout paints the supplies itself and **this project chooses where**:
`magic_init_project.tcl`'s `POWER_STRIPES` is a list of net name and x
position, the width is a separate `POWER_STRIPE_WIDTH`, and the comment
invites more stripes per net. So a lane is ours to pick and ours to keep
open.

Keeping it open is the part that needs a gate. A stripe painted over
existing met4 does not fail DRC -- the two merge into one legal polygon,
which is a short between a supply and whatever that metal carried, and every
deck calls it clean. That is how the comparator once read 11 nets against 14
on five clean decks. So nothing in `make verify-array`, `make drc-array` or
any other deck-based gate can notice a routing change closing this lane, and
the same is true of every block.

The lane was found by measuring each block's met4 rather than its bounding
box, which matters: the array's met4 stops at x 189.97 though the block runs
to 199.170, because that met4 is a comb -- a spine plus one bar per row,
about 12% of its own bounding box -- and not the plane it reads as. The
shared window is what is left when every block's occupancy is removed.

What this file does **not** check is that a stripe in the lane costs the
array nothing. That is a linearity claim and it was measured by extraction:
two stripes in the lane leave DNL -0.101, INL 0.178 and no folded code,
identical to the control, against 3.62 fF of coupling when the plate is
slotted instead. `tests/test_array_linearity.py` is where a claim of that
kind belongs.
"""

import pathlib

import pytest

import sky130
import stripe_lanes
import tinytapeout as tt


#: Imported where it is used, not here. Two of these tests are arithmetic on
#: declared widths and need no geometry at all -- and with the import at
#: module scope they skipped wherever klayout is absent, which is **every CI
#: job**: the `digital` job is the only one that runs `tests/` and it has no
#: klayout, while the `analog` job has klayout and never reaches `tests/`. So
#: this file's gates ran nowhere, which is this project's own rule that a skip
#: no other job covers is not a skip but a test that does not exist.
#:
#: Adding klayout to `requirements.txt` would not have fixed it, which is why
#: that is not what happened: the geometry tests also need `build/layout/`,
#: and CI builds no block GDS, so they would skip anyway and the dependency
#: would buy an install and no coverage.
def _db():
    return pytest.importorskip("klayout.db")


def _pdn_width():
    """The electromigration width, or a skip where the process is absent.

    `sky130.conductor` reads the technology LEF, so this test is **not**
    arithmetic on declared constants however much it looks like it: it needs
    the PDK. Guarding only `pdn` let it run on a bare runner and fail there,
    which is the defect the split above exists to prevent, committed in the
    same change that prevented it. Two tests were sorted into "arithmetic" and
    "geometry" and this one is neither -- it is arithmetic on a measured
    process figure, and the thing it reaches for is the thing that is missing.
    """
    pdn = pytest.importorskip("pdn")
    try:
        met4 = sky130.conductor("met4", "max")
    except FileNotFoundError as exc:
        pytest.skip(f"the technology LEF is needed for the current limit: {exc}")
    return pdn.width_for_current(tt.I_PDN_DROP, met4.dc)


ROOT = pathlib.Path(__file__).resolve().parent.parent
BUILD = ROOT / "build" / "layout"

#: Where the stripes go, read from the module that opens the lane for them so
#: there is one declaration rather than two that can drift apart. The checked
#: window is the stripes' own span: the first stripe's left edge to the last
#: one's right edge, which is what a stripe would short to.
#:
#: Not the widest window available. Each block's met4 leaves x 190.27 .. 198.72
#: free, 8.4 um, and the stripes sit inside that with room over -- so the gate
#: holds what the design needs rather than everything it was once offered, and
#: moving a stripe moves the gate with it.
LANE = (
    stripe_lanes.STRIPE_X[0],
    stripe_lanes.STRIPE_X[-1] + stripe_lanes.STRIPE_WIDTH,
)

#: Where each block sits, mirroring `scripts/tile-draft.py`. Stated here
#: rather than imported because a test that reads the value it is checking
#: cannot fail -- the placement moving is exactly what should break this.
#: The make target that builds each block, for the skip message. Spelled out
#: because deriving it from the block name gets four of the six wrong --
#: `cap_array` is built by `array-layout`, `strongarm` by
#: `comparator-layout`, and the two switch blocks are singular in the target
#: and plural in the cell. A skip that names a target which does not exist
#: sends a reader to a failing command.
TARGET = {
    "cap_array": "array-layout",
    "input_switches": "input-switch-layout",
    "phase_gen": "phase-gen-layout",
    "strongarm": "comparator-layout",
    "dac_switches": "dac-switch-layout",
    "top_switch": "top-switch-layout",
    "glue": "glue-layout",
}

#: Keyed by GDS STEM, because that is what `build/layout/` is named by and
#: it is not always the ledger's key for the block -- `comparator` is drawn
#: as `strongarm.gds`. Checked against the ledger by the test below.
#:
#: Every one of these was wrong, and two blocks were missing outright. The
#: copy said `phase_gen` at (199.550, 63.155) against the ledger's (199.845,
#: 64.315), and `strongarm` at (302.880, 63.155) against (281.945, 94.020)
#: -- some 37 um away -- while `top_switch` and `glue` were not listed at
#: all, so the lane was never checked against them. The verdict was right
#: anyway: measured at the live placement, no block has met4 in the lane.
#: Right for a tile that does not exist is the failure mode here, not a
#: near miss.
PLACE = {
    "cap_array": (0.0, 1.0),
    "input_switches": (199.385, 0.0),
    "phase_gen": (199.845, 64.315),
    "dac_switches": (0.0, 95.020),
    "strongarm": (281.945, 94.020),
    "top_switch": (308.095, 94.020),
    "glue": (281.945, 134.070),
}


def met4_of(name):
    """The block's met4, shifted to where the tile places it."""
    path = BUILD / f"{name}.gds"
    if not path.exists():
        pytest.skip(f"{path.name} is not built; run `make {TARGET[name]}`")
    klayout_db = _db()
    layout = klayout_db.Layout()
    layout.read(str(path))
    dbu = layout.dbu
    region = klayout_db.Region(layout.top_cell().begin_shapes_rec(layout.layer(*sky130.METAL4_GDS)))
    x, y = PLACE[name]
    box = layout.top_cell().dbbox()
    shift = klayout_db.Trans(int((x - box.left) / dbu), int((y - box.bottom) / dbu))
    return region.transformed(shift), dbu


def window(x0, x1, dbu):
    """A region spanning the stripe's full vertical run between two x."""
    klayout_db = _db()
    return klayout_db.Region(
        klayout_db.Box(
            int(x0 / dbu),
            int(tt.POWER_STRIPE_INSET_DRAWN / dbu),
            int(x1 / dbu),
            int((225.76 - tt.POWER_STRIPE_INSET_DRAWN) / dbu),
        )
    )


def test_the_lane_holds_both_supply_stripes_at_the_width_the_platform_draws():
    """Arithmetic, so it runs wherever the tests do.

    Two stripes plus the spacing between them, at the width the script
    actually sets rather than at the specification's floor -- the floor is
    what a lane may legally be, and the drawn width is what gets painted.
    """
    need = 2 * tt.POWER_STRIPE_WIDTH_DRAWN + sky130.METAL4_SPACING
    have = LANE[1] - LANE[0]
    assert have >= need, f"lane is {have:.2f} um, two stripes want {need:.2f}"


def test_the_lane_is_wide_enough_for_this_projects_own_current_budget():
    """The platform's width is a floor, not this project's requirement.

    `model/pdn.py` sizes a stripe for 20 mA on met4 and gets 2.94 um, which
    is wider than the 2.0 the script draws. Electromigration is the binding
    law and no DRC deck states it, so the lane is sized for it here.
    """
    width = _pdn_width()
    need = 2 * width + sky130.METAL4_SPACING
    have = LANE[1] - LANE[0]
    assert width > tt.POWER_STRIPE_WIDTH_DRAWN, "the platform's width would already do"
    assert have >= need, f"lane is {have:.2f} um, electromigration wants {need:.2f}"


#: Which blocks route on met4 at all. Pinned because the lane check is
#: **vacuous** for a block with none: an empty intersection is what "clear"
#: and "no metal on this layer" both look like, and this file would report a
#: lane held open by a block that had stopped using the layer. Caught here by
#: it happening -- the DAC block was read mid-regeneration with every met4
#: shape gone, and the lane test passed.
ROUTES_ON_MET4 = {
    "cap_array",
    "input_switches",
    "phase_gen",
    "strongarm",
    "dac_switches",
}


@pytest.mark.parametrize("name", sorted(PLACE))
def test_no_blocks_met4_reaches_into_the_lane(name):
    """What a deck cannot see: metal that would merge with the stripe."""
    region, dbu = met4_of(name)
    assert (name in ROUTES_ON_MET4) == (not region.is_empty()), (
        f"{name} has {'no' if region.is_empty() else 'some'} met4, against what "
        f"ROUTES_ON_MET4 records. If that is a deliberate routing change, add or "
        f"remove it there -- the lane check below cannot fail for a block with "
        f"no metal on the layer, so a silent pass here would mean nothing."
    )
    hit = region & window(LANE[0], LANE[1], dbu)
    assert hit.is_empty(), (
        f"{name} puts {hit.count()} met4 shapes in the lane; a stripe there "
        f"would merge with them into one polygon and no DRC deck would say so"
    )


def test_the_placement_this_file_checks_against_is_the_ledgers():
    """The literal above is deliberate; going stale was not.

    `PLACE` is written out rather than imported because a test that reads
    the value it is checking cannot fail, and the placement moving is
    exactly what should break this file. That reasoning is sound and it
    left no way to notice the copy drifting, which it had: this file still
    carried `phase_gen` at x 199.550, `strongarm` at 302.880 and
    `dac_switches` at y 94.020, from before the strip was re-placed, and
    the live ledger says 199.385, 302.760 and 93.855.

    Nothing failed, because the gate above asks whether a block's met4
    reaches into x 191.000..197.940 and none of those blocks is within
    0.165 um of deciding that. So the lane verdict was right and it was
    taken against a tile that does not exist -- which is this project's
    own recurring shape, a figure correct for the thing it came from and
    read into something else.

    So the copy stays and this holds it to the ledger. The principle is
    kept: move a block and this test fails, which is the prompt to update
    the literal deliberately rather than the gate silently following the
    design it is supposed to be grading.
    """
    import floorplan

    # Through `gds_stem`, because this file keys by the name on disk and the
    # ledger keys by the block. Comparing the two directly reports
    # `strongarm` as absent from a ledger that places it under `comparator`.
    ledger = {
        floorplan.gds_stem(block): floorplan.PLACEMENT[block.name][:2]
        for block in floorplan.drawn()
    }
    missing = sorted(set(ledger) - set(PLACE))
    assert not missing, (
        f"the ledger draws {missing}, which this file does not check against "
        f"the lane at all -- a block with no entry is a block no stripe is "
        f"protected from"
    )
    drift = {
        name: (here, ledger.get(name)) for name, here in PLACE.items() if ledger.get(name) != here
    }
    assert not drift, (
        "this file's PLACE no longer matches `floorplan.PLACEMENT`: "
        + "; ".join(f"{n} here {h} ledger {w}" for n, (h, w) in sorted(drift.items()))
        + ". Update the literal on purpose -- do not import it."
    )


#: The routes are a seventh occupant of the lane and were not checked.
#:
#: `test_no_blocks_met4_reaches_into_the_lane` parametrises over `PLACE`,
#: which mirrors `scripts/tile-draft.py` and holds the six DRAWN BLOCKS.
#: `inter_block_routes` is not in it and cannot be -- it has no
#: `build/layout/` GDS and no placement, being drawn at the tile's own
#: origin -- so the one occupant that a routing change actually moves was
#: the one occupant nothing watched. The lane is clear of route met4 today,
#: measured; it was clear and ungated, which is a different thing.
TILE = ROOT / "build" / "tile" / "sar_tile_routed.gds"
ROUTE_CELL = "inter_block_routes"


def _route_met4():
    if not TILE.exists():
        pytest.skip(f"{TILE.name} is not built; run `make route-two-layer`")
    klayout_db = _db()
    layout = klayout_db.Layout()
    layout.read(str(TILE))
    cell = layout.cell(ROUTE_CELL)
    if cell is None:
        pytest.fail(f"{TILE.name} has no {ROUTE_CELL} cell to check")
    region = klayout_db.Region(cell.begin_shapes_rec(layout.layer(*sky130.METAL4_GDS)))
    return region.merged(), layout.dbu


def test_the_routes_keep_out_of_the_lane():
    """The occupant a routing change moves, which is the point of a gate."""
    region, dbu = _route_met4()
    assert not region.is_empty(), (
        "the route cell has no met4 at all, so this check is vacuous -- the "
        "same trap ROUTES_ON_MET4 exists for one level up"
    )
    hit = region & window(LANE[0], LANE[1], dbu)

    # **The route puts no metal4 in the lane at all now, and the exemption
    # this used to need is gone.** It used to carry one: a supply landing on
    # its own stripe is inside the lane by construction, so the ban had to be
    # on metal4 in the lane that is NOT inside a stripe, and two via3 pads of
    # 0.490 um sat there, one per supply.
    #
    # That exemption had a soft spot this test recorded and could not close:
    # geometry cannot tell a pad carrying `vdd` inside the VDPWR stripe from
    # one carrying `vdd` inside the VGND stripe, and the second is a dead
    # chip. It deferred to the tile's LVS for which was which.
    #
    # The via farm closed it by removing the case. A supply lands on the
    # farm's metal3 pad instead of the stripe's metal4, so the lane holds the
    # two stripes and nothing else -- measured, 1268.6688 um2 of metal4 in
    # the lane and 1268.6688 of it the stripes. The assertion is therefore an
    # equality now rather than a subtraction, which is a strictly stronger
    # statement and needs no second gate to interpret it.
    import power_stripes
    import template

    _die_w, die_h = template.die_area()
    inside = _db().Region()
    for x0, y0, x1, y1 in power_stripes.geometry(die_h).values():
        inside.insert(_db().Box(int(x0 / dbu), int(y0 / dbu), int(x1 / dbu), int(y1 / dbu)))
    stray = hit - inside.merged()
    assert stray.is_empty(), (
        f"the routes put {stray.count()} met4 shape(s) in the supply lane and "
        f"outside every stripe, at "
        f"{[str(s.bbox().to_dtype(dbu)) for s in stray.each()][:4]}; a stripe "
        f"there would merge with them into one polygon and no deck would say so"
    )
    landed = hit & inside.merged()
    assert landed.is_empty(), (
        f"{landed.area() * dbu * dbu:.4f} um2 of route metal4 lies inside a "
        "stripe. That is no longer how a supply lands -- it lands on its via "
        "farm's metal3 pad -- so this is a route on a supply's metal4, and "
        "whether it is the RIGHT supply is a question geometry cannot answer"
    )


def test_the_route_lane_check_can_see_an_obstruction():
    """The control for the test above, and it is not optional.

    An empty intersection is what "the routes are clear" and "the probe is
    looking at nothing" both return, and this file already records being
    fooled that way once when a block was read mid-regeneration. Slide the
    window onto x where the routes certainly have met4 and the same check
    must fire.
    """
    region, dbu = _route_met4()
    span = LANE[1] - LANE[0]
    found = [
        x0
        for x0 in range(0, 330, 2)
        if not (region & window(float(x0), float(x0) + span, dbu)).is_empty()
    ]
    assert found, "the probe found route met4 nowhere across the whole strip"


def test_the_check_can_see_an_obstruction():
    """The control, because an empty intersection is also what a broken
    instrument returns.

    Slide the window onto metal the array certainly has -- its met4 runs from
    x 0.82 -- and the same check must fire. Without this the three tests
    above pass identically whether they are measuring met4 or nothing at all.
    """
    region, dbu = met4_of("cap_array")
    hit = region & window(0.0, LANE[1] - LANE[0], dbu)
    assert not hit.is_empty(), "the lane check found no met4 where the array has some"
