"""Group the forced-input glue's devices into columns and order the columns.

The glue is the fourth block of logic and the second that is *only* logic, so
it is the phase generator's placer that fits it and not the switch ladders'.
What differs is scale and structure: 148 devices in 51 columns against the
generator's 54 in 26, and where the generator is twenty-six one-off gates with
irregular connectivity, this block is **ten copies of one slice** plus eleven
shared gates that drive them all.

Two things follow from that, and both are measured here rather than assumed.

**The column rule is not `gate_of`.** `phase_gen_place.gate_of` drops one
character from each end, which turns `Xfor_a0p0` and `Xfor_a0n0` into
`for_a0p` and `for_a0n` -- two columns with one row empty in each. The DAC
switches paid 37.5 um of width for exactly that, so `column_of` strips the
flavour letter *and* its leg index, which puts a NOR's four devices in one
column with two per row. `test_every_column_holds_both_flavours` is what
holds it: a naming change that broke the rule would otherwise draw a legal
block twice as wide.

**The order is searched and the search is checked against its structure.**
`dac_switch_place.slice_order` records that `annealed_order` loses to a
structural sort at 92 gates, because `ANNEAL_STEPS` was tuned on 26. At 51
the question is open, so both are computed and `best_order` takes the lower
of the two on `span_of` -- the wire's own unit -- with the netlist's order and
a plain alphabetical sort kept as controls. A number out of a search is worth
nothing without a row where the same search reads a large one.

`slice_order` puts the shared gates in the *middle* of the ten slices rather
than at one end, because `sel` and `sel_hi` are read by every slice: from the
middle each reaches five slices in each direction instead of ten in one.
"""

from __future__ import annotations

import re

import phase_gen_place as logic

#: This block's gate gap, and at 51 gaps it *is* the block's width: the
#: devices come to 115.82 um and the packed block to `115.82 + 50 * gap`.
#:
#: **Measured, and the generator's 1.4 does not transfer.** Each 0.6 um buys
#: one more metal3 riser column in every gap, and this block needs them: it
#: puts 319 metal3 pads -- 148 gate landings and 171 signal rails -- where the
#: generator puts 112, which at 1.4 is 1.72 pads a micrometre against 0.99. A
#: riser runs from its pad past the ceiling, so it must find an x clear of
#: every pad in *both* row bands, and at that density those columns do not
#: exist:
#:
#:     gap   devices wide   router
#:     1.4       185.82     fails: for_y8 finds no column after 600 rip-ups
#:     2.0       229.62     fails: for_a7 finds no column after 600 rip-ups
#:     2.2       244.22     fails: for_y6 finds no column after 600 rip-ups
#:     2.4       258.82     fails: for_y8 finds no column after 600 rip-ups
#:     2.6       273.42     closes: 87 nets, 217 via3 landings   <- this
#:     3.2       317.22     closes
#:
#: Not `phase_gen_place.GATE_GAP`, which is the 3.2 row and costs 43.8 um
#: more. Passed in, the way `scripts/phase-gen-layout.py` passes its own, so
#: the constant the DAC switches place by is left alone.
#:
#: The sweep is one-sided on purpose: 2.5 is unmeasured, and a finer step
#: than this would be measuring the wrong quantity. A riser column is
#: `METAL3_WIDTH_MIN + METAL3_SPACING` = 0.6 um wide, so steps below that
#: only slide the pads about rather than adding anywhere to put a riser --
#: which is why the four failing rows differ in *which* pad fails and not in
#: whether one does. 2.6 is the narrowest figure measured to close.
GLUE_GAP = 2.6

#: Which gates every slice is made of, and the order they sit in within it.
#: The signal runs `dac_b[k]` -> inverter -> NOR -> NOR -> inverter ->
#: `bit_dac[k]`, so this is the order the wire takes and each gate sits
#: beside the gate it listens to.
SLICE = ("for_b", "for_a", "for_o", "for_q")

