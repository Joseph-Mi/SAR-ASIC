"""What the TinyTapeout tile template declares: the die, the pins, and which
edge each one sits on.

Contract: the platform's own file is the authority, not a transcription of it.
`layout/tt_analog_2x2.def` is vendored unmodified from the shuttle's support
tools -- it is the file the pins are actually placed from -- so everything
here is read out of it rather than written down beside it. Nothing in this
module depends on anything else in the repository.

Reading it is worth more than it looks. The port list of the tile top, the
die the floorplan budget divides, the width of the analog group and the pitch
the analog pins sit on are four facts that are otherwise copied by hand into
four places, at the one boundary that cannot be corrected after submission.

The power nets are read but deliberately not *named* here, and the reason is
the resolution of what used to be an open question. This file declares two
special nets, `VGND` and `VPWR`, while the platform's specification and its
Verilog template call the 1.8 V supply `VDPWR` -- so for a while the two
looked like two upstream repositories contradicting each other, with no way
to tell which the submission had to follow.

They are not in contradiction, because this file does not place power at all.
Its `SPECIALNETS` entries carry **no geometry**, and its `PINS` section
carries **no supply**: the names are declared and nothing is drawn under
them. What draws the stripes is the platform's own Magic script, which reads
this file -- its comment says "Read in the pin positions" -- and then paints
and labels met4 itself, as `VDPWR` and `VGND`. So `VPWR` never reaches a
submitted layout, and the names a project must use are the specification's.
`tech/tinytapeout.py` declares them with the evidence.

Which leaves this module reading the block rather than transcribing it, so
that the thing the resolution rests on -- that power here is a name without
geometry -- is checked on every run instead of remembered. A template refresh
that starts placing supply pins fails `tech/tests/test_template.py` and
reopens the question, which is the only way this stays answered.
"""

from __future__ import annotations

import json
import pathlib
import re
from dataclasses import dataclass

#: The vendored template, beside this package rather than under it: it is
#: layout's copy of a layout file, and `layout/PROVENANCE` says where from.
PATH = pathlib.Path(__file__).resolve().parent.parent / "layout" / "tt_analog_2x2.def"

#: Database units per micrometre, as the file's own UNITS line gives them.
_UNITS = re.compile(r"^UNITS\s+DISTANCE\s+MICRONS\s+(\d+)\s*;", re.M)

#: The die's far corner. The near one is the origin in every template drawn so
#: far, and the reader checks that rather than assuming it.
_DIEAREA = re.compile(
    r"^DIEAREA\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*;", re.M
)

#: How many pins the section says it holds, so a truncated read is caught
#: rather than quietly returning fewer.
_COUNT = re.compile(r"^PINS\s+(\d+)\s*;", re.M)

#: One pin: its name, possibly a bus bit, its direction, and where it is
#: placed. The layer and the port box are on the lines between.
_PIN = re.compile(
    r"^\s*-\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?:\[(?P<bit>\d+)\])?\s+"
    r"\+\s+NET\s+\S+\s+\+\s+DIRECTION\s+(?P<direction>[A-Z]+)\s+\+\s+USE\s+(?P<use>[A-Z]+)"
    # The rect after LAYER is REQUIRED, not optional. A pin is a point and a
    # shape, and the shape is what a router may land on -- `ua[0]` is 0.9 x
    # 1.0 um, which is a dozen cells of the tile router's grid, against none
    # at all for a point. An optional group would have matched the point and
    # silently returned a zero-size pin, which is the failure this file's
    # count check exists to make impossible: if a DEF ever omits the rect,
    # the pin stops matching and the count disagrees.
    r".*?\+\s+LAYER\s+(?P<layer>\S+)"
    r"\s*\(\s*(?P<x0>-?\d+)\s+(?P<y0>-?\d+)\s*\)"
    r"\s*\(\s*(?P<x1>-?\d+)\s+(?P<y1>-?\d+)\s*\)"
    r".*?\+\s+PLACED\s*\(\s*(?P<x>-?\d+)\s+(?P<y>-?\d+)\s*\)",
    re.M | re.S,
)

