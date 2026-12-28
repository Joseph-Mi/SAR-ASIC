"""Group the phase generator's devices into gates and order them by signal.

The comparator's placer gives one row per flavour and the input
switches' folds a binary ladder into segments. This block is neither:
fifty-four devices in twenty-six gate halves, about 313 um of channel in
total, and almost nothing wide enough to fold. What it has instead is
**irregular connectivity** -- twenty-three internal nets, each joining
two or three gates that the other two blocks' routers would have no way
to reach.

So the quantity this module exists to minimise is how far those nets
have to travel, and the lever is the order the gates sit in. That is
measured here rather than asserted: `net_span` adds up, over every
non-rail net, the distance between the leftmost and rightmost gate
carrying it, in gate pitches. A net joining neighbours costs 1; one
spanning the block costs 25.

**Signal order is not what the measurement picks.** The obvious heuristic
-- walk out from `sample` so a gate sits beside the gate it listens to --
loses to the anneal, which is the reason the order is searched rather than
walked. Measured in micrometres (`span_of`, the wire's own unit) at the
committed generator, the anneal scores 178.0 against 364.0 for the netlist's
order, 339.0 for signal order and 329.0 for a plain alphabetical sort: a
factor of at least 1.85x over every control. The anneal starts from the
alphabetical order, so its 1.85x is an improvement over its own start, not
over a strawman.

**The ranking of the controls is not stable, and the test pins it rather
than the prose.** Before the forced-input mode added `force_en`, signal
order was the worst of the candidates in micrometres, at 974.8 against
766.5 for alphabetical. The generator's gate set and net adjacency have
since changed, and the netlist's order is now the worst control. Scored in gate
pitches the ranking differs again: a pitch metric calls a 64 um buffer and
a 0.42 um detector leg one unit each, and this block spans 150x in width, so
pitch and micrometre scores are measurements of different blocks. The
micrometre one is the one wire is billed in.

So the order is annealed, deterministically, and the three candidates it
beat are kept as controls rather than deleted: a number out of a search
is worth nothing without a row where the same search reads a large one.
"""

from __future__ import annotations

import collections

import sky130

#: Rails, which are not routed as signals: every row's ring carries one
#: and the straps carry the other, so they cost no span at all.
RAILS = frozenset({"vdd", "vss"})


def gate_of(name: str) -> str:
    """Which gate a device belongs to.

    The generator names a device for its gate and then one character for
    which half it is -- `Mbtop0p` and `Mbtop0n` are the pfet and nfet of
    `btop0`, and the NOR legs number instead, `Mnor_cnvp0`..`Mnor_cnvp2`.
    Both spellings strip the same way, and that is checked rather than
    assumed: `test_every_device_lands_in_a_gate_with_a_partner`.
    """
    return name[1:-1]


def device_name(line: str) -> str:
    """A device's name as the rest of the toolchain spells it.

    SPICE marks what a line *is* with its first letter -- `M` for a
    transistor element, `X` for a subcircuit call -- and the two netlists
    use different ones, so the raw first field is `Mbtop0p` in the
    benches and `Xbtop0p` in the layout. `comparator_layout.devices_from`
    strips it and everything downstream is keyed on the stripped name, so
    this strips it too rather than letting the two spellings meet in a
    dictionary lookup. They met in one once and it was a `KeyError`,
    which is the benign version of that mistake.
    """
    return line.split()[0][1:]


def flavour_of(line: str) -> str:
    """Which row a device belongs in, from either netlist dialect.

    The benches build this block with generic models (`gen_p`, `gen_n`)
    and the layout builds it with the PDK's (`sky130_fd_pr__pfet_01v8`),
    and both have to read the same here -- the test measures the order on
    one and the script draws it from the other, so a helper that
    understood only one would order a different block from the one it
    drew.
    """
    if "gen_p" in line or "pfet" in line:
        return "p"
    if "gen_n" in line or "nfet" in line:
        return "n"
    raise ValueError(f"neither flavour is named in: {line[:60]}")


def gates(devices, key=gate_of) -> dict:
    """The devices of each gate, in the order the netlist gives them."""
    found: dict[str, list] = collections.defaultdict(list)
    for line in devices:
        if not line.strip():
            continue
        found[key(line.split()[0])].append(line)
    return dict(found)


def terminals_of(line: str) -> tuple[str, str, str]:
    """A device's drain, gate and source, by position in the M line."""
    field = line.split()
    return field[1], field[2], field[3]


