"""Every net of the analog tile that has to be routed between blocks.

Contract: nothing here lists a net. Each drawn block's wiring is its own
terminal list from `analog` (the comparator's through `COMPARATOR_NETS`), the
tile's boundary is `interface.PORTS`, and the crossing nets are what more than
one of those reaches. `tests/test_crossing_nets.py` netlists
`xschem/sar_analog.sch` and holds the wiring to it instance by instance, so a
block added to the sheet and not here fails.

It sits in `sim/` and not `layout/` because it is derived from `analog`, which
`layout/` may not import.

Port positions are read from each block's own GDS and are relative to that
block's bounding box, so they do not move when the tile's placement does.
"""

from __future__ import annotations

import pathlib
from dataclasses import dataclass

import analog
import pins
import sky130
import strongarm
from interface import ANALOG_ONLY, N_BITS, TO_ANALOG, TO_DIGITAL

#: The two parties to a net that are not blocks of the tile's sheet.
DIGITAL = "digital"
PAD = "pad"

SUPPLY, SIGNAL, PIN = "supply", "signal", "pin"

#: Each drawn block, by the stem of its GDS, against its instance on the sheet.
INSTANCES = {
    "cap_array": analog.ARRAY,
    "strongarm": analog.COMPARATOR,
    "phase_gen": analog.GENERATOR,
    "top_switch": analog.TOP_SWITCH,
    "input_switches": analog.INPUT_SWITCHES,
    "dac_switches": analog.DAC_SWITCHES,
    "glue": analog.FORCE_GLUE,
}


#: Blocks that are drawn but are not yet instances on the tile's sheet.
#:
#: **Empty**, and the glue leaving it is why. `INSTANCES` is the sheet's, so
#: a block cannot join it before an instance of it exists there, and the
#: glue had a verified netlist and a layout and no sheet; this held it in the
#: meantime so the tile router could read its ports the same way it reads
#: every other block's. `xschem/glue.sch` and its instance exist now, so the
#: block is in `INSTANCES` where it belongs and the wiring is the identity --
#: each terminal is named after the net it carries, so there is no table to
#: disagree with.
#:
#: Kept rather than deleted because the next block drawn ahead of its sheet
#: wants it, and because what it is for is a measurement: a net whose only
#: other party is `elsewhere` has one drawn terminal, and the tile router
#: skips a net it cannot give two endpoints.
UNSHEETED: dict[str, object] = {}


def terminals(block: str, n_bits: int = N_BITS) -> dict[str, str]:
    """`{terminal: tile net}` for any drawn block, on the sheet or not."""
    found = wiring(n_bits)
    if block in found:
        return found[block]
    if block in UNSHEETED:
        return {t: t for t in UNSHEETED[block]()}
    raise KeyError(f"{block} is neither on the sheet nor drawn ahead of it")


def wiring(n_bits: int = N_BITS) -> dict[str, dict[str, str]]:
    """`{block: {its terminal: the tile net}}`, in instance order.

    The comparator is wired through a table, as are the two blocks the
    forced-input mode reaches; every other terminal is named after its net.
    """
    named = {
        "cap_array": analog.array_terminals(n_bits),
        "phase_gen": analog.generator_terminals(),
        "top_switch": analog.top_switch_terminals(),
    }
    found = {block: {t: t for t in terminals} for block, terminals in named.items()}
    found["strongarm"] = {t: analog.COMPARATOR_NETS[t] for t in strongarm.TERMINALS}
    found["input_switches"] = analog.input_switch_nets(n_bits)
    found["dac_switches"] = analog.dac_switch_nets(n_bits)
    found["glue"] = {t: t for t in analog.force_glue_terminals(n_bits)}
    return {block: found[block] for block in INSTANCES}


def mux_nets() -> set[str]:
    """What the forced-input gates touch: their own boundary, less supplies.

    Named for what they were -- devices in the netlist with no sheet and no
    layout -- and kept because the set is still the glue's own boundary and
    several callers want it under that name. They are a block on all three
    now: `xschem/glue.sch`, `build/layout/glue.gds`, and an instance in
    `sar_analog.sch`.
    """
    return set(analog.force_glue_terminals()) - {"vdd", "vss"}


def boundary() -> dict[str, str]:
    """`{net: party}` for the tile's own ports, the bus split into bits.

    The supplies have no party: the platform paints stripes for them.
    """
    found = {}
    for port in TO_ANALOG + TO_DIGITAL:
        names = [port.name] if port.width == 1 else [f"{port.name}[{k}]" for k in range(port.width)]
        found.update(dict.fromkeys(names, DIGITAL))
    found.update({port.name: PAD for port in ANALOG_ONLY if port.direction == "in"})
    return found