#: Directions as DEF spells them, mapped to the way Verilog does.
VERILOG_DIRECTION = {"INPUT": "input", "OUTPUT": "output", "INOUT": "inout"}


@dataclass(frozen=True)
class Pin:
    """One pin of the template, in micrometres.

    `bit` is None for a pin that is not part of a bus, which is how a scalar
    port and a one-bit bus stay distinguishable -- the tile top has to declare
    each the way the template does.
    """

    name: str
    bit: int | None
    direction: str
    layer: str
    x: float
    y: float
    #: The pin's own shape, as `(x0, y0, x1, y1)` RELATIVE to `(x, y)` --
    #: which is how the DEF states it, and the frame it is useful in is the
    #: one it was written in. Defaulted so a Pin can still be built by hand
    #: in a test; every Pin a DEF produces carries the real rect, because
    #: the pattern requires it.
    box: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)

    @property
    def extent(self) -> tuple[float, float, float, float]:
        """The pin's shape in the DEF's own coordinates, absolute."""
        x0, y0, x1, y1 = self.box
        return (self.x + x0, self.y + y0, self.x + x1, self.y + y1)

    @property
    def declaration(self) -> str:
        """The pin as a net name, bus bit included."""
        return self.name if self.bit is None else f"{self.name}[{self.bit}]"


@dataclass(frozen=True)
class Group:
    """A port of the tile top: one pin, or a bus of them."""

    name: str
    width: int
    direction: str

    @property
    def declaration(self) -> str:
        """How Verilog has to declare it, without the name."""
        kind = VERILOG_DIRECTION[self.direction]
        return kind if self.width == 1 else f"{kind} [{self.width - 1}:0]"


def _text() -> str:
    if not PATH.exists():
        raise FileNotFoundError(f"the vendored template is missing from {PATH}")
    return PATH.read_text()


def _units_of(text: str, where: str) -> int:
    found = _UNITS.search(text)
    if not found:
        raise ValueError(f"{where} declares no UNITS line")
    return int(found.group(1))


def _pins_of(text: str, where: str) -> list[Pin]:
    """Every pin a DEF declares, in the order it declares them.

    Two DEFs are read in this project and this is both of them: the
    platform's vendored tile template, and the pin template the digital
    macro is hardened from. One parser rather than two, because the second
    reader would be a copy of the first and a copy is the defect this file
    exists to avoid.

    The count in the section header is checked against what was read: a
    pattern that stops matching partway through a file returns a shorter
    list and no error, which is the one failure mode a reader like this has.
    """
    declared = _COUNT.search(text)
    if not declared:
        raise ValueError(f"{where} declares no PINS section")
    body = text[text.index("PINS") : text.index("END PINS")]
    per = _units_of(text, where)
    found = [
        Pin(
            name=m.group("name"),
            bit=None if m.group("bit") is None else int(m.group("bit")),
            direction=m.group("direction"),
            layer=m.group("layer"),
            x=int(m.group("x")) / per,
            y=int(m.group("y")) / per,
            box=(
                int(m.group("x0")) / per,
                int(m.group("y0")) / per,
                int(m.group("x1")) / per,
                int(m.group("y1")) / per,
            ),
        )
        for m in _PIN.finditer(body)
    ]
    if len(found) != int(declared.group(1)):
        raise ValueError(
            f"{where} says it holds {declared.group(1)} pins and {len(found)} were read"
        )
    return found


def units() -> int:
    """Database units per micrometre."""
    return _units_of(_text(), PATH.name)


def die_area() -> tuple[float, float]:
    """The tile's width and height, micrometres."""
    found = _DIEAREA.search(_text())
    if not found:
        raise ValueError(f"{PATH.name} declares no DIEAREA")
    x0, y0, x1, y1 = (int(v) for v in found.groups())
    if (x0, y0) != (0, 0):
        raise ValueError(f"{PATH.name} does not start its die at the origin: ({x0}, {y0})")
    per = units()
    return x1 / per, y1 / per


def pins() -> list[Pin]:
    """Every pin the template declares, in the order it declares them."""
    return _pins_of(_text(), PATH.name)


