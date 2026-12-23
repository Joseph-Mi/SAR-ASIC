"""The comparator as transistors: a StrongARM latch, sized and measured.

Contract: the subcircuit's terminals are the supplies, the strobe, the two
inputs and the two outputs, in that order. Evaluate is the strobe high and
precharge is the strobe low, whichever input flavour is built -- a
pair-polarity that wants the opposite sense inverts it inside, so the digital
half's interface does not change with an analog decision.

`outp` goes high when `inp` is the greater input. That costs a crossing in
here, because the input device that conducts harder discharges the node on
*its* side, and the output above a discharged node is the one that falls. The
crossing is in one place rather than in every reading of the result.

The integration nodes are precharged alongside the outputs. Left floating
they keep charge from the previous decision, and a latch with memory between
trials is hysteresis inside a binary search, where it walks the code rather
than adding noise to it.

Sizing is a `Sizes`, and nothing here carries a default geometry that a
measurement could silently inherit: every width and length is named by the
caller, so a figure and a test cannot disagree about what was simulated.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np

import ngspice

NAME = "strongarm"

#: Terminals, in the order the subcircuit declares them.
TERMINALS = ("vdd", "vss", "vref", "clk", "inp", "inn", "outp", "outn")

#: What the outputs drive, which lives in the digital half and is therefore
#: modelled here and drawn nowhere. LVS legitimately never sees these.
EXTERNAL_CAPACITORS = ("Coutp", "Coutn")

#: Capacitance this block owns and a layout of it must contain. `c_node` is
#: "added deliberately... a design knob and not a parasitic" in `Sizes`, and
#: `docs/comparator.md` makes it load-bearing: the noise goes as the root of
#: `efficiency * C_node * dV`, the worst corner already sits at 1.48 times
#: the charge its target asks for, and a quarter of this capacitance would
#: take it to 0.37 and fail. `c_bias` is the mirror node's, which has to
#: absorb a supply's worth of gate charge every strobe.
#:
#: Separated from `EXTERNAL_CAPACITORS` because treating the two alike is
#: how a layout missing 510 fF of its own circuit passed LVS: the filter
#: removed all five, the gate went green, and the omission became a
#: sentence in a document rather than a failure. A component is not a load
#: model because it is spelled with a leading C.
ONCHIP_CAPACITORS = ("Cbias", "Cxp", "Cxn")

#: Both, for anything that needs to recognise a capacitor this block emits
#: at all -- as opposed to deciding what LVS may ignore, which is the
#: distinction above and the one that matters.
LOAD_CAPACITORS = EXTERNAL_CAPACITORS + ONCHIP_CAPACITORS

#: Which way each terminal faces, which the symbol a schematic is drawn
#: behind has to declare and the netlist itself does not say. The supplies
#: carry current both ways, the latch's two wires leave, and everything else
#: is driven from outside. Declared beside the terminals so a pin cannot be
#: added to one and not the other.
DIRECTIONS = {
    "vdd": "inout",
    "vss": "inout",
    "vref": "in",
    "clk": "in",
    "inp": "in",
    "inn": "in",
    "outp": "out",
    "outn": "out",
}

#: The integration nodes and the tail, named here because the measurements
#: probe them: they are where the noise and offset of this circuit are made,
#: and a bench that could not see them could not say which stage was at fault.
INTEGRATION = ("xp", "xn")
TAIL = "tail"

#: Input pair flavours. An NMOS pair needs its inputs well above ground and a
#: PMOS pair needs them well below the supply, which is the whole of the
#: question this design has about its own common mode.
FLAVOURS = ("n", "p")

#: The flavour this design builds, and the reason it is not a free choice.
#: The array holds its top plate at half the reference, which is under an
#: NMOS threshold once the tail's own headroom is taken off it: such a pair
#: integrates the right way but never regenerates to a logic level, leaving
#: every decision in the state the interface carries two wires to detect.
#: Widening it does not help, because what is missing is gate drive the
#: common mode never supplies. A PMOS pair has the whole excursion in its
#: range instead, at the cost of transconductance per micrometre, which is
#: paid back in the integration node the noise target asks for.
DESIGNED_FLAVOUR = "p"


#: The node the mirror holds, and the tail's own gate.
MIRROR = "bias"
TAIL_GATE = "tgate"


@dataclass(frozen=True)
class Bias:
    """A tail current the supply does not set.

    A tail whose gate is driven to a rail carries whatever current the
    overdrive of a whole supply gives it, which is the supply's number and
    not the design's. A mirror driven from a device gated at the converter's
    own reference carries a current the supply cannot reach: the diode's gate
    settles whereever it must for the reference's current to flow, however
    far the rail is above it.

    The reference is the array's, not a new one. A gate draws no current, so
    reading a voltage off that pin costs it nothing -- which is the whole
    reason this can hang on the pin the array's charge also comes from.

    What the reference buys is more than steadiness against the supply. The
    current a gated device passes and the transconductance it buys both carry
    the process's mobility, and the integration time carries it inversely, so
    in the product the noise actually depends on it cancels: what is left
    varies only with the threshold, and not with how fast the process is.
    """

    #: The device gated at the reference. Its width sets the current and its
    #: length keeps that current from following the drain.
    w_ref: float
    l_ref: float
    #: The diode the reference's current flows through, which the tail
    #: copies. Equal lengths make the copy a ratio of widths.
    w_mirror: float
    l_mirror: float
    #: The pair that hands the tail its gate: one holds it at the rail while
    #: the latch precharges, the other hands it the mirror to evaluate on.
    w_gate: float
    l_gate: float
    #: Capacitance on the mirror's node. The tail's gate arrives at it every
    #: strobe carrying the charge of a whole supply's swing, and a node that
    #: cannot absorb that hands the next decision a bias still recovering.
    c_bias: float = 0.0


@dataclass(frozen=True)
class Sizes:
    """One sizing of the latch. Micrometres, farads.

    `c_node` is capacitance added deliberately to the integration nodes. It is
    a design knob and not a parasitic: input-referred noise falls as the root
    of the charge swung on those nodes, so this is the cheapest way to buy
    quiet once the input pair is as efficient as it is going to get. It is paid
    for in energy per decision and in integration time.
    """

    w_in: float
    l_in: float
    w_tail: float
    l_tail: float
    w_latch_n: float
    w_latch_p: float
    l_latch: float
    w_pre: float
    l_pre: float
    #: How the tail is given its current. Left out, its gate is the strobe
    #: and the current is the supply's.
    bias: Bias | None = None
    c_node: float = 0.0
    c_load: float = 0.0
    flavour: str = "n"

    def __post_init__(self) -> None:
        if self.flavour not in FLAVOURS:
            raise ValueError(f"{self.flavour!r} is not an input pair flavour")
        widths = (self.w_in, self.w_tail, self.w_latch_n, self.w_latch_p, self.w_pre)
        lengths = (self.l_in, self.l_tail, self.l_latch, self.l_pre)
        if min(widths) <= 0.0:
            raise ValueError(f"{min(widths)} um is not a width")
        if min(lengths) <= 0.0:
            raise ValueError(f"{min(lengths)} um is not a length")
        if self.c_node < 0.0 or self.c_load < 0.0:
            raise ValueError("a capacitance added to a node is not negative")


def _rails(flavour: str) -> tuple[str, str]:
    """Which rail the tail sits on, and which the loads hang from."""
    return ("vss", "vdd") if flavour == "n" else ("vdd", "vss")


def subckt(sizes: Sizes, devices, name: str = NAME) -> str:
    """The latch as a subcircuit, text.

    `devices` is the netlister, so the same sizing can be built from the
    PDK's devices or from generic models and the difference is the only thing
    that changes between the two runs.
    """
    tail_rail, load_rail = _rails(sizes.flavour)
    sunk = devices.nmos if sizes.flavour == "n" else devices.pmos
    sourced = devices.pmos if sizes.flavour == "n" else devices.nmos
    xp, xn = INTEGRATION

    lines = [f".subckt {name} {' '.join(TERMINALS)}"]

    # The tail conducts while the strobe asks for a decision. An NMOS tail
    # does that on a high gate and a PMOS tail on a low one, so the second
    # flavour buys the frozen strobe sense with one inverter.
    strobe = "clk"
    if sizes.flavour == "p":
        strobe = "clk_i"
        lines += [
            devices.pmos("invp", strobe, "clk", "vdd", "vdd", sizes.w_pre, sizes.l_pre),
            devices.nmos("invn", strobe, "clk", "vss", "vss", sizes.w_pre, sizes.l_pre),
        ]

    # The tail's gate: the strobe itself, or the mirror the strobe hands it.
    gate = strobe
    if sizes.bias is not None:
        if sizes.flavour != "p":
            raise ValueError("the mirror is drawn for a tail that hangs from the supply")
        b = sizes.bias
        gate = TAIL_GATE
        lines += [
            devices.nmos("bref", MIRROR, "vref", "vss", "vss", b.w_ref, b.l_ref),
            devices.pmos("bdio", MIRROR, MIRROR, "vdd", "vdd", b.w_mirror, b.l_mirror),
            # Off at the rail while the latch precharges, on the mirror to
            # evaluate. The gate draws no current once it arrives, so what
            # the pass device costs is the time it takes and not the value.
            devices.pmos("bgoff", gate, "clk", "vdd", "vdd", b.w_gate, b.l_gate),
            devices.nmos("bgon", MIRROR, "clk", gate, "vss", b.w_gate, b.l_gate),
        ]
        if b.c_bias > 0.0:
            lines.append(f"Cbias {MIRROR} vss {b.c_bias:.6g}")

    lines += [
        sunk("tail", TAIL, gate, tail_rail, tail_rail, sizes.w_tail, sizes.l_tail),
        sunk("inp", xn, "inp", TAIL, tail_rail, sizes.w_in, sizes.l_in),
        sunk("inn", xp, "inn", TAIL, tail_rail, sizes.w_in, sizes.l_in),
        sunk("lchp", "outp", "outn", xp, tail_rail, sizes.w_latch_n, sizes.l_latch),
        sunk("lchn", "outn", "outp", xn, tail_rail, sizes.w_latch_n, sizes.l_latch),
        sourced("ldp", "outp", "outn", load_rail, load_rail, sizes.w_latch_p, sizes.l_latch),
        sourced("ldn", "outn", "outp", load_rail, load_rail, sizes.w_latch_p, sizes.l_latch),
        sourced("prep", "outp", strobe, load_rail, load_rail, sizes.w_pre, sizes.l_pre),
        sourced("pren", "outn", strobe, load_rail, load_rail, sizes.w_pre, sizes.l_pre),
        sourced("prxp", xp, strobe, load_rail, load_rail, sizes.w_pre, sizes.l_pre),
        sourced("prxn", xn, strobe, load_rail, load_rail, sizes.w_pre, sizes.l_pre),
    ]

    if sizes.c_node > 0.0:
        lines += [
            f"Cxp {xp} vss {sizes.c_node:.6g}",
            f"Cxn {xn} vss {sizes.c_node:.6g}",
        ]
    if sizes.c_load > 0.0:
        lines += [
            f"Coutp outp vss {sizes.c_load:.6g}",
            f"Coutn outn vss {sizes.c_load:.6g}",
        ]

    return "\n".join([*lines, ".ends"])


#: Strobe edge, seconds. Short against the period and long enough that the
#: solver does not have to resolve a step.
EDGE = 50e-12

#: Where in a strobe's period the inputs are allowed to move, and where the
#: outputs are read, as fractions of it. The inputs move early, while the
#: latch is precharging, because a latch whose input moves during evaluation
#: decides on a blend of two questions. The read sits just inside the end of
#: the evaluate phase, where the separation is largest and still held.
MOVE_AT = 0.05
READ_AT = 0.95

#: The largest step the solver may take, seconds. Set by regeneration and not
#: by the strobe: the separation grows by `e` every time constant, and the
#: constant is tens of picoseconds however long the strobe is held. A step
#: scaled to the period instead steps straight over the window where the
#: decision is actually made, and the answer that comes back is the solver's
#: rather than the circuit's -- including, at a long strobe, the wrong sign.
STEP = EDGE

#: When the first strobe rises, and how long it stays up, in periods. One
#: period passes before it does: the sources start at their first level and
#: the latch precharges, so the first decision is asked of a circuit at rest
#: rather than of one still settling from time zero.
FIRST_STROBE = 1.5
EVALUATE = 0.5


#: The sizing this converter asks for, and why each number is what it is.
#:
#: The input pair's width is what the array can afford to have hanging on its
#: top plate, since a comparator input *is* the top plate's parasitic, and the
#: pair is long because the noise wants transconductance per ampere rather
#: than per micrometre.
#:
#: The tail is narrow and the integration nodes are loaded heavily, which is
#: the whole of the noise result: input noise falls as the charge swung on
#: those nodes grows, and the tail current cancels out of it except through
#: the efficiency a leaner bias buys. Both are paid for in integration time,
#: which is the one thing this converter has in excess over the range it is
#: specified for -- the latch decides in tens of nanoseconds inside a strobe
#: of well over a hundred, until the process is slow and the part is cold,
#: where the same current spread stretches it past the phase a conversion
#: allows. Loading the nodes costs energy and no input capacitance, because
#: they are drains; a wider pair would have cost the array its swing
#: instead.
DESIGNED = Sizes(
    w_in=4.0,
    l_in=0.5,
    w_tail=2.0,
    l_tail=0.5,
    w_latch_n=1.0,
    w_latch_p=2.0,
    l_latch=0.15,
    w_pre=2.0,
    l_pre=0.15,
    c_node=200e-15,
    c_load=10e-15,
    flavour=DESIGNED_FLAVOUR,
    #: The reference device is long so its current does not follow its drain,
    #: and narrow because the pair wants transconductance per ampere. The
    #: mirror is half the tail's width, so the tail carries twice what the
    #: reference draws and the reference's own current -- which flows whether
    #: or not a decision is being taken -- costs half as much.
    bias=Bias(
        w_ref=1.0,
        l_ref=2.0,
        w_mirror=1.0,
        l_mirror=0.5,
        w_gate=1.0,
        l_gate=0.15,
        c_bias=100e-15,
    ),
)


@dataclass(frozen=True)
class Drive:
    """How the latch is strobed while it is measured. Volts, seconds, celsius."""

    supply: float
    period: float
    temp: float = 27.0
    #: The converter's reference, which the biased tail reads its current
    #: from. A latch whose tail hangs on the strobe never looks at it.
    reference: float = 1.0

    def __post_init__(self) -> None:
        if self.supply <= 0.0:
            raise ValueError(f"{self.supply} V is not a supply")
        if self.reference <= 0.0:
            raise ValueError(f"{self.reference} V is not a reference")
        if self.period <= 0.0:
            raise ValueError(f"{self.period} s is not a strobe period")


def around(common: float, differences) -> list[tuple[float, float]]:
    """Input levels for each difference, centred on one common mode.

    The common mode is a question and not a setting. An input pair's
    transconductance, and whether it conducts at all, follow from the level
    its gates sit at, which for this converter is the common mode the array
    holds its top plate to -- not the supply's midpoint. So a run is free to
    move it between strobes, and `levels` below takes the pairs rather than a
    centre, which is what lets one simulation sweep bias and difference at
    once instead of one simulation per bias.
    """
    return [(common + d / 2, common - d / 2) for d in differences]


def _staircase(name: str, node: str, levels, drive: Drive) -> str:
    """A source that steps to each level once per strobe period.

    The steps are offset from the strobe's own edges: two breakpoints a
    fraction of a picosecond apart, computed by different routes, stall the
    solver rather than resolving.
    """
    points = [(0.0, levels[0])]
    for index, level in enumerate(levels):
        moment = (index + 1 + MOVE_AT) * drive.period
        points += [(moment, points[-1][1]), (moment + EDGE, level)]
    body = " ".join(f"{t:.12g} {v:.9g}" for t, v in points)
    return f"V{name} {node} 0 pwl({body})"


def read_moments(count: int, drive: Drive) -> list[float]:
    """When each strobe's decision is read, seconds."""
    return [(index + 1 + READ_AT) * drive.period for index in range(count)]


