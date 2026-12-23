"""The DAC switches and their drivers as a schematic sheet, from their own
netlist.

Eleven branches, each holding its own bottom plate at the reference or at
ground during a conversion, and each with the logic and the taper that drive
the two switches doing it. This is the block the digital half's `dac_b` bus
arrives at, and the one DD-18 is about.

**Why a branch is a driver and not a switch.** The switches are binary-sized
-- branch `k` is `2**k` units -- so the gate a driver charges runs from half a
micrometre on the LSB branch to 512 on the MSB's PMOS. Left on the digital
side that would be ten different loads for STA to close against, across a
tile-crossing route; given one depth for the whole bus it would be four stages
of delay on a branch whose switch is half a micrometre wide. So each branch's
chain is as deep as its own load asks and no deeper, which comes out at zero
stages on the four lightest branches -- where the NOR that forms the gate *is*
the driver -- and five on the MSB's reference switch. What the boundary sees
of all of it is one number: 4.00 um of gate on every bit, the same on bit 0 as
on bit 9 (`analog.dac_bit_load`).

**Why the logic is two NORs and an inverter.** The switch to ground wants the
conversion line up and the bit down, which is `NOR(cnv_n, bit)` and already the
polarity its gate wants. The switch to the reference wants both up, which is
that same gate against the bit's complement -- and its gate wants the opposite
polarity. So one taper is even and the other odd, and where a load's depth
comes out the wrong parity the extra stage goes at the *front*, where it is a
unit inverter, rather than at the back, where it would be the widest device in
the block.

**Why the inverted conversion line is inside the block.** `cnv_n` belongs to no
other: one copy serves the whole array, it is tapered for the array's own
fan-in, and all twenty-one of its readers are drivers here. Drawn as an input
the sheet would carry a line arriving from nowhere and the generator -- which
makes `phi_conv`, not its complement -- would appear to drive a node it has
never heard of. So the port is `phi_conv` and the inversion is this sheet's
first row.

**What the drawing has to be careful about.** Three things, each a recorded
defect of this repository:

* `cnv_n` is read by twenty-one gate inputs, more times than any label on any
  sheet here has been repeated, and at the leg pitch where a name drawn on a
  stub once landed on the neighbour's body tie and merged two nets. Every name
  here sits on its pin (`sheet.gate`).
* **The PMOS switch's bulk is `vdd` and not `vref`.** It passes the reference
  and its well is tied to the supply, which is what `analog._dac_switches`
  netlists and is deliberate -- a well at `vref` would buy on-resistance and
  spend unconditional forward-bias margin. A sheet that ties the well to the
  source draws the obvious thing and is a different circuit.
* **Two drawing idioms share the page.** A switch carries `m=units` -- it is
  that many copies of one unit device, which is what makes every branch's time
  constant identical rather than approximately so -- while a taper stage is
  one device scaled to its step. Both are read out of the netlist, so the
  sheet cannot state a third opinion about either.

**And one thing the drawing cannot be careful about, which is why `check`
exists.** Every branch has the same shape. A sheet with two bits transposed,
or with a switch in the wrong row, netlists eleven well-formed branches and
converts a different transfer function -- and every device in it still
compares equal, because the comparison is by name. So the weighting, each
switch's own plate, each switch's own gate line, and the parity of each taper
are asserted structurally before anything is drawn.

The sheet is held to the netlist by `sim/tests/test_dac_switches.py`, which
netlists it back with the editor and compares it device by device.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field

import analog
import devices
from sheet import (
    FORMAT,
    PORT,
    REPO,
    SECTIONS,
    SHEET_DIR,
    Gates,
    elements,
    gate,
    instance,
    regenerate,
    stack,
)
from sheet import symbol as sheet_symbol

SHEET = SHEET_DIR / f"{analog.DAC_SWITCHES_NAME}.sch"
SYMBOL = SHEET_DIR / f"{analog.DAC_SWITCHES_NAME}.sym"

#: The scheme the sheet is drawn from: the sky130 devices, because the sheet
#: is what LVS will be handed and LVS runs against the process rather than
#: against the generic models the early benches used. The *sizes* are the
#: defaults every bench shares, so this names a device library and nothing
#: else about the circuit.
DRAWN_WITH = analog.NonOverlap(devices=devices.Sky130())

#: The nets every branch reaches and none of them draws a wire to. `vref` is
#: not a supply -- it is the level the PMOS switches pass, and the node this
#: block loads hardest, since the reference pin sags at the first trial -- but
#: on the page it is the same kind of thing as a rail: one net that every
#: branch touches, so a wire for it would cross every chain on the sheet.
RAILS = ("vdd", "vss", "vref")

#: What each part of a branch is called, by the netlist's own naming, and the
#: order the signal passes through them -- which is also the order
#: `analog._dac_switches` emits them in, so that the page and the netlist can
#: be read side by side.
#:
#: `gn` is the NOR that forms the ground-side gate and `tn` its taper; `dn` is
#: the switch to ground. Then `bn` complements the bit, `gp` is the NOR that
#: forms the reference-side gate, `tp` its taper, and `dp` the switch to the
#: reference.
ROLES = ("gn", "tn", "dn", "bn", "gp", "tp", "dp")

#: The shared line's role, which belongs to no branch.
CONVERSION = "cnv"

#: Which devices make up the two switches, so that a role can be read as a
#: flavour without a table saying so twice.
SWITCHES = {"dn": "n", "dp": "p"}

#: The shared taper's devices: the stage, then the flavour.
SHARED_TAPER = re.compile(r"^bcnvn(?P<stage>\d+)(?P<flavour>[pn])$")


@dataclass(frozen=True)
class Cell:
    """One gate of the block, and which device plays each part in it.

    `place` is keyed by flavour and position the way `sheet.stack` wants it:
    `("p", 1)` is the second PMOS of a series stack, `("n", 0)` the first
    parallel NMOS.
    """

    name: str
    branch: str | None
    role: str
    stage: int
    place: dict[tuple[str, int], str] = field(default_factory=dict)


def _part(name: str, tags: list[str]) -> tuple[str | None, str, str, int, tuple[str, int]]:
    """Which cell a device belongs to and what part it plays in it.

    Attributed by matching the block's own naming rather than by one generic
    pattern, because a generic one cannot name these: the phase generator's
    reads a flavour and an index off the end of a cell, and here the switches
    put their flavour in the *middle* -- `dn9` is branch nine's switch to
    ground, which that pattern reads as device nine of a cell called `d`, and
    `dnd` it cannot read at all. Twenty switches collapsing into one cell is
    not a drawing that fails, it is a drawing that places twenty devices on
    one point.

    Every candidate is collected and exactly one is required, so a naming that
    two branches could claim fails here rather than being resolved by whichever
    was tried first.
    """
    found = []
    if (shared := SHARED_TAPER.match(name)) is not None:
        stage = int(shared["stage"])
        found.append((None, f"bcnvn{stage}", CONVERSION, stage, (shared["flavour"], 0)))
    for tag in tags:
        quoted = re.escape(tag)
        for role, flavour in SWITCHES.items():
            if name == f"{role}{tag}":
                found.append((tag, name, role, 0, (flavour, 0)))
        for role in ("gn", "gp"):
            pattern = rf"{role}{quoted}(?P<flavour>[pn])(?P<index>\d+)"
            if (m := re.fullmatch(pattern, name)) is not None:
                found.append((tag, f"{role}{tag}", role, 0, (m["flavour"], int(m["index"]))))
        if (m := re.fullmatch(rf"bn{quoted}(?P<flavour>[pn])", name)) is not None:
            found.append((tag, f"bn{tag}", "bn", 0, (m["flavour"], 0)))
        for role in ("tn", "tp"):
            pattern = rf"{role}{quoted}(?P<stage>\d+)(?P<flavour>[pn])"
            if (m := re.fullmatch(pattern, name)) is not None:
                stage = int(m["stage"])
                found.append((tag, f"{role}{tag}{stage}", role, stage, (m["flavour"], 0)))
    if len(found) != 1:
        raise ValueError(
            f"{name} is a device of {len(found)} cells this drawing can name "
            f"({[cell for _, cell, *_ in found]}). A device this cannot attribute to "
            "exactly one branch is a device the page would place nowhere or twice"
        )
    return found[0]


def cells(scheme: analog.NonOverlap | None = None, n_bits: int = analog.N_BITS) -> dict[str, Cell]:
    """Every gate the netlist builds, by cell.

    Read out of the netlist rather than rebuilt, which is the whole point of
    the block having a generator of its own: a gate that gains a transistor
    gains it on the page, and a gate the drawing places and the circuit does
    not is refused.
    """
    scheme = DRAWN_WITH if scheme is None else scheme
    tags = analog.branch_tags(n_bits)
    built: dict[str, Cell] = {}
    for name in elements("\n".join(analog.dac_switch_devices(n_bits, scheme))):
        branch, cell, role, stage, part = _part(name, tags)
        if cell not in built:
            built[cell] = Cell(name=cell, branch=branch, role=role, stage=stage)
        if part in built[cell].place:
            raise ValueError(f"{cell} has two devices at {part}")
        built[cell].place[part] = name
    return built


def _taper(tag: str, role: str, built: dict[str, Cell]) -> list[Cell]:
    """One side's taper stages, in order, refusing a chain with a gap in it.

    A missing stage is not a shorter taper: the stages are named by their step
    in the chain, so stage 2 without stage 1 is a chain whose middle the page
    would leave out while the netlist still drives through it.
    """
    stages = sorted(
        (c for c in built.values() if c.branch == tag and c.role == role),
        key=lambda c: c.stage,
    )
    for expected, cell in enumerate(stages):
        if cell.stage != expected:
            raise ValueError(
                f"branch {tag}'s {role} chain jumps from stage {expected - 1} to {cell.stage}: "
                "a taper with a stage missing is a chain the page breaks and the netlist does not"
            )
    return stages


def _chain(tag: str, built: dict[str, Cell]) -> list[Cell]:
    """A branch's cells, in the order the signal passes through them."""
    ordered: list[Cell] = []
    for role in ROLES:
        if role in ("tn", "tp"):
            ordered += _taper(tag, role, built)
        elif (cell := built.get(f"{role}{tag}")) is not None:
            ordered.append(cell)
    return ordered