def groups() -> dict[str, Group]:
    """The template's pins collected into ports, keyed by name.

    A bus is as wide as its highest bit plus one, and a gap in the middle of
    one is refused: it would read as a narrower port that happens to elaborate.
    """
    collected: dict[str, list[Pin]] = {}
    for pin in pins():
        collected.setdefault(pin.name, []).append(pin)
    built = {}
    for name, found in collected.items():
        directions = {p.direction for p in found}
        if len(directions) > 1:
            raise ValueError(f"{name} points {len(directions)} ways: {sorted(directions)}")
        bits = sorted(p.bit for p in found if p.bit is not None)
        if not bits:
            if len(found) != 1:
                raise ValueError(f"{name} appears {len(found)} times without a bus index")
            width = 1
        elif bits != list(range(len(bits))):
            raise ValueError(f"{name} is missing bus bits: {bits}")
        else:
            width = len(bits)
        built[name] = Group(name=name, width=width, direction=found[0].direction)
    return built


#: The `SPECIALNETS` section, read whole so that an entry carrying geometry
#: can be told from one that is only a name. That distinction is the whole
#: resolution of the supply-naming question, so it is parsed rather than
#: assumed.
_SPECIALNETS = re.compile(r"^SPECIALNETS\s+(\d+)\s*;\s*$(.*?)^END SPECIALNETS", re.M | re.S)

#: One entry of it: `- VGND + USE GROUND ;`, up to its terminating semicolon,
#: which is where any geometry would also sit.
_SPECIALNET = re.compile(r"-\s+(\S+)\s+(.*?);", re.S)

#: What marks an entry as carrying routing rather than only a name. A DEF
#: spells placed geometry with one of these inside the entry.
_GEOMETRY = ("ROUTED", "FIXED", "COVER", "SHAPE", "RECT", "POLYGON", "LAYER")


@dataclass(frozen=True)
class SpecialNet:
    """One `SPECIALNETS` entry: a power or ground net the template declares.

    `routed` is the load-bearing field. A name with no geometry is a
    declaration that binds nothing, which is why this file's `VPWR` does not
    contradict the specification's `VDPWR` -- see the module docstring.
    """

    name: str
    use: str
    routed: bool


def special_nets() -> dict[str, SpecialNet]:
    """The template's power and ground nets, keyed by name.

    The count on the section's own header is checked against the entries
    found, so a parser that silently matches none of them is refused rather
    than reporting a template with no supplies -- which is exactly the answer
    this module would like to be true and must not invent.
    """
    found = _SPECIALNETS.search(_text())
    if not found:
        raise ValueError(f"{PATH} declares no SPECIALNETS section")
    declared, body = int(found.group(1)), found.group(2)
    nets: dict[str, SpecialNet] = {}
    for name, rest in _SPECIALNET.findall(body):
        use = re.search(r"USE\s+(\w+)", rest)
        nets[name] = SpecialNet(
            name=name,
            use=use.group(1) if use else "",
            routed=any(mark in rest for mark in _GEOMETRY),
        )
    if len(nets) != declared:
        raise ValueError(
            f"{PATH} says SPECIALNETS {declared} and {len(nets)} parsed: "
            f"{sorted(nets)}. The section's shape has changed, and the supply "
            "question rests on reading it correctly"
        )
    return nets


#: The tile size in the template's file name, which is how the platform spells
#: it in a submission too.
_TILES = re.compile(r"_(\d+x\d+)(?:_|$)")


def tiles() -> str:
    """How many tiles the template draws, as the platform writes it.

    Taken from the vendored file's name rather than from the die, because that
    string is what a submission has to repeat and the name is where it is
    already written.
    """
    found = _TILES.search(PATH.stem)
    if not found:
        raise ValueError(f"{PATH.name} does not name a tile size")
    return found.group(1)


def analog_group() -> Group:
    """The analog port, whose width is how many pins the template draws -- not
    how many the platform will connect, which is the specification's limit and
    smaller."""
    found = groups()
    analog = [g for g in found.values() if g.direction == "INOUT"]
    if len(analog) != 1:
        raise ValueError(f"{PATH.name} has {len(analog)} bidirectional ports, expected one")
    return analog[0]


