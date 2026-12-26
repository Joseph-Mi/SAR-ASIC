"""Fold the input switches into segments and pack them into rows.

The comparator's placer gives one row per flavour, which is right for
seventeen devices of a few micrometres each. This block is twenty-two
devices totalling 1536 um of channel, and `drawn_fingers` folds every
branch's `m` copies into fingers of one device -- so `inp9` draws as 512
fingers in a cell **246.41 um wide and 2.01 um tall**, and the eleven pfets
in one row come to 498.59 um against a strip 334.88 um wide.

**That is an aspect ratio, not an area.** The devices measure 1708 um2 of
drawn cell against the strip's 32,068 -- 5.3% of it.

**And the fold is not what makes it fit, which the first draft of this
module claimed.** Wrapping the rows is: unfolded, the widest cell is
246.41 um, inside the strip's 334.88, and the block packs at 246.41 x
55.85 um. A mutation making `fold` return its input passed the test that
asserted otherwise, because the assertion was false.

What the fold does is **trade width for height**, 246.41 x 55.85 um
becoming 105.73 x 67.88 -- 2.3 times narrower for twelve rows instead of
ten. That trade is worth making because width is the axis the array (~97
um of the 334.88) and the DAC switches are short of, and height is what
this strip has spare. It also takes the worst cell from 173.5:1 to 22.0:1,
which is the difference between a shape something can be routed to and a
sliver.

**Folding is what a wide device gets anyway**, and three of the four usual
reasons apply here. Aspect ratio, above. Gate resistance -- one 512 um poly
strip is a distributed RC where 512 short fingers are not. And junction
capacitance, because adjacent fingers share a source/drain diffusion: that
sharing is the 1.97x `switch_study` measures between the netlist's separate
devices and any folded drawing. What it costs is the end diffusions each
new segment adds back, which is measured here rather than assumed small.

**What the fold does not touch is the axis that decided the drawing.**
`switch_study` chose the finger width -- the unit, 1.0 um on the pfet and
0.5 on the nfet -- on on-resistance, by 3.84x. A segment keeps `w` and
changes only how many fingers sit in one cell, so `finger_width` is
identical and R is identical. The fold is free on the deciding axis, which
is why it can be settled on geometry alone.

**The segments are electrically one device**: same four nets, in parallel,
and netgen's own parallel reduction is what has to agree. That is the
pattern `comparator_layout.segments` already uses for the matched pair, and
LVS asserts it rather than this module claiming it.

**Order within a row is branch order, and matching is not the reason.**
These switches match nothing -- DD-11 is explicit that the input switches'
charge dump lands on bottom plates that are about to be driven to VREF or
ground anyway, so it never reaches the sample, which is the entire argument
for sealing the top plate first. What does matter is that each branch's
switch sits near its own capacitor columns, so physical order follows
electrical order and the bottom-plate wires stay short.
"""

from __future__ import annotations

import dataclasses

import comparator_layout
import device_strap
import input_switch_guard as guard
import sky130

#: Fingers in one segment. A power of two, because every branch's `m` is
#: one (1 through 512, and the dummy at 1), so every branch divides exactly
#: and no segment is a remainder of a different width from its siblings.
#:
#: 64 is where the widest segment stops being a sliver: `inp9` goes from
#: 246.41 um in one cell to about 31 um in eight, an aspect ratio of 15:1
#: rather than 123:1. Smaller segments would be squarer still and cost more
#: end diffusion; `segment_junction` reports that trade rather than this
#: comment asserting where it lands.
MAX_FINGERS = 64

#: How wide a row may get before the next segment starts a new one. Not the
#: strip's own 334.88 um: the array takes about 97 of that and the block
#: has to leave room beside it, and a block three times as wide as it is
#: tall is as awkward to route into as the sliver it replaced.
ROW_WIDTH = 120.0


