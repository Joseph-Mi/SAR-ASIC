"""Place the DAC switches: a binary ladder and its per-branch logic, in one cell.

This block is the first that is two blocks. The three drawn before it are each
one kind of thing -- the comparator is a matched pair, the input switches are a
binary ladder, the phase generator is logic -- and each has a placer that
assumes it. The DAC switches are a ladder *and* logic, and the measurement that
settled how to draw them is that **using either placer for the whole block is
worse than using both**:

    switch ladder + logic through `phase_gen_place.pack_columns`
        1689.08 x 16.78 = 28,343 um2, five times the strip's width
    switch ladder through `input_switch_place.pack`, logic through
    `pack_columns`
        ~6,150 + ~10,520 = ~16,670 um2

The difference is `GATE_GAP`. A logic gate must be reachable, so the phase
generator's placer leaves a routing gap between every gate; a switch finger
must only be *parallel*, so the input switches' placer abuts them. Gate-gapping
2,047 switch fingers spends the gap 2,047 times on devices that have one gate
net between them. Abutting logic gates makes them unroutable. So the kind of
device decides the placer, and this module is the seam.

**What it does not do is choose where the block sits.** DD-13 asks for the
switches at the array edge, and the reason that was thought to matter --
keeping each branch's wire short -- does not survive the arithmetic: the
bottom-plate node is driven at all times, so wire capacitance on it never
enters the top plate's charge-conservation sum and cannot move a threshold.
It lands on settling instead, where the term divides by `2**k` and so vanishes
exactly where settling binds (branch 9, 166 ns against a 225 ns clock). The
block is therefore shaped for area and for fit, and the derivation lives in
the design docs rather than being repeated here.
"""

from __future__ import annotations

import re

import input_switch_place as ladder
import phase_gen_place as logic

#: Which devices are the switches themselves. `analog.dac_switch_devices`
#: names them `dp<k>` (to the reference) and `dn<k>` (to ground), plus `dnd`
#: for the terminating branch; everything else is a NOR, an inverter or a
#: taper stage. Matched on the name because that is what the netlist states --
#: a width threshold would have put the MSB's taper stages, which are wider
#: than the lighter branches' switches, on the wrong side of the seam.
SWITCH = re.compile(r"^d[pn]")

#: How wide a logic row may get before the next gate starts a new pair. The
#: whole block in two rows is 1689 um against a 334.88 um strip, so the logic
#: has to wrap whatever else is true. Narrower than the strip because the
#: block has to leave room beside it for the array it serves.
#:
#: 320 and not the 160 this started at, swept against the *derived* group gap
#: -- the first sweep ranked an illegal block, since a 2.0 um seam drew 6,526
#: errors, and at 5.010 um the ranking inverts. Fewer wide rows beat more
#: narrow ones because a guard ring's allowance is charged per row and paid
#: across that row's whole width.
LOGIC_ROW_WIDTH = 270.0

#: How wide a ladder row may get. Not `input_switch_place.ROW_WIDTH`, which
#: is 120 and tuned for a block that sits beside the array: every row pair
#: costs two guard-ring allowances and a row gap, about 7 um of height, so
#: 43 segments at 120 um is twelve rows and 84 um of pure overhead. Passed
#: explicitly rather than by patching that module, because its default is
#: bound at definition time and assigning the attribute does nothing -- a
#: sweep that "varied" it reported four identical rows before this was found.
#:
#: **280 and not 250, because the ladder was being wrapped narrower than the
#: block it lives in.** The block's width is the widest row either group
#: produces, and `LOGIC_ROW_WIDTH` already sets 312.66, so every ladder row
#: capped below that bought nothing and cost row pairs. Measured, 43 segments
#: need six rows at 250 and four at 280, and the two pairs removed are
#: 3,814.5 um2 -- the width identical at 312.66 either way:
#:
#:     250  10 rows  312.66 x 73.33 = 22,927.4
#:     280   8 rows  312.66 x 61.13 = 19,112.9
#:     300   8 rows  312.66 x 61.13 = 19,112.9   same
#:     320   8 rows  318.56 x 61.13 = 19,473.6   worse
#:
#: Note 320 is *worse* rather than free, so deriving this from `row_width` is
#: wrong: the packer fills greedily to its cap, so a ladder allowed the full
#: width sets the block's width itself. The value wanted is the largest that
#: still lets the logic set the width, which is what the test asserts rather
#: than this constant claiming it.
LADDER_ROW_WIDTH = 280.0


