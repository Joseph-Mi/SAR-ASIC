"""The floorplan ledger, held to the files it cites.

`tech/floorplan.py` is where every block's drawn size lives, and each entry
names a GDS bounding box as its authority. Until this file there was nothing
checking that the entry and the file agree.
"""

from __future__ import annotations

import pathlib

import pytest

import floorplan


def test_every_ledger_size_is_the_built_gds_and_not_a_remembered_one():
    """The ledger's own claim, checked against the files it names.

    Every `Block` cites a GDS bounding box as its authority, and nothing
    read those files -- so when the input switches went from 111.935 x
    80.320 to 135.495 x 62.940 the ledger went on reporting the old pair,
    and so did `docs/tile-fit.md`, four tests and the placer. A figure whose
    stated source is a file nobody opens is prose.

    That is the shape this project has recorded repeatedly: a number
    computed once, quoted onward, and graded by nothing. The area arithmetic
    this whole floorplan effort rests on was built on these pairs, so a
    stale one does not fail a gate -- it moves every conclusion quietly.

    A block whose GDS is absent is passed over, because not every drawn block
    is rebuilt in every checkout. With none of them present there is nothing
    to check and the test **skips rather than passes**: a sweep that silently
    checks nothing is the defect it is guarding against. Where the layouts
    are supposed to exist, `SAR_REQUIRE_TOOLS` makes that skip a failure (root
    `conftest.py`) -- which is how CI runs it, through `make verify-ledger`
    after the steps that build layouts, and why `make verify-rules`, which
    runs before any are built, leaves this file out.
    """
    kdb = pytest.importorskip("klayout.db")

    root = pathlib.Path(__file__).resolve().parents[2]
    cited = [b for b in floorplan.BLOCKS if b.drawn and "bounding box" in b.source]
    assert cited, "no ledger entry cites a GDS bounding box, so this would check nothing"
    built = [(b, root / b.source.split()[0]) for b in cited]
    built = [(b, gds) for b, gds in built if gds.exists()]
    if not built:
        pytest.skip("none of the ledger's GDS files is built, so there is nothing to read")

    for block, gds in built:
        layout = kdb.Layout()
        layout.read(str(gds))
        box = layout.top_cell().dbbox()
        assert (box.width(), box.height()) == pytest.approx(block.drawn, abs=0.01), (
            f"{block.name}: the ledger says {block.drawn[0]:.3f} x "
            f"{block.drawn[1]:.3f} and {gds.name} is {box.width():.3f} x "
            f"{box.height():.3f}"
        )
