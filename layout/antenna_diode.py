"""Antenna diodes: an n+ island on a signal net, giving its gates a discharge path.

**What the device is.** Not a drawn diode symbol and not a device at all, as
far as the netlist is concerned: an n+ diffusion region in grounded p material
is a p-n junction, and that junction is the whole mechanism. Measured -- Magic
extracts such an island as junction area attributed to the NET and emits no
`device` line for it, so the netlist, the schematic and LVS's device count do
not move. That is what makes this repair pure layout.

**Why a gate needs one.** During the plasma etch of a metal layer, every
exposed conductor collects charge. A conductor whose only path is a transistor
gate discharges through the gate oxide -- 4.1 nm of it in sky130 -- which
shifts the threshold and spends the oxide's life. It is a reliability failure,
invisible to simulation and to every DRC deck here. A junction anywhere on the
net conducts far below the oxide's breakdown and clamps the node instead.

**And the junction has to be REACHABLE at the plane being etched**, which is
the part that makes these islands necessary at all. Metals are built bottom
up, so at met3 etch only met1..met3 exist. The glue's bus gates reach their
only junction -- the macro's output driver -- by climbing to met4, so while
met3 is cut they are unprotected. An island contacted at met1 is present from
the first metal etch onward. `make antenna-model` measures both halves of
that: `far` is the unprotected case and `drawn` is this construction.

**Sizing.** The relief the checker grants scales with the junction area on the
net against the gate area, so the island can be small: the rule is
`antenna m1,m2,m3 sidewall 400 2200 400`, a base ratio of 400 raised by the
diffusion already present. A minimum island is
`LICON_SIDE + 2 * LICON_TAP_ENCLOSURE` on a side, 0.41 um, which is 0.168 um2
against a 0.075 um2 gate. Rather than trust that arithmetic -- an attempt to
confirm the coefficient at small sizes measured a contact that had missed its
own diffusion -- the shipped construction is measured directly in the control.

For comparison, sky130's own `sky130_fd_sc_hd__diode_2` is 0.920 x 2.720 um =
2.50 um2 of cell, and LibreLane placed two of them in this chip's own digital
macro. This island is the same device without the standard-cell frame.
"""

from __future__ import annotations

import sky130

#: The island's side: a contact plus the enclosure the process asks of it.
#: Square, because a junction's job here is area and a square is the most of
#: it per unit of perimeter spacing owed to whatever sits beside it.
SIDE = sky130.LICON_SIDE + 2 * sky130.LICON_TAP_ENCLOSURE

#: What the implant owes the diffusion it covers, copied from the construction
#: `glue_cells.frame` already draws and that five decks already pass.
IMPLANT_ENCLOSURE = 0.125

#: Centre-to-centre of neighbouring islands: their own width plus the spacing
#: the process asks between two diffusions.
PITCH = SIDE + sky130.DIFFTAP_SPACING


def island(draw, x: float, y: float, side: float = SIDE) -> None:
    """One island, centred, contacted from diffusion up to metal1.

    The stack is the one `glue_cells.frame` uses for its taps -- licon, li,
    mcon, metal1 -- because that construction is already clean on all five
    decks, and a new one would be a new DRC argument for no gain.

    The n+ implant is NOT drawn here. Per island it came out as twelve shapes
    whose cross-row edges sit 0.05 um apart -- nine `nsdm.1` violations, since
    two implants that nearly touch are a notch. `implant` draws one shape over
    the whole band instead, which is what an implant is for: it has no
    connectivity and nothing is gained by cutting it up.
    """
    half = side / 2
    draw.rect(x - half, y - half, x + half, y + half, sky130.DIFF_GDS)
    draw.square(x, y, sky130.LICON_SIDE, sky130.LICON_GDS)
    draw.square(x, y, max(side, sky130.LI_WIDTH_MIN), sky130.LI_GDS)
    draw.square(x, y, sky130.MCON_SIDE, sky130.MCON_GDS)
    draw.square(x, y, max(side, sky130.LI_WIDTH_MIN), sky130.METAL1_GDS)


def reach(draw, x: float, y0: float, y1: float, width: float | None = None) -> None:
    """Metal1 from an island up to the net it protects.

    Drawn on metal1 and not higher on purpose: the island earns its relief
    only if it is attached by the time the offending layer is etched, so the
    connection must live BELOW that layer. met1 is below every routing layer
    the tile uses, which makes this the one choice that cannot be wrong.
    """
    w = width if width is not None else max(SIDE, sky130.LI_WIDTH_MIN)
    draw.rect(x - w / 2, min(y0, y1), x + w / 2, max(y0, y1), sky130.METAL1_GDS)


def band(draw, xs: list[float], y: float) -> float:
    """A row of islands at the given x positions, all on one y.

    Returns the half-height the band occupies, so a caller can grow a block's
    bounding box by what it added rather than measuring it afterwards.
    """
    for x in xs:
        island(draw, x, y)
    return SIDE / 2 + IMPLANT_ENCLOSURE


#: Between two rows of islands, centre to centre. Neighbouring islands in
#: DIFFERENT rows are offset by the nets' own pitch, which is tighter than the
#: islands', so their x edges come within 0.07 um and the separation is
#: diagonal: sqrt(0.07^2 + (ROW_GAP - SIDE)^2) must clear `DIFFTAP_SPACING`.
#: At ROW_GAP = SIDE + 0.30 that is 0.308 against 0.27, about 14% of margin.
#: Taking the islands' own pitch instead would give exactly 0.279, and a
#: clearance equal to the rule is not a margin against it -- `docs/routing-
#: lessons.md` records four scattered violations bought that way.
ROW_GAP = SIDE + 0.30


