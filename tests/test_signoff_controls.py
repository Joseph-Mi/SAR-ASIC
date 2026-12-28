"""The antenna and ERC gates are only as good as the layouts that must fail.

Both checks report a clean block by printing nothing, and both print nothing
for a tcl error, a missing cell and a GDS Magic could not open. So each has a
control -- a layout built to violate -- and the gate fails if its control
comes back clean. That makes the control load-bearing, and a load-bearing
artifact wants a test for the same reason a measurement does.

Two ways a control stops being one, and both have happened here. It can be
**edited into something benign** -- the antenna slab shrunk, the ERC squares
moved until they touch -- which leaves every gate green and checking nothing.
And it can be **absent**: the antenna control lived under `build/` for a day,
so `make antenna` passed on any tree but the one it was drawn in, and because
a missing GDS exits exactly the way a violating one does, the gate read that
as the control working.

What is checked here is each control's defining property, not its drawing. The
antenna control is one gate under a conductor orders of magnitude too large
for it; the ERC control is one name on two nodes, beside the same name on one,
so a check that counts shapes rather than nodes fails the pair.
"""

import pathlib
import re
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "layout")]
sys.path.insert(0, str(ROOT / "scripts"))


def _module(name: str, path: str):
    """Load a `scripts/*.py` whose name is not an identifier.

    `importlib` rather than an import, for the reason
    `test_connectivity_grader.py` gives: the hyphens in these filenames are
    the repository's convention for a script, and a script is still code
    that can be wrong.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _controls():
    pytest.importorskip("gdspy")
    return (
        _module("antenna_control", "scripts/antenna-control.py"),
        _module("erc_control", "scripts/erc-control.py"),
    )


def _connected(a, b) -> bool:
    """Would two axis-aligned rectangles of one layer extract as one node?

    Touching counts, and that is the whole of this function. Written with
    strict inequalities first -- "do they share area" -- it called two
    squares that abut on an edge separate, so closing the control's gap to
    zero left the test passing on a control that is one node and warns about
    nothing. Metal that meets is one polygon, which is the same fact DD-20
    is about from the other side.
    """
    (ax0, ay0), (ax1, ay1) = a.min(axis=0), a.max(axis=0)
    (bx0, by0), (bx1, by1) = b.min(axis=0), b.max(axis=0)
    return ax0 <= bx1 and bx0 <= ax1 and ay0 <= by1 and by0 <= ay1


def test_the_antenna_control_keeps_the_slab_that_measured_over_the_limit():
    """The slab, held to the size the effective ratio was measured at.

    This test cannot run `antennacheck` -- that needs Magic and the PDK, and
    this file runs on a bare runner -- so what it holds is the input the
    measurement was taken with. 60 um square on one minimum gate reads an
    **effective ratio of 1371.89 against a limit of 400**, so the margin is
    3.4x and not the four orders the 57,000x area ratio suggests: `sidewall`
    grades the conductor's perimeter against the gate's area, and the swept
    ratio is linear in the side rather than in the area.

    Swept with the same check, the control goes clean between 15 and 20 um
    (20 um reads 457.6, 30 um 686.2). The floor here is 30, above the cliff
    and below the drawn size, so a shrink fails this test before it silently
    turns the gate into a formality.
    """
    antenna, _ = _controls()
    import sky130

    assert antenna.SLAB >= 30.0, (
        f"a {antenna.SLAB} um slab is within sight of the 15-20 um at which"
        " this control was measured to stop violating at all"
    )
    # Drawn on metal1 and nowhere above it: a via to metal2 is exactly the
    # path that bleeds the charge away, so adding one makes the control pass.
    assert antenna.POLY_GDS != sky130.METAL1_GDS


def test_the_erc_control_puts_one_name_on_two_nodes_and_one_name_on_one(tmp_path):
    """Both halves, read back from the GDS rather than from the constants.

    `vdd` must be two squares that do not touch -- two nodes, one name, an
    open the layout calls a net. `vss` must be two that overlap -- one node,
    one name. A check that reports "two shapes carry this label" flags both
    and has measured nothing, so the pair is the test and neither half is.

    Read back rather than asserted of `GAP` and `SIDE`, because arithmetic on
    a generator's own constants is the shape of a test that confirms itself:
    what decides the node count is the geometry written, and `build` is free
    to place a square somewhere the constants do not predict.
    """
    gdspy = pytest.importorskip("gdspy")
    _, erc = _controls()
    import sky130

    out = tmp_path / f"{erc.NAME}.gds"
    erc.build(out)

    cell = gdspy.GdsLibrary(infile=str(out)).cells[erc.NAME]
    squares = cell.get_polygons(by_spec=True)[sky130.METAL1_GDS]
    assert len(squares) == 4

    # A `vss` label legitimately sits inside both of its squares, since they
    # overlap -- so a square is grouped by the names on it rather than a
    # label by the square under it.
    named = {}
    for square in squares:
        on_it = {label.text for label in cell.labels if gdspy.inside([label.position], [square])[0]}
        assert len(on_it) == 1, f"a square carries {sorted(on_it)}"
        named.setdefault(on_it.pop(), []).append(square)

    assert sorted(named) == ["vdd", "vss"]
    for name, shapes in named.items():
        assert len(shapes) == 2, f"{name} is drawn on {len(shapes)} squares"

    # Connectivity from the bounding boxes rather than from a boolean, because
    # these are axis-aligned rectangles and that makes it arithmetic: two
    # overlap exactly when they overlap on both axes.
    assert not _connected(*named["vdd"]), (
        "the vdd squares touch, so the control is one node and warns about nothing"
    )
    assert _connected(*named["vss"]), (
        "the vss squares are apart, so both pairs violate and the control's"
        " own control has stopped telling nodes from shapes"
    )


def test_each_gate_keeps_its_control():
    """A gate that stops depending on its control passes on a bare tree.

    Read out of the Makefile rather than asserted of the scripts, because
    what went wrong was the dependency and not the check: `antenna` named a
    GDS that no target built, and a GDS Magic cannot open exits the way a
    violating one does.
    """
    text = (ROOT / "Makefile").read_text()
    for gate, control in (("antenna", "antenna-control"), ("erc", "erc-control")):
        rule = re.search(rf"^{gate}:(.*)$", text, re.MULTILINE)
        assert rule, f"no {gate} target"
        assert control in rule.group(1), f"{gate} does not depend on {control}"
        assert re.search(rf"^{control}:", text, re.MULTILINE), f"no {control} target"
