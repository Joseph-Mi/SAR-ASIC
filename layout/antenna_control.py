"""Synthetic antenna controls: what earns a gate relief, and at which plane.

Eight variants on one gate of 0.15 x 0.50 um = 0.075 um2 -- the same gate the
tile's six violations are on -- each with a 100 um conductor hanging off it,
differing only in what else is on the net and which plane the long run takes.
Ratios therefore compare directly with the tile's.

    bare       long met3, no junction anywhere          VIOLATES metal3
    far        long met3, junction only through met4     VIOLATES metal3
    diode      long met3, junction beside the gate       clean
    child      the junction in a CHILD cell              clean
    siblings   gate in one child, junction in another    clean
    nested     the junction two levels down              clean
    hop_up     long run on MET4, junction through met4   clean  <- the repair
    hop_down   long run on MET2                          clean, see below

**What the set establishes.** A junction on the net grants relief, and no
cell boundary or nesting depth hides it -- `child`, `siblings` and `nested`
are that result, and they are the reason the tile's violations are NOT an
artifact of checking a hierarchy. But relief arrives only once the junction
is REACHABLE: `far` carries a junction and still violates, because the path
to it climbs to met4 and `model partial` gives plane met3 the metal up to
met3 only. `far` is the tile reproduced -- metal3, limit 400, ratio within
10% of the glue's -- and `hop_up` is the same topology with the long run
moved up one plane, which is clean.

**`hop_down` is clean for a reason that does not transfer, and is kept to
say so.** Its long met2 reaches the gate only through met3, so during met2
etch it is not attached to the gate at all. Read as "hopping down works
too", it would send a reader to move a route the wrong way; what actually
happens in the tile's topology is that the violation follows the long run
to whichever plane it is put on, unless the junction is reachable there.

`bare` and `far` must violate. A control set where everything passes has
stopped measuring, which is this repository's recurring failure and the
reason the expected verdicts are asserted rather than eyeballed.
"""

import sys

DIFF, TAP, POLY, LICON = (65, 20), (65, 44), (66, 20), (66, 44)
NPC, NSDM, LI, MCON = (95, 20), (93, 44), (67, 20), (67, 44)
MET1, VIA1, MET2, VIA2, MET3 = (68, 20), (68, 44), (69, 20), (69, 44), (70, 20)
VIA3, MET4 = (70, 44), (71, 20)

WIRE_LEN = 100.0  # long enough to be decisively over 400:1
WIRE_W = 0.30


def box(cell, layout, layer, x1, y1, x2, y2):
    import klayout.db as db

    cell.shapes(layout.layer(*layer)).insert(db.DBox(x1, y1, x2, y2))


def transistor(cell, ly, x, y):
    """An nfet: poly over ndiff, with its own source/drain contacts.

    Its source and drain are junctions, but they are NOT on the gate net --
    which is the whole point. The gate net leaves on poly.
    """
    box(cell, ly, DIFF, x, y, x + 1.0, y + 0.5)
    box(cell, ly, NSDM, x - 0.13, y - 0.13, x + 1.13, y + 0.63)
    box(cell, ly, POLY, x + 0.40, y - 0.30, x + 0.55, y + 0.80)
    for sx in (x + 0.10, x + 0.75):  # source and drain contacts
        box(cell, ly, LICON, sx, y + 0.15, sx + 0.17, y + 0.32)
        box(cell, ly, LI, sx - 0.05, y + 0.10, sx + 0.22, y + 0.37)
    return x + 0.40, y + 0.80  # where the gate poly leaves


