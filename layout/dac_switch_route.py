"""Wiring for the DAC switches: a ladder and its logic, on one layer budget.

The block arrives as 227 placed cells in twelve guard-ringed row bands --
four of ladder and eight pairs of logic -- and has to leave as the 117 nets
`dac_switches.sch` declares, of which 25 are ports.

**What makes this block different from the three routed before it is that it
has two source nets on one kind of row.** The input switches tie every source
in the block to `vs`; here an nfet switch sources to `vss` and a pfet switch
sources to `vref`, and `vref` is *not* `vdd`, which is what the pfet rows'
n-well ring carries as their bulk. So a p row holds two nets that a single
stray metal2 polygon would merge, and the merge would be a short that no DRC
deck reports -- the defect the comparator's trunks taught this project twice.
`separation()` is the arithmetic that keeps them apart and
`phase_gen_route.shorts` is what proves it.

The seam is the other difference. Twenty-one gate nets join a switch to the
driver that drives it, measured from the netlist rather than assumed:

    gate_n0..gate_n9, gate_nd   the eleven nfet switches
    gate_p0..gate_p9            the ten pfet switches

`input_switch_route.tie_gates` draws one metal1 bar per row and cannot carry
them -- that router is right for a block whose row is one gate net, and this
ladder has twenty-one over twenty-one devices. They are routed the way the
phase generator's gates are, a riser per net in the gap beside its own device,
which is what `dac_switch_place.gate_escape` reserves the room for.

What transfers unchanged, and is reused rather than copied:

  * `input_switch_route.branch_of` already names this block's drain nets. A
    segment `dn7_0` and a segment `dp7_0` both answer `b7`, which is right
    for the same reason it was right there -- the pair shares a bottom plate.
  * `assign_columns`, `bus_heights`, `route_drains`, `tie_bulk`, `add_ports`
    are all written against `(placed, strapped, columns, lanes)` and know
    nothing about which block they are in.
"""

from __future__ import annotations

import math

import input_switch_route as wire
import sky130
from array_bottom import rectangle as _rectangle

#: Which net each flavour of ladder switch sources to. The nfets pull their
#: branch to ground and the pfets push it to the reference, which is the
#: whole circuit: `analog.dac_switch_devices` wires them that way and this is
#: read back from the netlist by `source_nets`, never asserted over it.
SOURCE_NETS = {"n": "vss", "p": "vref"}

#: Which net each flavour's guard ring carries as the body tie. The same
#: table the input switches use, and it matters more here: on a p row the
#: bulk is `vdd` and the source is `vref`, two different nets, where that
#: block had one.
BULK_NETS = dict(wire.BULK_NETS)


def is_ladder_row(key: str) -> bool:
    """Is this row key one of the ladder's, rather than the logic's?

    `dac_switch_place.place` names a logic row `f"{row}l{index}"` and leaves
    the ladder's as `input_switch_place.pack` made them, `n0`/`p0`. So the
    `l` is the discriminator, and it is checked rather than assumed: a logic
    row reaching the ladder's router would be handed to `rail_span`, which
    refuses a row whose devices disagree about their rail height -- the
    logic's do, since its columns are many widths, so the failure would be
    loud. This predicate exists so it never gets that far.
    """
    return "l" not in key


def ladder_placed(placed) -> dict:
    """Just the ladder's devices, keyed as `placed` keys them."""
    return {name: v for name, v in placed.items() if is_ladder_row(v[0])}


def source_nets(devices) -> dict:
    """Each ladder device's source net, read from the netlist.

    Taken from the device's third terminal, so the table above is a comment
    on the circuit rather than a second copy of it: if a switch is ever wired
    to a different rail the router follows the netlist and `SOURCE_NETS`
    becomes wrong in a way `test_the_router_follows_the_netlists_rails` says
    so about.
    """
    return {d.name: d.nets[2] for d in devices}


def separation() -> float:
    """How far a metal2 spine must stay from any other metal2 it crosses.

    Two spines run down this block -- `vss` for the nfet rows and `vref` for
    the pfet ones -- and they are the same layer as every rail they pass. One
    bar width plus one spacing is what keeps a spine clear of a neighbouring
    spine; `SPINE_CLEARANCE` is the same figure against the devices.
    """
    return wire.BAR_WIDTH + sky130.METAL2_SPACING


