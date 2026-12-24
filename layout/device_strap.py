"""Parallel a fingered device's fingers, which Magic's gencell does not do.

A gencell asked for `nf` fingers draws one transistor per gate and shares a
diffusion between neighbours, so what comes out is `nf` devices in **series**,
not in parallel. Paralleling them means tying every even diffusion together
and every odd one together, and until something does, the cell is a different
circuit from the one the netlist asks for -- which is not a DRC error, because
nothing overlaps wrongly and nothing is too close.

Two facts about the cell, both measured off a generated `nf=4` device rather
than assumed (`build/strap/look.py`, `build/strap/bars.py`):

* **There are `nf + 1` diffusions and only `nf` ports.** For four fingers the
  labels are `D0 S1 D2 S3` at x -0.96, -0.48, 0.0, 0.48, and the fifth bar at
  +0.96 carries no label at all. It is the one the extraction reports as a
  dangling internal node, and it is always the last one, so a strap that works
  from the ports alone leaves exactly one finger's worth of the device out.
  This module works from the **geometry**, so the unported bar is strapped
  like any other.
* **Metal1 is already spoken for, and that is what makes this subtle.** The
  gencell is asked for `viasrc 100 viadrn 100`, so it has already carried
  every diffusion up to metal1 as a full-height bar 0.23 um wide. The first
  version of this module put its rails on metal1 and shorted all five
  together -- the extraction read `Xdev0 g g g VSUBS`, one net for drain,
  gate and source. Metal1 is one layer and a crossing is a short, which is
  the same sentence the comparator's capacitor straps had to learn, there
  about metal4 and three nets.

So the rails go on **metal2**, with one via1 onto every bar of its own parity
and none onto the other's. The bar is 0.23 um against a via1 landing that
wants 0.26, which is legal because the rule asks for enclosure on two
opposite sides and the bar is microns tall in the other direction -- the way
the standard cells land via1 on a narrow bar.
"""

from __future__ import annotations

import sky130

#: A metal2 rail wide enough to enclose one via1 on every side.
RAIL_WIDTH = sky130.VIA1_SIDE + 2 * sky130.VIA1_METAL2_ENCLOSURE

#: How tall the horizontal rail is drawn, which is **not** the stub's
#: width. A via2 climbing off the rail wants 0.085 of metal2 round it and
#: the via1-sized rail gives 0.060, so the riser's landing pad protruded
#: 0.025 below the rail -- and beside a stub hanging off the same rail
#: that left a 0.005 um slot, which `met2.2` reports as a notch rather
#: than as a spacing. Making the rail the taller of the two means the pad
#: sits inside it and the slot cannot form.
#:
#: The *stubs* stay at `RAIL_WIDTH`. They run on the bar pitch, and
#: widening them to 0.370 would put a drain stub 0.110 from the source
#: stub beside it against the same 0.140.
RAIL_HEIGHT = max(
    sky130.VIA1_SIDE + 2 * sky130.VIA1_METAL2_ENCLOSURE,
    sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL2_ENCLOSURE_ADJACENT,
)

#: Clear space kept between the two rails. The process minimum, and no more:
#: the rails sit within the device's own height and a finger half a
#: micrometre wide has very little of it to spend.
RAIL_GAP = sky130.METAL2_SPACING

#: How tall a metal1 shape has to be to be one of the device's diffusion
#: bars rather than part of its gate strapping. The bars run the finger's
#: whole height and everything else the cell draws on metal1 is a stub
#: near the gate rail, so any threshold between the two separates them;
#: this one is expressed as a fraction of the finger so it holds at every
#: width rather than at the one it was measured on.
BAR_FRACTION = 0.75


