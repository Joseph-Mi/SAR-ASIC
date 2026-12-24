"""Contacted bottom plates, row channels and binary-branch output trunks.

Contract: only the selected row track receives a via; crossing a different
branch's track on another metal layer does not create a connection.
"""

from __future__ import annotations

import plates
import sky130
from array_geometry import bottom_offset, metal1_width, metal2_width, track_pitch
from array_place import Placement, lane_ranks


def branch_label(branch: int, n_bits: int) -> str:
    """Name the weighted bottom terminals and the terminating bottom terminal."""
    return plates.branch_label(branch, n_bits)


def rectangle(cell, lower, upper, spec):
    import gdspy

    cell.add(gdspy.Rectangle(lower, upper, layer=spec[0], datatype=spec[1]))


def square(cell, x, y, side, spec):
    half = side / 2
    rectangle(cell, (x - half, y - half), (x + half, y + half), spec)


def _contact_half() -> float:
    """Half the bottom-contact landing, metal3 enclosure included."""
    return sky130.VIA2_SIDE / 2 + sky130.VIA2_METAL3_ENCLOSURE


def contact_tab_left() -> float:
    """The left edge of the bottom-contact tab.

    One definition, because `add_dummy_short` lands a via3 on this tab and the
    first version of it restated the geometry instead of reading it -- it took
    the tab's left edge to be `-bottom_offset()`, which is 0.24, where the tab
    actually reaches `-bottom_offset() - _contact_half()`, 0.405. The via3
    landed 0.165 to the right of where it was meant to, which put it across
    `x = 0` and through capm, shorting every dummy's bottom plate to its own
    upper plate. DRC passed it. The lesson is the repository's own: the defect
    was not a wrong number, it was two places stating one.
    """
    return -bottom_offset() - _contact_half()


def add_bottom_contact(cell, side: float) -> None:
    """Reach metal2 outside capm without punching through the capacitor."""
    x, y = -bottom_offset(), side / 2
    half = _contact_half()
    rectangle(cell, (contact_tab_left(), y - half), (0, y + half), sky130.MIM_GDS_BOTTOM)
    square(cell, x, y, sky130.VIA2_SIDE, sky130.VIA2_GDS)
    square(cell, x, y, metal2_width(), sky130.METAL2_GDS)


def add_dummy_short(cell, side: float) -> None:
    """Short a dummy's two plates to each other, on metal4.

    A dummy carries no charge, so both of its plates belong on one net: the
    ratio of the two plates' antenna areas is then exactly one, which is the
    quantity plasma-charging damage actually follows (`plates.DUMMY_TIE`), and
    183 pieces of floating metal4 beside the upper plate's spine become a
    grounded shield instead.

    There is no via from capm down to metal3 -- via3 only ever goes up -- so
    the short is made above: a second via3 lands on the bottom plate's own
    metal3 and a metal4 strap carries it to the upper pad the cell already
    has.

    Where it can go is forced. The bottom plate's `MIM_PLATE_ENCLOSURE` ring
    is 0.14 wide and a via3 there would need 0.14 clear of capm plus its own
    width plus an enclosure, so the ring cannot host it. What can is the
    bottom *contact* tab, which `add_bottom_contact` already runs out to
    `bottom_offset()`.

    The tab has to grow for it, and only in one direction. Taller is free;
    **wider is not**, and that is measured rather than reasoned: `pitch_x`
    leaves the existing tab 1.345 um from the neighbouring plate against
    Magic's `MIM_METAL_SPACING` of 1.34, which is 0.005 um -- one grid step --
    of margin. Widening the tab by 0.195 um to get a roomier landing produced
    830 Magic `capm.11` errors, and KLayout passed the same geometry because
    its own `capm.11` is 0.5. So the deck that is this rule's authority is the
    only one that sees it, which is `tech/sky130.py`'s "the strictest is also
    the corroborated one" applied to a real mistake.
    """
    left, y = contact_tab_left(), side / 2
    # Two adjacent edges of this landing are deficient at the contact tab's own
    # height, so `via3.5`'s corner enclosure is what sets it, not the ordinary
    # one. 0.19 against the contact's 0.165.
    half = sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL3_ENCLOSURE_CORNER
    centre = left + sky130.VIA3_METAL3_ENCLOSURE + sky130.VIA3_SIDE / 2
    rectangle(cell, (left, y - half), (0.0, y + half), sky130.MIM_GDS_BOTTOM)
    square(cell, centre, y, sky130.VIA3_SIDE, sky130.MIM_GDS_CONTACT)
    strap = centre - sky130.VIA3_SIDE / 2 - sky130.VIA3_METAL4_ENCLOSURE
    rectangle(cell, (strap, y - half), (side / 2, y + half), sky130.MIM_GDS_UPPER)


