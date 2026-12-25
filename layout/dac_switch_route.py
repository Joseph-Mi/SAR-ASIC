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