def staggered(anchors: list[float], rows: int = 2) -> list[tuple[float, int]]:
    """Each net's island directly ABOVE its own port, spread over `rows` rows.

    The alternative is one row and a dogleg per net, because the glue's bus
    surfaces on a 0.48 um pitch and two islands cannot sit that close. Doglegs
    on a 0.48 um pitch are met2 spacing violations waiting to happen and they
    can cross; staggering keeps every reach a straight vertical wire over its
    own port, which is the one arrangement that cannot short two nets.
    """
    return [(x, i % rows) for i, x in enumerate(anchors)]


def spread(anchors: list[float], pitch: float = PITCH) -> list[float]:
    """Island positions for nets whose own pitch is tighter than the islands'.

    The glue's bus surfaces on a 0.48 um pitch and two islands cannot sit that
    close, so they are spread to `pitch` about the same centre. The order is
    preserved, which is what keeps each island over its own net's side of the
    band and the reach wires from crossing.
    """
    if not anchors:
        return []
    middle = (min(anchors) + max(anchors)) / 2
    first = middle - pitch * (len(anchors) - 1) / 2
    return [first + pitch * i for i in range(len(anchors))]


#: What a via1 owes metal2 around it. The island's landing was first drawn at
#: `SIDE`, 0.410 um, which is the DIFFUSION's width and has nothing to do with
#: what met2 needs -- and being wider than the block's own 0.320 um pads it
#: came within 0.115 um of a neighbouring port against met2's 0.140 rule. At
#: the landing's own size the gap is 0.160, about 14% of margin.
LANDING = sky130.VIA1_SIDE + 2 * sky130.VIA_LANDING_ENCLOSURE

#: The reach wire's width on metal2. The nets surface on a 0.48 um pitch, so
#: 0.28 leaves 0.20 um between neighbouring reaches against met2's own
#: spacing, rather than the minimum width leaving the minimum gap.
REACH_WIDTH = 0.28


def protect(built, nets, gap: float = 0.30) -> float:
    """Give each of `nets` an island above its own port.

    Returns how far the band reaches above the ports -- NOT how much the block
    grew, which is a different quantity because the ports sit below the
    block's own top edge. A caller that wants the footprint measures the
    drawing.

    Takes a `glue_cells.Built`, so the ports come from the block that was
    actually drawn rather than from a table of where they were expected.

    The islands sit ABOVE the block's top edge, in substrate with no n-well
    over it. That placement is not cosmetic: an n+ island inside an N-WELL is
    an ohmic contact and not a junction, so it would protect nothing -- while
    still being diffusion on the net, which the checker may well credit. That
    is a fix that passes its own gate and leaves the chip unprotected, so the
    well map is asserted rather than assumed (`no_nwell_over`).
    """
    import sky130

    placed = sorted(
        (name for name in nets if name in built.ports),
        key=lambda name: built.ports[name][1],
    )
    missing = sorted(set(nets) - set(placed))
    if missing:
        raise ValueError(f"no port to protect for {missing}")

    draw = built.drawing
    top_y = max(built.ports[name][2] for name in placed)
    base = top_y + gap + SIDE / 2

    for name, (_face, x, y) in ((n, built.ports[n]) for n in placed):
        row = placed.index(name) % 2
        iy = base + row * ROW_GAP
        island(draw, x, iy)
        # up to metal2, which is where every one of these ports surfaces, and
        # which is still BELOW met3 -- so the junction is attached by the time
        # the offending layer is etched, which is the whole requirement.
        draw.square(x, iy, sky130.VIA1_SIDE, sky130.VIA1_GDS)
        draw.square(x, iy, LANDING, sky130.METAL2_GDS)
        draw.rect(
            x - REACH_WIDTH / 2,
            min(y, iy),
            x + REACH_WIDTH / 2,
            max(y, iy),
            sky130.METAL2_GDS,
        )

    highest = base + ROW_GAP * (1 if len(placed) > 1 else 0)
    implant(
        draw,
        min(built.ports[n][1] for n in placed),
        base,
        max(built.ports[n][1] for n in placed),
        highest,
    )
    return highest + SIDE / 2 + IMPLANT_ENCLOSURE - top_y


def implant(draw, x0: float, y0: float, x1: float, y1: float) -> None:
    """One n+ implant over every island in the band.

    An implant carries no connectivity, so one shape over the lot is the same
    device as twelve shapes over one each -- and it is the only one of the two
    that does not put two implant edges 0.05 um apart.
    """
    import sky130

    pad = SIDE / 2 + IMPLANT_ENCLOSURE
    draw.rect(x0 - pad, y0 - pad, x1 + pad, y1 + pad, sky130.NSDM_GDS)


def no_nwell_over(path, y_from: float) -> bool:
    """Is the band's strip free of n-well? The island is a diode only if it is."""
    import klayout.db as db

    import sky130

    layout = db.Layout()
    layout.read(str(path))
    top = layout.top_cell()
    well = db.Region(top.begin_shapes_rec(layout.layer(*sky130.NWELL_GDS)))
    strip = db.Region(
        db.Box(
            db.DBox(top.dbbox().left, y_from, top.dbbox().right, top.dbbox().top).to_itype(
                layout.dbu
            )
        )
    )
    return (well & strip).is_empty()