def deck(
    sizes: Sizes,
    devices,
    levels,
    drive: Drive,
    draws: int = 1,
    mismatch: bool = False,
    seed: int | None = None,
    netlist: str | None = None,
) -> str:
    """One run that asks the latch every question in `levels`.

    `levels` is a pair of input voltages per strobe. Each pair gets its own
    strobe and the outputs are read inside each evaluate phase, so a whole
    transfer curve -- or a whole bias study -- costs one simulation instead of
    one per point. With `mismatch`, `draws` passes each redraw the process'
    own matching terms, which is what makes the spread of the result a yield
    statement rather than a single part's.

    `seed` fixes which part those terms describe, so the same run asked twice
    returns the same part and a measurement of one becomes repeatable. It
    names one part and not a population: the simulator re-seeds on every
    redraw, so a seeded run of many draws is one part measured many times,
    reporting a spread of zero while looking in every other way like a
    Monte Carlo. A population is drawn by running this once per seed.
    """
    if draws < 1:
        raise ValueError(f"{draws} is not a number of draws")
    if netlist is not None and mismatch:
        # An extracted netlist carries no `mult`, and the PDK's wrappers take
        # `mult` only to scale their mismatch term. So a Monte Carlo over one
        # would report the netlister's construction rather than the layout's
        # parasitics -- two quantities at once, which is the shape of every
        # measurement this project has had to withdraw. Parasitics are what
        # an extraction knows; device statistics are not.
        raise ValueError(
            "a replacement netlist cannot be drawn for mismatch: it carries no "
            "`mult`, so the spread would be the netlister's and not the layout's"
        )
    if seed is not None and draws != 1:
        raise ValueError(
            f"a seeded run draws one part, not {draws}: the simulator re-seeds on "
            "each redraw, so every draw here would be the same part and the spread "
            "of them zero. Run once per seed instead."
        )
    asked = [(float(high), float(low)) for high, low in levels]
    if not asked:
        raise ValueError("a run with no levels asks nothing")
    flat = [level for pair in asked for level in pair]
    if min(flat) < 0.0 or max(flat) > drive.supply:
        raise ValueError(
            f"inputs span {min(flat):g} V to {max(flat):g} V, outside a {drive.supply:g} V supply"
        )

    highs = [high for high, _ in asked]
    lows = [low for _, low in asked]
    span = (len(asked) + FIRST_STROBE + EVALUATE) * drive.period
    pulse = (
        f"pulse(0 {drive.supply:g} {FIRST_STROBE * drive.period:.12g} "
        f"{EDGE:.12g} {EDGE:.12g} {EVALUATE * drive.period:.12g} {drive.period:.12g})"
    )

    lines = [
        f"* {NAME}: one strobe per question",
        *devices.header(),
        *devices.models(),
        f".param mc_mm_switch={int(mismatch)}",
        ".param mc_pr_switch=0",
        *([f".option seed={seed:d}"] if seed is not None else []),
        subckt(sizes, devices) if netlist is None else netlist,
        f".options reltol={ngspice.RELTOL}",
        f"Vdd vdd 0 {drive.supply:g}",
        f"Vref vref 0 {drive.reference:g}",
        f"Vclk clk 0 {pulse}",
        _staircase("inp", "inp", highs, drive),
        _staircase("inn", "inn", lows, drive),
        f"X{NAME} vdd 0 vref clk inp inn outp outn {NAME}",
        f".temp {drive.temp:g}",
        ".control",
        "set nomodcheck",
        "let draw = 0",
        f"dowhile draw < {draws}",
        "  reset",
        f"  tran {STEP / 5:.12g} {span:.12g} 0 {STEP:.12g}",
    ]
    for index, moment in enumerate(read_moments(len(asked), drive)):
        lines += [
            f"  meas tran p{index} find v(outp) at={moment:.12g}",
            f"  meas tran n{index} find v(outn) at={moment:.12g}",
        ]
    lines += ["  let draw = draw + 1", "end", ".endc", ".end"]
    return "\n".join(lines) + "\n"