def diffusion_bars(cell) -> list[tuple[float, float, float]]:
    """The source/drain bars of a device cell, left to right.

    Each as `(x centre, y bottom, y top)`, read off **metal1**, which is
    where the gencell has already taken them. A bar runs the finger's whole
    height; the cell's other metal1 is gate stubs at the rail, so the two are
    separated by height and not by position, and nothing here needs to know
    which the cell drew first or what it called them.

    `width` is the finger's width, which is the bar's own height: measured on
    a generated device, a 4 um finger has bars spanning y -2.000..2.000.
    """
    polys = cell.get_polygons(by_spec=True).get(sky130.METAL1_GDS, [])
    if not polys:
        raise ValueError("the device cell draws no metal1: nothing to strap")
    tallest = max(poly[:, 1].max() - poly[:, 1].min() for poly in polys)
    bars = []
    for poly in polys:
        y0, y1 = poly[:, 1].min(), poly[:, 1].max()
        if (y1 - y0) >= BAR_FRACTION * tallest:
            bars.append(((poly[:, 0].min() + poly[:, 0].max()) / 2, y0, y1))
    return sorted(bars)


def rail_heights(bars) -> tuple[float, float]:
    """Where the two rails sit, as y centres, drain first.

    Pushed to the ends of the diffusion so the middle of the device stays
    clear, and refused outright when the finger is too short to hold both --
    rather than drawn overlapping, which would short the two rails into one
    and pass every DRC deck, exactly as the comparator's first strap scheme
    did on three nets at once.
    """
    low = max(bar[1] for bar in bars)
    high = min(bar[2] for bar in bars)
    inset = RAIL_WIDTH / 2
    drain, source = high - inset, low + inset
    if drain - source < RAIL_WIDTH + RAIL_GAP:
        raise ValueError(
            f"a finger {high - low:.3f} um tall cannot hold two rails: "
            f"{RAIL_WIDTH:.3f} um each and {RAIL_GAP:.3f} um apart "
            f"needs {2 * RAIL_WIDTH + RAIL_GAP:.3f} um"
        )
    return drain, source


def strap(top, cell, origin, rectangle) -> dict:
    """Draw both rails and their vias over a placed device.

    `origin` is where the device cell was placed, `rectangle` the caller's own
    shape writer so this module draws nothing itself. Returns each rail's span
    and the bars it took, so the caller can land a route on it and a test can
    count what was tied.
    """
    bars = diffusion_bars(cell)
    if len(bars) < 2:
        raise ValueError(f"{len(bars)} diffusion bars: this is not a fingered device")
    drain_y, source_y = rail_heights(bars)
    half = RAIL_WIDTH / 2
    rails = {}
    for name, offset, parity in (("drain", drain_y, 0), ("source", source_y, 1)):
        mine = [bar for i, bar in enumerate(bars) if i % 2 == parity]
        xs = [origin[0] + bar[0] for bar in mine]
        y = origin[1] + offset
        rectangle(
            top,
            (min(xs) - half, y - half),
            (max(xs) + half, y + half),
            sky130.METAL2_GDS,
        )
        side = sky130.VIA1_SIDE / 2
        # The bar is 0.23 um wide and a via1 wants 0.055 um of metal1 round
        # it, which leaves 0.04 -- so every via needs a landing pad widening
        # its own bar locally. Measured as `via.4a`, ten errors for five
        # vias, two sides each: the deck enforces both, and the guess that
        # enclosure on two opposite sides would do was wrong. The pad is
        # 0.29 um on the 0.48 um bar pitch, so it still clears its
        # neighbours by 0.22 against a 0.14 minimum.
        pad = sky130.via1_landing() / 2
        for x, bar in zip(xs, mine, strict=True):
            # Widen the whole bar rather than patch it at the via. A square
            # pad on a narrower bar is 0.03 um wider than what it sits on,
            # and the step at its corners is a notch: Magic reads it as
            # `via.5a - via.4a`, metal1 overlap under 0.03 in one
            # direction, while all four KLayout decks call the same shapes
            # clean. Widening over the bar's whole height leaves one
            # rectangle and no step, and still clears the next bar by 0.19
            # on a 0.48 um pitch against a 0.14 minimum.
            rectangle(
                top,
                (x - pad, origin[1] + bar[1]),
                (x + pad, origin[1] + bar[2]),
                sky130.METAL1_GDS,
            )
            rectangle(top, (x - side, y - side), (x + side, y + side), sky130.VIA1_GDS)
        rails[name] = {"y": y, "x": (min(xs), max(xs)), "bars": len(mine)}
    return rails


