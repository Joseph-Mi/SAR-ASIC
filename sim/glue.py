"""The forced-input glue as a schematic sheet, generated from its own netlist.

What the sheet is of: DFT mode 4, in gates, between the digital half's bus and
the DAC switches. `phi_dac` is the conversion line or `force_en`, and
`bit_dac[k]` is `dac_b[k]` unless the select is up, in which case it is
`force_hi` -- so the array samples a rail through the switches that already
exist and nothing is added in series with `vin`.

It is drawn as a logic sheet for the reason `sim/phase_gen.py` is: every gate
is a stack, PMOS above and NMOS below, and the lines between gates are carried
by name. What a reader needs here is *which line each gate watches* -- that
`sel` is made from `force_en_n` and the conversion line, and that `sel_hi` is
made from `sel` and therefore lags it, which is the whole reason a bit high in
both does not dip as conversion starts. Labelled gates say that on sight,
where a hundred and forty-eight devices wired across thirteen rows would bury
it. Within a gate the wires are real, because a stack is a picture of a gate
and a netlist is not.

**The ten bit rows are identical and that is the risk.** A sheet with two bits
transposed netlists ten well-formed rows and gates the wrong plate, and every
device in it still compares equal, because the comparison is by name. What
rules it out is that the row a cell goes in is *derived* from the bit in its
name rather than written down: `_bit_rows` builds them, so a transposition is
not expressible in this file.

The cells are not listed here either. They are read out of the netlist by name
-- `analog.force_glue_devices` builds every gate through `_nor`, `_inverter`
and `_taper`, and each names its devices after itself -- so this module says
where each cell goes and never what is in one. A gate that gains a transistor
appears on the sheet; a cell this file places and the netlist does not build
is refused.
"""

from __future__ import annotations

import itertools
import re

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

SHEET = SHEET_DIR / f"{analog.FORCE_GLUE_NAME}.sch"
SYMBOL = SHEET_DIR / f"{analog.FORCE_GLUE_NAME}.sym"

#: A device's name split into the cell it belongs to and its place in it, the
#: same way the generator's sheet reads its own: `for_orp1` is the second PMOS
#: of `for_or`, `for_a3n0` the first NMOS of bit 3's first NOR. Read rather
#: than tabulated, because the netlist builds these names.
CELL = re.compile(r"^(?P<cell>.+?)(?P<flavour>s?[pn])(?P<index>\d*)$")

#: The supplies, which every cell reaches and none of them draws.
RAILS = ("vdd", "vss")

# ---------------------------------------------------------------- the drawing
#
# Three shared rows and then one per bit. The shared rows are in the order the
# signals they make are needed: the conversion line the DAC switches run on,
# the select that says whether the bus is being overridden, and the second
# select that says which rail it is overridden to.

SHARED = (
    (
        "the conversion line out: phi_conv OR force_en, so the switches close"
        " while a rail is being sampled",
        ("for_or", "for_ori"),
    ),
    (
        "the select: force_en AND NOT phi_conv, buffered for the ten bits that read it",
        ("for_en", "for_sel", "for_selt0", "for_selt1"),
    ),
    (
        "the high select: made from sel, so it lags it -- which is what keeps a"
        " bit high in both from dipping",
        ("for_seli", "for_hi", "for_selhi", "for_selhit0", "for_selhit1"),
    ),
)

#: One bit's four cells, in the order the signal travels: the bus bit
#: inverted, gated against the select, gated against the high select, and
#: inverted out. The row each bit gets is its own index, so the arrangement
#: cannot transpose two bits.
BIT_CELLS = ("for_b{k}", "for_a{k}", "for_o{k}", "for_q{k}")

#: How far apart the rows sit, and where the first one's output node is.
ROW_PITCH = 560
ROW_Y = 0

#: Within a cell, side to side, and the drain pin's own offset -- the same
#: three the generator's sheet uses, because it is the same drawing.
STEP = 100
LEG_PITCH = 100
CELL_GAP = 100
SPINE = 20

