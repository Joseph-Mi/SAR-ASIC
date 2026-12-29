"""The layouts built to fail, and whether they still fail the way they must.

Each gate here refuses to report a pass until the same command has been seen
to report a failure on a control -- which makes the control load-bearing, and
a load-bearing generator with no test is a gate that can quietly stop being
one. Two ways a control stops being a control, and both have happened in
this repository. It can be **wrong**: closing the duplicate control's gap to
zero leaves two squares that extract as ONE node, so the check it grades
warns about nothing and reads as clean. And it can be **absent**: the
antenna control lived under gitignored `build/` for a day, and
`scripts/antenna-check.sh` exits 2 when Magic cannot read its input, so a
missing layout and a violating one left the gate by the same door.

What is checked is each control's defining property, not its drawing.
"""

from __future__ import annotations

import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _module(name: str, path: str):
    """Load a `scripts/*.py` whose file name is not an identifier.

    The hyphens are this repository's convention for a script, and a script
    is still code that can be wrong.
    """
    import importlib.util
    import sys

    for part in ("tech", "reference", "model", "layout"):
        entry = str(ROOT / part)
        if entry not in sys.path:
            sys.path.insert(0, entry)
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _controls():
    pytest.importorskip("gdspy")
    return _module("check_controls", "scripts/check-controls.py")


def _connected(a, b) -> bool:
    """Would two axis-aligned rectangles of one layer extract as one node?

    Touching counts, and that is the whole of this function. Written with
    strict inequalities first -- "do they share area" -- it called two
    squares abutting on an edge separate, so closing the control's gap to
    zero would leave this test passing on a control that is one node and
    warns about nothing. Metal that meets is one polygon, which is the fact
    DD-20 is about from the other side.
    """
    (ax0, ay0), (ax1, ay1) = a.min(axis=0), a.max(axis=0)
    (bx0, by0), (bx1, by1) = b.min(axis=0), b.max(axis=0)
    return ax0 <= bx1 and bx0 <= ax1 and ay0 <= by1 and by0 <= ay1


def test_the_duplicate_control_puts_one_name_on_two_nodes_and_one_name_on_one(tmp_path):
    """Both halves, read back from the GDS rather than from the constants.

    `vdd` must be two squares that do not touch -- two nodes, one name, an
    open the layout calls a net. `vss` must be two that overlap -- one node,
    one name. A check reporting "two shapes carry this label" flags both and
    has measured nothing, so the pair is the test and neither half is.

    Read back rather than asserted of `DUP_GAP` and `DUP_SIDE`, because
    arithmetic on a generator's own constants is the shape of a test that
    confirms itself: what decides the node count is the geometry written.
    """
    gdspy = pytest.importorskip("gdspy")
    controls = _controls()
    import sky130

    out = tmp_path / "duplicate.gds"
    assert controls.main(["check-controls.py", "duplicate", str(out)]) == 0

    cell = gdspy.GdsLibrary(infile=str(out)).cells["duplicate"]
    squares = cell.get_polygons(by_spec=True)[sky130.METAL1_GDS]
    assert len(squares) == 4

    # A `vss` label legitimately sits inside both of its squares, since they
    # overlap -- so a square is grouped by the names on it rather than a
    # label by the square under it.
    named: dict[str, list] = {}
    for square in squares:
        on_it = {label.text for label in cell.labels if gdspy.inside([label.position], [square])[0]}
        assert len(on_it) == 1, f"a square carries {sorted(on_it)}"
        named.setdefault(on_it.pop(), []).append(square)

    assert sorted(named) == ["vdd", "vss"]
    for name, shapes in named.items():
        assert len(shapes) == 2, f"{name} is drawn on {len(shapes)} squares"

    assert not _connected(*named["vdd"]), (
        "the vdd squares touch, so the control is one node and warns about nothing"
    )
    assert _connected(*named["vss"]), (
        "the vss squares are apart, so both pairs violate and the control's"
        " own control cannot tell a node count from a shape count"
    )


def test_every_control_the_makefile_draws_is_one_the_script_knows():
    """The absent-control guard, in both directions.

    A gate asks for its control by name, and a name the script does not know
    exits non-zero -- which `make antenna` once read as "violates, as it
    must". So the set the Makefile loops over and the set the script
    implements have to be the same set, and a kind added to either without
    the other fails here rather than at the gate it was added for.
    """
    controls = _controls()
    makefile = (ROOT / "Makefile").read_text()
    drawn = re.search(r"@for c in ([a-z ]+); do", makefile)
    assert drawn, "check-controls no longer loops over a list of kinds"
    assert sorted(drawn.group(1).split()) == sorted(controls.CONTROLS)


def test_a_control_the_script_does_not_know_is_refused(tmp_path):
    """The control for the test above: the script must refuse an unknown kind.

    If an unknown kind wrote an empty GDS instead, the check downstream would
    extract nothing, find nothing and pass -- which is the failure one level
    up from the one these controls exist to rule out.
    """
    controls = _controls()
    with pytest.raises(SystemExit, match="usage"):
        controls.main(["check-controls.py", "nosuchkind", str(tmp_path / "x.gds")])
    assert not (tmp_path / "x.gds").exists()