def tie_ladder_sources(top, placed, strapped, nets, left: float, rectangle=_rectangle) -> dict:
    """Join each ladder row's source rail to its own net's spine.

    `input_switch_route.tie_sources` does this for a block with one source
    net, in one pass, with one spine. Here there are two, so the same
    geometry runs once per net and the spines are stacked outward from the
    block's left edge -- `vss` nearest, then `vref` a `separation()` further
    out, so neither spine crosses the other and neither crosses a rail of
    the other's net.

    Returns `{net: {"spine_x": x, "rows": {row: (x0, x1, y)}}}`.
    """
    rows = {k: v for k, v in wire.rows_of(placed).items() if is_ladder_row(k)}
    by_net: dict[str, list] = {}
    for row, names in rows.items():
        found = {nets[name] for name in names if name in nets}
        if len(found) != 1:
            raise ValueError(
                f"row {row} sources to {sorted(found)}: a row must be one source "
                "net or a single bar cannot join it"
            )
        by_net.setdefault(found.pop(), []).append((row, names))

    half = wire.BAR_WIDTH / 2
    out = {}
    for index, net in enumerate(sorted(by_net)):
        spine_x = left - wire.SPINE_CLEARANCE - index * separation()
        bars = {}
        for row, names in sorted(by_net[net]):
            lo, hi, y = wire.rail_span(strapped, names, "source")
            rectangle(top, (spine_x - half, y - half), (hi, y + half), sky130.METAL2_GDS)
            bars[row] = (spine_x, hi, y)
        ys = [y for _, _, y in bars.values()]
        rectangle(
            top,
            (spine_x - half, min(ys) - half),
            (spine_x + half, max(ys) + half),
            sky130.METAL2_GDS,
        )
        out[net] = {"spine_x": spine_x, "rows": bars}
    return out


def branches_of(placed, sizes, nets) -> dict:
    """Each ladder row's branches, in x order, as `(net, left, right)`.

    A branch is a run of adjacent segments carrying one gate net -- which is
    what the fold produces, since `input_switch_place.branch_order` sorts by
    branch and then by segment. Grouping them is what makes the escape
    countable: `k` branches in a row have `k - 1` gaps between them, so with
    the ring's own channel at the left edge there are exactly `k` places a
    riser can go, and no two branches compete for one.
    """
    out: dict[str, list] = {}
    for row, names in wire.rows_of(placed).items():
        if not is_ladder_row(row):
            continue
        groups: list[list] = []
        for name in sorted(names, key=lambda n: placed[n][1]):
            x, width = placed[name][1], sizes[name][0]
            if groups and groups[-1][0] == nets[name]:
                groups[-1][2] = x + width
            else:
                groups.append([nets[name], x, x + width])
        out[row] = [tuple(g) for g in groups]
    return out


def escape_margin() -> float:
    """How far a gate riser's centre must stay from its escape gap's edges.

    **Metal1 and metal2, and deliberately not metal3.** What sits at a cell's
    edge decides this: the gencell's diffusion bars are metal1 and
    `device_strap.strap_outside` lays its rails on metal2, and both run the
    cell's full width, so a landing placed too near the gap's edge lands
    beside them. Measured, the via1 landing is 0.290 um and the via2 landing
    0.370 um, so with their own spacings the margin is 0.325.

    Metal3 is a different case and charging it here would be wrong twice
    over. A neighbouring device carries no metal3 at its edge at all -- its
    drain riser sits *inside* its drain rail, inset from the cell -- so there
    is nothing at the gap's edge to clear. And `assign_columns` already holds
    every metal3 riser in the block, gates and drains together, to one pitch
    on one grid, which is the only place that constraint can be resolved:
    the conflicts are global, since every riser climbs the full height.
    Charging metal3's 0.490 um here as well would leave a 0.000 um window --
    a point -- and refuse an assignment that has room.

    The first version omitted this margin entirely and drew four `met1.2`
    items, because a riser allowed to sit 0.190 um from the gap's edge puts
    its 0.145 um landing within 0.045 um of the next branch's bar.
    """
    return max(
        sky130.via1_landing() / 2 + sky130.METAL1_SPACING,
        (sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL2_ENCLOSURE_ADJACENT) / 2 + sky130.METAL2_SPACING,
    )


def ladder_gate_spans(placed, sizes, nets, ringed) -> dict:
    """Where each branch's gate riser may sit: the gap on its left.

    **One gap holds one riser and that is measured, not assumed.** A gap is
    `dac_switch_place.gate_escape()` = 0.980 um and a second riser in it would
    need 1.640, so the assignment has to be one branch to one gap. Taking the
    gap on the right makes it a bijection: `k` branches have `k - 1` gaps
    between them and `input_switch_guard.add_rings` reserves its channel past
    the row's right edge -- `gate_x = x1 + channel / 2` -- so the last branch
    takes the channel and every other takes the gap before its successor.
    Counting it the other way round was the first version and it fails on
    branch 0, which has no gap to its left at all.

    The window is the gap less one `escape_margin()` each side, which clears
    the neighbouring cells' metal1 bars and metal2 rails. Metal3 is not
    charged here and `escape_margin` says why.
    """
    spans = {}
    for row, groups in branches_of(placed, sizes, nets).items():
        channel = ringed[row]["gate_x"]
        for index, (net, _left, right) in enumerate(groups):
            last = index == len(groups) - 1
            if last:
                lo = hi = channel
            else:
                lo, hi = right, groups[index + 1][1]
                margin = escape_margin()
                if hi - lo < 2 * margin:
                    raise ValueError(
                        f"{net} in row {row} has a {hi - lo:.3f} um gap on its "
                        f"right and needs {2 * margin:.3f} um to land a riser "
                        "clear of both neighbours: the escape was not reserved "
                        "for this branch"
                    )
                lo, hi = lo + margin, hi - margin
            spans[("gate", row, net)] = (lo, hi, net)
    return spans