def separations(workdir, sizes: Sizes, devices, levels, drive: Drive, **kwargs):
    """Signed output separation for every question asked, volts.

    Rows are draws and columns are the levels in the order they were asked.
    Positive means the latch said `inp` was the greater, so where a row of a
    difference sweep changes sign is where that part's own decision boundary
    lies.
    """
    levels = list(levels)
    found = ngspice.run(deck(sizes, devices, levels, drive, **kwargs), workdir)
    width = len(levels)
    high = np.array([found[f"p{index}"] for index in range(width)]).T
    low = np.array([found[f"n{index}"] for index in range(width)]).T
    return high - low


#: How far apart in magnitude the two separations straddling a crossing must
#: be before interpolating between them says anything, as a fraction of the
#: larger. A latch that has regenerated drives both of its outputs to a rail,
#: so the pair comes back equal and opposite and the interpolation returns the
#: midpoint of the bracket whatever the part is. Measured on three parts at
#: `INTEGRATION_READ`: the magnitudes agree to 17-67 parts per million and the
#: interpolation moved the answer 7 to 27 nanovolts on a 1.6 mV grid. This
#: threshold is far above that and far below a genuine ramp, which the control
#: test pins from the other side.
SATURATION_WITHIN = 1e-3


def _crossing(differences, separation):
    """The sorted sweep and the index below the first sign change.

    It refuses a staircase that does not bracket the crossing instead of
    returning its nearest end, because an offset reported as the edge of the
    range it was looked for in is indistinguishable from a real answer and
    reads as a suspiciously round number.
    """
    order = np.argsort(differences)
    swept, signs = np.asarray(differences)[order], np.asarray(separation)[order]
    crossings = np.nonzero(np.diff(np.sign(signs)))[0]
    if not crossings.size:
        raise ValueError(
            f"no decision boundary between {swept[0]:g} V and {swept[-1]:g} V: "
            f"the latch answered {'high' if signs[0] > 0 else 'low'} throughout"
        )
    return int(crossings[0]), swept, signs