#: How much of the die's height the digital macro is given, micrometres.
#:
#: The one number on this page that is not read out of the vendored file,
#: because it is not in it: the platform hands over one die and the split is
#: ours. It is assigned rather than discovered -- LibreLane is given a hard
#: `DIE_AREA` and has to fit -- so it is a decision, and the design docs argue
#: it. It is declared here rather than left in prose because the analog half's
#: own budget is arithmetic on it, and a budget checked against a number in a
#: document is checked against nothing.
#:
#: A measured decision, not an estimate: ten compliant hardens of `sar_top` at
#: heights from 80 down to 60 um, every one of them clean on all six signoff
#: gates from 80 to 60.96 and failing global routing at 60. The table and what
#: makes a run
#: compliant are in `hdl/openlane/height_baseline.txt`; the config that
#: produces it is beside it, so this number and the `DIE_AREA` the flow is
#: given cannot drift apart -- `test_the_committed_config_uses_the_declared_
#: digital_height` fails if they do.
#:
#: Why 70 and not the 60.96 floor. That floor is a standard-cell row quantum,
#: `floor((H - 12) / 2.72)` rows of sky130_fd_sc_hd's site, so 60.96 is the
#: smallest die holding 18 rows; 70 holds 21 and leaves three rows for the
#: RTL to grow into. M2's rule is to over-budget this half deliberately, and
#: 70 was chosen on the grounds that the analog half had room it did not need.
#: It does need it, and the figure in that argument was stale: with every
#: drawn block placed the analog half is at **91.2%** of its strip, not the
#: 61.9% once recorded here.
#:
#: What forces 65 is not area but a channel. The DAC switches end at
#: y 153.855, so a 70 um digital half leaves **1.905 um** between them and the
#: macro -- and a met4 wire plus its clearance is about 0.9 um, so the
#: sixteen nets that cross to the digital half cannot physically fit. At 65
#: the band is 6.905 um. The run at this height is already hardened and
#: verified clean: all 72 steps, Magic DRC 0, KLayout DRC 0, netgen circuits
#: match, which is why this costs no schedule.
#:
#: What it does NOT buy is room for the forced-input glue. Seven blocks are
#: 99.0% of the strip at 65 and 96.6% at 61, and area that fits at 99% does
#: not pack. The glue is distributed into the DAC block instead.
DIGITAL_HEIGHT = 65.0


#: How much of the analog strip's height the capacitor array is budgeted,
#: micrometres.
#:
#: Declared because `array_place.placement` fills whatever height it is given
#: -- it maximises rows to minimise columns -- so without a budget the array
#: is a function of the digital split. When the digital half came down from
#: 130 um to 70 the array silently went from 199.17 x 93.64 to
#: 124.17 x 154.84, which is 99.4% of the taller strip and leaves 0.92 um of
#: vertical margin. DD-13 requires a double guard ring around array and
#: comparator, so that is not margin, it is a collision.
#:
#: The value is the strip height the committed array was verified at, and it
#: is deliberately conservative. The taller array is arguably *better*
#: placed -- 124 x 155 is nearly square, and DD-17 says a square array makes a
#: gradient shortest in both directions -- but that decision is not free:
#: changing the array's shape re-opens the DRC, the conductor extraction and
#: the PEX that DD-17's amendment was settled on, to buy gradient margin
#: nothing has asked for. DD-17's own amendment records that routing bound
#: and the gradient did not. So the array keeps the shape it was measured
#: with, and the height the strip gained goes to the blocks that still have
#: no home.
ARRAY_HEIGHT_BUDGET = 95.76


def analog_strip() -> tuple[float, float]:
    """What the split leaves the analog half, micrometres.

    The full width, because the two halves are stacked and not side by side:
    each half's pins are on its own edge of the die, and routing one half's
    signals across the other is how both halves get worse.
    """
    width, height = die_area()
    if not 0.0 < DIGITAL_HEIGHT < height:
        raise ValueError(f"a {DIGITAL_HEIGHT} um digital half does not divide a {height} um die")
    return width, height - DIGITAL_HEIGHT