def gate_riser(cell, ly, px, py):
    """Take the gate poly up to met3, where the long wire will hang."""
    box(cell, ly, NPC, px - 0.15, py - 0.20, px + 0.30, py + 0.25)
    box(cell, ly, LICON, px, py - 0.12, px + 0.17, py + 0.05)
    box(cell, ly, LI, px - 0.08, py - 0.20, px + 0.25, py + 0.13)
    box(cell, ly, MCON, px, py - 0.12, px + 0.17, py + 0.05)
    for layer in (MET1, MET2, MET3):
        box(cell, ly, layer, px - 0.10, py - 0.22, px + 0.27, py + 0.15)
    for layer in (VIA1, VIA2):
        box(cell, ly, layer, px, py - 0.12, px + 0.17, py + 0.05)
    return px, py


def junction(cell, ly, x, y):
    """A diffusion region with a contact: a junction and nothing else.

    No poly, so it is not a transistor -- it is the discharge path an
    antenna diode provides, reduced to its essentials.
    """
    box(cell, ly, DIFF, x, y, x + 1.0, y + 1.0)
    box(cell, ly, NSDM, x - 0.13, y - 0.13, x + 1.13, y + 1.13)
    box(cell, ly, LICON, x + 0.40, y + 0.40, x + 0.57, y + 0.57)
    box(cell, ly, LI, x + 0.30, y + 0.30, x + 0.67, y + 0.67)
    box(cell, ly, MCON, x + 0.40, y + 0.40, x + 0.57, y + 0.57)
    box(cell, ly, MET1, x + 0.30, y + 0.30, x + 0.67, y + 0.67)


def build(variant: str, path: str):
    import klayout.db as db

    ly = db.Layout()
    ly.dbu = 0.001
    top = ly.create_cell(variant)

    px, py = transistor(top, ly, 0.0, 0.0)
    gate_riser(top, ly, px, py)

    # the long met3 conductor hanging on that gate
    box(top, ly, MET3, px, py, px + WIRE_W, py + WIRE_LEN)

    if variant == "siblings":
        # The tile's own topology: the GATE in one child cell, the junction in
        # a SIBLING child, joined only by metal in the parent. `child` above
        # puts the gate in the parent, which is a different question.
        pass
    elif variant == "diode":
        # a junction on the gate net, in this same cell: met1 joins them
        junction(top, ly, px + 1.0, py - 0.22)
        box(top, ly, MET1, px, py - 0.22, px + 1.40, py + 0.15)
    elif variant == "child":
        # the identical junction, one cell down
        kid = ly.create_cell("junction_cell")
        junction(kid, ly, 0.0, 0.0)
        top.insert(db.DCellInstArray(kid, db.DVector(px + 1.0, py - 0.22)))
        box(top, ly, MET1, px, py - 0.22, px + 1.40, py + 0.15)

    ly.write(path)
    print(f"  {variant}: written to {path}")


def build_siblings(path: str):
    """Gate in child A, junction in child B, bridged by parent metal."""

    import klayout.db as db

    ly = db.Layout()
    ly.dbu = 0.001
    top = ly.create_cell("siblings")

    a = ly.create_cell("gate_cell")
    px, py = transistor(a, ly, 0.0, 0.0)
    gate_riser(a, ly, px, py)
    box(a, ly, MET1, px, py - 0.22, px + 0.60, py + 0.15)  # reaches its edge

    b = ly.create_cell("junction_cell")
    junction(b, ly, 0.0, 0.0)

    top.insert(db.DCellInstArray(a, db.DVector(0.0, 0.0)))
    top.insert(db.DCellInstArray(b, db.DVector(px + 1.0, py - 0.22)))
    # the parent's own metal is the ONLY thing joining the two
    box(top, ly, MET1, px + 0.50, py - 0.22, px + 1.40, py + 0.15)
    box(top, ly, MET3, px, py, px + WIRE_W, py + WIRE_LEN)

    ly.write(path)
    print(f"  siblings: written to {path}")