# ---------------------------------------------------------------- the drawing
#
# One row per branch, weights ascending down the page, in the same order and
# with the same eleven members as the array's sheet and the input switches' --
# so a reader moving between the three sees the same branches in the same
# places. Above them, the one row that is not a branch: the inverted
# conversion line every branch reads.
#
# Within a row the cells run left to right in signal order, each gate drawn as
# the stack it is, and the lines between gates carried by name. What a reader
# needs from this sheet is which line each gate watches and how deep each
# branch's chain is, and both are what the arrangement shows.

#: Within a cell: the output node's height is the row's, the NMOS sit one step
#: below it and each PMOS one step above the next, so a stack hangs from the
#: output upward and a taller gate reaches toward its supply instead of pushing
#: the row apart.
STEP = 100

#: Side to side: between the parallel NMOS of one gate, and between gates.
LEG_PITCH = 100
CELL_GAP = 100

#: The output node's wire runs from the drain pin's own x, which the symbol
#: puts a little to the right of the instance's origin.
SPINE = 20

#: Those put together, as `sheet.gate` wants them.
GATES = Gates(step=STEP, leg_pitch=LEG_PITCH, spine=SPINE, rails=RAILS)

#: How far apart the rows sit, and where the first one's output node is.
ROW_PITCH = 480
ROW_Y = 0