def analog_pitch() -> float:
    """How far apart consecutive analog pins sit, micrometres.

    Every gap is checked rather than the first one: a template that moved one
    pin would otherwise read as evenly spaced.
    """
    name = analog_group().name
    placed = sorted((p.bit, p.x) for p in pins() if p.name == name and p.bit is not None)
    gaps = {round(abs(b - a), 6) for (_, a), (_, b) in zip(placed, placed[1:], strict=False)}
    if len(gaps) != 1:
        raise ValueError(f"the analog pins are not evenly spaced: {sorted(gaps)}")
    return gaps.pop()


#: Where the hardened digital macro's LEF is written by LibreLane.
MACRO_LEF = "build/lane2/runs/h65/56-magic-writelef/sar_top.lef"

#: Every LibreLane run that streamed a macro out, newest step name first.
MACRO_RUNS = "build/lane2/runs/*/54-klayout-streamout/sar_top.klayout.gds"

#: The hardening config, which is where the pin template is *named*. Read
#: rather than written down here: the file the macro's pins were placed from
#: is whichever one LibreLane was handed, and a second copy of that name is
#: how a check comes to be taken against a file the flow does not use.
MACRO_CONFIG = "hdl/openlane/config.json"

#: How LibreLane spells a path relative to the config's own directory.
_DIR = "dir::"


def macro_pin_template(root: pathlib.Path) -> pathlib.Path:
    """The DEF the hardened macro's pins were placed from.

    This is the committed half of the macro's pin positions, and that is
    what makes it worth reading. The hardened GDS is a LibreLane run under
    gitignored `build/`, hours to produce and absent from every machine but
    the one that made it, so a check that can only read the GDS cannot run
    in CI at all -- it skips, and a skip where every tool is required is a
    red job that names nothing (`conftest.py`).

    The template is the *request*, and `macro_ports` holds the hardened
    macro to it, so the claim graded here is not weaker for being cheap:
    measured against the 65 um run, all sixteen analog-facing pins agree
    with this file to 5.7e-14 um, which is float noise against a 0.001 um
    database unit. The request and the result are one fact, checked in two
    places.
    """
    config = root / MACRO_CONFIG
    if not config.exists():
        raise FileNotFoundError(f"no hardening config at {config}")
    named = json.loads(config.read_text()).get("FP_DEF_TEMPLATE")
    if not named:
        raise FileNotFoundError(f"{config} names no FP_DEF_TEMPLATE")
    path = config.parent / named[len(_DIR) :] if named.startswith(_DIR) else root / named
    if not path.exists():
        raise FileNotFoundError(f"{config} names {named}, which is not at {path}")
    return path


def macro_pins(root: pathlib.Path) -> list[Pin]:
    """Every pin asked of the hardened macro, from the template above."""
    path = macro_pin_template(root)
    return _pins_of(path.read_text(), path.name)


def macro_gds(root: pathlib.Path) -> pathlib.Path:
    """The hardened macro whose height is the one the floorplan declares.

    There are fourteen runs under `build/lane2/runs/` at eleven different
    heights, and the run to read is not a name -- it is whichever one is
    `DIGITAL_HEIGHT` tall. Three callers each carried their own literal and
    two of them named `committed`, which is the **70 um** macro, against a
    declared split of 65. That is the duplicated-fact defect this repository
    keeps paying for, in its usual shape: the copy is not obviously wrong,
    because a path that exists and opens and has sixty pins on it looks
    exactly like the right one.

    What it cost is bounded and worth recording, because it is the reason
    this is a fix and not a scare. The 70 um and 65 um runs differ in 44 of
    their 60 pins -- everything on the top edge and the two supply labels
    move with the height -- and they agree **exactly** on the other 16,
    which are precisely the analog-facing pins, all at local y 0.5 on the
    bottom edge. So nothing about analog-to-digital routing was ever read
    from the wrong file; what was, is anything that measures the macro's
    extent, and a 70 um macro at y 160.76 runs 5 um past the top of a
    225.76 um tile.

    Measured with gdspy rather than klayout because gdspy is the dependency
    this repository commits and klayout is absent from CI's bare runner. The
    import is inside the function either way, so importing this module stays
    free.
    """
    import gdspy

    want = DIGITAL_HEIGHT
    found = []
    for path in sorted(root.glob(MACRO_RUNS)):
        (_x0, y0), (_x1, y1) = gdspy.GdsLibrary(infile=str(path)).top_level()[0].get_bounding_box()
        found.append((abs((y1 - y0) - want), str(path), y1 - y0))
    if not found:
        raise FileNotFoundError(f"no hardened macro under {root / MACRO_RUNS}")
    found.sort()
    off, path, height = found[0]
    if off > 1e-6:
        raise ValueError(
            f"no run is {want} um tall; the closest is {path} at {height:.3f} um. "
            "Harden at the declared height rather than reading a near miss."
        )
    return pathlib.Path(path)