def kind(net: str) -> str:
    for port in ANALOG_ONLY:
        if port.name == net:
            return SUPPLY if port.direction == "inout" else PIN
    return SIGNAL


def analog_pin(net: str) -> int | None:
    """The `ua` index of a pin net, provisional as `pins.UA` says."""
    return pins.UA.index(net) if net in pins.UA else None


@dataclass(frozen=True)
class Net:
    name: str
    kind: str
    #: `(block, terminal)` on drawn blocks.
    terminals: tuple[tuple[str, str], ...]
    #: Parties with no drawn terminal: the digital half, a pad, the mux.
    elsewhere: tuple[str, ...]

    @property
    def blocks(self) -> tuple[str, ...]:
        return tuple(block for block, _ in self.terminals)


def crossing_nets() -> dict[str, Net]:
    """Every net with more than one party on it.

    A party is drawn if it has geometry, which is not the same question as
    whether it is on the sheet. The forced-input glue was counted as
    `elsewhere` under the name `forced_input_mux` on the grounds that it was
    "what the netlist has and no sheet, symbol or GDS does" -- true when it
    was written and false once the block was drawn. The cost was not
    cosmetic: a net whose only other party is `elsewhere` has one drawn
    terminal, and the tile router skips a net it cannot give two endpoints.
    So `bit_dac[9:0]`, `phi_conv` and `phi_dac` -- twelve nets wholly inside
    the analog strip, with geometry at both ends -- were unroutable by
    construction, and the router reported them among its "fewer than two
    drawn terminals" rather than as anything wrong.

    `UNSHEETED` says this is the intent in its own words: putting a block
    there "is what lets the tile router read its ports the same way it reads
    every other block's". It now does. Supplies come with it, so the glue's
    `vdd` and `vss` join those nets too, which is correct -- the block needs
    them routed like any other.
    """
    drawn: dict[str, list[tuple[str, str]]] = {}
    for block, terms in wiring().items():
        for terminal, net in terms.items():
            drawn.setdefault(net, []).append((block, terminal))
    for block in UNSHEETED:
        for terminal, net in terminals(block).items():
            drawn.setdefault(net, []).append((block, terminal))
    other: dict[str, list[str]] = {net: [party] for net, party in boundary().items()}
    return {
        net: Net(net, kind(net), tuple(drawn.get(net, ())), tuple(other.get(net, ())))
        for net in sorted(set(drawn) | set(other))
        if len(drawn.get(net, ())) + len(other.get(net, ())) > 1
    }


SETTLED = (
    *(f"b{i}" for i in range(10)),
    "bd",
    "top",
    "vcm",
    "phi_top",
    "phi_bot",
    "phi_bot_n",
    # `vref` and `vdd` were absent, so two of the five open nets were nets
    # THE ROUTER NEVER ATTEMPTED rather than nets it failed. `vref` is a pin
    # across dac_switches and strongarm; `vdd` is the analog supply across
    # four blocks. An open that was never tried reads identically to an open
    # that was tried and lost, which is why they sat in the column for weeks.
    #
    # `vss` stays out deliberately: it already reads whole, carried by the
    # blocks' own guard rings, and routing over a net that is already
    # connected can only add metal that might short it.
    "vref",
    "vdd",
    "vss",
)

#: Which parties count as something a route can reach.
_DRAWN = set(INSTANCES) | set(UNSHEETED)


def _attemptable(net) -> bool:
    """Two or more parties that a route can actually land on.

    `PAD` counts, and that it did not is why the tile had no `vin` net.
    `vin`'s only drawn terminal is the input switches and its other party is
    a pad, so it scored one and was never attempted -- which reads in the
    router's report as "fewer than two drawn terminals", exactly like a net
    with nothing at the far end. It is the same defect `crossing_nets`
    records for `bit_dac[9:0]` and the same one `SETTLED` records for
    `vref`: **a net that was never attempted looks identical to a net that
    was tried and lost**, and this file has now paid for that three times.

    What changed is that the pads became reachable rather than that the
    rule was wrong. They are template pins with declared geometry
    (`pad_ports`), so a route can be given a coordinate to land on; until
    something read the DEF there was nowhere to send it.
    """
    reachable = len([t for t in net.terminals if t[0] in _DRAWN])
    if DIGITAL in net.elsewhere:
        reachable += 1
    if PAD in net.elsewhere:
        reachable += 1
    return reachable >= 2