def build_nested(path: str):
    """The tile's real shape: the junction two levels down.

    Gate in child `gate_cell` (the glue), junction in `junction_cell` nested
    inside a wrapper `macro_cell` (the hardened macro's standard cell inside
    the macro), joined only by metal in the parent. If the checker credits a
    junction across a sibling but not through a nested instance, this is the
    variant that says so.
    """

    import klayout.db as db

    ly = db.Layout()
    ly.dbu = 0.001
    top = ly.create_cell("nested")

    a = ly.create_cell("gate_cell")
    px, py = transistor(a, ly, 0.0, 0.0)
    gate_riser(a, ly, px, py)
    box(a, ly, MET1, px, py - 0.22, px + 0.60, py + 0.15)

    leaf = ly.create_cell("junction_cell")
    junction(leaf, ly, 0.0, 0.0)
    macro = ly.create_cell("macro_cell")
    macro.insert(db.DCellInstArray(leaf, db.DVector(0.0, 0.0)))

    top.insert(db.DCellInstArray(a, db.DVector(0.0, 0.0)))
    top.insert(db.DCellInstArray(macro, db.DVector(px + 1.0, py - 0.22)))
    box(top, ly, MET1, px + 0.50, py - 0.22, px + 1.40, py + 0.15)
    box(top, ly, MET3, px, py, px + WIRE_W, py + WIRE_LEN)

    ly.write(path)
    print(f"  nested: written to {path}")


def build_hop(path: str, up: bool):
    """The two candidate repairs, with a junction reachable only through the long run.

    This is the tile's situation: the gate's only junction is the macro's
    driver, at the far end of the route. The question is which plane the
    long conductor sits on while met3 is being etched.

      up=True   gate -> short met3 -> via3 -> long MET4 -> down -> junction
      up=False  gate -> short met3 -> via2 -> long MET2 -> up   -> junction

    Under `model partial` the net at plane N is the metal up to N, so the
    met2 hop leaves the whole run connected to the gate during met3 etch
    while the met4 hop does not.
    """

    import klayout.db as db

    ly = db.Layout()
    ly.dbu = 0.001
    top = ly.create_cell("hop_up" if up else "hop_down")

    px, py = transistor(top, ly, 0.0, 0.0)
    gate_riser(top, ly, px, py)

    run, via = (MET4, VIA3) if up else (MET2, VIA2)
    stub = 1.0  # the short piece that stays on met3 beside the gate
    box(top, ly, MET3, px, py, px + WIRE_W, py + stub)
    box(top, ly, via, px + 0.05, py + stub - 0.25, px + 0.25, py + stub - 0.05)
    box(top, ly, run, px, py + stub - 0.30, px + WIRE_W, py + WIRE_LEN)
    # come back to met3 at the far end and land on a junction there
    box(top, ly, via, px + 0.05, py + WIRE_LEN - 0.25, px + 0.25, py + WIRE_LEN - 0.05)
    box(top, ly, MET3, px, py + WIRE_LEN - 0.30, px + WIRE_W, py + WIRE_LEN)
    for layer in (MET1, MET2):
        box(top, ly, layer, px, py + WIRE_LEN - 0.30, px + WIRE_W, py + WIRE_LEN)
    for v in (VIA1, VIA2):
        box(top, ly, v, px + 0.05, py + WIRE_LEN - 0.25, px + 0.25, py + WIRE_LEN - 0.05)
    # `junction` puts its met1 at +0.30..+0.67 of its own origin, so place it
    # where that lands on the stack above. The first version left a 0.40 um
    # gap and the junction was not connected at all -- which reads exactly
    # like "the junction earns no relief" and is the control failing, not the
    # mechanism. Asserted by `bare` vs `diode`, which differ only in this.
    junction(top, ly, px - 0.30, py + WIRE_LEN - 0.60)

    ly.write(path)
    print(f"  {'hop_up' if up else 'hop_down'}: written to {path}")


