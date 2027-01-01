"""Foreign metal lying on the macro's own metal, away from its pins.

`tile-boundary.sh` grades the boundary by CONNECTIVITY: every label on
one node is one net, so two nets on one node is a weld. What it cannot
see is a weld to a macro net that reaches no pin -- there is no label
there to collide with, and the macro carries 1,869 um2 of internal met2
in 3,404 pieces for a route to land on.

This is that half, and it is geometry: foreign metal overlapping macro
metal on the SAME layer is one polygon, therefore one conductor. It needs
no labels, so it is exhaustive over exactly the case connectivity is
blind to.

**The two halves do not substitute for each other, which was measured
rather than reasoned.** This check was first proposed as the cheap
replacement for a flat tile LVS and it FAILED its own mutation: a met4
bar drawn across the macro edge, bridging two `dac_b` pins and both
supply straps, lies on PIN metal -- so geometry reads it as a legitimate
landing and reports nothing. `tile-boundary`'s union-find caught that
same bar as a weld of four nets. Geometry cannot tell "a route lands on
pin A" from "a route bridges pin A to pin B"; only connectivity can.
Pointed at its own class -- a 0.6 um square on macro-internal met2 -- it
reports 0.122 um2 and one piece.

So: connectivity owns the pins, geometry owns everything that is not a
pin, and a flat LVS would be a third way of covering ground these two
already hold between them.

Vias are not examined. A foreign cut can only reach macro metal through
a foreign pad on that same layer, which this check already sees, and a
cut with no pad fails its enclosure rule on every deck.
"""

from __future__ import annotations

#: The routable stack, by drawing purpose. Overlap here is a conductor.
METALS = {
    "li1": (67, 20),
    "met1": (68, 20),
    "met2": (69, 20),
    "met3": (70, 20),
    "met4": (71, 20),
    "met5": (72, 20),
}

#: Where the macro INVITES contact. A route landing here is doing its job;
#: whether it landed on the right one is the connectivity check's question.
PIN_PURPOSE = 16

MACRO = "sar_top"


def _instance(top, name):
    return next((i for i in top.each_inst() if i.cell.name == name), None)


def _region(layout, inst, layer, datatype):
    import klayout.db as db

    index = layout.find_layer(layer, datatype)
    if index is None:
        return db.Region()
    region = db.Region(inst.cell.begin_shapes_rec(index))
    region.transform(db.ICplxTrans(inst.trans))
    return region


def _top_own(layout, top, layer, datatype):
    import klayout.db as db

    index = layout.find_layer(layer, datatype)
    return db.Region() if index is None else db.Region(top.shapes(index))


def pins(layout, top, layer, macro_name: str = MACRO):
    """The macro's pin shapes ON ONE LAYER.

    Per layer, and that is the whole point. The first version unioned
    every layer's pins into one region and subtracted it from every
    layer's overlap, so a met2 trespass lying under a met4 pin was
    excused by a shape it cannot touch. A pin is an invitation to contact
    on its OWN layer; on any other it is just metal somewhere above or
    below. This file's own header is about two checks being confused for
    one another, and the same mistake one layer down was sitting in it.
    """
    macro = _instance(top, macro_name)
    region = _region(layout, macro, layer, PIN_PURPOSE)
    region.merge()
    return region


def trespasses(layout, macro_name: str = MACRO):
    """`[(metal, area_um2, pieces, bboxes)]` for contact away from a pin.

    Foreign metal is every OTHER instance plus whatever is drawn in the
    top cell itself. Scoping it to the routes cell alone is what let a
    top-level bar through once, and a check that reads one cell of a tile
    reports on that cell.
    """
    top = layout.top_cell()
    macro = _instance(top, macro_name)
    if macro is None:
        raise SystemExit(f"no {macro_name!r} instance in {top.name!r}")
    found = []
    for name, (layer, datatype) in METALS.items():
        mine = _region(layout, macro, layer, datatype)
        if mine.is_empty():
            continue
        theirs = _top_own(layout, top, layer, datatype)
        for inst in top.each_inst():
            if inst.cell.name != macro_name:
                theirs += _region(layout, inst, layer, datatype)
        if theirs.is_empty():
            continue
        theirs.merge()
        outside = (mine & theirs) - pins(layout, top, layer, macro_name)
        outside.merge()
        if not outside.is_empty():
            found.append(
                (
                    name,
                    outside.area() / 1e6,
                    outside.count(),
                    [p.bbox().to_s() for p in list(outside.each())[:4]],
                )
            )
    return found