def bracket(differences, separation) -> tuple[float, float]:
    """The two differences the boundary lies between, volts.

    This is what a staircase establishes and the whole of what it establishes.
    Anything finer is the interpolation's claim, and `informative` is whether
    that claim has any support.
    """
    k, swept, _ = _crossing(differences, separation)
    return float(swept[k]), float(swept[k + 1])


def informative(differences, separation) -> bool:
    """Whether interpolating across the crossing resolves anything.

    False when the latch has regenerated, which at `INTEGRATION_READ` is
    always: both outputs sit at a rail, so the separation either side of the
    boundary is equal and opposite and carries the sign of the answer without
    its distance. Interpolating a sign returns the midpoint of the bracket, so
    an answer taken that way is bisection and its resolution is the step --
    which is correct, and is not what a six-decimal figure reports.
    """
    k, _, signs = _crossing(differences, separation)
    low, high = abs(float(signs[k])), abs(float(signs[k + 1]))
    return abs(low - high) > SATURATION_WITHIN * max(low, high)


def boundary(differences, separation) -> float:
    """Where one part's decision boundary sits, volts of input difference.

    The input-referred offset: the difference the latch calls a tie.

    Interpolated through zero where the separation supports it, and otherwise
    the midpoint of the bracket, which is bisection and is said rather than
    arrived at by an interpolation that quietly degenerates to it. Callers
    that need to know how fine the answer is ask `bracket`; `offset` refines
    until the bracket is as narrow as it was asked for.
    """
    k, swept, signs = _crossing(differences, separation)
    if not informative(differences, separation):
        return (float(swept[k]) + float(swept[k + 1])) / 2.0
    gap = signs[k + 1] - signs[k]
    return float(swept[k] - signs[k] * (swept[k + 1] - swept[k]) / gap)


