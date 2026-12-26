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
}

PLACE = {
    "cap_array": (0.0, 0.0),
    "input_switches": (199.385, 0.0),
    "phase_gen": (199.550, 63.155),
    "strongarm": (302.880, 63.155),
    "dac_switches": (0.0, 94.020),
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
