"""Wiring for the input switches, net by net, each checked by extraction.

The block arrives here as 44 four-terminal devices -- `device_strap` put
every segment's fingers in parallel and the PDK's own `conn_gates` joined
their gates -- and leaves as the 16 nets `input_switches.sch` declares.
What makes that tractable is a fact about the packing rather than about
the router: a row holds one flavour at one finger width, so **every
segment in a row presents its rails at the same two heights**. Anything
joining a row is therefore a horizontal run at a known y, and only
crossing between rows needs a layer of its own.

The layer budget, and it is tight because two layers are already spoken
for. metal1 is the gencell's diffusion bars, its gate straps and the
guard rings; metal2 is the strap rails. So metal3 carries what crosses
rows and metal4 the buses that gather it, and metal5 is forbidden by
`docs/floorplan.md`.

`vs` is the exception and needs neither. Every source rail in a row sits
at one height and they are all the same net, so one metal2 bar joins the
row; the rows are then joined by one metal2 spine clear of the devices.
Same layer throughout, no via anywhere, because a short between two
pieces of one net is not a short.
"""

from __future__ import annotations

import sky130
from array_bottom import rectangle as _rectangle

#: A metal2 run wide enough to be drawn, and to take a via2 later.
BAR_WIDTH = max(
    sky130.METAL2_WIDTH_MIN, sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL2_ENCLOSURE_ADJACENT
)

#: How far clear of the leftmost drawn shape the `vs` spine runs. The
#: spine is metal2 and so is every rail it must not touch, so this is a
#: real spacing and not a drawing preference.
SPINE_CLEARANCE = sky130.METAL2_SPACING + BAR_WIDTH


def rows_of(placed) -> dict:
    """Which segments sit in which row, in placement order."""
    rows: dict[str, list[str]] = {}
    for name, (row, _x) in placed.items():
        rows.setdefault(row, []).append(name)
    return rows


def rail_span(strapped, names, rail: str) -> tuple[float, float, float]:
    """The x range and the single y of one rail across a set of segments.

    Refuses a row whose segments disagree about the height, because that
    is the assumption the whole scheme rests on and it is cheap to check:
    a row of mixed finger widths would put two rails at two heights and a
    bar drawn at one of them would quietly miss the other.
    """
    rails = [strapped[name][rail] for name in names if strapped.get(name)]
    if not rails:
        raise ValueError(f"no {rail} rail among {sorted(names)}")
    heights = {round(r["y"], 6) for r in rails}
    if len(heights) != 1:
        raise ValueError(
            f"the {rail} rails of {sorted(names)} sit at {sorted(heights)}: "
            "a row must present one height or a bar cannot join it"
        )
    return (
        min(r["x"][0] for r in rails),
        max(r["x"][1] for r in rails),
        rails[0]["y"],
    )


def tie_sources(top, placed, strapped, left: float, rectangle=_rectangle) -> dict:
    """Join every segment's source rail into one net.

    One metal2 bar along each row, extended left to a common spine, and
    one metal2 spine joining the rows. The spine is clear of every device
    and every drain rail, so the only metal2 it meets is the bars it is
    there to meet.
    """
    spine_x = left - SPINE_CLEARANCE
    half = BAR_WIDTH / 2
    bars = {}
    for row, names in sorted(rows_of(placed).items()):
        lo, hi, y = rail_span(strapped, names, "source")
        rectangle(top, (spine_x - half, y - half), (hi, y + half), sky130.METAL2_GDS)
        bars[row] = (spine_x, hi, y)
    ys = [y for _, _, y in bars.values()]
    rectangle(
        top,
        (spine_x - half, min(ys) - half),
        (spine_x + half, max(ys) + half),
        sky130.METAL2_GDS,
    )
    return {"spine_x": spine_x, "rows": bars}