def crossings() -> tuple[str, ...]:
    """Everything beyond `SETTLED` with two ends a route can reach: the
    glue's own nets and the crossings to the hardened macro.

    Derived rather than listed, because a list is the thing that goes stale.
    `SETTLED` records that inside itself -- two of its nets spent weeks in
    the open column because they were never in it, and a net that was never
    attempted reads exactly like one that was tried and lost.

    A function rather than a module constant so that importing this module
    stays free; it reads the netlist, and every test here imports it.
    """
    return tuple(
        name
        for name, net in sorted(crossing_nets().items())
        if name not in SETTLED and _attemptable(net)
    )


def routed() -> tuple[str, ...]:
    """Every net the tile router is asked to draw."""
    return SETTLED + crossings()


# --- geometry ---------------------------------------------------------------

#: Metal layers a port can be on or leave by: drawing, label, width, spacing.
METALS = {
    name: (
        getattr(sky130, f"{long}_GDS"),
        getattr(sky130, f"{long}_LABEL_GDS"),
        getattr(sky130, f"{long}_WIDTH_MIN"),
        getattr(sky130, f"{long}_SPACING"),
    )
    for name, long in (
        ("met1", "METAL1"),
        ("met2", "METAL2"),
        ("met3", "METAL3"),
        ("met4", "METAL4"),
    )
}

# The order the metals stack in, which is the order a via stack climbs.
LADDER = tuple(METALS)

# Half the side of a via landing pad. A port that leaves on a layer it has no
# metal on needs one here, and it has to be clear of other nets on every layer
# the stack passes through. Taken as the largest cut plus its largest
# enclosure, so the figure is never optimistic for the cut actually used.
PAD_HALF = max(
    sky130.VIA1_SIDE / 2 + sky130.VIA1_METAL2_ENCLOSURE,
    sky130.VIA2_SIDE / 2 + sky130.VIA2_METAL3_ENCLOSURE,
    sky130.VIA3_SIDE / 2 + sky130.VIA3_METAL4_ENCLOSURE,
)
VIAS = (("met1", "VIA1", "met2"), ("met2", "VIA2", "met3"), ("met3", "VIA3", "met4"))
FACES = ("left", "right", "bottom", "top")


@dataclass(frozen=True)
class Port:
    block: str
    terminal: str
    net: str
    layer: str
    #: From the lower-left corner of the block's bounding box, micrometres.
    x: float
    y: float
    size: tuple[float, float]
    #: Distance from the label point to each face.
    to_face: dict[str, float]
    #: `{face: layers}` on which a straight minimum-width wire runs from the
    #: net's own metal to that face clear of every other shape in the block.
    escapes: dict[str, tuple[str, ...]]
    #: The port's OWN metal on its own layer, as block-relative rectangles.
    #:
    #: A port is a shape, not a point. Several here are long rails -- `b9` on
    #: the DAC switches is a 172 um met4 bar, `vref` is 276 um of met2 -- and
    #: a route may legally join one anywhere along its length. Measured over
    #: all 74 ports, the median spans 10 grid cells and the largest 59,696,
    #: while a router that lands on the label alone offers 9 wherever it is.
    #: That costs twice: nets fail for want of access that exists microns
    #: away, and the ones that succeed detour to an arbitrary point instead
    #: of the nearest one.
    reach: tuple[tuple[float, float, float, float], ...] = ()

    @property
    def face(self) -> str:
        return min(self.to_face, key=self.to_face.get)


def _holds(rect, x: float, y: float) -> bool:
    """Does this rectangle contain the point, within a grid step?"""
    x0, y0, x1, y1 = rect
    e = 0.005
    return x0 - e <= x <= x1 + e and y0 - e <= y <= y1 + e


def _clear(own, others, box, face: str, width: float, spacing: float) -> bool:
    """Is there a straight wire from any shape of `own` to `face`?

    Same-layer spacing only: MiM keep-away, via landing and DD-13's ban on
    routing over the array are not judged here.

    `own` and `others` are rectangles `(x0, y0, x1, y1)`. Each face is turned
    into "left" so one interval subtraction serves all four.
    """

    def turn(r):
        x0, y0, x1, y1 = r
        if face == "left":
            return x0, y0, x1, y1
        if face == "right":
            return -x1, y0, -x0, y1
        if face == "bottom":
            return y0, x0, y1, x1
        return -y1, x0, -y0, x1

    edge = turn(box)[0]
    reach = spacing + width / 2
    blockers = [turn(r) for r in others]
    for x0, y0, _, y1 in (turn(r) for r in own):
        # Centrelines the wire may take while staying on this shape.
        lo, hi = y0 + width / 2, y1 - width / 2
        if lo > hi:
            lo = hi = (y0 + y1) / 2
        spans = sorted(
            (by0 - reach, by1 + reach)
            for bx0, by0, bx1, by1 in blockers
            if bx0 < x0 and bx1 > edge and by1 + reach > lo and by0 - reach < hi
        )
        at = lo
        for start, stop in spans:
            if start >= at:
                break
            at = max(at, stop)
        if at <= hi:
            return True
    return False