#: Where the page's title sits, and the row captions.
TITLE_X = -420
TITLE_UP = 300

#: How far out from the leftmost gate the bus arrives, how far past the widest
#: row the plates leave, and how far apart the shared terminals stack.
MARGIN_X = 320
BOUNDARY_PITCH = 60


def _width(cell: Cell) -> int:
    """How wide a cell is on the page: its parallel legs, plus a gap.

    At least one leg's worth, because a cell with no pull-down at all -- the
    switch to the reference, which is a single PMOS -- still occupies a column.
    """
    return LEG_PITCH * (max(len(stack(cell.place, "n")), 1) - 1) + CELL_GAP


def rows(
    scheme: analog.NonOverlap | None = None, n_bits: int = analog.N_BITS
) -> list[tuple[str, list[Cell]]]:
    """Each row of the sheet, with its caption and its cells in order.

    Computed rather than tabulated, because what is in a row depends on how
    deep that branch's taper came out, which depends on the gate sizes. A
    tabulated row would have to be rewritten every time a size moved and would
    agree with the netlist until it did not.
    """
    scheme = DRAWN_WITH if scheme is None else scheme
    built = cells(scheme, n_bits)
    sw = scheme.switches
    placed_rows: list[tuple[str, list[Cell]]] = []

    shared = sorted((c for c in built.values() if c.branch is None), key=lambda c: c.stage)
    placed_rows.append(
        (
            f"the conversion line, inverted once for the whole array: "
            f"{analog.conversion_fan_in(n_bits, scheme):.2f} um of gate behind it",
            shared,
        )
    )

    units = analog.branch_multipliers(n_bits)
    for index, tag in enumerate(analog.branch_tags(n_bits)):
        chain = _chain(tag, built)
        count = units[index]
        if tag == analog.plates.DUMMY_TAG:
            caption = (
                "the terminating unit: one unit, no bit of its own, so it follows the "
                "conversion line alone and is held at ground throughout"
            )
        else:
            deep_n = len(_taper(tag, "tn", built))
            deep_p = len(_taper(tag, "tp", built))
            caption = (
                f"bit {tag}, {count} unit{'s' if count != 1 else ''}: "
                f"{sw.w_dac_n * count:g} um to ground behind {deep_n} taper "
                f"stage{'s' if deep_n != 1 else ''}, "
                f"{sw.w_dac_p * count:g} um to the reference behind {deep_p}"
            )
        placed_rows.append((caption, chain))

    drawn = {c.name for _, row in placed_rows for c in row}
    stranded = sorted(set(built) - drawn)
    if stranded:
        raise ValueError(
            f"the netlist builds gates this drawing places in no row: {stranded}. "
            "A gate the page leaves out is a gate the circuit still has"
        )
    return placed_rows