#: How far either side of a tie a part's boundary is looked for, volts. Wide
#: enough to hold the spread this process gives the latch, and narrow enough
#: that the first pass brackets it closely.
OFFSET_SPAN = 40e-3

#: Points per pass. What a pass resolves is the gap between the two points
#: that straddle the boundary, because a latch that regenerates drives both of
#: them to a rail and nothing in between is measured -- so the gap is the
#: answer's resolution and not a starting point the interpolation improves on.
#: The span is therefore walked repeatedly, each pass inside the last one's
#: bracket, until the gap is `OFFSET_RESOLUTION`.
#:
#: Eleven is close to the cheapest way down. A pass costs one strobe per point
#: and divides the gap by `(OFFSET_POINTS - 1) / 2`, so five points cost 5 and
#: divide by 2 while these cost 11 and divide by 5; reaching 0.064 mV from
#: 8 mV takes five of the former against two of the latter, 130 s against 116.
OFFSET_POINTS = 11

#: How narrow the bracket must be before an answer is reported, volts of input
#: difference. This is the resolution of every offset this module measures.
#:
#: Why this value. The population's spread is about 5.7 mV, so a grid of
#: 1.6 mV -- where two passes land -- inflates sigma by only 0.33% through
#: Sheppard's correction and is perfectly adequate for it. What it is not
#: adequate for is a single part: `worst_mv` gets no averaging, so it carried
#: +-0.8 mV of grid and was reported to five decimals. And it is the wrong
#: order entirely for the measurement this module exists to make next -- an
#: extracted layout against an ideal netlist through `mismatch=False`, where
#: the quantity hoped for is a few tenths of a millivolt and a 1.6 mV grid
#: reports it as zero however good or bad the layout is.
OFFSET_RESOLUTION = 100e-6