#: The hardened macro's own cell name, which is also its block name here.
MACRO = "sar_top"

#: The checkout, for the committed half of the macro's pin positions.
REPO = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "pyproject.toml").exists())


def macro_port(net: str) -> str:
    """The macro's name for a tile net, derived rather than tabulated.

    The RTL suffixes every port of the analog boundary by the direction it
    has **from the macro's side**: what the analog half takes in is an
    output there and ends `_o`, what the analog half drives is an input
    there and ends `_i`. So `dac_b[3]` is `dac_b_o[3]` and `cmp_out` is
    `cmp_out_i`, and the rule needs no table -- which matters, because a
    table can be written to agree with a mistake and this one would have
    sixteen chances to. Checked against both authorities: every derived
    name is a label in the hardened GDS, and every unindexed one is a port
    declaration in `hdl/rtl/sar_top.v`.
    """
    base, bracket, index = net.partition("[")
    tail = "_o" if base in {port.name for port in TO_ANALOG} else "_i"
    return f"{base}{tail}{bracket}{index}"


def macro_ports(path: pathlib.Path) -> list[Port]:
    """The macro's analog-facing pins, from its pin labels.

    Deliberately not `ports()`. That function runs a conductor extraction to
    work out which faces a net can escape by, which is the right question
    for a block this project draws and the wrong one for a block LibreLane
    hardened: the macro is finished, its pins are declared on the met4 pin
    layer, and what a tile router needs from it is where they are. Running
    an extraction over a whole digital half to rediscover that would cost
    minutes and answer a question nobody asked.

    `escapes` and `to_face` are therefore empty rather than guessed. Every
    one of these pins is on the macro's **bottom** edge, at y 0.5 in its own
    frame, facing the analog strip -- which is what makes this tractable,
    and it is held here rather than assumed: each label is checked against
    the pin template the macro was hardened from, which is the committed
    half of this fact (`template.macro_pins`).

    The check belongs at the read and not only in a test, because a test on
    the hardened GDS cannot run anywhere the GDS is absent -- it is a
    gitignored LibreLane run, so CI has none and a skip there is a red job
    (`conftest.py`). Here it runs wherever the macro is actually read, which
    is every caller that routes against it, and the test grades the
    template. Measured against the 65 um run, all sixteen agree with the
    template to 5.7e-14 um against a 0.001 um database unit.
    """
    import klayout.db as db

    layout = db.Layout()
    layout.read(str(path))
    top = layout.top_cell()
    wanted = {macro_port(net): net for net, party in boundary().items() if party == DIGITAL}
    pin_layer = layout.layer(*METALS["met4"][1])
    found = []
    for shape in top.shapes(pin_layer).each():
        if not shape.is_text():
            continue
        label = shape.text.string
        if label not in wanted:
            continue
        x, y = shape.text.x * layout.dbu, shape.text.y * layout.dbu
        found.append(
            Port(
                block=MACRO,
                terminal=label,
                net=wanted[label],
                layer="met4",
                x=x,
                y=y,
                size=(0.0, 0.0),
                to_face={},
                escapes={},
            )
        )
    missing = set(wanted) - {port.terminal for port in found}
    if missing:
        raise KeyError(f"{path} carries no pin label for {sorted(missing)}")
    _as_asked(path, found)
    return found


