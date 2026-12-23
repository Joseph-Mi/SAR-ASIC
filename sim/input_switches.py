"""The sampling input switches as a schematic sheet, from their own netlist.

Eleven transmission gates in a binary row, one per branch of the array, all
sharing the sampled input `vs` and the two phase lines that open and close
them. This is the block that connects the array's bottom plates to the input
while a sample is taken, and lets go of them -- second, after the top switch
-- when it ends.

**Why each branch is a pair and not an NMOS.** Vin spans the whole reference,
and an NMOS pass device has `Vgs = VDD - Vin`, so its gate drive collapses as
the input rises; worse, its source *is* the level it passes, so the body
effect raises its threshold at the same time. Measured at the slow corner,
cold, on nine tenths of the supply, an NMOS alone passing the top of the
range reads over a thousand times the pair's resistance, while at half the
reference the PMOS contributes nothing at all -- it has less than a threshold
across it there (`sim/tests/test_probe.py`). Neither device covers the range;
the pair does, each carrying the end the other cannot.

**Why each branch is a row of unit devices and not one wide one.** Branch `k`
is `2**k` copies of one 0.5 um NMOS and one 1.0 um PMOS, which is what the
multiplier on each line says. `units` identical copies have exactly
`R_unit / units` of on-resistance, so the branch's time constant is
`R_unit * C_unit` whatever the branch weighs -- an identity rather than the
`R ~ 1/W` approximation a widened device would rest on, and the reason the
top switch's measured R*W droop does not reach these. It is also what makes
switch mismatch common-mode: every branch is built from the same geometry, so
what differs between branches is averaged over `units` draws of it.

**What the drawing has to be careful about, and both are recorded defects.**
The two FET symbols are drawn opposite ways round -- `pfet_01v8.sym` keeps its
drain where `nfet_01v8.sym` keeps its source -- so a pair drawn by copying one
flavour's pin offsets to the other swaps the PMOS's source and drain, which is
a circuit that is wrong and draws right. Here the PMOS is mirrored
(`PMOS_ROT`, `PMOS_FLIP`) so that its terminals land where the NMOS's do, and
the orientation is solved for against the symbol's own records rather than
tabulated. And every name sits *on its pin*: a name drawn on a stub once
reached one gate-pitch across and landed on the neighbour's body tie, merging
two nets and netlisting a gate that could never go high.

The sheet is held to the netlist by `sim/tests/test_input_switches.py`, which
netlists it back with the editor and compares it device by device.
"""

from __future__ import annotations

import analog
import devices
from sheet import (
    BULK,
    FORMAT,
    LABEL,
    PORT,
    REPO,
    SECTIONS,
    SHEET_DIR,
    elements,
    instance,
    placed,
    regenerate,
)
from sheet import symbol as sheet_symbol

SHEET = SHEET_DIR / f"{analog.INPUT_SWITCHES_NAME}.sch"
SYMBOL = SHEET_DIR / f"{analog.INPUT_SWITCHES_NAME}.sym"

#: The scheme the sheet is drawn from: the sky130 devices, because the sheet
#: is what LVS will be handed and LVS runs against the process rather than
#: against the generic models the early benches used. The *sizes* are the
#: defaults every bench shares, so this names a device library and nothing
#: else about the circuit.
DRAWN_WITH = analog.NonOverlap(devices=devices.Sky130())

#: What each branch's two devices are called, by the netlist's own naming.
NMOS_PREFIX = "in"
PMOS_PREFIX = "inp"

# ---------------------------------------------------------------- the drawing
#
# One column a branch, weights ascending left to right, each column a pair side
# by side so that a reader sees two devices in parallel rather than a stack.
# The plates leave upward and `vs` downward, which is the order the charge
# moves when the gate opens and the way the top switch's own sheet stacks its
# two. `vs` is one unbroken wire along the bottom rather than a name repeated
# eleven times, for the reason the array draws its top plate that way: a reader
# should be able to see that there is exactly one of it. The phases are carried
# by name instead, because a rail for either would have to cross every plate
# riser on the sheet.

#: Across: between the two devices of one pair, and between pairs.
PAIR_GAP = 100
PITCH = 260

