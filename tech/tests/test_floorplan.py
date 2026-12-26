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

    Skips per block when the GDS is absent, because not every drawn block is
    rebuilt in every checkout, but **fails rather than skips when none of
    them is present**: a sweep that silently checks nothing is the defect it
    is guarding against.
    """
    kdb = pytest.importorskip("klayout.db")

    root = pathlib.Path(__file__).resolve().parents[2]
    checked = []
    for block in floorplan.BLOCKS:
        if block.drawn is None or "bounding box" not in block.source:
            continue
        gds = root / block.source.split()[0]
        if not gds.exists():
            continue
        layout = kdb.Layout()
        layout.read(str(gds))
        box = layout.top_cell().dbbox()
        assert (box.width(), box.height()) == pytest.approx(block.drawn, abs=0.01), (
            f"{block.name}: the ledger says {block.drawn[0]:.3f} x "
            f"{block.drawn[1]:.3f} and {gds.name} is {box.width():.3f} x "
            f"{box.height():.3f}"
        )
        checked.append(block.name)

    assert checked, (
        "no block's GDS was present, so this checked nothing -- build the "
        "blocks before trusting a pass here"
    )