def route_dummy_tie(top, drawn: Placement) -> None:
    """Bring every edge and filler dummy to one net, as a ring.

    A ring rather than a track per row, and the difference is 7.9x of metal
    under the plates: 586 um in three segments against 4627 um in seventeen.
    Two metal2 spines on the dummy columns' own contact x merge with the pads
    `add_bottom_contact` already draws there, so the columns cost no new
    landings at all; the two all-dummy rows take one metal1 track each; and
    the eleven interior fillers take one short segment to the right spine.

    What it must not do is take a lane of its own. The row pitch is exactly
    `ROW_LANES` track pitches, so a lane index equal to that count lands *on
    the next row's lane zero* -- same layer, same y, no gap. That shorts every
    dummy to a branch, and it is DRC-clean, because two metal1 wires of equal
    width at one y merge rather than violate a spacing. It was built and
    extracted before it was believed.

    So the tie borrows a free *reserved* lane: the branches take ranks
    0..k-1, leaving lane k. That used to be guaranteed by slack -- eleven
    lanes reserved against a busiest row of eight -- and the slack is now one
    lane rather than three, so it is checked instead of assumed. `lane_ranks`
    refuses the placement and this function refuses the row.
    """
    import gdspy

    side = drawn.side
    half1, half2 = metal1_width() / 2, metal2_width() / 2
    rows, columns = {}, {}
    for unit in drawn.units:
        rows.setdefault(unit.row, []).append(unit)
        columns.setdefault(unit.column, []).append(unit)
    far_edge = max(u.x for u in drawn.units) + side
    trunk = far_edge + sky130.MIM_METAL_SPACING + (drawn.n_bits + 2) * track_pitch()

    # The two dummy columns, as metal2 spines over the contacts already there.
    for column in (0, drawn.columns - 1):
        units = columns[column]
        x = units[0].x - bottom_offset()
        low = min(u.y for u in units) + side / 2
        high = max(u.y for u in units) + side / 2
        rectangle(top, (x - half2, low - half2), (x + half2, high + half2), sky130.METAL2_GDS)

    # The two all-dummy rows, on the plate centre -- the lane furthest from
    # both neighbours, and the only choice in row 0, whose lowest lane would
    # otherwise sit below the array's own origin.
    lanes = []
    for row in (0, drawn.rows - 1):
        units = rows[row]
        lane = units[0].y + side / 2
        lanes.append(lane)
        for unit in units:
            x = unit.x - bottom_offset()
            square(top, x, lane, sky130.VIA1_SIDE, sky130.VIA1_GDS)
            square(top, x, lane, metal1_width(), sky130.METAL1_GDS)
        left = units[0].x - bottom_offset()
        rectangle(
            top, (left - half1, lane - half1), (trunk + half1, lane + half1), sky130.METAL1_GDS
        )
        square(top, trunk, lane, sky130.VIA1_SIDE, sky130.VIA1_GDS)

    # The interior fillers, out to the right spine on that row's free lane.
    #
    # Interior in *both* axes, which is the whole of this selection and was
    # wrong in the first version: picking interior columns alone also picks
    # every unit of the all-dummy rows, so the group spanned three rows, took
    # the first one's identity, and gave each row-15 filler a metal2 stub
    # running the full height of the array down to row 0's lane -- through the
    # contact pad of every electrical unit in its column. That shorted all
    # eleven branches into one net and DRC passed it, because a stub landing
    # on a pad is a connection and not a spacing error. Grouped by row, so a
    # future placement with fillers on several rows stays correct rather than
    # merely working.
    interior = [
        unit
        for unit in drawn.units
        if unit.slot is None
        and 0 < unit.column < drawn.columns - 1
        and 0 < unit.row < drawn.rows - 1
    ]
    by_row: dict[int, list] = {}
    for unit in interior:
        by_row.setdefault(unit.row, []).append(unit)
    for row, filler in by_row.items():
        edge = next(u for u in rows[row] if u.column == drawn.columns - 1)
        used = {u.branch for u in rows[row] if u.slot is not None}
        # The branches take ranks 0..len(used)-1, so the first free lane is
        # exactly len(used). `next` over a range used to supply this and would
        # fall through to StopIteration -- or worse, with the old global
        # indexing, silently pick a lane the row's own pitch does not reserve.
        free = len(used)
        if free >= drawn.lanes:
            raise ValueError(
                f"row {row} holds {len(used)} branches and has no free lane "
                f"for its dummy tie among the {drawn.lanes} reserved; a tie on "
                f"lane {drawn.lanes} lands on the next row's lane zero and "
                f"shorts every dummy to a branch"
            )
        lane = filler[0].y + side / 2 + (free - (drawn.lanes - 1) / 2) * track_pitch()
        for unit in [*filler, edge]:
            x, y = unit.x - bottom_offset(), unit.y + side / 2
            rectangle(
                top,
                (x - half2, min(y, lane) - half2),
                (x + half2, max(y, lane) + half2),
                sky130.METAL2_GDS,
            )
            square(top, x, lane, sky130.VIA1_SIDE, sky130.VIA1_GDS)
            square(top, x, lane, metal1_width(), sky130.METAL1_GDS)
        rectangle(
            top,
            (min(u.x for u in filler) - bottom_offset() - half1, lane - half1),
            (edge.x - bottom_offset() + half1, lane + half1),
            sky130.METAL1_GDS,
        )

    # The trunk, and the terminal that makes it a port rather than a label.
    rectangle(
        top,
        (trunk - half2, min(lanes) - half2),
        (trunk + half2, max(lanes) + half2),
        sky130.METAL2_GDS,
    )
    square(top, trunk, min(lanes), metal2_width(), sky130.METAL2_PIN_GDS)
    top.add(
        gdspy.Label(
            plates.DUMMY_TIE,
            (trunk, min(lanes)),
            layer=sky130.METAL2_LABEL_GDS[0],
            texttype=sky130.METAL2_LABEL_GDS[1],
        )
    )