def nets(devices, key=gate_of) -> dict:
    """Which gates touch each non-rail net.

    `key` is how a device name becomes a column, the same parameter
    `gates` and `pack_columns` already take: a block whose NOR halves
    are named `p0`/`n0` needs the two merged into one column, and a net
    map built with a different rule from the placement would order a
    different block from the one it draws.
    """
    touching: dict[str, set] = collections.defaultdict(set)
    for line in devices:
        if not line.strip():
            continue
        owner = key(line.split()[0])
        for net in terminals_of(line):
            if net not in RAILS:
                touching[net].add(owner)
    return {net: owners for net, owners in touching.items()}


def net_span(order, devices) -> float:
    """Total distance every net travels, in gate pitches.

    The sum over non-rail nets of the distance between the leftmost and
    rightmost gate on it. A net between neighbours costs 1 and one
    crossing the block costs as many pitches as there are gates.

    It is a proxy and says so: real wire length depends on each gate's
    width, which pitch alone does not carry, and on which row a gate sits
    in. What it does capture is the thing the order controls, and it is
    the only thing the order controls -- widths are the netlist's and
    rows are the flavour's.
    """
    where = {gate: index for index, gate in enumerate(order)}
    total = 0.0
    for owners in nets(devices).values():
        seats = [where[gate] for gate in owners if gate in where]
        if len(seats) > 1:
            total += max(seats) - min(seats)
    return total


def signal_order(devices) -> list:
    """Gates in the order the signal reaches them.

    A breadth-first walk from the block's input, following each net from
    the gates that drive it to the gates that read it, so a gate sits
    next to the gate it listens to. Gates the walk never reaches -- there
    are none today, and a net added wrongly would make some -- come
    after, in netlist order, rather than being dropped.
    """
    found = gates(devices)
    driven: dict[str, set] = collections.defaultdict(set)
    reads: dict[str, set] = collections.defaultdict(set)
    for gate, lines in found.items():
        for line in lines:
            drain, gate_net, source = terminals_of(line)
            if drain not in RAILS:
                driven[drain].add(gate)
            if source not in RAILS:
                driven[source].add(gate)
            if gate_net not in RAILS:
                reads[gate_net].add(gate)
    start = sorted(
        gate
        for gate, lines in found.items()
        if any(terminals_of(line)[1] == "sample" for line in lines)
    )
    order, seen = [], set()
    queue = collections.deque(start)
    while queue:
        gate = queue.popleft()
        if gate in seen:
            continue
        seen.add(gate)
        order.append(gate)
        outputs = {net for net, owners in driven.items() if gate in owners}
        for net in sorted(outputs):
            for listener in sorted(reads.get(net, ())):
                if listener not in seen:
                    queue.append(listener)
    order.extend(gate for gate in found if gate not in seen)
    return order


