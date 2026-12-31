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
import subprocess
import sys
import textwrap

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


def holder(path, x, y, layer="met3"):
    """Which conductor, if any, holds the point -- ON THE NAMED LAYER.

    The layer is not optional and used to be absent. A conductor is metal on
    four layers, and a point is a 2D thing: asked flat, "is this point in
    that conductor" answers yes wherever any of the four runs overhead, which
    is a shadow and not a connection.
    """
    _layout, joined = route_connected.conductors(path)
    li = route_connected.LAYER_INDEX[layer]
    probe = db.Region(
        db.Box(
            db.Point(int(x / 0.001) - 5, int(y / 0.001) - 5),
            db.Point(int(x / 0.001) + 5, int(y / 0.001) + 5),
        )
    )
    for i, by_layer in enumerate(joined):
        here = by_layer.get(li)
        if here is not None and not here.interacting(probe).is_empty():
            return i
    return None


def test_a_crossing_without_a_cut_is_two_conductors(tmp_path):
    """The defect that inflated 7 of 16 to 13 of 16."""
    path = build(tmp_path, cut=False)
    end_of_met3 = holder(path, -9.0, 0.0, "met3")
    end_of_met4 = holder(path, 0.0, -9.0, "met4")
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
    end_of_met3 = holder(path, -9.0, 0.0, "met3")
    end_of_met4 = holder(path, 0.0, -9.0, "met4")
    assert end_of_met3 is not None and end_of_met4 is not None, "neither bar was found"
    assert end_of_met3 == end_of_met4, (
        "a via3 overlapping both a met3 bar and a met4 bar did not join them, "
        "so this grader cannot see a connection that exists and every broken "
        "net it reports is suspect"
    )