#: A stop, so a resolution asked for in error raises rather than simulating
#: forever. Twelve passes reach a picovolt.
OFFSET_PASSES_MAX = 12


def resolution_after(passes: int) -> float:
    """The bracket `passes` passes leave, volts.

    The first pass walks the whole span, so its gap is `2 * OFFSET_SPAN /
    (OFFSET_POINTS - 1)`; each pass after it spans the last gap either side of
    the answer, dividing the gap by `(OFFSET_POINTS - 1) / 2`.
    """
    if passes < 1:
        raise ValueError(f"{passes} passes measures nothing")
    narrowing = (OFFSET_POINTS - 1) / 2.0
    return 2.0 * OFFSET_SPAN / (OFFSET_POINTS - 1) / narrowing ** (passes - 1)


def passes_for(resolution: float) -> int:
    """How many passes reach `resolution`, and so what one part costs."""
    if resolution <= 0.0:
        raise ValueError(f"{resolution} V is not a resolution")
    for passes in range(1, OFFSET_PASSES_MAX + 1):
        if resolution_after(passes) <= resolution:
            return passes
    raise ValueError(
        f"{resolution * 1e3:g} mV needs more than {OFFSET_PASSES_MAX} passes "
        f"from a {OFFSET_SPAN * 1e3:g} mV span"
    )