#: The gates the whole bus shares: the conversion-line OR and its inverter,
#: and the two select terms with their inverters and tapers. In signal order.
SHARED = (
    "for_or",
    "for_ori",
    "for_en",
    "for_sel",
    "for_selt0",
    "for_selt1",
    "for_seli",
    "for_hi",
    "for_selhi",
    "for_selhit0",
    "for_selhit1",
)


def column_of(name: str) -> str:
    """Which column a device shares: all four devices of a NOR, not one each.

    Takes the raw first field of a netlist line, SPICE letter included, which
    is what `phase_gen_place.gates` and `pack_columns` hand their `key`. The
    two netlist dialects spell that letter differently -- `M` in the benches,
    `X` in the layout -- and both strip the same way.

    A device is named for its gate and then its flavour, with a leg index
    where the gate has more than one device per row: `for_orp0`, `for_orn1`,
    `for_orip`, `for_q9n`. So the suffix to strip is a flavour letter and any
    digits after it, and what is left is the gate.
    """
    return re.sub(r"[pn]\d*$", "", name[1:])


def nets(devices) -> dict:
    """Which columns touch each non-rail net, by this block's column rule."""
    return logic.nets(devices, column_of)


def columns(devices) -> dict:
    """The devices of each column, in netlist order."""
    return logic.gates(devices, column_of)


def _slice_index(gate: str) -> int | None:
    match = re.fullmatch(r"(for_[a-z]+?)(\d)", gate)
    if match is None or match.group(1) not in SLICE:
        return None
    return int(match.group(2))


def slice_order(gates, shared=SHARED) -> list[str]:
    """The gates grouped by bit, with the shared gates in the middle.

    Every gate must be accounted for: an unknown name is refused rather than
    appended, because a gate silently placed at one end is a wire nobody
    measured and the measurement is the whole of this module.
    """
    slices: dict[int, list[str]] = {}
    rest = []
    for gate in gates:
        index = _slice_index(gate)
        if index is None:
            rest.append(gate)
        else:
            slices.setdefault(index, []).append(gate)
    unknown = sorted(set(rest) - set(shared))
    if unknown:
        raise ValueError(f"{unknown} belong to no slice and are not shared gates")
    order = []
    for index in sorted(slices):
        order.append(sorted(slices[index], key=lambda g: SLICE.index(_slice_stem(g))))
    middle = len(order) // 2
    flat: list[str] = []
    for position, group in enumerate(order):
        if position == middle:
            flat.extend(gate for gate in shared if gate in rest)
        flat.extend(group)
    if middle >= len(order):
        flat.extend(gate for gate in shared if gate in rest)
    return flat


def _slice_stem(gate: str) -> str:
    return re.fullmatch(r"(for_[a-z]+?)(\d)", gate).group(1)


def netlist_order(devices) -> list[str]:
    """The columns in the order the netlist first names them: a control."""
    seen: list[str] = []
    for line in devices:
        if not line.strip():
            continue
        gate = column_of(line.split()[0])
        if gate not in seen:
            seen.append(gate)
    return seen


def candidates(devices, widths) -> dict[str, list[str]]:
    """Every order worth scoring, the searched one and its three controls."""
    gates = sorted(columns(devices))
    annealed, _cost = logic.annealed_order(devices, widths, key=column_of)
    return {
        "annealed": annealed,
        "slice": slice_order(gates),
        "alphabetical": gates,
        "netlist": netlist_order(devices),
    }


def scored(devices, widths) -> dict[str, tuple[list[str], float]]:
    """Each candidate order with the wire it costs, in micrometres."""
    touching = nets(devices)
    return {
        name: (order, logic.span_of(order, widths, touching))
        for name, order in candidates(devices, widths).items()
    }