def check(scheme: analog.NonOverlap | None = None, n_bits: int = analog.N_BITS) -> None:
    """Refuse a drawing that is not the block the netlist states.

    What an element-by-element comparison cannot catch, because this module
    would be generating both sides of it. Every branch here has the same
    shape, so each of these draws a sheet that is well formed, netlists the
    right number of devices of the right kinds, and converts something else:

    * the **weighting**, which is the circuit -- a row that is not binary is a
      different transfer function and every device in it compares equal;
    * a switch **in the wrong row**, which wires a branch to its neighbour's
      plate or hangs it on its neighbour's gate line;
    * the two switches of a branch sharing **one gate line**, which is not a
      pair of switches at all -- at some level both conduct and the branch is a
      short from the reference to ground. That one is *not* checked here, and
      deliberately: each switch's gate is already required to be its own
      `gate_n{tag}` or `gate_p{tag}`, and those differ, so a check for the two
      being equal could never fire. A check that cannot report failure is the
      defect this project keeps collecting, so it is absent rather than
      reassuring. The sheet's own netlist is where it is read instead
      (`test_the_two_switches_of_a_branch_are_driven_by_different_lines`),
      which is a different measurement: that one reads the drawing;
    * the two **rails swapped**, which inverts every bit of the converter;
    * the PMOS switch's **well tied to its source**, the obvious thing to
      draw and a second well per branch that the netlist does not have;
    * a **taper of the wrong parity**, which drives each switch with the
      complement of what its gate wants, so the array holds every plate at
      the opposite rail and still settles beautifully doing it.
    """
    scheme = DRAWN_WITH if scheme is None else scheme
    built = cells(scheme, n_bits)
    found = elements("\n".join(analog.dac_switch_devices(n_bits, scheme)))
    declared = set(analog.dac_switch_terminals(n_bits))
    tags = analog.branch_tags(n_bits)
    units = analog.branch_multipliers(n_bits)

    reached: dict[str, int] = {}
    for element in found.values():
        for net in set(element.nets.values()):
            reached[net] = reached.get(net, 0) + 1
    dangling = sorted(net for net, count in reached.items() if count < 2 and net not in declared)
    if dangling:
        raise ValueError(
            f"{dangling} is reached by one device and is not a terminal of this block: "
            "a node with nothing on the other end of it is a line that goes nowhere"
        )

    for index, tag in enumerate(tags):
        plate = analog.plates.branch_label(index, n_bits)
        weights = {}
        for role, flavour in SWITCHES.items():
            cell = built.get(f"{role}{tag}")
            if cell is None:
                if role == "dp" and tag == analog.plates.DUMMY_TAG:
                    continue
                raise ValueError(f"branch {tag} netlists no {role} switch")
            element = found[cell.place[(flavour, 0)]]
            wanted = "nfet" if flavour == "n" else "pfet"
            if wanted not in element.symbol:
                raise ValueError(
                    f"{cell.name} is drawn with {element.symbol}, which is not an {wanted}"
                )
            if element.nets["D"] != plate:
                raise ValueError(
                    f"{cell.name} is on {element.nets['D']} and sits in branch {tag}'s row, "
                    f"whose plate is {plate}: a switch in the wrong row holds a branch at its "
                    "neighbour's level and draws correctly doing it"
                )
            rail = "vss" if flavour == "n" else "vref"
            if element.nets["S"] != rail:
                raise ValueError(
                    f"{cell.name}'s source is {element.nets['S']}, not {rail}. The NMOS of a "
                    "branch goes to ground and the PMOS to the reference; swapped, every bit "
                    "of the converter is inverted"
                )
            well = "vss" if flavour == "n" else "vdd"
            if element.nets["B"] != well:
                raise ValueError(
                    f"{cell.name}'s bulk is {element.nets['B']}, not {well}. The reference-side "
                    "switch passes vref and its well is tied to the supply: a well at vref is "
                    "the obvious thing to draw, buys on-resistance, and spends 0.8 V of "
                    "unconditional forward-bias margin the netlist does not spend"
                )
            line = f"gate_{flavour}{tag}"
            if element.nets["G"] != line:
                raise ValueError(f"{cell.name}'s gate is on {element.nets['G']}, not {line}")
            weights[role] = int(dict(p.split("=") for p in element.attributes.split()[1:])["m"])
        if set(weights.values()) != {units[index]}:
            raise ValueError(
                f"branch {tag}'s switches weigh {weights}, not {units[index]} units each. "
                "The ratio is the circuit here exactly as it is in the array, and a pair "
                "weighing different amounts is not one switch"
            )
        if tag == analog.plates.DUMMY_TAG:
            continue

        bit = f"dac_b[{index}]"
        for role, watched in (("gn", bit), ("gp", f"bit_n{tag}")):
            inputs = {found[name].nets["G"] for name in built[f"{role}{tag}"].place.values()}
            if inputs != {"cnv_n", watched}:
                raise ValueError(
                    f"{role}{tag} reads {sorted(inputs)}, not the conversion line and "
                    f"{watched}. The ground side reads the bit and the reference side its "
                    "complement; either one reading the other holds the branch at the "
                    "wrong rail for every code"
                )
        for role, parity, flavour in (("tn", 0, "ground"), ("tp", 1, "reference")):
            depth = len(_taper(tag, role, built))
            if depth % 2 != parity:
                raise ValueError(
                    f"branch {tag}'s taper to the {flavour} switch is {depth} stages, whose "
                    f"parity is wrong: that chain has to end at the polarity its gate wants, "
                    f"and an inverter chain's polarity is its length. One stage out and the "
                    "switch is on exactly when it should be off"
                )

    for tag in tags:
        for cell in _chain(tag, built):
            for name in cell.place.values():
                if found[name].nets["G"] in RAILS:
                    raise ValueError(
                        f"{name}'s gate is held at {found[name].nets['G']}. Nothing in this "
                        "block is tied off, so a gate on a rail is always a mistake -- and a "
                        "gate that cannot change is a switch that never moves"
                    )