def macro_supply_ports(path: pathlib.Path) -> list[Port]:
    """The macro's own power straps, as terminals on `vdd` and `vss`.

    **Without these the digital half is not connected to anything.** The
    macro was hardened standalone, so its power grid is a closed island:
    four metal4 straps at x 21.96..23.56, 25.26..26.86, 175.56..177.16 and
    178.86..180.46, each spanning the macro's whole height, tied together by
    its own internal grid and tied to the rest of the tile by nothing. The
    tile passed DRC, LVS, boundary, connectivity, quality and antenna in
    that state, because no gate asked whether a supply reaches a pin.

    Deliberately separate from `macro_ports` rather than folded into it.
    That function validates what it found against `template.macro_pins`, the
    committed record of the sixteen signals the macro was hardened to
    publish, and supplies are not among them -- so folding these in would
    either fail that check or require loosening it, and loosening the one
    check that holds the macro to its template is a bad trade for saving a
    function.

    The rail names are `interface.MACRO_RAIL`, which is the sky130 standard
    cells' vocabulary and not the platform's: the macro says `VPWR` where
    the shuttle bonds `VDPWR`, and says `VGND` where the shuttle agrees. One
    of the two pairs matching is exactly why that table is written out rather
    than derived.

    `macro_shapes` needs no change to serve these: it keys on the port's
    terminal, finds that label, and returns the merged metal4 it sits on --
    which for a strap is the strap. Its docstring's measured claim carries
    over too, and was re-measured here: every strap runs down to y = 0 in the
    macro's frame with **no metal4 at all in the 6 um below it**, so each is
    reachable from the analog strip without entering the macro.
    """
    import klayout.db as db

    import interface

    layout = db.Layout()
    layout.read(str(path))
    top = layout.top_cell()
    wanted = {rail: net for net, rail in interface.MACRO_RAIL.items()}
    found = []
    for shape in top.shapes(layout.layer(*METALS["met4"][1])).each():
        if not shape.is_text() or shape.text.string not in wanted:
            continue
        label = shape.text.string
        found.append(
            Port(
                block=MACRO,
                terminal=label,
                net=wanted[label],
                layer="met4",
                x=shape.text.x * layout.dbu,
                y=shape.text.y * layout.dbu,
                size=(0.0, 0.0),
                to_face={},
                escapes={},
            )
        )
    missing = set(wanted) - {port.terminal for port in found}
    if missing:
        raise KeyError(
            f"{path} carries no metal4 label for {sorted(missing)}: the digital "
            "half's power grid has no terminal and a route to it would have "
            "nothing to land on"
        )
    return found


#: The tile's own analog pads, as a party a route can land on. A block name
#: rather than a block: `PLACE` offsets every port by its block's origin, and
#: these are already in tile coordinates, so the router places it at (0, 0).
PADS = "analog_pads"


def pad_ports() -> list[Port]:
    """The analog pads this design claims, as ports a route can reach.

    Deliberately not `ports()`, for `macro_ports`' reason: a pad is not a
    block this project draws. It is the platform's, declared in the vendored
    DEF that the pins are actually placed from, and what a tile router needs
    from it is where it is. `escapes` and `to_face` are empty rather than
    guessed, as the macro's are.

    Which pad carries which signal is `pins.UA`, still provisional as that
    file says -- so this reads the assignment rather than restating it, and
    a reordering there moves the routes without touching this.

    Only the pads a net actually claims are returned. A pad with no net is
    not a port, it is a pin the project did not buy, and handing the router
    one would be inviting it to draw metal to an unbonded pad -- which
    `pins.ANALOG_WIDTH` exists to prevent.
    """
    import template

    placed = {pin.bit: pin for pin in template.pins() if pin.name == "ua"}
    found = []
    for net, party in sorted(boundary().items()):
        if party != PAD:
            continue
        bit = analog_pin(net)
        if bit is None:
            raise KeyError(f"{net} is a pad net with no `ua` index in pins.UA")
        if bit not in placed:
            raise KeyError(f"the template draws no ua[{bit}] for {net}")
        pin = placed[bit]
        found.append(
            Port(
                block=PADS,
                terminal=f"ua[{bit}]",
                net=net,
                layer=pin.layer,
                x=pin.x,
                y=pin.y,
                size=(0.0, 0.0),
                to_face={},
                escapes={},
            )
        )
    return found


def pad_shapes():
    """What a route may land on at a pad: the pad's own rectangle.

    Same contract as `net_shapes` and `macro_shapes` -- a closure from a
    port to `{layer: [rects]}` in the block's frame, which for the pads is
    the tile's own, since `PLACE` puts them at the origin.

    THE RECTANGLE AND NOT THE POINT, which is the whole reason this exists
    rather than the ports alone being enough. `terminals()` turns a port's
    shapes into grid cells and a point produces none, so the first version
    of this -- ports with no shapes, copying `macro_ports`, which gets its
    own from `macro_shapes` -- failed all three pins with "no free metal
    near a port". A pad is 0.9 x 1.0 um, which is a dozen cells of the
    0.28 um grid; the label position is zero.
    """
    import template

    rects = {
        f"ua[{pin.bit}]": (pin.layer, pin.extent) for pin in template.pins() if pin.name == "ua"
    }

    def shapes(port):
        found = rects.get(port.terminal)
        return {} if found is None else {found[0]: [found[1]]}

    return shapes