GATES = Gates(step=STEP, leg_pitch=LEG_PITCH, spine=SPINE, rails=RAILS)


def _bit_rows(n_bits: int) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """One row a bit, derived from the bit's index rather than written out.

    This is what makes a transposition inexpressible: the cells in row `k` are
    the cells whose names carry `k`, so there is no table a mistake could be
    typed into.
    """
    return tuple(
        (
            f"bit {k}: dac_b[{k}] unless the select is up, and then force_hi",
            tuple(cell.format(k=k) for cell in BIT_CELLS),
        )
        for k in range(n_bits)
    )


def rows(n_bits: int = analog.N_BITS) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Every row of the sheet, captioned, top to bottom."""
    return SHARED + _bit_rows(n_bits)


def cells(
    scheme: analog.NonOverlap, n_bits: int = analog.N_BITS
) -> dict[str, dict[tuple[str, int], str]]:
    """Every gate the netlist builds, and which device plays each part in it.

    Keyed by cell, then by flavour and position, exactly as the generator's
    sheet keys its own.
    """
    found: dict[str, dict[tuple[str, int], str]] = {}
    for name in elements("\n".join(analog.force_glue_devices(n_bits, scheme))):
        split = CELL.match(name)
        if split is None:
            raise ValueError(f"{name} is not a device of any gate this can draw")
        part = (split["flavour"], int(split["index"] or 0))
        place = found.setdefault(split["cell"], {})
        if part in place:
            raise ValueError(f"{split['cell']} has two devices at {part}")
        place[part] = name
    return found


def _width(place: dict[tuple[str, int], str]) -> int:
    """How wide a cell is on the page: its parallel legs, plus a gap."""
    return LEG_PITCH * (len(stack(place, "n")) - 1) + CELL_GAP


def _columns(scheme: analog.NonOverlap, n_bits: int = analog.N_BITS) -> dict[str, tuple[int, int]]:
    """Where each cell's output node sits, by cell."""
    built = cells(scheme, n_bits)
    placed = [name for _, row in rows(n_bits) for name in row]
    missing = sorted(set(built) - set(placed))
    stale = sorted(set(placed) - set(built))
    if missing:
        raise ValueError(f"the glue has gates this drawing does not place: {missing}")
    if stale:
        raise ValueError(f"this drawing places gates the glue does not have: {stale}")

    places = {}
    for index, (_, row) in enumerate(rows(n_bits)):
        x = 0
        for name in row:
            places[name] = (x, ROW_Y + index * ROW_PITCH)
            x += _width(built[name])
    return places


#: Which devices the sheet is drawn with. The process's, not the generic
#: models the benches default to: a sheet is a drawing of what gets laid out.
DRAWN_WITH = analog.NonOverlap(devices=devices.Sky130())

#: Where the page's title sits, and the row captions.
TITLE_X = -420
TITLE_UP = 240


def _ports(n_bits: int = analog.N_BITS) -> dict[str, tuple[int, int]]:
    """Where each terminal is brought out: what arrives on the left of the row
    that reads it, what leaves on the left of the row that makes it.

    Derived for the bus for the reason the rows are -- a bit's port belongs
    beside a bit's row, and writing twenty of them out is twenty chances to
    put one in the wrong place.
    """
    shared = len(SHARED)
    out = {
        "vdd": (TITLE_X, ROW_Y - STEP * 3),
        "vss": (TITLE_X, ROW_Y - STEP * 2),
        "force_en": (TITLE_X, ROW_Y + STEP),
        "force_hi": (TITLE_X, ROW_Y + ROW_PITCH * 2 + STEP),
        "phi_conv": (TITLE_X, ROW_Y),
        "phi_dac": (TITLE_X, ROW_Y + STEP * 2),
    }
    for k in range(n_bits):
        y = ROW_Y + (shared + k) * ROW_PITCH
        out[f"dac_b[{k}]"] = (TITLE_X, y)
        out[f"bit_dac[{k}]"] = (TITLE_X, y + STEP)
    return out