#: Clear space between a device's own metal1 and an outside rail's metal2.
#: They are different layers, so this is not a spacing rule -- it is room
#: for the stub's own via landing to sit clear of the device edge.
OUTSIDE_GAP = sky130.METAL2_SPACING


def outside_rail_offsets(bars) -> tuple[float, float]:
    """Where the two rails sit when they cannot sit on the device.

    `rail_heights` puts both rails inside the finger and refuses when the
    finger is too short -- which it is for anything at or below about
    0.78 um, and the input switches' nfet unit is 0.5. So the rails go
    above and below instead, and the finger's height stops being a
    constraint on strapping at all.

    Returned as offsets from the device's own origin, drain first, matching
    `rail_heights` so a caller can swap one for the other.
    """
    low = max(bar[1] for bar in bars)
    high = min(bar[2] for bar in bars)
    reach = RAIL_WIDTH / 2 + OUTSIDE_GAP
    return high + reach, low - reach


def outside_reach() -> float:
    """How far past the device the rails and their stubs extend, one side."""
    return RAIL_WIDTH + OUTSIDE_GAP


def strap_outside(top, cell, origin, rectangle) -> dict:
    """Parallel a device's fingers with the rails above and below it.

    One via per bar as `strap` does, but the metal2 runs *out* of the
    device to its rail instead of along it: even bars stub up, odd bars
    stub down. Two neighbouring stubs of opposite parity sit a bar pitch
    apart -- 0.48 um, 0.16 of it clear between 0.32 um stubs, against
    metal2's 0.14 -- so the two rails never meet, which is the one way this
    can go wrong and the way the comparator's capacitor straps went wrong:
    metal2 is one layer and a crossing is a short that no DRC deck reports.
    """
    bars = diffusion_bars(cell)
    if len(bars) < 2:
        raise ValueError(f"{len(bars)} diffusion bars: this is not a fingered device")
    if len(bars) == 2:
        return _single_finger(top, bars, origin, rectangle)
    drain_y, source_y = outside_rail_offsets(bars)
    half = RAIL_WIDTH / 2
    side = sky130.VIA1_SIDE / 2
    pad = sky130.via1_landing() / 2
    rails = {}
    for name, offset, parity in (("drain", drain_y, 0), ("source", source_y, 1)):
        mine = [bar for i, bar in enumerate(bars) if i % 2 == parity]
        if not mine:
            raise ValueError(f"no bars of parity {parity}: nothing to tie to {name}")
        xs = [origin[0] + bar[0] for bar in mine]
        y = origin[1] + offset
        tall = RAIL_HEIGHT / 2
        rectangle(top, (min(xs) - half, y - tall), (max(xs) + half, y + tall), sky130.METAL2_GDS)
        for x, bar in zip(xs, mine, strict=True):
            # The via lands at the bar's own middle, which is the only place
            # the metal1 it needs exists; the stub then carries metal2 from
            # there out to the rail.
            via_y = origin[1] + (bar[1] + bar[2]) / 2
            rectangle(
                top,
                (x - pad, origin[1] + bar[1]),
                (x + pad, origin[1] + bar[2]),
                sky130.METAL1_GDS,
            )
            rectangle(top, (x - side, via_y - side), (x + side, via_y + side), sky130.VIA1_GDS)
            lo, hi = sorted((via_y, y))
            rectangle(top, (x - half, lo - half), (x + half, hi + half), sky130.METAL2_GDS)
        rails[name] = {"y": y, "x": (min(xs), max(xs)), "bars": len(mine)}
    if abs(rails["drain"]["y"] - rails["source"]["y"]) < RAIL_WIDTH + RAIL_GAP:
        raise ValueError("the two outside rails are closer than they may be drawn")
    return rails