def _one_part(
    workdir,
    sizes: Sizes,
    devices,
    differences,
    drive: Drive,
    common,
    seed,
    netlist=None,
    mismatch: bool = True,
):
    """The separation curve of the one part `seed` names.

    With `mismatch` off there is no part: what comes back is the netlist's own
    asymmetry, which is the quantity to compare an extraction against an ideal
    netlist on -- the ideal one is symmetric by construction, so whatever the
    extracted one reads is what the layout put there.
    """
    return separations(
        workdir,
        sizes,
        devices,
        around(common, differences),
        drive,
        mismatch=mismatch,
        seed=seed if mismatch else None,
        netlist=netlist,
    )[0]


def offset(
    workdir,
    sizes: Sizes,
    devices,
    drive: Drive,
    common: float,
    seed: int,
    netlist: str | None = None,
    mismatch: bool = True,
    resolution: float = OFFSET_RESOLUTION,
) -> float:
    """One part's input-referred offset, volts of input difference.

    Contract: `seed` names the part, so every pass measures the same devices
    and the answer is repeatable. The matching terms are on whether or not a
    caller asks -- an offset measured without them is the netlist's own
    asymmetry rather than a part's, and this function exists to report both,
    the second being what an extraction is compared against an ideal netlist
    on.

    **The answer is as fine as `resolution` and no finer.** Each pass spans
    the last one's bracket, so the sequence narrows by five a pass from 8 mV,
    and the last bracket is the resolution because the separation it is read
    from cannot be interpolated -- see `informative`. For a long time this ran
    two passes and interpolated, which reads as an answer finer than the grid
    and is the grid: every one of the 201 committed draws landed on a 1.6 mV
    node, to within a thousandth of a step. Sigma survived that (0.33% by
    Sheppard's correction) and the single-part figures did not.

    Both passes are driven the same, and the strobe is part of the answer
    rather than a setting the measurement is free to choose. Shortening the
    bracketing pass -- which only has to get the sign right at the span's ends,
    and holds most of the points -- was measured and does not work: inside a
    strobe too short to finish regenerating, what displaces the crossing is
    which output got ahead rather than where the circuit ties, and the two sit
    tens of millivolts apart. A bracket taken that way does not contain the
    answer the long strobe gives. That is the reason this refines by
    simulating more rather than by reading the separation earlier, where it
    would still be proportional to the input and one pass would genuinely
    answer it: an earlier read is a different quantity, and spending runs
    keeps the observable that is robust -- the sign.
    """
    passes = passes_for(resolution)
    centre, half = 0.0, OFFSET_SPAN
    for _ in range(passes):
        asked = np.linspace(centre - half, centre + half, OFFSET_POINTS)
        found = _one_part(workdir, sizes, devices, asked, drive, common, seed, netlist, mismatch)
        centre = boundary(asked, found)
        half = float(asked[1] - asked[0])
    return centre


#: Where inside the strobe the integration is read from, as a fraction of the
#: strobe: far enough in that the latch has long since turned over at any
#: corner, so the window never truncates the thing being measured.
INTEGRATION_READ = 0.98

#: How far the input sits from the common mode while the operating point is
#: measured. Large enough that the decision is never in doubt, small enough
#: that both input devices stay at the bias the converter will ask them to
#: resolve at.
OPERATING_DIFFERENCE = 1e-3