#: Down: the devices' own row, the rail joining a pair's two plates, the port
#: above it, and the one `vs` trunk below.
DEVICE_Y = 0
PLATE_Y = -140
PORT_Y = -260
TRUNK_Y = 160

#: How far left of the first column the trunk runs before its own port, and
#: where the terminals carried by name are declared.
MARGIN_X = 180
BOUNDARY_PITCH = 40

#: The mirroring that puts the PMOS's terminals where the NMOS keeps its own.
#: Solved against the symbol's records by `sim/tests/test_input_switches.py`
#: rather than trusted here, because this is the pair of symbols whose
#: disagreement the repository has already been caught by.
PMOS_ROT = 2
PMOS_FLIP = 1


def _columns(n_bits: int = analog.N_BITS) -> list[str]:
    """The branch tags, in the order the row draws them."""
    return analog.branch_tags(n_bits)


def _pairs(scheme=None, n_bits: int = analog.N_BITS):
    """Each branch's devices, read out of the netlist and keyed by branch.

    Read rather than rebuilt: the whole point of the block having a generator
    of its own is that the drawing and the benches cannot be two circuits.
    """
    netlisted = "\n".join(
        analog.input_switch_devices(n_bits, DRAWN_WITH if scheme is None else scheme)
    )
    found = elements(netlisted)
    pairs = {}
    for tag in _columns(n_bits):
        pairs[tag] = [
            (name, found.pop(name))
            for name in (f"{NMOS_PREFIX}{tag}", f"{PMOS_PREFIX}{tag}")
            if name in found
        ]
    if found:
        raise ValueError(
            f"the input switches netlist devices this drawing has no column for: "
            f"{sorted(found)}. A switch that is not one branch's pair is a different "
            "drawing and wants a column, not a place in one of these."
        )
    return pairs


def check(scheme=None, n_bits: int = analog.N_BITS) -> None:
    """Refuse a drawing that is not the row of switches the netlist states.

    What an element-by-element comparison cannot catch, because this module
    would be generating both sides of it: the weighting, which is the whole
    circuit; a pair whose two gates are on one line, which draws identically
    and is not a transmission gate at all; and the two flavours swapped,
    which is the recorded symbol trap.
    """
    pairs = _pairs(scheme, n_bits)
    declared = set(analog.input_switch_terminals(n_bits))

    weights = {}
    for tag, devs in pairs.items():
        if not devs:
            raise ValueError(f"branch {tag} netlists no switch at all")
        plate = f"{analog.plates.BRANCH_PREFIX}{tag}"
        multipliers = set()
        for name, element in devs:
            stray = sorted(set(element.nets.values()) - declared)
            if stray:
                raise ValueError(f"{name} reaches {stray}, which this block does not bring out")
            if element.nets["D"] != plate:
                raise ValueError(
                    f"{name} is on {element.nets['D']} and sits in branch {tag}'s column, "
                    f"whose plate is {plate}: a switch in the wrong column wires a branch "
                    "to its neighbour's plate and draws correctly doing it"
                )
            if element.nets["S"] != "vs":
                raise ValueError(
                    f"{name}'s source is {element.nets['S']}, not vs. Every switch here "
                    "shares the one sampled input; a branch sampling anything else is "
                    "not in the same array"
                )
            multipliers.add(int(dict(p.split("=") for p in element.attributes.split()[1:])["m"]))
        if len(multipliers) != 1:
            raise ValueError(
                f"branch {tag}'s two devices carry different multipliers ({sorted(multipliers)}): "
                "the pair is one switch and both halves weigh the same branch"
            )
        weights[tag] = multipliers.pop()

        nmos = dict(devs).get(f"{NMOS_PREFIX}{tag}")
        pmos = dict(devs).get(f"{PMOS_PREFIX}{tag}")
        if nmos is not None and "nfet" not in nmos.symbol:
            raise ValueError(
                f"{NMOS_PREFIX}{tag} is drawn with {nmos.symbol}, which is not an NMOS"
            )
        if pmos is None:
            continue
        if "pfet" not in pmos.symbol:
            raise ValueError(f"{PMOS_PREFIX}{tag} is drawn with {pmos.symbol}, which is not a PMOS")
        if nmos is not None and nmos.nets["G"] == pmos.nets["G"]:
            raise ValueError(
                f"branch {tag}'s two gates are both on {nmos.nets['G']}: a pair driven by one "
                "line is not a transmission gate -- the two devices have to be opened by "
                "opposite phases or one of them is always off"
            )
        if nmos is not None and nmos.nets["G"] != "phi_bot":
            raise ValueError(f"{NMOS_PREFIX}{tag}'s gate is on {nmos.nets['G']}, not phi_bot")
        if pmos.nets["G"] != "phi_bot_n":
            raise ValueError(f"{PMOS_PREFIX}{tag}'s gate is on {pmos.nets['G']}, not phi_bot_n")

    expected = dict(zip(_columns(n_bits), analog.branch_multipliers(n_bits), strict=True))
    if weights != expected:
        raise ValueError(
            f"the switches weigh {weights}, which is not a binary row with one dummy "
            f"({expected}). The ratio is the circuit here, exactly as it is in the array: "
            "a row that is not binary converts a different transfer function and every "
            "device in it still compares equal"
        )