def group_gap() -> float:
    """What must separate one group of rows from the next.

    Not a constant, and the constant it replaces is why. This was 2.0 um --
    "one more row gap and nothing cleverer" -- against rows that each carry
    their own guard ring and n-well. The written block reported **6,526** DRC
    errors, led by `nwell.2a` (spacing under 1.27), `nwell.1` (width under
    0.84) and `diff/tap.11`: two rings standing on each other.

    The right figure is the one both existing placers already compute, and it
    is derived rather than measured -- a ring allowance below the upper row, a
    ring allowance above the lower one, and whichever of the two flavours'
    row gaps is larger between them. `input_switch_place.pack` spaces its
    twelve rows this way and `phase_gen_place.pack_columns` spaces its two the
    same; this is the same arithmetic at the seam between groups, reused
    rather than restated.
    """
    import input_switch_guard as guard

    return (
        guard.ring_allowance("n")
        + guard.ring_allowance("p")
        + max(guard.row_gap("n"), guard.row_gap("p"))
    )


def gate_escape() -> float:
    """How wide a ladder gap must be where two different gate nets meet.

    **The ladder has 21 devices and 21 distinct gate nets**, measured from
    the netlist rather than inferred: every branch's switch is driven by its
    own driver, so there is no shared gate line for `input_switch_route.
    tie_gates` to draw one bar along. That router is right for the input
    switches, which have two gate nets over twenty-two devices; it cannot
    transfer here however the rows are cut, so the ladder is routed the way
    the phase generator's logic is -- a riser per gate, in the gap beside
    its own device.

    Which makes the gap a routing dimension, and it is two quantities and
    not one. A margin at each edge, so the riser's landings clear the
    neighbouring cells' metal1 bars and metal2 rails -- that is
    `dac_switch_route.escape_margin()`, 0.325 um, and what it covers and
    deliberately does not is recorded there. And **freedom**, so the riser
    has somewhere else to go when the column it wants is taken.

    **Freedom is what the first two versions were missing, and each failed
    differently.** At 0.980 um -- a riser plus metal3 spacing either side,
    with no margin at all -- four `met1.2` items, because a landing 0.145 um
    wide sat 0.045 um from the next branch's bar. With the margins and no
    freedom the window is 0.000 um, a point, and `assign_columns` refused
    `gate_p0`: 23 columns were taken and its one candidate was blocked.
    `input_switch_route.GATE_FREEDOM` records the same lesson from the same
    router -- "one pitch was not enough ... with three it steps past both
    neighbours".

    **Two pitches, because three costs a row and two does not.** Measured
    through the real packer at this block's own `LADDER_ROW_WIDTH`:

        escape   widest ladder row   window   rows
        0.980         268.930        0.330      4   <- too narrow to assign
        1.330         269.410        0.680      4
        2.010         274.850        1.360      4   <- this
        2.690         274.860        2.040      5   <- GATE_FREEDOM, costs a row

    So the escape is free: the widest ladder row is `p0`, whose pitch is
    already `nwell.2a`'s 1.27 um, and the block's width is the logic's
    312.66 um either way. What a third pitch would buy is one more place to
    step, and it would buy it with a guard-ringed row pair.
    """
    import dac_switch_route as route
    import input_switch_route as wire

    return 2 * route.escape_margin() + 2 * wire.RISER_PITCH


def gate_nets(switches, folded) -> dict:
    """Each folded segment's gate net, read from the netlist.

    Keyed by segment name, including the unsplit devices the fold returns
    unrenamed. Taken from the device's second terminal rather than from its
    name, because the name is a convention and the terminal is the circuit
    -- and the whole escape calculation turns on which boundaries really
    separate two nets.
    """
    base = {d.name: d.nets[1] for d in switches}
    out = {}
    for device in folded:
        stem = device.name.rpartition("_")[0] or device.name
        if device.name in base:
            out[device.name] = base[device.name]
        elif stem in base:
            out[device.name] = base[stem]
        else:
            raise ValueError(f"{device.name} folded from no device the netlist has")
    return out


