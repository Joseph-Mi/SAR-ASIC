"""The hardened macro as interconnect only: every conductor, no device.

The tile's LVS drops `sar_top` by cell selection, so three classes of net
are ungraded -- the macro's wires, the analog pads, and the glue. The
thing that cannot be graded any other way is a route WELDING to the
macro's own metal: DRC cannot see a short, because merged metal is one
legal polygon, and the tile's netgen half compares against the analog
sheet, which has no macro on it.

So the metal stays and the devices go. Keeping the metal is what makes a
weld visible, since the weld merges the route's node with the macro's.
Dropping the devices costs nothing that is in question: LibreLane's own
netgen step already matched the macro's 10,805 instances against its
netlist, and nothing in this repository can change them.

**What this cannot see**, and the flat extraction is what would: a weld
to a macro net that reaches no pin has no label to collide with, and a
tile built against the WRONG macro is self-consistent here. That second
one is not hypothetical -- `template.macro_gds` records three callers
carrying literals where two named the 70 um run against a declared 65.
"""

from __future__ import annotations

#: li1, met1..met5 and every cut between them, drawing and pin purposes.
#: A conductor path from a weld to a labelled pin has to survive intact,
#: or the weld reaches no label and the check reports clean.
INTERCONNECT = {
    (67, 20),
    (68, 20),
    (69, 20),
    (70, 20),
    (71, 20),
    (72, 20),  # li1, met1-5
    (67, 44),
    (68, 44),
    (69, 44),
    (70, 44),
    (71, 44),  # mcon, via1-via4
    (67, 16),
    (68, 16),
    (69, 16),
    (70, 16),
    (71, 16),
    (72, 16),  # pin purposes
    (67, 5),
    (68, 5),
    (69, 5),
    (70, 5),
    (71, 5),
    (72, 5),  # label purposes -- see below
}

#: The macro names all 60 of its own pins on the met4 label purpose,
#: supplies included, which is the only reason the boundary can be graded
#: against `VGND` and `VPWR` at all: `crossing_nets.macro_ports` knows
#: only the 16 signals that cross to the analog half, and the power grid
#: is by far the largest thing a stray route can weld to.
#:
#: Strip this purpose and the check still runs and still passes -- the
#: weld merges the route's node with an UNLABELLED one, so it collides
#: with nothing and reports clean. That is this file's own failure mode,
#: so a test asserts the labels survive.
LABEL_PURPOSE = 5

#: What must NOT survive, named rather than merely excluded. A device
#: needs its diffusion and its gate, so these are the layers whose
#: absence is what makes the extraction device-free -- and a test asserts
#: that naming them is not just commentary.
DEVICE_LAYERS = {(65, 20), (66, 20), (64, 20), (66, 44)}  # diff, poly, nwell, licon


def strip(layout, cell_name: str = "sar_top") -> tuple[int, int, int]:
    """Clear every non-interconnect shape in `cell_name` and below.

    Returns `(cells, before, after, left)`, where `left` counts shapes
    still on a `DEVICE_LAYERS` layer -- which must be zero, and is
    RETURNED rather than asserted here so the caller prints a measured
    number. The first version of this printed "0 devices" as a literal
    and would have said so over a macro full of transistors.

    Edits the layout in place; the
    caller writes it. Walks the hierarchy rather than flattening, because
    the macro's 10,805 instances share 81 masters and the shapes to drop
    live in the masters.
    """
    macro = layout.cell(cell_name)
    if macro is None:
        raise SystemExit(f"no {cell_name!r} in this layout: nothing to black-box")
    reached: set[int] = set()
    stack = [macro.cell_index()]
    while stack:
        index = stack.pop()
        if index in reached:
            continue
        reached.add(index)
        stack.extend(layout.cell(index).each_child_cell())

    before = after = 0
    for index in reached:
        cell = layout.cell(index)
        for li in layout.layer_indexes():
            info = layout.get_info(li)
            count = cell.shapes(li).size()
            before += count
            if (info.layer, info.datatype) in INTERCONNECT:
                after += count
            else:
                cell.shapes(li).clear()

    left = 0
    for index in reached:
        cell = layout.cell(index)
        for li in layout.layer_indexes():
            info = layout.get_info(li)
            if (info.layer, info.datatype) in DEVICE_LAYERS:
                left += cell.shapes(li).size()
    return len(reached), before, after, left