def sheet(scheme=None, n_bits: int = analog.N_BITS) -> str:
    """The sheet, text."""
    check(scheme, n_bits)
    pairs = _pairs(scheme, n_bits)
    columns = _columns(n_bits)

    records = [FORMAT, *SECTIONS]
    records.append(
        f"T {{{analog.INPUT_SWITCHES_NAME} -- the switches that hold the array's bottom "
        f"plates at the sampled input, and let go of them second.}} "
        f"{-MARGIN_X} {PORT_Y - 120} 0 0 0.4 0.4 {{}}"
    )
    records.append(
        "T {Each branch is a transmission gate: an NMOS alone cannot pass the top of the "
        "input range,\nand the PMOS does nothing in the bottom half. Each is this many "
        "copies of one unit device,\nnot one wide device -- so every branch settles with "
        "the same time constant. See sim/input_switches.py.} "
        f"{-MARGIN_X} {PORT_Y - 80} 0 0 0.25 0.25 {{}}"
    )

    # Where every device goes, solved before anything is drawn, because the
    # trunk has to reach the last source pin and that pin is not at the last
    # column's x -- it is one pin offset to the right of it. Assuming the two
    # were the same left the dummy's PMOS hanging 20 units short of the trunk,
    # on a net the editor named for itself, and the drawing looked right: the
    # netlist-back is what said otherwise, which is the whole reason it exists.
    row = []
    for index, tag in enumerate(columns):
        # Not strict: a branch is a pair in the design and one device under a
        # scheme with no PMOS, and the drawing follows the netlist into that
        # rather than keeping a pair of its own. It cannot silently drop a
        # third device, because `_pairs` has already refused any name that is
        # not one of this branch's two.
        for offset, (name, element) in zip((0, PAIR_GAP), pairs[tag], strict=False):
            x = index * PITCH + offset
            rot, flip = (PMOS_ROT, PMOS_FLIP) if name.startswith(PMOS_PREFIX) else (0, 0)
            at = {
                t: tuple(round(v) for v in xy)
                for t, xy in placed(element.symbol, x, DEVICE_Y, rot, flip).items()
            }
            row.append((index, tag, name, element, x, rot, flip, at))

    right = max(at["S"][0] for *_, at in row)
    records.append(f"N {-MARGIN_X} {TRUNK_Y} {right} {TRUNK_Y} {{}}")
    records.append(instance(PORT["inout"], -MARGIN_X, TRUNK_Y, "name=pvs lab=vs"))

    for index, tag in enumerate(columns):
        base = index * PITCH
        plate = f"{analog.plates.BRANCH_PREFIX}{tag}"
        drains = []
        for _, _, name, element, x, rot, flip, at in [r for r in row if r[0] == index]:
            records.append(instance(element.symbol, x, DEVICE_Y, element.attributes, rot, flip))
            dx, dy = at["D"]
            sx, sy = at["S"]
            records.append(f"N {dx} {dy} {dx} {PLATE_Y} {{}}")
            records.append(f"N {sx} {sy} {sx} {TRUNK_Y} {{}}")
            drains.append(dx)
            gx, gy = at["G"]
            records.append(instance(LABEL, gx, gy, f"name=l{name}g lab={element.nets['G']}"))
            bx, by = at[BULK]
            records.append(instance(LABEL, bx, by, f"name=l{name}b lab={element.nets[BULK]}"))

        if len(drains) > 1:
            records.append(f"N {min(drains)} {PLATE_Y} {max(drains)} {PLATE_Y} {{}}")
        records.append(f"N {drains[0]} {PLATE_Y} {drains[0]} {PORT_Y} {{}}")
        records.append(instance(PORT["inout"], drains[0], PORT_Y, f"name=p{index} lab={plate}"))
        units = analog.branch_multipliers(n_bits)[index]
        label = "dummy" if tag == analog.plates.DUMMY_TAG else f"bit {tag}"
        records.append(
            f"T {{{label}\n{units} unit{'s' if units != 1 else ''}}} "
            f"{base - 20} {TRUNK_Y + 30} 0 0 0.25 0.25 {{}}"
        )

    # Every terminal the block declares has to appear on the page as a port and
    # not only as a label. A net keeps its name from the wire it was drawn on,
    # so a sheet missing a port symbol netlists exactly the same devices and
    # declares a different boundary -- which is why the element comparison
    # cannot see it and the port list is asserted on its own. The phases and
    # the two bulks are the ones that need it here: they are named on their
    # pins, so they are declared over here instead.
    drawn = {"vs"} | {f"{analog.plates.BRANCH_PREFIX}{tag}" for tag in columns}
    for index, terminal in enumerate(analog.input_switch_terminals(n_bits)):
        if terminal in drawn:
            continue
        y = PORT_Y + index * BOUNDARY_PITCH
        direction = "in" if terminal.startswith("phi_") else "inout"
        records.append(instance(PORT[direction], -MARGIN_X, y, f"name=p{terminal} lab={terminal}"))

    return "\n".join(records) + "\n"