def fold(devices, max_fingers: int = MAX_FINGERS) -> tuple:
    """Split each device into parallel segments of at most `max_fingers`.

    `m` is what moves; `w` and `nf` are untouched, so every segment has the
    same `finger_width` as the device it came from and the same as its
    siblings. A device already inside the bound is returned unsplit and
    unrenamed -- renaming it would make a one-segment device look like a
    fold in the extracted netlist for no reason.
    """
    out = []
    for device in devices:
        if device.drawn_fingers <= max_fingers:
            out.append(device)
            continue
        count, rest = divmod(device.m, max_fingers)
        if rest:
            raise ValueError(
                f"{device.name} has m={device.m}, which {max_fingers} does not divide; "
                "a remainder segment would be a different width from its siblings and "
                "the fold would stop being uniform"
            )
        for index in range(count):
            out.append(dataclasses.replace(device, name=f"{device.name}_{index}", m=max_fingers))
    return tuple(out)


def branch_order(name: str) -> tuple:
    """Sort key putting branch 0 first and the dummy last, segments in order.

    `in9_3` sorts by its branch and then its segment, so a row reads along
    the array the way the bus does.
    """
    base, _, segment = name.partition("_")
    digits = "".join(c for c in base if c.isdigit())
    return (0 if digits else 1, int(digits) if digits else 0, int(segment or 0))


def escape_gap(previous, name, gap: float, escape: float, gate_net) -> float:
    """The gap to leave before `name`, given what sits to its left.

    Two segments of one branch carry **one gate net**, so the boundary
    between them needs no riser and the plain device pitch is right. A
    boundary between two different gate nets is the only place a riser can
    escape, so it gets `escape` instead.

    `gate_net` of `None` returns the plain pitch for every boundary, which
    is what the input switches want and is why this is a no-op for them:
    that block has two gate nets over twenty-two devices and every row
    carries one of them, so no boundary inside a row is ever a net
    boundary. Passing the map is what makes a block pay for escapes, and
    not passing it leaves the drawn block byte-identical.
    """
    if previous is None or gate_net is None or not escape:
        return gap
    if gate_net.get(previous) == gate_net.get(name):
        return gap
    return max(gap, escape)