def sheet(scheme: analog.NonOverlap | None = None, n_bits: int = analog.N_BITS) -> str:
    """The sheet, text."""
    scheme = DRAWN_WITH if scheme is None else scheme
    check(scheme, n_bits)
    laid = rows(scheme, n_bits)
    found = elements("\n".join(analog.dac_switch_devices(n_bits, scheme)))
    tag = itertools.count()

    records = [FORMAT, *SECTIONS]
    records.append(
        f"T {{{analog.DAC_SWITCHES_NAME} -- each branch's bottom plate held at the reference "
        f"or at ground,\nby a driver as deep as that branch's own load (DD-18).}} "
        f"{TITLE_X} {ROW_Y - TITLE_UP} 0 0 0.4 0.4 {{}}"
    )
    records.append(
        "T {A logic sheet: every gate is a stack, and the lines between gates are carried "
        "by\nname. The switches are the last cell of each row -- `m` copies of one unit "
        "device,\nnot one wide device, so every branch settles with the same time constant. "
        f"\nWhat the bus sees of the {2 ** (n_bits - 1)}-to-1 spread is one load: "
        f"{analog.dac_bit_load(scheme):.2f} um on every bit.\nThe arrangement is "
        "sim/dac_switches.py; the circuit is sim/analog.py, netlisted back\nand compared "
        "element by element by sim/tests/test_dac_switches.py.} "
        f"{TITLE_X} {ROW_Y - TITLE_UP + 60} 0 0 0.25 0.25 {{}}"
    )

    # Where every cell goes, solved before anything is drawn, because the
    # plates leave past the widest row and that width is not the last row's.
    places: dict[str, tuple[int, int]] = {}
    for index, (_, row) in enumerate(laid):
        x, y = 0, ROW_Y + index * ROW_PITCH
        for cell in row:
            places[cell.name] = (x, y)
            x += _width(cell)
    right = max(places[row[-1].name][0] + _width(row[-1]) for _, row in laid)

    for index, (caption, row) in enumerate(laid):
        y = ROW_Y + index * ROW_PITCH
        records.append(f"T {{{caption}}} {TITLE_X} {y - STEP * 3} 0 0 0.25 0.25 {{}}")
        for cell in row:
            x, _ = places[cell.name]
            records += gate(cell.name, cell.place, x, y, found, tag, GATES)

    # Every terminal the block declares has to appear on the page as a port and
    # not only as a label. A net keeps its name from the wire it was drawn on,
    # so a sheet missing a port symbol netlists exactly the same devices and
    # declares a different boundary -- which is why the element comparison
    # cannot see it and the port list is asserted on its own.
    #
    # The bus arrives on the left of the row it drives and the plate leaves on
    # the right of it, where the array sits on the tile's sheet; the four the
    # whole block shares stack above the row that is not a branch. All of them
    # are declarations rather than junctions, because on a logic sheet every
    # line is carried by name.
    for index, terminal in enumerate(analog.dac_switch_terminals(n_bits)):
        if terminal in RAILS or terminal == "phi_conv":
            y = ROW_Y - TITLE_UP + index * BOUNDARY_PITCH
            direction = "in" if terminal == "phi_conv" else "inout"
            records.append(instance(PORT[direction], TITLE_X, y, f"name=p{index} lab={terminal}"))
            continue
        branch = (
            terminal.removeprefix("dac_b[").removesuffix("]")
            if terminal.startswith("dac_b[")
            else analog.branch_tags(n_bits)[
                [analog.plates.branch_label(k, n_bits) for k in range(n_bits + 1)].index(terminal)
            ]
        )
        y = ROW_Y + (analog.branch_tags(n_bits).index(branch) + 1) * ROW_PITCH
        if terminal.startswith("dac_b["):
            records.append(instance(PORT["in"], -MARGIN_X, y, f"name=p{index} lab={terminal}"))
        else:
            records.append(
                instance(PORT["inout"], right + MARGIN_X, y, f"name=p{index} lab={terminal}")
            )
    return "\n".join(records) + "\n"