#: The narrowest metal2 a via1 may sit in, across the via.
#:
#: Not `RAIL_WIDTH`. `via.5a` and `m2.5` want 0.085 on one horizontal *and*
#: one vertical edge, with 0.055 elsewhere, so the smallest landing is
#: `0.15 + 0.085 + 0.055` across and not `0.15 + 2 * 0.085` -- which
#: `tech/sky130.py` records having cost a layout once by being read as
#: all-round.
NARROW_WIDTH = sky130.VIA1_SIDE + sky130.VIA1_METAL2_ENCLOSURE + sky130.VIA1_METAL2_ENCLOSURE_MIN


def _single_finger(top, bars, origin, rectangle) -> dict:
    """Bring a one-finger device's two diffusions out to the rail heights.

    There is nothing to parallel here -- one drain, one source -- but both
    still have to leave the device, and this is the tightest geometry in
    the block: a single-finger cell draws its two diffusions **0.44 um**
    apart where a multi-finger one uses 0.48. Two 0.32 um stubs on that
    pitch sit 0.12 apart against met2.2's 0.14, which is exactly the four
    error pairs the four single-finger devices produced.

    What makes it fit is the asymmetry of the enclosure rule. A stub
    `NARROW_WIDTH` across is legal if the 0.085 edge is one side and the
    0.055 edge the other, so pointing each stub's narrow side at its
    neighbour leaves `0.44 - 0.26 = 0.18` between them -- clear of 0.14 by
    a margin rather than by a hundredth, which is what simply narrowing
    both to 0.29 symmetrically would have left.
    """
    drain_y, source_y = outside_rail_offsets(bars)
    wide = sky130.VIA1_SIDE / 2 + sky130.VIA1_METAL2_ENCLOSURE
    narrow = sky130.VIA1_SIDE / 2 + sky130.VIA1_METAL2_ENCLOSURE_MIN
    side = sky130.VIA1_SIDE / 2
    pad = sky130.via1_landing() / 2
    rails = {}
    # bars are sorted left to right, so the drain's neighbour is on its
    # right and the source's on its left.
    for name, bar, offset, facing in (
        ("drain", bars[0], drain_y, +1),
        ("source", bars[1], source_y, -1),
    ):
        x = origin[0] + bar[0]
        y = origin[1] + offset
        via_y = origin[1] + (bar[1] + bar[2]) / 2
        lo_x, hi_x = (x - wide, x + narrow) if facing > 0 else (x - narrow, x + wide)
        rectangle(
            top,
            (x - pad, origin[1] + bar[1]),
            (x + pad, origin[1] + bar[2]),
            sky130.METAL1_GDS,
        )
        rectangle(top, (x - side, via_y - side), (x + side, via_y + side), sky130.VIA1_GDS)
        lo, hi = sorted((via_y, y))
        rectangle(top, (lo_x, lo - RAIL_WIDTH / 2), (hi_x, hi + RAIL_WIDTH / 2), sky130.METAL2_GDS)
        rails[name] = {"y": y, "x": (x, x), "bars": 1}
    return rails


def gate_strap_offset(cell) -> float:
    """Where the cell presents its gates, as an offset from its origin.

    The PDK's `conn_gates` paints `li` and `m1` from each gate contact out
    to its neighbours, which puts a strap above the diffusion and another
    below it -- the gate contacts alternate sides, so both exist and both
    carry the same net. This returns the upper one.

    Measured off the cell rather than derived from `w`, because the two
    flavours put it in different places: the nfet's sits at +0.525 of its
    origin and the pfet's at +0.820, following each one's own finger
    width, and a router that computed it would be rederiving the
    generator's arithmetic from the outside.
    """
    bars = diffusion_bars(cell)
    above = max(bar[2] for bar in bars)
    straps = [
        poly
        for poly in cell.get_polygons(by_spec=True).get(sky130.METAL1_GDS, [])
        if poly[:, 1].min() > above
    ]
    if not straps:
        raise ValueError("the cell draws no metal1 above its diffusion: no gate strap")
    widest = max(straps, key=lambda p: p[:, 0].max() - p[:, 0].min())
    return (widest[:, 1].min() + widest[:, 1].max()) / 2