def pack(
    devices,
    sizes,
    row_width: float = ROW_WIDTH,
    escape: float = 0.0,
    gate_net=None,
    share_rings=(),
) -> tuple[dict, dict]:
    """Assign every segment a row and an x, and give each row its baseline.

    Returns `(placed, baseline)` in exactly the shape
    `comparator_layout.tcl` wants: `placed[name] = (row key, x)` and
    `baseline[row key] = y`. The row key is the flavour and an index, so a
    block of one row per flavour produces `n0` and `p0` and reads the same
    way as the comparator's `n` and `p`.

    The flavours do not share a row. They cannot: a pfet row sits in an
    n-well and an nfet row does not, and `nwell.4` would oblige a ring
    between them anyway.
    """
    placed: dict[str, tuple[str, float]] = {}
    # A pfet row's segments cannot sit at the plain device pitch. Each
    # gencell carries its own n-well, and `nwell.2a` says two wells closer
    # than 1.27 um must instead be one -- so at `DIFFTAP_SPACING` the row
    # draws fifteen spacing errors, one per gap, which is how this was
    # found. Spacing them is the fix a placement can make; merging the row
    # into a single well is the ring's job and belongs with the routing.
    gaps = {
        "n": comparator_layout.DEVICE_GAP,
        "p": max(comparator_layout.DEVICE_GAP, sky130.NWELL_SPACING),
    }
    rows: list[tuple[str, list[str]]] = []
    for kind in ("n", "p"):
        row: list[str] = []
        x = 0.0
        previous = None
        for device in sorted(
            (d for d in devices if d.kind == kind), key=lambda d: branch_order(d.name)
        ):
            width = sizes[device.name][0]
            before = escape_gap(previous, device.name, gaps[kind], escape, gate_net)
            step = width if not row else before + width
            if row and x + step > row_width:
                rows.append((kind, row))
                row, x, previous, before = [], 0.0, None, 0.0
                step = width
            if row:
                x += before
            placed[device.name] = (f"{kind}{sum(1 for k, _ in rows if k == kind)}", x)
            x += width
            row.append(device.name)
            previous = device.name
        if row:
            rows.append((kind, row))

    # Which rows will share a ring with the row above. `share_rings` is the
    # set of flavour letters allowed to pair, not a flag, because the gap
    # a shared ring reclaims is **also a routing channel**: measured on the
    # DAC, sharing both ladder pairs takes its three ladder channels from
    # 6, 6, 8 metal4 tracks to 2, 6, 2, and 13 nets want one. So which
    # pairs to share is a trade against track demand and has to be
    # selectable.
    # Greedy over consecutive same-flavour rows, which is the same rule
    # `input_switch_guard.pair_rows` applies to the finished baseline -- the
    # two have to agree or the rings are drawn around a spacing nobody left
    # room for, so the agreement is asserted downstream rather than assumed.
    paired = [False] * len(rows)
    share = set(share_rings or ())
    index = 0
    while index + 1 < len(rows):
        kind = rows[index][0]
        if kind in share and kind == rows[index + 1][0]:
            paired[index] = True
            index += 2
        else:
            index += 1

    baseline: dict[str, float] = {}
    y = 0.0
    counts = {"n": 0, "p": 0}
    for position, (kind, names) in enumerate(rows):
        key = f"{kind}{counts[kind]}"
        counts[kind] += 1
        baseline[key] = y
        tallest = max(sizes[name][1] for name in names)
        if paired[position]:
            # This row shares its ring with the next, so neither the
            # allowance nor the row gap falls between them. What does is the
            # rails: `device_strap` runs them OUTSIDE each device, so the two
            # rows are held apart rail to rail and not implant to implant.
            y += tallest + 2 * device_strap.outside_reach() + device_strap.RAIL_GAP
        else:
            # Room for this row's guard ring on both sides and for the next
            # row's ring to clear it. Without the allowance the rings land on
            # their own devices, and for the pfet rows the clearance is
            # `nwell.2a` again -- the same 1.27 um that spaces the segments
            # along a row, binding vertically too.
            y += tallest + 2 * guard.ring_allowance(key) + guard.row_gap(key)
    # The row keys each segment was given, against the rows that got a
    # baseline -- not the segment names, which was the first version of
    # this check and compared two different kinds of string, so it fired on
    # every segment and said nothing about any of them.
    used = {key for key, _ in placed.values()}
    missing = used - set(baseline)
    if missing:
        raise ValueError(f"rows {sorted(missing)} hold segments but have no baseline")
    empty = set(baseline) - used
    if empty:
        raise ValueError(f"rows {sorted(empty)} have a baseline but hold nothing")
    return placed, baseline


def extent(placed, baseline, sizes) -> tuple[float, float]:
    """The block's width and height from the placement alone, micrometres.

    Computed from the map rather than from the written GDS, so a placement
    can be rejected before Magic spends a minute drawing it.
    """
    right = max(x + sizes[name][0] for name, (_, x) in placed.items())
    top = max(baseline[key] + sizes[name][1] for name, (key, _) in placed.items())
    return right, top


def segment_junction(devices, folded) -> tuple[float, float]:
    """What the fold costs in junction area on `vs`, um2, before and after.

    Each new segment gains its own pair of end diffusions, so folding adds
    junction back. This is the one quantity the fold is not free on, and it
    is reported rather than argued about.
    """
    import sky130

    def total(group):
        area = 0.0
        for d in group:
            g = sky130.mosfet(w=d.total_width, length=d.length, nf=d.drawn_fingers)
            area += g["ad"] + g["as"]
        return area

    return total(devices), total(folded)