def folded(devices, limit: float = sky130.W_FINGER_MAX) -> dict:
    """How many fingers each device draws.

    **Both halves of the arithmetic, because the two netlists split it
    differently.** The benches write a wide device as one `W=64u`, and
    folding is `ceil(W / limit)` = 13. `devices.Sky130` has already done
    that split by the time the layout sees it and writes `W=4.92308
    m=13`, where folding is 1 and the count is in the multiplier. So the
    fingers are `m * ceil(W / limit)` and that is right in both, where
    either term alone is right in one and silently wrong in the other --
    it read 54 fingers for a block with 98, and only the extraction
    disagreed.
    """
    counts = {}
    for line in devices:
        if not line.strip():
            continue
        field = line.split()
        width = next(
            float(part.split("=")[1].rstrip("u")) for part in field if part.lower().startswith("w=")
        )
        multiplier = next(
            (int(float(part.split("=")[1])) for part in field if part.lower().startswith("m=")),
            1,
        )
        per_device = max(1, -(-int(round(width * 1000)) // int(limit * 1000)))
        counts[device_name(line)] = multiplier * per_device
    return counts


def span_of(order, widths, touching) -> float:
    """`hpwl` with the net map handed in, so it can be called in a loop."""
    at, x = {}, 0.0
    for gate in order:
        at[gate] = x + widths[gate] / 2
        x += widths[gate]
    total = 0.0
    for owners in touching.values():
        seats = [at[gate] for gate in owners if gate in at]
        if len(seats) > 1:
            total += max(seats) - min(seats)
    return total


#: How many swaps the anneal tries. Fixed, not a wall-clock budget, so
#: the generator draws the same block on a fast machine and a slow one --
#: a layout that depends on how busy the host was is not a layout.
ANNEAL_STEPS = 60_000

#: The seed. One number, stated, because an unstated seed is a result
#: nobody else can reproduce.
ANNEAL_SEED = 7


def annealed_order(
    devices, widths, steps: int = ANNEAL_STEPS, seed: int = ANNEAL_SEED, key=gate_of
):
    """The gate order that minimises `span_of`, by simulated annealing.

    Twenty-six gates is 26! orders, which is not searched exhaustively,
    so this is a good order and not provably the best one -- which is
    what the controls in the test are for. Deterministic: same devices,
    same widths, same order, on any machine.
    """
    import math
    import random

    rng = random.Random(seed)
    touching = nets(devices, key)
    current = sorted(gates(devices, key))
    cost = span_of(current, widths, touching)
    best, best_cost = list(current), cost
    temperature = max(cost, 1e-9) / 10
    for _ in range(steps):
        i, j = rng.randrange(len(current)), rng.randrange(len(current))
        current[i], current[j] = current[j], current[i]
        trial = span_of(current, widths, touching)
        if trial < cost or rng.random() < math.exp(-(trial - cost) / max(temperature, 1e-12)):
            cost = trial
            if trial < best_cost:
                best, best_cost = list(current), trial
        else:
            current[i], current[j] = current[j], current[i]
        temperature *= 0.99995
    return best, best_cost


def finger_widths(devices, limit: float = sky130.W_FINGER_MAX) -> dict:
    """A stand-in width per gate: its widest row's finger count.

    A proxy, and labelled one. A folded device's cell is about `nf` poly
    pitches wide, so a 0.42 um leg and a 1 um leg both cost one finger
    while a 64 um buffer costs thirteen -- which is the shape of the real
    thing, and not the real thing. Replace it with Magic's own extents
    once the gencells exist.
    """
    counts = folded(devices, limit)
    widest: dict[str, float] = {}
    for gate, lines in gates(devices).items():
        rows = {"n": 0, "p": 0}
        for line in lines:
            rows[flavour_of(line)] += counts[device_name(line)]
        widest[gate] = float(max(rows.values()))
    return widest


#: How far apart two gates' cells sit.
#:
#: **Not the diffusion spacing, which is what this was and what it
#: cannot be.** A gate has to be reachable, and measured on every cell
#: this block draws, the strap rails overhang the gate strap by exactly
#: 0.160 um on both sides -- `RAIL_WIDTH / 2`, since a rail runs from
#: its outermost bar centre plus half its width and the strap ends at
#: that centre. So there is no sliver of gate strap anywhere inside a
#: cell that a via1 could land on without sitting under a rail, and the
#: only place left is the gap.
#:
#: Which makes the gap a routing dimension rather than a spacing one.
#: It has to hold a landing clear of both neighbours on both of the two
#: layers it occupies: metal1 for the pad the strap extends into, and
#: metal2 for the pad above it, which must also clear the two rails
#: either side -- and metal2's landing is the larger, so it governs.
#: 0.65 um against the diffusion rule's 0.27.
#:
#: It costs 26 gaps times 0.38 um, which is 9.88 um of width on a block
#: that has 271 um of strip spare. Spacing rules are a floor here and
#: not the answer.
#: Metal3's own requirement on the gap, **measured**, because it
#: cannot be derived without assuming where a cell puts its bars.
#:
#: Every signal rail carries a riser up to metal3, and that riser's x
#: is not free: a two-bar device's drain rail spans one bar *centre*,
#: so `rail["x"]` is a point and the pad can only go there. A gate
#: landing therefore sits between two fixed risers, 0.02 um away in y,
#: and all three pads are 0.37 um wide and want 0.300 between them.
#: At the metal2 figure, 21 pairs were short by up to 0.075 um -- so
#: metal3 asks 0.150 more than metal2 does, and this is that figure
#: rather than an argument for it. `test_no_two_landings_crowd_on_
#: metal3` is what holds it: it fails if the number moves or if a
#: future cell puts its bars somewhere new.
METAL3_CROWDING = 0.800

#: Metal3 riser columns reserved in every gap between gate columns.
#:
#: **Measured, and the reason the gap is not a spacing figure at all.**
#: Routing this block needs 49 vertical metal3 columns -- 38 risers for
#: the 13 global nets and 11 for the local nets that cross between the
#: rows. At a gap sized only for a gate landing there are **15** free
#: full-height columns in 138, because the 112 metal3 pads sit at
#: device positions and a riser has to clear every one of them in both
#: row bands. So the columns do not exist and no router can find them:
#: a single-layer comb on metal4 failed on its 28th net, and a metal3
#: trunk failed on its first, and both failures were the same fact.
#:
#: Two per gap over 26 gaps is 52 against the 49 wanted. The channel is
#: part of the floorplan rather than something a router discovers,
#: which is how a standard cell row has always worked.
#:
#: It costs 26 gaps times 1.20 um and takes the block to about 112 um
#: in a 334.88 um strip. `test_the_block_has_the_riser_columns_it_needs`
#: is what holds it.
RISER_COLUMNS = 4

#: A metal3 riser's width, set by **via3's corner enclosure** and not by
#: metal3's own minimum width: 0.38 against 0.30.
#:
#: `via3.4` asks 0.06 um of metal3 around a via3 and `via3.5` asks 0.09
#: "of 2 adjacent edges". A 0.32 um riser satisfies the first and fails
#: the second, on **every one of the 112 vias** -- which is the same
#: lesson via2 taught the input switches, where only a symmetric pad
#: built from the corner figure passed. The side rule is never the one
#: that governs.
RISER_WIDTH = max(
    sky130.METAL3_WIDTH_MIN,
    sky130.VIA3_SIDE + 2 * sky130.VIA3_METAL3_ENCLOSURE_CORNER,
)

#: Centre-to-centre of the risers in a channel.
RISER_PITCH = RISER_WIDTH + sky130.METAL3_SPACING

GATE_GAP = max(
    METAL3_CROWDING,
    METAL3_CROWDING + RISER_COLUMNS * (sky130.METAL3_WIDTH_MIN + sky130.METAL3_SPACING),
    sky130.VIA1_SIDE + 2 * sky130.VIA1_METAL1_ENCLOSURE_ADJACENT + 2 * sky130.METAL1_SPACING,
    sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL2_ENCLOSURE_ADJACENT + 2 * sky130.METAL2_SPACING,
    sky130.DIFFTAP_SPACING,
)


def pack_columns(devices, order, sizes, gap: float = GATE_GAP, key=gate_of) -> tuple[dict, dict]:
    """Place each gate as a column: its nfets in one row, its pfets above.

    Two rows and not one per device, because a gate's two halves share
    their input -- the gate line is the same net -- so putting them in
    one column makes that net a vertical stub rather than a journey. It
    is the standard-cell arrangement and it is chosen here for the same
    reason standard cells choose it.

    Returns the placement, keyed by device name, and the two rows'
    baselines.
    """
    found = gates(devices, key)
    placed, x = {}, 0.0
    for gate in order:
        if gate not in found:
            raise ValueError(f"{gate} is in the order and not in the netlist")
        column = {"n": [], "p": []}
        for line in found[gate]:
            column[flavour_of(line)].append(device_name(line))
        widest = 0.0
        for row, names in column.items():
            offset = 0.0
            for name in sorted(names):
                width, height, cell = sizes[name]
                placed[name] = (row, x + offset, width, height, cell)
                offset += width + gap
            widest = max(widest, offset - gap if names else 0.0)
        if widest <= 0:
            raise ValueError(f"{gate} placed nothing")
        x += widest + gap
    # The rows are separated by what the *rings* need, not by what the
    # devices need. Each row carries a ring of its own -- the body tie,
    # mandatory -- and between two of them sit two ring allowances and
    # the gap the two implants demand of each other. Spaced at the device
    # gap instead, which is what the first version did, the two rings
    # land on each other: 374 BEOL, 627 FEOL and 3345 Magic errors
    # against zero. It is the same arithmetic `input_switch_place.pack`
    # does between its twelve rows, reused rather than restated.
    import input_switch_guard as guard

    tallest = {"n": 0.0, "p": 0.0}
    for row, _, _, height, _ in placed.values():
        tallest[row] = max(tallest[row], height)
    lift = (
        tallest["n"]
        + guard.ring_allowance("n")
        + guard.ring_allowance("p")
        + max(guard.row_gap("n"), guard.row_gap("p"))
    )
    return placed, {"n": 0.0, "p": lift}


def measured_widths(devices, sizes, gap: float = GATE_GAP, key=gate_of) -> dict:
    """Each gate's real width, from what Magic reports for its cells.

    This is what replaces `finger_widths` once the gencells exist, and
    the swap is the point: the order is annealed against the width the
    block will actually have, not against a proxy for it.
    """
    widest = {}
    for gate, lines in gates(devices, key).items():
        rows = {"n": 0.0, "p": 0.0}
        for line in lines:
            rows[flavour_of(line)] += sizes[device_name(line)][0] + gap
        widest[gate] = max(rows.values()) - gap
    return widest
