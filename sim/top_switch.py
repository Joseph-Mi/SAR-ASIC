"""The top switch as a schematic sheet, generated from its own netlist.

One transistor, and still a block of its own. It is the device DD-11 orders
every other phase around -- the top switch must let go before the input
switches, because it passes a constant Vcm and so dumps the same channel
charge every conversion, which is an offset the field removes, while the
input switches' dump depends on Vin and is distortion. And it is the device
DD-13's floating top plate hangs on. Drawing, laying out and extracting it
on its own is what four deferred questions are waiting for: what the finger
split costs in junction capacitance, whether a wide switch is drawn as
fingers at all (worth twelvefold in off-state leakage), the bend-against-
leakage cross-check, and DD-16's reopen trigger.

**This sheet draws it as the netlist states it -- two parallel
single-finger devices and not one two-finger device -- and the layout does
not.** The distinction is the whole of it: "drawn" here means this page,
and the block's GDS is one 8 um finger (`scripts/top-switch-layout.py`,
`docs/switch-layout.md`). The two are allowed to differ and netgen's
parallel reduction is what holds them together; it is the *netlist* both
answer to, not each other. Saying "it is drawn" without naming the artifact
read as an instruction about the layout, and cost a reader a day. `devices.Sky130`
splits anything wider than the models' bin at `W_FINGER_MAX`, so 8 um of top
switch netlists as `W=4 nf=1 mult=2 m=2`. A drawn multi-finger device shares
a diffusion between neighbours and carries `int((nf+1)/2)` junction regions
instead of `nf`, which is 1.33x less junction at this switch. That gap is a
real open finding and it is deliberately not pre-empted here: `analog.
top_switch_devices` is the one definition, this sheet reads it, and when the
netlister starts passing `nf` this sheet follows on the next regeneration
rather than disagreeing with every measurement in the repository in the
meantime.

The sheet is held to that netlist by `sim/tests/test_top_switch.py`, which
netlists it back with the editor and compares the device element by element.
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

SHEET = SHEET_DIR / f"{analog.TOP_SWITCH_NAME}.sch"
SYMBOL = SHEET_DIR / f"{analog.TOP_SWITCH_NAME}.sym"

#: The scheme the sheet is drawn from: the sky130 devices, because the sheet
#: is what LVS will be handed and LVS runs against the process rather than
#: against the generic models the early benches used. The *sizes* are the
#: defaults every bench shares, so this names a device library and nothing
#: else about the circuit.
DRAWN_WITH = analog.NonOverlap(devices=devices.Sky130())

# ---------------------------------------------------------------- the drawing
#
# The device in the middle, the plate leaving upward and `vcm` downward,
# because that is the order the charge moves when the switch opens and it is
# how the tile's own sheet stacks the two. The gate comes in from the left,
# from the generator. The body tie is named on its pin rather than on a stub
# reaching out to it -- a stub is what a person draws and it is what the
# generator's sheet drew first, where between parallel legs it landed one
# gate's label on the neighbour's body tie and merged the two nets.

#: Where the device sits, and how far its two switched terminals reach before
#: their ports.
DEVICE_X, DEVICE_Y = 0, 0
PLATE_Y = -180
VCM_Y = 180

#: How far left the gate runs before its port.
GATE_X = -220

#: Where terminals that have no wire of their own are declared: a short
#: column under the gate's port, the way the generator's sheet declares its
#: boundary. They connect by name, which is what a label does.
BOUNDARY_Y = 80
BOUNDARY_PITCH = 40


def _device(scheme: analog.NonOverlap | None = None):
    """The one element this sheet is of, read out of the netlist."""
    netlisted = "\n".join(analog.top_switch_devices(DRAWN_WITH if scheme is None else scheme))
    found = elements(netlisted)
    if len(found) != 1:
        raise ValueError(
            f"the top switch netlists as {len(found)} devices ({sorted(found)}) and this "
            "sheet draws one. A switch built from more than one element is a different "
            "drawing and wants a row, not a single placement."
        )
    return next(iter(found.items()))


def check(scheme: analog.NonOverlap | None = None) -> None:
    """Refuse a drawing that is not of the switch the netlist states.

    Three ways this one could be quietly wrong, and none of them would be
    caught by comparing the sheet against itself: a terminal on a net the
    block does not bring out, a device that is not an NMOS, and a gate wired
    to anything but the phase whose whole purpose is to open this switch
    first.
    """
    name, element = _device(scheme)
    declared = set(analog.top_switch_terminals())
    stray = sorted(set(element.nets.values()) - declared)
    if stray:
        raise ValueError(f"{name} reaches {stray}, which the top switch does not bring out")
    if "nfet" not in element.symbol:
        raise ValueError(
            f"{name} is drawn with {element.symbol}: the top switch passes Vcm, which an "
            "NMOS passes well and a PMOS does not at this common mode"
        )
    if element.nets["G"] != "phi_top":
        raise ValueError(
            f"{name}'s gate is on {element.nets['G']}, not phi_top. DD-11's ordering is "
            "that this switch opens first, and it is this gate that the generator's "
            "off-detector watches to know that it has"
        )


def sheet(scheme: analog.NonOverlap | None = None) -> str:
    """The sheet, text."""
    check(scheme)
    name, element = _device(scheme)

    records = [FORMAT, *SECTIONS]
    records.append(
        f"T {{{analog.TOP_SWITCH_NAME} -- the switch that returns the array's top "
        f"plate to vcm.}} {GATE_X} {PLATE_Y - 120} 0 0 0.4 0.4 {{}}"
    )
    records.append(
        "T {This SHEET draws the netlist's own construction: wider than the models' "
        "bin,\nso parallel single-finger devices (m=2) and not one multi-finger "
        "device.\nThe LAYOUT is one 8 um finger and is not a copy of this -- see "
        "docs/switch-layout.md.\nBoth answer to the netlist, not to each other; "
        "netgen's parallel reduction is the tie.} "
        f"{GATE_X} {PLATE_Y - 80} 0 0 0.25 0.25 {{}}"
    )

    records.append(instance(element.symbol, DEVICE_X, DEVICE_Y, element.attributes))

    at = placed(element.symbol, DEVICE_X, DEVICE_Y, 0, 0)
    ports = {"D": (PLATE_Y, "inout"), "S": (VCM_Y, "inout")}
    for terminal, (py, direction) in ports.items():
        px, pin_y = (round(v) for v in at[terminal])
        net = element.nets[terminal]
        records.append(f"N {px} {pin_y} {px} {py} {{}}")
        records.append(instance(PORT[direction], px, py, f"name=p{net} lab={net}"))

    gx, gy = (round(v) for v in at["G"])
    gate = element.nets["G"]
    records.append(f"N {GATE_X} {gy} {gx} {gy} {{}}")
    records.append(instance(PORT["in"], GATE_X, gy, f"name=p{gate} lab={gate}", rot=0, flip=0))

    bx, by = (round(v) for v in at[BULK])
    records.append(instance(LABEL, bx, by, f"name=lbulk lab={element.nets[BULK]}"))

    # Every terminal the block declares has to appear on the page as a port,
    # not only as a label. A net keeps its name from the wire it was drawn
    # on, so a sheet missing a port symbol netlists the same elements and
    # declares a different boundary -- which is why the element comparison
    # cannot catch it and the port list is asserted on its own. The bulk is
    # the one that needs this here: its pin sits between the two vertical
    # runs, so it is named where it stands and declared over here instead.
    declared = {element.nets[t] for t in ports} | {element.nets["G"]}
    for index, terminal in enumerate(analog.top_switch_terminals()):
        if terminal in declared:
            continue
        y = BOUNDARY_Y + index * BOUNDARY_PITCH
        records.append(instance(PORT["inout"], GATE_X, y, f"name=p{terminal} lab={terminal}"))

    return "\n".join(records) + "\n"


def sides() -> dict[str, str]:
    """Which edge of the symbol's box each terminal leaves by.

    The plate to the right, where the array and the comparator are on the
    tile's sheet; the phase in from the left, where the generator is. A
    drawing choice and only that -- the port order is
    `analog.top_switch_terminals` and does not follow from this.
    """
    return {"top": "right", "phi_top": "left", "vcm": "bottom", "vss": "bottom"}


def directions() -> dict[str, str]:
    """`phi_top` is the only one that points. A MOS switch conducts both ways,
    so the plate and `vcm` are each driven from either side depending on the
    phase, which is what `inout` says."""
    return {"top": "inout", "phi_top": "in", "vcm": "inout", "vss": "inout"}


#: `vss` is a rail and `vcm` is not, however much the name suggests otherwise:
#: it is a driven analog reference whose steadiness within a conversion is the
#: whole of what DD-10 asks of it. Drawing it in the supply colour would say
#: the opposite.
SUPPLIES = ("vss",)


def symbol() -> str:
    """The block's symbol, declaring exactly its terminals, in its order."""
    return sheet_symbol(
        analog.TOP_SWITCH_NAME,
        analog.top_switch_terminals(),
        directions(),
        sides(),
        supplies=SUPPLIES,
    )


#: Who owns the sheet's arrangement. `generated` while the placement here is
#: the arrangement; `drawn` once it is taken over in the editor, after which a
#: regeneration leaves it alone and writes what it would have produced under
#: build/. One device does not need arranging by hand, so this stays
#: generated until the switch gains company.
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
        held_by="sim/tests/test_top_switch.py",
    )


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1:]))