def macro_gds_if_built(root: pathlib.Path) -> pathlib.Path | None:
    """`macro_gds`, or None where the hardened macro is not built here.

    The macro is a build product under a gitignored directory, so a fresh
    clone and every CI runner have none. `macro_gds` raising is right for a
    caller that needs the file; it is wrong at MODULE SCOPE, where it makes
    the module unimportable and takes the whole test session with it at
    COLLECTION -- which is how this was found, as 1 error and 0 tests run.

    The sharper half is what the raise was hiding. Three scripts resolved the
    macro at import and then guarded every use with `if MACRO_GDS.exists()`,
    written to degrade gracefully when it is absent. Those guards could never
    be false: `macro_gds` globs the filesystem, so every path it returns
    exists, and the one case they were written for raised before reaching
    them. A guard that cannot fire is not a guard, and it reads in review
    exactly like one that can.

    So this returns None and the guards test for it, which makes the absent
    case reachable. What the callers must then do is refuse rather than
    narrow: without the macro, the fifteen analog-to-digital nets have one
    reachable end each and `route-connected` reports them UNGRADED, which
    fails its verdict. Grading 32 of 47 and printing a pass is the exact
    defect that motivated putting the macro in the frame to begin with.
    """
    try:
        return macro_gds(root)
    except FileNotFoundError:
        return None


def macro_obstructions(lef: pathlib.Path) -> dict[str, list[tuple[float, ...]]]:
    """What the hardened macro forbids, per layer, from its own LEF.

    A macro is not a solid block, and treating it as one is what kept the
    tile router inside the analog strip. This macro's `OBS` says so itself:
    met1, met2 and met3 carry ONE rectangle each -- a blanket, LibreLane's
    territory and correctly off limits -- while **met4 carries ninety**,
    which is the routed shapes and the pin surrounds rather than the area.
    Its own pins agree: 63 of them are on met4 against one each on the lower
    metals. The macro is built to be reached from above on met4, with the
    rest of that layer free for over-the-macro routing, which is the
    ordinary arrangement.

    Measured on the h65 run, met4 is 2.8% occupied over 334.88 x 65.00 um,
    so about 21,100 um2 of it is free -- against an analog strip of 53,834
    um2, a routing area this project had excluded by construction.

    Returns `{layer: [(x0, y0, x1, y1), ...]}` in the macro's own
    coordinates. A layer absent from the result is unobstructed; a caller
    that cannot find the LEF should block the whole macro on every layer
    instead, which is what the strip-only grid did and is always safe.
    """
    found: dict[str, list[tuple[float, ...]]] = {}
    inside, layer = False, None
    for line in lef.read_text().splitlines():
        s = line.strip()
        if s.startswith("OBS"):
            inside = True
            continue
        if inside and s.startswith("END"):
            inside = False
            continue
        if not inside:
            continue
        if s.startswith("LAYER"):
            layer = s.split()[1].rstrip(";")
        elif s.startswith("RECT") and layer:
            nums = [float(v) for v in s.replace(";", "").split()[1:5]]
            found.setdefault(layer, []).append(tuple(nums))
    return found