def column_of(name: str) -> str:
    """Which column a logic device shares: both halves of a NOR, not one each.

    `phase_gen_place.gate_of` drops one character from each end, which for
    `Xgn0n0` / `Xgn0p0` leaves `gn0n` and `gn0p` -- two "gates", each with
    one row empty.
    """
    return re.sub(r"^(g[np]\d)[np]$", r"\1", logic.gate_of(name))


def is_switch(name: str) -> bool:
    """Is this device one of the DAC's own switches, rather than its logic?"""
    return SWITCH.match(name) is not None


def split(devices) -> tuple[tuple, tuple]:
    """Separate the ladder from the logic, preserving each one's order."""
    switches = tuple(d for d in devices if is_switch(d.name))
    gates = tuple(d for d in devices if not is_switch(d.name))
    if not switches:
        raise ValueError("no DAC switches in the netlist: the seam matched nothing")
    if not gates:
        raise ValueError("no logic in the netlist: this block drives its switches")
    return switches, gates


#: Where each kind of gate sits inside its branch's slice, drivers last so a
#: taper runs toward the switch it drives.
FAMILY = {"bn": 0, "gn": 1, "gp": 2, "tn": 3, "tp": 4}


def branch_key(gate: str) -> tuple:
    """Sort key: the branch a gate serves, then its place within that branch.

    **The branch is the FIRST digit and the whole name is not a number.**
    `tp10` is branch 1 stage 0, so a greedy `(\\d+)` reads it as branch ten
    and scatters the taper stages it is supposed to be gathering. Measured
    with that bug the "slice-grouped" order came out 1.28x *worse* than the
    anneal, which is the shape of a measurement reporting its own instrument
    -- the order was never grouped, so what was compared was not what was
    named.

    `bcnvn*` is the conversion buffer, which every branch shares, so it has
    no branch of its own and goes at one end rather than in the middle of
    somebody's slice.
    """
    stem = re.match(r"^([a-z]+)", gate).group(1)
    digit = re.search(r"(\d)", gate)
    if stem == "bcnvn":
        return (99, 0, gate)
    return (int(digit.group(1)) if digit else 99, FAMILY.get(stem, 5), gate)


def slice_order(widths) -> list[str]:
    """The gate order, by branch rather than by search.

    `phase_gen_place.annealed_order` is not used here, and the reason is
    measured on that function's own objective: at this block's 92 gates it
    returns **1788.51 um** of span where this sort key returns **926.42**,
    which is 1.93x. `ANNEAL_STEPS = 60_000` and `ANNEAL_SEED = 7` were tuned
    on a 26-gate block and the search does not reach the optimum at three and
    a half times that size.

    This block does not need a search, because it already knows its own
    structure: the circuit is ten copies of one slice, so the order that puts
    each branch's gates together is a property of the netlist rather than
    something to look for. What it buys is **routability and not area** --
    `pack_columns` lays out gate count times width plus gap, so no ordering
    changes the packed figure. It changes how far the nets travel, which is
    what decides whether the channel can carry them.

    `annealed_order` is left alone deliberately. Changing it would regenerate
    the phase generator, which is drawn, DRC clean on five decks, LVS clean
    and extracted, to improve a block that is not it.
    """
    return sorted(widths, key=branch_key)


def wrap(body, order, sizes, row_width: float = LOGIC_ROW_WIDTH) -> list[list[str]]:
    """Cut the annealed gate order into row pairs no wider than `row_width`.

    `pack_columns` places every gate in one pair of rows, which is right for a
    block that fits in one and is what makes this block 1689 um wide. Cutting
    the order rather than re-annealing keeps the ordering the anneal bought:
    gates that wanted to be neighbours still are, except across the few cuts.
    """
    widths = logic.measured_widths(body, sizes, key=column_of)
    rows, current, used = [], [], 0.0
    for gate in order:
        width = widths[gate]
        if current and used + width > row_width:
            rows.append(current)
            current, used = [], 0.0
        current.append(gate)
        used += width + logic.GATE_GAP
    if current:
        rows.append(current)
    if not rows:
        raise ValueError("the gate order is empty, so the logic has no rows")
    return rows