def reach_ladder_gates(
    top, placed, centres, sizes, library, nets, columns, lanes, rectangle=_rectangle
):
    """Take every ladder branch's gate up to its own metal4 lane.

    `input_switch_route.tie_gates` draws one metal1 bar the length of a row,
    which is right when the row is one gate net and is a twenty-one-way short
    here. The bar is per *branch* instead: from the branch's own left edge
    across its segments to the riser in the gap on its right, stopping before
    the next branch begins. It merges with each segment's gate strap on the
    way, which is what ties a folded branch's gates together -- the same
    mechanism, at the right granularity.

    Everything above metal1 is `tie_gates`' stack unchanged, because the
    layers and their enclosures do not depend on how far the bar ran.
    """
    import device_strap

    half1 = sky130.via1_landing() / 2
    v1, v2, v3 = sky130.VIA1_SIDE / 2, sky130.VIA2_SIDE / 2, sky130.VIA3_SIDE / 2
    half_r = wire.RISER_WIDTH / 2
    bar = sky130.METAL1_WIDTH_MIN / 2
    drawn: dict[str, list] = {}
    for row, groups in branches_of(placed, sizes, nets).items():
        names = [n for n in placed if placed[n][0] == row]
        offsets = {device_strap.gate_strap_offset(library.cells[sizes[n][2]]) for n in names}
        if len(offsets) != 1:
            raise ValueError(f"row {row} presents its gates at {sorted(offsets)}")
        offset = offsets.pop()
        heights = {round(centres[n][1], 6) for n in names}
        if len(heights) != 1:
            raise ValueError(f"row {row} is not at one height, so no bar can join it")
        y = centres[names[0]][1] + offset
        for net, left, _right in groups:
            x = columns[("gate", row, net)]
            rectangle(top, (left, y - bar), (x + half1, y + bar), sky130.METAL1_GDS)
            wire.landing(
                top,
                x,
                y,
                sky130.VIA1_SIDE,
                sky130.VIA1_METAL1_ENCLOSURE_ADJACENT,
                sky130.VIA1_METAL1_ENCLOSURE,
                sky130.METAL1_GDS,
                rectangle,
            )
            rectangle(top, (x - v1, y - v1), (x + v1, y + v1), sky130.VIA1_GDS)
            wire.landing(
                top,
                x,
                y,
                sky130.VIA2_SIDE,
                sky130.VIA2_METAL2_ENCLOSURE_ADJACENT,
                sky130.VIA2_METAL2_ENCLOSURE,
                sky130.METAL2_GDS,
                rectangle,
            )
            rectangle(top, (x - v2, y - v2), (x + v2, y + v2), sky130.VIA2_GDS)
            lane_y = lanes[net]
            rectangle(
                top,
                (x - half_r, y - half_r),
                (x + half_r, lane_y + half_r),
                sky130.METAL3_GDS,
            )
            wire.landing(
                top,
                x,
                lane_y,
                sky130.VIA3_SIDE,
                sky130.VIA3_METAL3_ENCLOSURE_CORNER,
                sky130.VIA3_METAL3_ENCLOSURE,
                sky130.METAL3_GDS,
                rectangle,
            )
            rectangle(top, (x - v3, lane_y - v3), (x + v3, lane_y + v3), sky130.VIA3_GDS)
            drawn.setdefault(net, []).append(x)
    half_b = wire.BUS_WIDTH / 2
    # The shortest metal4 a lane may be: `met4.4`'s minimum area over the bus
    # width, rounded up to the grid. Derived the way `route_drains` derives
    # it rather than restated, because a one-riser net's lane is a stub and
    # the rule is what stops it being a sliver.
    least = (
        math.ceil(sky130.METAL4_MIN_AREA / wire.BUS_WIDTH / sky130.LAYOUT_GRID) * sky130.LAYOUT_GRID
    )
    for net, xs in drawn.items():
        lane_y = lanes[net]
        lo, hi = min(xs) - half_b, max(xs) + half_b
        if hi - lo < least:
            middle = (lo + hi) / 2
            lo, hi = middle - least / 2, middle + least / 2
        rectangle(top, (lo, lane_y - half_b), (hi, lane_y + half_b), sky130.METAL4_GDS)
    return {net: sorted(xs) for net, xs in drawn.items()}