#: How far apart the outputs must end for the strobe to have produced an
#: answer. A latch that resolved drives them to opposite rails, so that is
#: the whole of the question: how far the losing output rose on the way is a
#: consequence of the sizing, not evidence of anything.
RESOLVED = 0.9

#: A moment inside the strobe before any decision exists.
SETTLED = 20e-9


@dataclass(frozen=True)
class Integration:
    """What the input pair did while it was converting a difference to charge.

    `t_int` ends where the losing output turns over: until then both outputs
    move on the tail current, and after it the cross-coupled pair is pulling
    one of them back. `charge` is the product the noise law needs -- a
    transconductance times a time is a capacitance, and the input noise is
    that capacitance's kT/C -- so it, and not a volts figure, is what a
    measurement of this circuit yields.
    """

    t_int: float
    transconductance: float
    drain_current: float

    @property
    def charge(self) -> float:
        return self.transconductance * self.t_int

    @property
    def efficiency(self) -> float:
        return self.transconductance / self.drain_current


def integration(workdir, sizes: Sizes, devices, drive: Drive, common: float) -> Integration:
    """Measure one strobe's integration, with the inputs held either side of
    `common`.

    The strobe is the whole of `drive.period` rather than a fraction of it:
    this asks how long the latch integrates, and a window that ended first
    would answer with its own length. A turnover found at the very end is
    refused for the same reason.
    """
    kind = sizes.flavour
    gm, drain = (devices.probe(f"x{NAME}", "inp", p, kind) for p in ("gm", "id"))
    vectors = f"v(outp) v(outn) {gm} {drain}"
    span = SETTLED + drive.period
    table = f"_integration{os.getpid()}.txt"
    found = ngspice.run(
        "\n".join(
            [
                f"* {NAME}: one integration, measured",
                *devices.header(),
                *devices.models(),
                subckt(sizes, devices),
                f".options reltol={ngspice.RELTOL}",
                f"Vdd vdd 0 {drive.supply:g}",
                f"Vref vref 0 {drive.reference:g}",
                f"Vclk clk 0 pulse(0 {drive.supply:g} {SETTLED:.12g} {EDGE:.12g} "
                f"{EDGE:.12g} {drive.period:.12g} {2 * span:.12g})",
                f"Vinp inp 0 {common + OPERATING_DIFFERENCE:.12g}",
                f"Vinn inn 0 {common:.12g}",
                f"X{NAME} vdd 0 vref clk inp inn outp outn {NAME}",
                f".temp {drive.temp:g}",
                f".save {vectors}",
                ".control",
                "set nomodcheck",
                f"tran {STEP / 2:.12g} {span:.12g} 0 {STEP / 2:.12g}",
                f"meas tran m_decided find v(outp) at={SETTLED + drive.period * READ_AT:.12g}",
                f"wrdata {table} {vectors}",
                ".endc",
                ".end",
            ]
        ),
        workdir,
    )
    del found
    rows = np.loadtxt(workdir / table)
    (workdir / table).unlink(missing_ok=True)
    time = rows[:, 0]
    during = (time >= SETTLED) & (time <= SETTLED + drive.period)
    t = time[during] - SETTLED
    outp, outn = rows[during, 1], rows[during, 3]
    # The turnover measures this latch only if this latch answered. Inside
    # too short a strobe the maximum sits wherever the window cut the rise
    # off, or in the noise before anything has moved, and the time returned
    # is the window's rather than the circuit's.
    separation = abs(outp[-1] - outn[-1])
    if separation < RESOLVED * drive.supply:
        raise ValueError(
            f"a {drive.period * 1e9:g} ns strobe leaves the outputs {separation:.3f} V "
            f"apart at {drive.temp:g} C, not the {RESOLVED * drive.supply:.3f} V a "
            f"resolved latch drives them to: this sizing does not decide there"
        )
    loser = outn if outp[-1] > outn[-1] else outp
    t_int = float(t[int(np.argmax(loser))])
    if not 0.0 < t_int < INTEGRATION_READ * drive.period:
        raise ValueError(
            f"the losing output turns over at {t_int * 1e9:.2f} ns, at the edge of a "
            f"{drive.period * 1e9:g} ns strobe: the window and not the latch set it"
        )
    window = (t > 0) & (t <= t_int)
    mean = [
        float(np.trapezoid(np.abs(rows[during, column])[window], t[window]) / t_int)
        for column in (5, 7)
    ]
    return Integration(t_int=t_int, transconductance=mean[0], drain_current=mean[1])