def logic_lines(devices) -> list:
    """The logic half as netlist lines, which is what its router reads.

    `phase_gen_route` works from lines rather than from `Device` objects --
    `supply_rails`, `signal_rails` and `pad_boxes` all read terminals off the
    text -- and `place` already rebuilds them internally. Exposed here so the
    generator can hand the same lines to the router without reaching into a
    private helper or rebuilding them a second way, which is how the two would
    drift apart.
    """
    _, gates = split(devices)
    return [_line_of(device) for device in gates]


def for_sizing(devices) -> tuple:
    """Every device Magic must measure: the ladder folded, the logic as it is.

    The caller needs this before `place`, because `place` wants `sizes` and
    `sizes` is keyed by the names the fold invents. Folding twice is safe --
    `fold` is a pure function of the netlist -- and the alternative, threading
    the folded list back out of `place`, makes the caller hold two lists whose
    agreement nothing checks.
    """
    switches, gates = split(devices)
    return tuple(ladder.fold(switches)) + tuple(gates)


def place(
    devices,
    sizes,
    row_width: float = LOGIC_ROW_WIDTH,
    ladder_width: float = LADDER_ROW_WIDTH,
    share_rings=(),
) -> tuple[dict, dict]:
    """Place the whole block, returning what `comparator_layout.tcl` wants.

    `placed[name] = (row_key, x)` and `baseline[row_key] = y`, the contract
    both existing placers already converge on. Row keys keep `n`/`p` as their
    first character because `input_switch_guard.flavour_of` reads that one
    character to decide which implant a row's ring is drawn in, and a row
    ringed in the wrong implant is a short that no DRC deck reports.
    """
    switches, gates = split(devices)

    folded = ladder.fold(switches)
    # `share_rings` reaches only the ladder, which is where the two
    # shareable pairs are: its rows come out n0, n1, p0, p1, so the
    # flavours are already adjacent. The logic rows below alternate, so
    # pairing them would need a reorder, and that is where latch-up margin
    # is thinnest -- about 2.2x against Magic's 15 um LU.2 reach, against
    # 5.6x and 4.6x here. They keep a ring each.
    placed, baseline = ladder.pack(
        folded,
        sizes,
        row_width=ladder_width,
        escape=gate_escape(),
        gate_net=gate_nets(switches, folded),
        share_rings=share_rings,
    )
    placed = dict(placed)
    baseline = dict(baseline)

    tops = [baseline[key] + sizes[name][1] for name, (key, _) in placed.items()]
    lift = max(tops) + group_gap()

    body = [_line_of(d) for d in gates]
    order = slice_order(logic.measured_widths(body, sizes, key=column_of))
    for index, chunk in enumerate(wrap(body, order, sizes, row_width)):
        # `gate_of` takes the raw first field -- it strips the SPICE letter
        # and the half suffix in one slice -- so passing `device_name`'s
        # output here strips one character too many and loses the gate.
        wanted = set(chunk)
        part = [line for line in body if column_of(line.split()[0]) in wanted]
        sub, bases = logic.pack_columns(part, chunk, sizes, key=column_of)
        height = 0.0
        for name, (row, x, _, tall, _) in sub.items():
            key = f"{row}l{index}"
            placed[name] = (key, x)
            baseline[key] = lift + bases[row]
            height = max(height, bases[row] + tall)
        lift += height + group_gap()

    missing = {key for key, _ in placed.values()} - set(baseline)
    if missing:
        raise ValueError(f"rows {sorted(missing)} hold devices but have no baseline")
    return placed, baseline


def _line_of(device) -> str:
    """Rebuild the netlist line a `Device` was parsed from.

    `phase_gen_place` reads lines and `comparator_layout.Device` is what the
    ladder's side wants, so one of the two has to be reconstructed. This
    direction is the safe one: every field it writes is a field the parser
    read, so a round trip that loses something fails the gate-name lookup
    immediately rather than placing a device the netlist does not have.
    """
    params = f"L={device.length} W={device.w} nf={device.nf}"
    if device.m != 1:
        params += f" m={device.m} mult={device.m}"
    return f"X{device.name} {' '.join(device.nets)} {device.model} {params}"


def extent(placed, baseline, sizes) -> tuple[float, float]:
    """The block's width and height, from the map rather than from the GDS."""
    right = max(x + sizes[name][0] for name, (_, x) in placed.items())
    top = max(baseline[key] + sizes[name][1] for name, (key, _) in placed.items())
    return right, top