def route_bottom(top, drawn: Placement) -> None:
    """Collect branch tracks on metal1 and join rows through metal2 trunks."""
    import gdspy

    channels = {}
    for unit in drawn.units:
        if unit.slot is not None:
            channels.setdefault((unit.row, unit.branch), []).append(unit)
    far_edge = max(u.x for u in drawn.units) + drawn.side
    trunks = {}
    ranks = lane_ranks(drawn)
    for (row, branch), units in channels.items():
        # The lane is the branch's rank within this row, so a row draws only
        # as many tracks as it holds branches. The trunk below is still indexed
        # by the branch number, because a trunk is per branch for the whole
        # array and every branch needs one of its own.
        rank = ranks[(row, branch)]
        lane = units[0].y + drawn.side / 2 + (rank - (drawn.lanes - 1) / 2) * track_pitch()
        trunk = far_edge + sky130.MIM_METAL_SPACING + (branch + 1) * track_pitch()
        trunks.setdefault(branch, []).append(lane)
        half = metal2_width() / 2
        for unit in units:
            x, y = unit.x - bottom_offset(), unit.y + drawn.side / 2
            rectangle(
                top,
                (x - half, min(y, lane) - half),
                (x + half, max(y, lane) + half),
                sky130.METAL2_GDS,
            )
            square(top, x, lane, sky130.VIA1_SIDE, sky130.VIA1_GDS)
            square(top, x, lane, metal1_width(), sky130.METAL1_GDS)
        half = metal1_width() / 2
        left = min(u.x for u in units) - bottom_offset()
        rectangle(top, (left - half, lane - half), (trunk + half, lane + half), sky130.METAL1_GDS)
        square(top, trunk, lane, sky130.VIA1_SIDE, sky130.VIA1_GDS)
    for branch, lanes in trunks.items():
        x = far_edge + sky130.MIM_METAL_SPACING + (branch + 1) * track_pitch()
        half = metal2_width() / 2
        rectangle(
            top, (x - half, min(lanes) - half), (x + half, max(lanes) + half), sky130.METAL2_GDS
        )
        square(top, x, min(lanes), metal2_width(), sky130.METAL2_PIN_GDS)
        top.add(
            gdspy.Label(
                branch_label(branch, drawn.n_bits),
                (x, min(lanes)),
                layer=sky130.METAL2_LABEL_GDS[0],
                texttype=sky130.METAL2_LABEL_GDS[1],
            )
        )