def best_order(devices, widths) -> tuple[list[str], dict[str, float]]:
    """The cheapest order, and what every candidate scored.

    Both returned, because the score alone cannot say whether the search
    worked: `dac_switch_place.slice_order` is 1.93x better than the anneal at
    92 gates and the generator's anneal is 1.85x better than its controls at
    26, so which wins is a property of the block and has to be read off the
    table rather than decided here.
    """
    table = scored(devices, widths)
    name = min(table, key=lambda key: table[key][1])
    return table[name][0], {key: cost for key, (_order, cost) in table.items()}


def widths_of(devices, sizes, gap: float = GLUE_GAP) -> dict[str, float]:
    """Each column's real width, from what Magic reports for its cells."""
    return logic.measured_widths(devices, sizes, gap, key=column_of)


#: How many nfet/pfet row pairs the columns are folded into. One pair is the
#: 276 um bar, which fits nowhere in the analog strip.
ROW_PAIRS = 3

#: Height reserved above each row pair for that pair's metal4 lanes. A riser
#: that only has to clear its own pair's pads is what lets the folded block
#: route: `glue_route.join_by_pair` refuses a figure its lanes do not fit.
CHANNEL = 10.0


def split_order(order, widths, pairs: int, gap: float) -> list[list[str]]:
    """Cut the column order into `pairs` contiguous runs, the widest as narrow
    as a contiguous cut allows.

    Contiguous, so the order's neighbours stay neighbours and only the nets at
    a cut travel between pairs.
    """
    if not 1 <= pairs <= len(order):
        raise ValueError(f"{len(order)} columns cannot make {pairs} row pairs")

    def run(start: int, stop: int) -> float:
        return sum(widths[gate] for gate in order[start:stop]) + gap * (stop - start - 1)

    best = {(0, 0): (0.0, [])}
    for used in range(1, pairs + 1):
        for stop in range(used, len(order) + 1):
            options = []
            for start in range(used - 1, stop):
                if (used - 1, start) not in best:
                    continue
                widest, cuts = best[(used - 1, start)]
                options.append((max(widest, run(start, stop)), [*cuts, stop]))
            best[(used, stop)] = min(options)
    cuts = [0, *best[(pairs, len(order))][1]]
    return [order[a:b] for a, b in zip(cuts, cuts[1:], strict=False)]


def pack(
    devices,
    order,
    sizes,
    gap: float = GLUE_GAP,
    pairs: int = ROW_PAIRS,
    channel: float = CHANNEL,
):
    """Place each column: nfets below and pfets above, in `pairs` stacked pairs.

    Rows are keyed `n0`, `p0`, `n1`, ... from the bottom: the flavour letter
    first, which is what `input_switch_guard` reads. Each row keeps a guard
    ring of its own, so consecutive pairs are held apart by two ring
    allowances and the wider row gap, the same arithmetic `pack_columns` uses
    between the two rows of one pair.
    """
    import input_switch_guard as guard

    widths = widths_of(devices, sizes, gap)
    runs = split_order(order, widths, pairs, gap)
    columns_of = columns(devices)

    packed = []
    for run in runs:
        lines = [line for gate in run for line in columns_of[gate]]
        packed.append(logic.pack_columns(lines, run, sizes, gap, key=column_of))

    lift = max(base["p"] for _, base in packed)
    tallest_p = max(h for placed, _ in packed for r, _, _, h, _ in placed.values() if r == "p")
    pitch = (
        lift
        + tallest_p
        + guard.ring_allowance("p")
        + guard.ring_allowance("n")
        + max(guard.row_gap("p"), guard.row_gap("n"))
        + channel
    )

    placed, baselines = {}, {}
    for index, (here, _) in enumerate(packed):
        baselines[f"n{index}"] = index * pitch
        baselines[f"p{index}"] = index * pitch + lift
        for name, (row, x, width, height, cell) in here.items():
            placed[name] = (f"{row}{index}", x, width, height, cell)
    return placed, baselines