class _Shim:
    """Enough of `glue_cells.Drawing` for `antenna_diode` to draw into klayout.

    The shipped generator draws through gdspy and this harness through
    klayout, and the point of the `drawn` case is that the construction
    MEASURED here is the construction SHIPPED -- so the adapter goes here
    rather than a second copy of the island going in the control.
    """

    def __init__(self, cell, layout):
        self.cell, self.layout = cell, layout

    def rect(self, x0, y0, x1, y1, layer):
        box(self.cell, self.layout, layer, min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))

    def square(self, x, y, side, layer):
        self.rect(x - side / 2, y - side / 2, x + side / 2, y + side / 2, layer)


def build_drawn(path: str):
    """`bare`, plus the island `antenna_diode` actually draws.

    `diode` above proves a 1.0 um square junction earns relief; this proves
    the 0.41 um one that will be built does. They are not the same claim, and
    an attempt to settle it by arithmetic on the deck's coefficient measured a
    contact that had missed its own diffusion instead -- so it is measured on
    the real construction, through the real generator.
    """
    import klayout.db as db

    import antenna_diode

    ly = db.Layout()
    ly.dbu = 0.001
    top = ly.create_cell("drawn")

    px, py = transistor(top, ly, 0.0, 0.0)
    gate_riser(top, ly, px, py)
    box(top, ly, MET3, px, py, px + WIRE_W, py + WIRE_LEN)

    shim = _Shim(top, ly)
    dx = px + 1.2
    antenna_diode.island(shim, dx, py)
    antenna_diode.reach(shim, dx, py, py)
    # metal1 from the island across to the gate's own met1 riser
    box(top, ly, MET1, px, py - 0.22, dx, py + 0.15)

    ly.write(path)
    print(f"  drawn: written to {path}")


def build_far(path: str):
    """The tile reproduced: long met3 on the gate, junction only through met4.

    This is what the glue's `dac_b[k]` gates are. The route runs on met3 and
    the only junction on the net is the macro's output driver, reached by
    climbing to met4. Under `model partial` the net at plane met3 holds metal
    up to met3 only, so that junction is not connected while met3 is etched
    and the gate has nowhere to send the charge.

    Must violate at metal3 with limit 400 -- the tile's own signature. If it
    ever comes back clean, the model in `docs/` is wrong and the repair drawn
    from it is unfounded.
    """

    import klayout.db as db

    ly = db.Layout()
    ly.dbu = 0.001
    top = ly.create_cell("far")

    px, py = transistor(top, ly, 0.0, 0.0)
    gate_riser(top, ly, px, py)
    box(top, ly, MET3, px, py, px + WIRE_W, py + WIRE_LEN)  # the long run, on met3

    # at the far end: up to met4 and back down, then a junction. The climb is
    # what makes the junction unreachable until met4 exists.
    top_y = py + WIRE_LEN
    box(top, ly, VIA3, px + 0.05, top_y - 0.25, px + 0.25, top_y - 0.05)
    box(top, ly, MET4, px, top_y - 0.30, px + WIRE_W + 1.0, top_y)
    box(top, ly, VIA3, px + 0.85, top_y - 0.25, px + 1.05, top_y - 0.05)
    for layer in (MET3, MET2, MET1):
        box(top, ly, layer, px + 0.80, top_y - 0.30, px + 1.10, top_y)
    for v in (VIA2, VIA1):
        box(top, ly, v, px + 0.85, top_y - 0.25, px + 1.05, top_y - 0.05)
    junction(top, ly, px + 0.50, top_y - 0.60)

    ly.write(path)
    print(f"  far: written to {path}")


if __name__ == "__main__":
    for v in ("bare", "diode", "child"):
        build(v, f"build/ant/{v}.gds")
    build_siblings("build/ant/siblings.gds")
    build_nested("build/ant/nested.gds")
    build_hop("build/ant/hop_up.gds", True)
    build_hop("build/ant/hop_down.gds", False)
    build_far("build/ant/far.gds")
    build_drawn("build/ant/drawn.gds")
    sys.exit(0)