def _directions(n_bits: int = analog.N_BITS) -> dict[str, str]:
    """Which way each terminal faces: the bus and the controls arrive, the
    gated bus and line leave, the supplies do neither."""
    out = {"vdd": "inout", "vss": "inout"}
    for name in analog.force_glue_terminals(n_bits):
        if name in RAILS:
            continue
        out[name] = "out" if name == "phi_dac" or name.startswith("bit_dac") else "in"
    return out


def _sides(n_bits: int = analog.N_BITS) -> dict[str, str]:
    """Which edge of the symbol's box each terminal leaves by.

    A drawing choice and only that: the port order is
    `analog.force_glue_terminals()` and does not follow from this, which is
    the distinction that cost this project a symbol wired supply-to-output.

    What arrives is on the left and what leaves is on the right, which is the
    tile sheet's own idiom -- every block there reads that way, and a block
    that put its bus along the top edge would be the one instance a reader
    has to look twice at. It is also what the signal does: the bus and the
    two controls come in, the gated bus and the conversion line go out to the
    switches.
    """
    leaving = ("phi_dac", "bit_dac")
    return {
        name: "left" if name in RAILS or not name.startswith(leaving) else "right"
        for name in analog.force_glue_terminals(n_bits)
    }


def sheet(scheme: analog.NonOverlap | None = None, n_bits: int = analog.N_BITS) -> str:
    """The sheet, text."""
    scheme = DRAWN_WITH if scheme is None else scheme
    built = cells(scheme, n_bits)
    places = _columns(scheme, n_bits)
    found = elements("\n".join(analog.force_glue_devices(n_bits, scheme)))
    tag = itertools.count()

    records = [FORMAT, *SECTIONS]
    records.append(
        f"T {{{analog.FORCE_GLUE_NAME} -- forced-input mode in gates (DFT mode 4): the "
        f"array samples\na rail through the switches that already exist, so nothing is "
        f"added in series with vin.}} "
        f"{TITLE_X} {ROW_Y - TITLE_UP} 0 0 0.4 0.4 {{}}"
    )
    records.append(
        f"T {{A logic sheet: every gate is a stack, and the lines between gates are "
        f"carried by\nname. What matters here is that sel_hi is made from sel and so "
        f"lags it, which is\nwhat keeps a bit high in both from dipping. The "
        f"arrangement is sim/glue.py; the\ncircuit is sim/analog.py, netlisted back and "
        f"compared element by element by\nsim/tests/test_glue_sheet.py.}} "
        f"{TITLE_X} {ROW_Y - TITLE_UP + 60} 0 0 0.25 0.25 {{}}"
    )

    for index, (caption, row) in enumerate(rows(n_bits)):
        y = ROW_Y + index * ROW_PITCH
        records.append(f"T {{{caption}}} {TITLE_X} {y - STEP * 3} 0 0 0.25 0.25 {{}}")
        for name in row:
            x, _ = places[name]
            records += gate(name, built[name], x, y, found, tag, GATES)

    ports, directions = _ports(n_bits), _directions(n_bits)
    for index, port in enumerate(analog.force_glue_terminals(n_bits)):
        x, y = ports[port]
        records.append(instance(PORT[directions[port]], x, y, f"name=p{index} lab={port}"))
    return "\n".join(records) + "\n"


def symbol(n_bits: int = analog.N_BITS) -> str:
    """The block's symbol, declaring exactly its terminals, in its order."""
    return sheet_symbol(
        analog.FORCE_GLUE_NAME,
        analog.force_glue_terminals(n_bits),
        _directions(n_bits),
        _sides(n_bits),
        supplies=RAILS,
    )


#: Who owns the sheet's arrangement; see `cap_array.ARRANGEMENT`. Generated,
#: and the thirteen rows are regular enough that there is nothing a hand would
#: add -- so this stays generated until somebody wants something the generator
#: has no vocabulary for.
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
        held_by="sim/tests/test_glue_sheet.py",
    )


if __name__ == "__main__":
    import sys

    raise SystemExit(main(sys.argv[1:]))