#: Half a database unit of the hardened macro, which is the finest difference
#: a GDS can express: anything the two files really disagree about is at
#: least one unit, and anything below this is the float arithmetic of
#: dividing integers by a thousand twice.
_PLACED_TOLERANCE = 0.0005


def _as_asked(path: pathlib.Path, found: list[Port]) -> None:
    """Hold what was hardened to what was asked for, pin by pin."""
    import template

    asked = {pin.declaration: pin for pin in template.macro_pins(REPO)}
    for port in found:
        want = asked.get(port.terminal)
        if want is None:
            raise KeyError(
                f"{path} carries a pin label {port.terminal!r} that "
                f"{template.macro_pin_template(REPO)} never asked to be placed"
            )
        off = max(abs(port.x - want.x), abs(port.y - want.y))
        if off > _PLACED_TOLERANCE:
            raise ValueError(
                f"{path}: {port.terminal} is at ({port.x:.3f}, {port.y:.3f}) and "
                f"{template.macro_pin_template(REPO).name} asked for "
                f"({want.x:.3f}, {want.y:.3f}). The macro and the config it was "
                "hardened from disagree, so neither is the tile's pin order."
            )


def macro_shapes(path: pathlib.Path):
    """What a route may land on at the macro: its published pin stubs.

    Same contract as `net_shapes` -- a closure from a port to
    `{layer: [rects]}` in the block's own frame -- and deliberately not the
    same method. `net_shapes` extracts the whole conductor because for a
    block this project draws, the whole conductor is what the net is, and
    landing on the label's rectangle alone was the difference between 3 of
    19 nets reachable and 19 of 19.

    **For a hardened macro that reasoning inverts.** Its internal net is
    LibreLane's, routed to its own rules and signed off by its own STA; the
    stub on the pin layer is the contract it publishes, and landing anywhere
    else on that net would be drawing inside a finished block. So this
    returns the met4 drawing interacting with the pin label and nothing
    further, which is a narrower answer than an extraction would give and
    the correct one. It also costs milliseconds instead of minutes, which
    is a consequence and not the reason.

    Measured, every one of these stubs runs down to y = 0 in the macro's own
    frame -- the boundary it is placed on -- so at `DIGITAL_HEIGHT` each is
    reachable from the analog strip without entering the macro at all.
    """
    import klayout.db as db

    layout = db.Layout()
    layout.read(str(path))
    top = layout.top_cell()
    dbu = layout.dbu
    drawing = db.Region(top.begin_shapes_rec(layout.layer(*METALS["met4"][0]))).merged()
    labels = {
        shape.text.string: shape.text
        for shape in top.shapes(layout.layer(*METALS["met4"][1])).each()
        if shape.is_text()
    }

    def of(port) -> dict[str, list[tuple[float, float, float, float]]]:
        text = labels.get(port.terminal)
        if text is None:
            return {}
        at = db.Region(db.Box(text.x - 1, text.y - 1, text.x + 1, text.y + 1))
        found = []
        for piece in drawing.interacting(at).each():
            box = piece.bbox().to_dtype(dbu)
            found.append((box.left, box.bottom, box.right, box.top))
        return {"met4": found} if found else {}

    return of