def sides(n_bits: int = analog.N_BITS) -> dict[str, str]:
    """Which edge of the symbol's box each terminal leaves by.

    The plates to the right, where the array sits on the tile's sheet, the bus
    and the phase to the left, where the macro and the generator are, and the
    reference with the supplies along the bottom. A drawing choice and only
    that -- the port order is `analog.dac_switch_terminals` and does not follow
    from this, which is the distinction that cost this project a symbol wired
    strobe-to-phase.
    """
    placement = {"phi_conv": "left"}
    placement |= {f"dac_b[{k}]": "left" for k in range(n_bits)}
    placement |= {"vref": "bottom", "vdd": "bottom", "vss": "bottom"}
    placement |= {analog.plates.branch_label(k, n_bits): "right" for k in range(n_bits + 1)}
    return placement


def directions(n_bits: int = analog.N_BITS) -> dict[str, str]:
    """The phase and the bus arrive; everything else is `inout`.

    A bottom plate is not an output even though this block is the only thing
    that drives it during a conversion: the input switches drive the same node
    while a sample is taken, and a node two blocks drive in turn is what
    `inout` says. `vref` is the same: current leaves this block into it as
    readily as it arrives, which is the whole of the reference pin's sag.
    """
    arriving = {"phi_conv"} | {f"dac_b[{k}]" for k in range(n_bits)}
    return {
        terminal: "in" if terminal in arriving else "inout"
        for terminal in analog.dac_switch_terminals(n_bits)
    }


