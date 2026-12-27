"""The connectivity grader has to be able to report a break.

`scripts/route-connected.py` is the only instrument that says whether a net
crossing between blocks is whole, and two versions of it were wrong in ways
that inflated the answer: it unioned every layer into one flat region, so a
crossing counted as a connection, and it carried a placement copy that was
stale for three of six blocks. Both produced numbers that read as
measurements for hours.

So the grader is held to synthetic layouts whose answer is known by
construction. Each case is a few shapes, costs milliseconds, and fails if the
grader ever stops being able to say "broken".

The cases that matter are the ones the old grader got wrong: a crossing with
no cut must read BROKEN, and the same geometry with a cut must read WHOLE.
A grader that passes only the first is a grader that sees nothing.
"""

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]
sys.path.insert(0, str(ROOT / "scripts"))

db = pytest.importorskip("klayout.db")

sky130 = pytest.importorskip("sky130")

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "route_connected", ROOT / "scripts/route-connected.py"
)
route_connected = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(route_connected)


def build(tmp_path, cut):
    """A met3 bar and a met4 bar crossing at the origin, cut or not.

    With no cut these are two conductors that merely overlap in plan view.
    That is the exact geometry the flat-union grader called connected.
    """
    layout = db.Layout()
    layout.dbu = 0.001
    top = layout.create_cell("probe")

    def put(spec, box):
        top.shapes(layout.layer(*spec)).insert(box.to_itype(layout.dbu))

    put(sky130.METAL3_GDS, db.DBox(-10.0, -0.15, 10.0, 0.15))
    put(sky130.METAL4_GDS, db.DBox(-0.15, -10.0, 0.15, 10.0))
    if cut:
        h = sky130.VIA3_SIDE / 2
        put(sky130.VIA3_GDS, db.DBox(-h, -h, h, h))
    path = tmp_path / f"cross_{'cut' if cut else 'bare'}.gds"
    layout.write(str(path))
    return path


def holder(path, x, y):
    """Which conductor, if any, contains the point."""
    _layout, joined = route_connected.conductors(path)
    probe = db.Region(
        db.Box(
            db.Point(int(x / 0.001) - 5, int(y / 0.001) - 5),
            db.Point(int(x / 0.001) + 5, int(y / 0.001) + 5),
        )
    )
    for i, c in enumerate(joined):
        if not c.interacting(probe).is_empty():
            return i
    return None


def test_a_crossing_without_a_cut_is_two_conductors(tmp_path):
    """The defect that inflated 7 of 16 to 13 of 16."""
    path = build(tmp_path, cut=False)
    end_of_met3 = holder(path, -9.0, 0.0)
    end_of_met4 = holder(path, 0.0, -9.0)
    assert end_of_met3 is not None and end_of_met4 is not None, "neither bar was found at all"
    assert end_of_met3 != end_of_met4, (
        "a met3 bar and a met4 bar that merely cross, with no via between "
        "them, were reported as ONE conductor -- which is the flat-union "
        "defect this grader was rewritten to remove"
    )


def test_the_same_crossing_with_a_cut_is_one_conductor(tmp_path):
    """The control. Without it the test above passes on a grader that sees
    nothing at all, which is the failure mode it exists to catch."""
    path = build(tmp_path, cut=True)
    end_of_met3 = holder(path, -9.0, 0.0)
    end_of_met4 = holder(path, 0.0, -9.0)
    assert end_of_met3 is not None and end_of_met4 is not None, "neither bar was found"
    assert end_of_met3 == end_of_met4, (
        "a via3 overlapping both a met3 bar and a met4 bar did not join them, "
        "so this grader cannot see a connection that exists and every broken "
        "net it reports is suspect"
    )


@pytest.mark.parametrize(
    "lower, upper, cut",
    [
        (sky130.METAL1_GDS, sky130.METAL2_GDS, sky130.VIA1_GDS),
        (sky130.METAL2_GDS, sky130.METAL3_GDS, sky130.VIA2_GDS),
        (sky130.METAL3_GDS, sky130.METAL4_GDS, sky130.VIA3_GDS),
    ],
)
def test_every_cut_the_router_can_draw_joins_its_own_two_metals(tmp_path, lower, upper, cut):
    """met1 and via1 were absent from this grader while the router ran on two
    layers. The router draws on them now, and a grader blind to a layer calls
    every net routed on it BROKEN -- a routing failure that is not one."""
    layout = db.Layout()
    layout.dbu = 0.001
    top = layout.create_cell("probe")

    def put(spec, box):
        top.shapes(layout.layer(*spec)).insert(box.to_itype(layout.dbu))

    put(lower, db.DBox(-10.0, -0.15, 10.0, 0.15))
    put(upper, db.DBox(-0.15, -10.0, 0.15, 10.0))
    h = sky130.VIA3_SIDE / 2
    put(cut, db.DBox(-h, -h, h, h))
    path = tmp_path / "stack.gds"
    layout.write(str(path))

    assert holder(path, -9.0, 0.0) == holder(path, 0.0, -9.0) != None, (  # noqa: E711
        f"{cut} did not join {lower} to {upper}, so the grader is blind to "
        "routes drawn on that pair"
    )


def test_a_via3_on_a_mim_plate_is_not_a_cut(tmp_path):
    """The capacitor's own top-plate contact is not a met3-to-met4 via.

    In the drawn array 1173 of 1322 via3 shapes land on `capm`. Counted as
    cuts they weld every plate into one conductor, so b0..b9, bd and `top`
    extract as a single net before anything is routed -- and this grader
    then calls a bit net whole because a route touched some *other* array
    net. The grader was doing exactly that while reporting whole-net counts.
    """
    layout = db.Layout()
    layout.dbu = 0.001
    top = layout.create_cell("probe")

    def put(spec, box):
        top.shapes(layout.layer(*spec)).insert(box.to_itype(layout.dbu))

    # two met3 islands, a plate under a via3 on each: a plate contact, not a cut
    put(sky130.METAL3_GDS, db.DBox(-10.0, -0.15, -2.0, 0.15))
    put(sky130.METAL3_GDS, db.DBox(2.0, -0.15, 10.0, 0.15))
    put(sky130.METAL4_GDS, db.DBox(-0.15, -10.0, 0.15, 10.0))
    h = sky130.VIA3_SIDE / 2
    put(sky130.MIM_GDS_PLATE, db.DBox(-1.0, -1.0, 1.0, 1.0))
    put(sky130.VIA3_GDS, db.DBox(-h, -h, h, h))
    path = tmp_path / "plate.gds"
    layout.write(str(path))

    assert holder(path, -9.0, 0.0) != holder(path, 0.0, -9.0), (
        "a via3 sitting on a MiM plate was counted as a met3-to-met4 cut, so "
        "the plate's own contact joined unrelated metal -- which in the real "
        "array merges all 1024 plates into one conductor"
    )