def ports(block: str, path: pathlib.Path) -> list[Port]:
    """One block's ports, from its labels and the metal under them."""
    import klayout.db as db

    layout = db.Layout()
    layout.read(str(path))
    top, dbu = layout.top_cell(), layout.dbu
    extractor = db.LayoutToNetlist(top.name, dbu)
    regions = {}
    for name, (drawing, _, _, _) in METALS.items():
        regions[name] = db.Region(top.begin_shapes_rec(layout.layer(*drawing))).merged()
        extractor.register(regions[name], name)
        extractor.connect(regions[name])
    # A via3 that lands on a MiM plate is the capacitor's own top-plate
    # contact, NOT a met3-to-met4 cut, and it has to come out of the stack
    # before the extraction runs.
    #
    # In the drawn array 1173 of 1322 via3 shapes are of that kind. Left in,
    # they weld all 1024 plates into one conductor, and this module then
    # reports that **every face of the array is open to every bit** --
    # including `left`, which is straight through the middle of the array.
    # That is not a wrong decimal, because the router aims at what this
    # declares: an audit of the routed tile found 68.7 um2 of met4 over the
    # array, 22% of all route met4, invited there by this. DD-13 forbids it,
    # and the violation had a cause rather than being a router that wandered.
    plate = db.Region(top.begin_shapes_rec(layout.layer(*sky130.MIM_GDS_PLATE)))
    for low, via, high in VIAS:
        cut = db.Region(top.begin_shapes_rec(layout.layer(*getattr(sky130, f"{via}_GDS"))))
        if via == "VIA3" and not plate.is_empty():
            cut = cut - cut.interacting(plate)
        extractor.register(cut, via)
        extractor.connect(cut)
        extractor.connect(regions[low], cut)
        extractor.connect(cut, regions[high])
    extractor.extract_netlist()
    bbox = top.dbbox()
    box = (0.0, 0.0, bbox.width(), bbox.height())

    def rectangles(region):
        found = []
        for piece in region.decompose_trapezoids_to_region().each():
            b = piece.bbox().to_dtype(dbu)
            found.append(
                (
                    b.left - bbox.left,
                    b.bottom - bbox.bottom,
                    b.right - bbox.left,
                    b.top - bbox.bottom,
                )
            )
        return found

    nets = terminals(block)
    found = []
    for name, (_, label, _, _) in METALS.items():
        for shape in top.shapes(layout.layer(*label)).each():
            if not shape.is_text() or shape.text.string not in nets:
                continue
            point = db.DPoint(shape.text.x * dbu, shape.text.y * dbu)
            net = extractor.probe_net(regions[name], point)
            if net is None:
                raise ValueError(f"{block}: label {shape.text.string} is on no {name}")
            own, escapes = {}, {face: [] for face in FACES}
            mine_by_layer = {}
            for layer, (_, _, width, spacing) in METALS.items():
                mine = extractor.shapes_of_net(net, regions[layer], True).merged()
                if mine.is_empty():
                    continue
                own[layer] = rectangles(mine)
                others = rectangles(regions[layer] - mine)
                # Certify from the PORT'S OWN POINT, not from any shape of
                # the net.
                #
                # `_clear` returns true if a straight wire from ANY of the
                # net's rectangles reaches the face -- and the router draws
                # the corridor from the port's (x, y). So a corridor could be
                # certified clear on the strength of a shape the wire is
                # never drawn from, and then drawn through whatever stands in
                # front of the port. Measured on the routed tile, three of
                # four escapes were exactly that:
                #
                #     top,       right met4   certified yes, clear from port NO
                #     phi_bot,   bottom met2  certified yes, clear from port NO
                #     b9,        top met2     certified yes, clear from port NO
                #     phi_bot_n, bottom met2  certified yes, clear from port yes
                #
                # `top`'s corridor then crossed the array's `vss` met4 bar and
                # welded fourteen nets to the supply -- the one short the tile
                # LVS gate reports, which no DRC deck can see because
                # overlapping metal of two nets is a single legal polygon.
                #
                # This is the project's own recurring defect at its most
                # expensive: a guarantee measured about one thing and applied
                # to another. The certification was sound; it was certifying a
                # different wire.
                # `rectangles()` is block-relative and `point` is
                # absolute -- the `x, y = point.x - bbox.left` below is the
                # same conversion. Comparing them directly certified NOTHING,
                # which at least failed loudly rather than quietly.
                rx, ry = point.x - bbox.left, point.y - bbox.bottom
                here = [r for r in own[layer] if _holds(r, rx, ry)]
                for face in FACES:
                    if here and _clear(here, others, box, face, width, spacing):
                        escapes[face].append(layer)
                mine_by_layer[layer] = (own[layer], others, width, spacing)
            # A port may also LEAVE ON A LAYER IT HAS NO METAL ON, by
            # stacking a via at the port and running from there. Certifying
            # only the layers the net already occupies is what dropped the
            # router to 5 nets of 16 with "no path": `cap_array`'s bits are
            # met3 and every consumer is reached on met4, so the one escape
            # that matters was never offered.
            #
            # The wire is then a pad at the port plus a straight run, so that
            # is what is certified: the pad has to be clear of other nets on
            # every layer the stack passes through, and the run has to be
            # clear on the layer it runs on. Both are judged against the same
            # `others` the direct case uses, from the port's own point.
            rx, ry = point.x - bbox.left, point.y - bbox.bottom
            for cand, (_o, others_c, w_c, sp_c) in mine_by_layer.items():
                if cand == name:
                    continue
                lo, hi = sorted((LADDER.index(name), LADDER.index(cand)))
                pad = (rx - PAD_HALF, ry - PAD_HALF, rx + PAD_HALF, ry + PAD_HALF)
                # the stack's pad must be clear on every layer it passes
                blocked = False
                for mid in LADDER[lo : hi + 1]:
                    if mid not in mine_by_layer:
                        continue
                    _o2, others_m, _w, sp_m = mine_by_layer[mid]
                    keep = sp_m + PAD_HALF
                    for bx0, by0, bx1, by1 in others_m:
                        if (
                            bx0 - keep < rx + PAD_HALF
                            and rx - PAD_HALF < bx1 + keep
                            and by0 - keep < ry + PAD_HALF
                            and ry - PAD_HALF < by1 + keep
                        ):
                            blocked = True
                            break
                    if blocked:
                        break
                if blocked:
                    continue
                for face in FACES:
                    if cand in escapes[face]:
                        continue
                    if _clear([pad], others_c, box, face, w_c, sp_c):
                        escapes[face].append(cand)
            x, y = point.x - bbox.left, point.y - bbox.bottom
            found.append(
                Port(
                    block,
                    shape.text.string,
                    nets[shape.text.string],
                    name,
                    round(x, 3),
                    round(y, 3),
                    (round(box[2], 3), round(box[3], 3)),
                    {
                        "left": x,
                        "right": box[2] - x,
                        "bottom": y,
                        "top": box[3] - y,
                    },
                    {face: tuple(layers) for face, layers in escapes.items()},
                    tuple(r for r in own.get(name, ()) if _holds(r, rx, ry)),
                )
            )
    return found