def sides(n_bits: int = analog.N_BITS) -> dict[str, str]:
    """Which edge of the symbol's box each terminal leaves by.

    The plates to the right, where the array sits on the tile's sheet, and
    everything the row shares to the left, where the generator and the input
    are. A drawing choice and only that -- the port order is
    `analog.input_switch_terminals` and does not follow from this, which is
    the distinction that cost this project a symbol wired strobe-to-phase.
    """
    placement = {"vs": "left", "phi_bot": "left", "phi_bot_n": "left"}
    placement |= {"vdd": "bottom", "vss": "bottom"}
    for tag in _columns(n_bits):
        placement[f"{analog.plates.BRANCH_PREFIX}{tag}"] = "right"
    return placement


def directions(n_bits: int = analog.N_BITS) -> dict[str, str]:
    """The two phases are the only ones that point. A transmission gate
    conducts both ways, so `vs` and every plate is driven from either side
    depending on the phase, which is what `inout` says."""
    pointing = {"phi_bot": "in", "phi_bot_n": "in"}
    return {
        terminal: pointing.get(terminal, "inout")
        for terminal in analog.input_switch_terminals(n_bits)
    }


#: The rails, and only the rails. `vs` is a driven analog node and not a
#: supply, however much sharing one wire across the row makes it look like
#: one; drawing it in the supply colour would say the sample sits on a rail.
SUPPLIES = ("vdd", "vss")


def symbol(n_bits: int = analog.N_BITS) -> str:
    """The block's symbol, declaring exactly its terminals, in its order."""
    return sheet_symbol(
        analog.INPUT_SWITCHES_NAME,
        analog.input_switch_terminals(n_bits),
        directions(n_bits),
        sides(n_bits),
        supplies=SUPPLIES,
    )


#: Who owns the sheet's arrangement. `generated` while the placement here is
#: the arrangement; `drawn` once it is taken over in the editor, after which a
#: regeneration leaves it alone and writes what it would have produced under
#: build/. Eleven regular columns is an arrangement a generator can state, so
#: this stays generated until a person needs it to say something else.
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
        held_by="sim/tests/test_input_switches.py",
    )


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1:]))