@pytest.mark.parametrize(
    "lower, upper, cut, lo_name, hi_name",
    [
        (sky130.METAL1_GDS, sky130.METAL2_GDS, sky130.VIA1_GDS, "met1", "met2"),
        (sky130.METAL2_GDS, sky130.METAL3_GDS, sky130.VIA2_GDS, "met2", "met3"),
        (sky130.METAL3_GDS, sky130.METAL4_GDS, sky130.VIA3_GDS, "met3", "met4"),
    ],
)
def test_every_cut_the_router_can_draw_joins_its_own_two_metals(
    tmp_path, lower, upper, cut, lo_name, hi_name
):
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

    assert holder(path, -9.0, 0.0, lo_name) == holder(path, 0.0, -9.0, hi_name) != None, (  # noqa: E711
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

    assert holder(path, -9.0, 0.0, "met3") != holder(path, 0.0, -9.0, "met4"), (
        "a via3 sitting on a MiM plate was counted as a met3-to-met4 cut, so "
        "the plate's own contact joined unrelated metal -- which in the real "
        "array merges all 1024 plates into one conductor"
    )


def test_a_conductor_is_not_found_under_metal_that_merely_passes_overhead(tmp_path):
    """A shadow is not a connection, and this grader counted it as one.

    Two bars that cross with no cut between them are two conductors -- the
    test at the top of this file already says so. What it cannot see is the
    probe: a conductor used to be kept as ONE region holding all four metals,
    so asking "does this conductor hold the point" answered yes wherever any
    of its layers ran overhead.

    Measured on cap_array, whose own LVS is clean at 13 nets: twelve of its
    thirteen ports came back in the SAME conductor, because every branch's
    met3 trunk has vss metal beneath it. On the tile that read as five
    shorts the tile does not have, and -- the half that is easy to miss --
    as fourteen BROKEN nets that are whole, because a port found in the
    wrong conductor is a port not found in its own.
    """
    layout = db.Layout()
    layout.dbu = 0.001
    top = layout.create_cell("probe")

    def put(spec, box):
        top.shapes(layout.layer(*spec)).insert(box.to_itype(layout.dbu))

    # a met1 plane, and a met3 bar crossing above it with nothing between
    put(sky130.METAL1_GDS, db.DBox(-10.0, -10.0, 10.0, 10.0))
    put(sky130.METAL3_GDS, db.DBox(-20.0, -0.15, 20.0, 0.15))
    path = tmp_path / "shadow.gds"
    layout.write(str(path))

    # a point out beyond the plane, unambiguously on the met3 bar alone
    beyond = holder(path, -15.0, 0.0, "met3")
    # the same bar where it runs OVER the plane
    above = holder(path, 0.0, 0.0, "met3")
    plane = holder(path, 0.0, 0.0, "met1")

    assert beyond is not None and plane is not None, "a bar or the plane went missing"
    assert above == beyond, (
        "the met3 bar was reported as a different conductor where it crosses "
        "the plane than where it runs clear of it, so the grader is splitting "
        "one piece of metal in two"
    )
    assert plane != beyond, (
        "a met1 plane and a met3 bar with NO cut between them were reported "
        "as one conductor: the probe is reading a 2D shadow rather than the "
        "layer the port is actually on"
    )


def test_the_macro_is_in_the_placement_frame():
    """The fifteen nets this grader could not see, and did not say so.

    `floorplan.PLACEMENT` lists the blocks this project draws; the hardened
    digital macro is not one. With it absent from `PLACE`, every net with one
    end on it had fewer than two reachable ports and was `continue`d -- so
    the ten `dac_b` bits, both comparator outputs, `cmp_clk`, `sample` and
    `force_hi` left the DENOMINATOR. 32 of 47 graded, printed as "32 nets
    whole": the entire analog-to-digital interface, uncounted, behind a
    number that reads like a complete pass.
    """
    assert route_connected.crossing_nets.MACRO in route_connected.PLACE, (
        "the digital macro is not in this grader's placement frame, so every "
        "net crossing to it has one reachable end and is dropped rather than "
        "failed"
    )


def test_the_probe_box_cannot_reach_a_neighbouring_macro_pin():
    """A macro pin is a label, so its probe is a box -- a guess, and this is
    what makes it a safe one.

    Every other port carries extracted metal and is probed with that. The
    macro's pins come from labels (`macro_ports` says why), so there is
    nothing to probe but a box around the point, and a box wide enough to
    touch the next pin would report two nets in one conductor -- a short that
    is the instrument's.
    """
    template = pytest.importorskip("template")
    crossing_nets = route_connected.crossing_nets
    # `macro_gds` raises where no run is built; the `.exists()` this used to
    # guard with could never be false, because every path it returns was
    # globbed off the filesystem. So the skip was unreachable and the test
    # errored instead -- the same dead guard the scripts carried, one level up.
    gds = template.macro_gds_if_built(ROOT)
    if gds is None:
        pytest.skip("the hardened macro is not built here")
    pins = crossing_nets.macro_ports(gds)
    assert len(pins) > 1, "fewer than two macro pins: nothing to be close to"
    closest = min(
        max(abs(a.x - b.x), abs(a.y - b.y)) for i, a in enumerate(pins) for b in pins[i + 1 :]
    )
    assert closest > 2 * route_connected.PIN_PROBE, (
        f"two macro pins are {closest:.3f} um apart and the probe reaches "
        f"{route_connected.PIN_PROBE:.3f} um, so one pin's probe can touch "
        "another pin's metal and invent a short"
    )


@pytest.mark.parametrize("script", ["route-connected.py", "route-quality.py", "route-two-layer.py"])
def test_the_routing_scripts_import_where_no_macro_is_built(script, tmp_path):
    """The hardened macro is a build product under a gitignored directory, so
    a fresh clone and every CI runner have none.

    All three scripts resolved it at MODULE SCOPE with `template.macro_gds`,
    which raises when no run is there. That is not a failing test, it is a
    failing COLLECTION: the import runs before any test does, so CI reported
    `1 error` and ran none of this file -- the gates went from green to
    absent, which is the loudest version of a skip no other job covers.

    Run as a subprocess with `MACRO_RUNS` pointed at a glob that matches
    nothing, which is the condition exactly, rather than by deleting
    anything. A test that needs the macro gone is a test that cannot run
    beside one that needs it present.
    """
    source = textwrap.dedent(f"""
        import importlib.util, pathlib, sys
        root = pathlib.Path({str(ROOT)!r})
        sys.path[:0] = [str(root / p) for p in
                        ("tech", "reference", "model", "sim", "layout", "scripts")]
        import template
        template.MACRO_RUNS = "no/such/run/*/sar_top.klayout.gds"
        assert template.macro_gds_if_built(root) is None, "the glob still matches"
        spec = importlib.util.spec_from_file_location(
            "under_test", root / "scripts" / {script!r})
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        # Only where the module resolves the macro itself. `route-quality`
        # reaches it through the module it imports and has no `MACRO_GDS` of
        # its own, so asserting one here failed it for a reason that has
        # nothing to do with what is under test -- which is importability.
        found = getattr(module, "MACRO_GDS", None)
        assert found is None, f"the module found a macro that is not there: {{found}}"
        print("imported")
    """)
    probe = tmp_path / "probe.py"
    probe.write_text(source)
    done = subprocess.run([sys.executable, str(probe)], capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, (
        f"{script} does not import where the macro is absent, which takes the "
        f"whole test session with it at collection:\n{done.stderr[-2000:]}"
    )


def test_an_absent_macro_is_refused_rather_than_quietly_narrowing_the_grade():
    """The control for the test above, and the more important half.

    Importing is necessary and not sufficient: a module that imports and then
    skips the macro would grade 32 of 47 nets and print `32 nets whole`,
    which is the exact defect that put the macro in the placement frame in
    the first place. So the guards must leave those nets UNGRADED, and
    ungraded must fail.

    Asserted against the source rather than by running the grader, because
    running it needs a built tile; what is checked here is that the verdict
    reads `ungraded` at all, so deleting that branch breaks this.
    """
    text = (ROOT / "scripts/route-connected.py").read_text()
    assert "routed-ungraded" in text, "nothing fails on an ungraded net"
    assert "MACRO_GDS is not None" in text, (
        "the macro guard is not the reachable form, so an absent macro raises "
        "at import instead of being graded as absent"
    )
