"""Is the macro in the tile the macro that was verified?

LibreLane's own netgen step proved `sar_top`'s layout matches its netlist
-- "Circuits match uniquely", in `66-netgen-lvs` of the run on disk. The
only thing standing between that verdict and this tile is the assumption
that this tile contains THAT macro. Prove the geometry identical and the
verdict carries; leave it unproven and a flat tile LVS is the only way to
get it back, over 10,805 instances.

So this is what makes a finished verification transferable, and it is
arithmetic rather than a tool run.

**The failure it exists for is recorded.** `template.macro_gds`'s own
docstring says three callers carried literals where two named the 70 um
run against a declared split of 65 -- two macros differing in 44 of their
60 pins. Today every caller resolves the path through one function, which
is discipline and not a check: nothing compares what the built tile
actually holds against what that function returns.

**A digest of the wrong thing cries wolf, which is worse than silence.**
The first version hashed `str(shape)` and reported the tile's macro and
the macro on disk as DIFFERENT when all 34 layers carry identical shape
counts -- a guard that fires on every run gets switched off. What is
hashed here is each layer's merged `Region`, so the answer cannot depend
on how a writer split a polygon, on cell names, or on the order a
hierarchy is walked. `test_macro_identity` asserts that robustness rather
than trusting it.
"""

from __future__ import annotations

import hashlib

MACRO = "sar_top"


def _layers(layout):
    return sorted(
        layout.layer_indexes(),
        key=lambda index: (layout.get_info(index).layer, layout.get_info(index).datatype),
    )


def geometry(layout, cell_name: str = MACRO):
    """`{(layer, datatype): Region}` for one cell and everything under it.

    Flattened through `begin_shapes_rec`, so a cell renamed or a hierarchy
    re-nested on import changes nothing, and merged, so neither does a
    polygon split differently by whoever wrote the file. Both are things
    that happen when a macro is read into a tile, and neither is a
    different macro.
    """
    import klayout.db as db

    cell = layout.cell(cell_name)
    if cell is None:
        raise SystemExit(f"no {cell_name!r} in this layout")
    out = {}
    for index in _layers(layout):
        region = db.Region(cell.begin_shapes_rec(index))
        if region.is_empty():
            continue
        region.merge()
        info = layout.get_info(index)
        out[(info.layer, info.datatype)] = region
    return out


def digest(layout, cell_name: str = MACRO) -> str:
    """One hash over that geometry, layer by layer in a fixed order."""
    running = hashlib.sha256()
    running.update(f"dbu={layout.dbu}".encode())
    for (layer, datatype), region in sorted(geometry(layout, cell_name).items()):
        running.update(f"|{layer}/{datatype}|{region.count()}|".encode())
        for polygon in sorted(region.each(), key=lambda p: p.bbox().to_s()):
            running.update(polygon.to_s().encode())
    return running.hexdigest()


def read(path):
    import klayout.db as db

    layout = db.Layout()
    layout.read(str(path))
    return layout


def compare(tile_gds, macro_gds, cell_name: str = MACRO):
    """`(same, tile_digest, macro_digest, per_layer_disagreements)`.

    The per-layer counts come back whether or not the digests agree,
    because a bare "they differ" says nothing about whether the cause is
    a different macro or a different way of writing the same one -- which
    is the distinction the first version of this got wrong.
    """
    tile, macro = geometry(read(tile_gds), cell_name), geometry(read(macro_gds), cell_name)
    differing = sorted(
        (
            key,
            tile.get(key).count() if key in tile else 0,
            macro.get(key).count() if key in macro else 0,
        )
        for key in set(tile) | set(macro)
        if (key not in tile)
        or (key not in macro)
        or tile[key].count() != macro[key].count()
        or (tile[key] ^ macro[key]).area() != 0
    )
    one, two = digest(read(tile_gds), cell_name), digest(read(macro_gds), cell_name)
    return one == two, one, two, differing