def main() -> int:
    root = pathlib.Path(__file__).resolve().parent.parent
    for net in crossing_nets().values():
        parties = ", ".join(net.blocks + net.elsewhere)
        print(f"{net.name:10} {net.kind:7} {parties}")
    for block in list(INSTANCES) + list(UNSHEETED):
        path = root / "build" / "layout" / f"{block}.gds"
        if not path.exists():
            continue
        print()
        drawn = ports(block, path)
        print(f"{block}  {drawn[0].size[0]} x {drawn[0].size[1]}")
        for p in sorted(drawn, key=lambda p: list(terminals(block)).index(p.terminal)):
            out = "; ".join(f"{f}:{'/'.join(v)}" for f, v in p.escapes.items() if v) or "NONE"
            gap = p.to_face[p.face]
            print(f"  {p.net:10} {p.layer} ({p.x:8.3f},{p.y:7.3f}) {p.face:6} {gap:6.2f}  {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


def net_shapes(block: str, path: pathlib.Path):
    """Every metal rectangle of a port's whole net, by layer, block-relative.

    A port is not a point and it is not one rectangle: it is whatever
    conductor the block has drawn for that net, on every layer the net
    reaches. Landing a route on the label's own rectangle -- or on a patch
    around the label -- throws the rest of that conductor away, and
    measured over the placed blocks it is the difference between 3 of 19
    nets being reachable and 19 of 19.

    Extracted rather than assumed, with the same connectivity the LVS gate
    uses, so what the router may land on is what the block actually joins.
    """
    import klayout.db as db

    layout = db.Layout()
    layout.read(str(path))
    top = layout.top_cell()
    dbu = layout.dbu
    extractor = db.LayoutToNetlist(top.name, dbu)
    regions: dict[str, db.Region] = {}
    for name, (gds, _, _, _) in METALS.items():
        regions[name] = db.Region(top.begin_shapes_rec(layout.layer(*gds))).merged()
        extractor.register(regions[name], name)
        extractor.connect(regions[name])
    plate = db.Region(top.begin_shapes_rec(layout.layer(*sky130.MIM_GDS_PLATE)))
    for lo, via, hi in VIAS:
        cut = db.Region(top.begin_shapes_rec(layout.layer(*getattr(sky130, f"{via}_GDS"))))
        # A via3 landing on a MiM plate is the capacitor's own contact, not a
        # route's, and joining through it merges the plate into the net.
        if via == "VIA3" and not plate.is_empty():
            cut = cut - cut.interacting(plate)
        extractor.register(cut, via)
        extractor.connect(cut)
        extractor.connect(regions[lo], cut)
        extractor.connect(cut, regions[hi])
    extractor.extract_netlist()
    bbox = top.dbbox()

    def of(port) -> dict[str, list[tuple[float, float, float, float]]]:
        net = extractor.probe_net(
            regions[port.layer],
            db.DPoint(port.x + bbox.left, port.y + bbox.bottom),
        )
        out: dict[str, list[tuple[float, float, float, float]]] = {}
        for name in regions:
            if net is None:
                out[name] = []
                continue
            region = extractor.shapes_of_net(net, regions[name], True).merged()
            out[name] = [
                (
                    b.left - bbox.left,
                    b.bottom - bbox.bottom,
                    b.right - bbox.left,
                    b.top - bbox.bottom,
                )
                for b in (
                    q.bbox().to_dtype(dbu) for q in region.decompose_trapezoids_to_region().each()
                )
            ]
        return out

    return of