#: The rails, and only the rails. `vref` is a driven analog node and not a
#: supply, however much every branch reaching it makes it look like one;
#: drawing it in the supply colour would say the reference cannot sag, and
#: the reference sagging at the first trial is a measured property of it.
SUPPLIES = ("vdd", "vss")


def symbol(n_bits: int = analog.N_BITS) -> str:
    """The block's symbol, declaring exactly its terminals, in its order."""
    return sheet_symbol(
        analog.DAC_SWITCHES_NAME,
        analog.dac_switch_terminals(n_bits),
        directions(n_bits),
        sides(n_bits),
        supplies=SUPPLIES,
    )


#: Who owns the sheet's arrangement. `generated` while the placement here is
#: the arrangement; `drawn` once it is taken over in the editor, after which a
#: regeneration leaves it alone and writes what it would have produced under
#: build/. Eleven rows whose contents follow each branch's own taper depth is
#: an arrangement a generator can state -- and one a person would have to
#: redraw every time a gate size moved -- so this stays generated.
ARRANGEMENT = "generated"

#: Where a regeneration puts the sheet it would have written, once the sheet
#: itself is hand-drawn.
PROPOSED = REPO / "build" / "schematic" / SHEET.name


def main(argv: list[str] | None = None) -> int:
    """Write the symbol, and the sheet if this stage still owns it."""
    return regenerate(
        list(argv if argv is not None else []),
        drawing=SHEET,
        description=SYMBOL,
        arrangement=ARRANGEMENT,
        draw=sheet,
        describe=symbol,
        proposed=PROPOSED,
        held_by="sim/tests/test_dac_switches.py",
    )


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1:]))
