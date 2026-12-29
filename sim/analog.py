"""The analog block as a netlist, generated from the contract.

Contract: the subcircuit this emits declares exactly the terminals the
interface declares, by name, with the bus expanded one terminal per bit. It is
the behavioural stand-in for the analog block: the capacitor array is real
capacitance, the comparator is a decision on the top-plate voltage, and every
switch is ideal unless a sampling scheme puts transistors in -- so any
disagreement with the golden model is architecture, or exactly the device a
test chose to add. The netlist is generated rather than drawn because the array's
size is the resolution's, and a drawing would restate it.

Digital inputs are read against half the supply, the way a CMOS gate reads
them. Every control expression is referred to `vss`, so the block works
whatever potential the testbench puts there.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import plates
import sky130
import strongarm
from devices import Generic, Sky130
from interface import N_BITS, PORTS

NAME = "sar_analog"

#: An on switch has to settle the array well inside one protocol phase, and an
#: off one has to hold the floating top plate for a whole conversion. These
#: are far past both, so neither ever limits a result; finite switches are a
#: realism step of their own, measured against this.
IDEAL_RON = 1.0
IDEAL_ROFF = 1e12

#: How fast an ideal bottom-plate switch settles its own capacitance, in
#: seconds -- a hundredth of any edge a bench drives. Each branch's switch is
#: scaled to its branch, so this holds for every branch. It is a time rather
#: than a resistance because a resistance that is "small" for one unit is
#: vanishing for the largest branch: a bottom plate switched between two ideal
#: sources in far under a picosecond is an event the solver cannot always
#: resolve while transistors elsewhere are mid-transition.
IDEAL_UNIT_TAU = 1e-12

#: The comparator's hold capacitor. It is driven by an ideal difference
#: amplifier, so its size sets nothing but the solver's view of it.
HOLD_FARADS = 1e-15

#: Hysteresis on the ideal switches' control, so a control sitting exactly at
#: its threshold cannot chatter. Controls here are clean 0/1 levels.
SWITCH_VT = 0.5
SWITCH_VH = 0.2


@dataclass(frozen=True)
class Ideal:
    """A unit capacitor as a plain SPICE capacitor of `farads`."""

    farads: float


@dataclass(frozen=True)
class Mim:
    """A unit capacitor as the PDK's MiM device at the smallest drawable area.

    Square, so its perimeter is the smallest that area allows: perimeter is
    where the fringe term lives, and a unit that differs from its neighbours in
    shape differs in value.
    """

    area: float = sky130.CAP_MIN_AREA_MIM

    @property
    def side(self) -> float:
        return math.sqrt(self.area)


@dataclass(frozen=True)
class MosSwitches:
    """Transistor sizes, in micrometres, for the switches sampling uses.

    Minimum length: it is the shortest channel, so the least charge for a
    given resistance. The top switch passes Vcm and the input switches Vin;
    each input switch is its unit width times its branch's units, so every
    branch settles alike, as with the ideal ones.

    An input switch is a transmission gate: an NMOS and a PMOS side by side,
    driven by opposite lines. Vin spans the reference, and an NMOS alone
    conducts less the higher the voltage it passes -- near the top of the
    range it has barely more gate drive than its threshold, and a sample of a
    high input does not settle. The PMOS conducts best exactly there. Set
    `w_unit_p` to zero for an NMOS alone.
    """

    #: The top switch returns the whole array to Vcm, in series with the input
    #: and common-mode pins; sized so its on-resistance at the slowest corner
    #: stays under one pin's, and no wider -- its channel charge, released onto
    #: the top plate, grows with it.
    w_top: float = 8.0
    w_unit: float = 0.5
    w_unit_p: float = 1.0
    length: float = 0.15
    #: The switches that drive each bottom plate during conversion, per unit:
    #: an NMOS to ground and a PMOS to the reference, always both.
    w_dac_n: float = 0.5
    w_dac_p: float = 1.0
    #: Divide each branch's DAC switch unit count by this, flooring at one
    #: unit. 1 leaves the binary sizing alone and is what every committed
    #: measurement was taken at.
    #:
    #: The knob exists because the two flavours are nowhere near matched:
    #: measured per unit at the plate's final value, the NMOS is 2,330 ohm
    #: at tt against the PMOS's 25,161, and 2,455 against 173,689 at
    #: ss/-40 -- 4x to 70x. A switch sized for a settling budget the other
    #: flavour misses by seventy times is not sized for anything, and the
    #: widths are `MosSwitches` defaults with no derivation from a clock
    #: anywhere in the tree.
    #:
    #: Dividing the count rather than the width keeps each device a whole
    #: number of drawn units and lets the per-branch taper re-derive itself.
    #: The floor breaks the binary ratio at the light end -- branch 0 is one
    #: unit and stays one -- which is the safe direction, since a relatively
    #: wider switch settles faster.
    dac_divisor_n: int = 1
    dac_divisor_p: int = 1


@dataclass(frozen=True)
class GateSizes:
    """Logic gate sizes, in micrometres, for the phase generator. The PMOS is
    wider to match the NMOS's drive; each buffer stage is `fanout` times the
    last, the usual taper for driving a large load quickly."""

    w_n: float = 0.5
    w_p: float = 1.0
    length: float = 0.15
    fanout: int = 4


@dataclass(frozen=True)
class Gapped:
    """Transistor sampling switches, the two phases made from `sample` by ideal
    delays: the input switches open `gap` seconds after the top switch, or
    before it if `gap` is negative. The experiment, not the design: it sets the
    order by fiat to show what the order does."""

    gap: float
    devices: Generic | Sky130 = Generic()
    switches: MosSwitches = MosSwitches()


@dataclass(frozen=True)
class NonOverlap:
    """Transistor sampling switches, the phases made from `sample` by a
    transistor-level generator in which each phase can only change once the
    phase it must follow has finished changing. The design."""

    devices: Generic | Sky130 = Generic()
    switches: MosSwitches = MosSwitches()
    gates: GateSizes = GateSizes()
    #: Extra capacitance on the switches' gate lines, in farads: a long wire,
    #: or a slow corner, made explicit.
    top_line_load: float = 0.0
    bottom_line_load: float = 0.0
    bottom_n_line_load: float = 0.0


#: The phase generator's buffer depths. The input switches' gates are the
#: largest load in the block -- one unit's width for every unit of the array --
#: so their line gets the deeper taper. Even depths keep the polarity; the
#: PMOS line's buffer is one stage shorter, and starts one taper step larger,
#: to end inverted at the same size.
TOP_BUFFER_STAGES = 2
BOTTOM_BUFFER_STAGES = 4
CONVERT_BUFFER_STAGES = 2

#: The off-detector's inverter: a strong NMOS against a weak PMOS pulls its
#: switching point from mid-supply down toward the NMOS threshold -- no lower,
#: since the NMOS must be off for the output to rise. A line is read as off
#: only below that, which is below where the top switch (passing Vcm) has
#: stopped conducting. Reading at the usual mid-supply point instead lets the
#: next phase start while a slow line is still halfway down and its switch
#: still on. The PMOS is weakened by length rather than width: it is already
#: as narrow as the process draws.
SENSE_W_N = 2.0
SENSE_W_P = 0.42
SENSE_L_P = 1.0

#: The same for a PMOS switch's line, mirrored: a PMOS is off when its gate is
#: high, so its line reads as off only above a switching point pulled up
#: toward the supply less the PMOS threshold, by a strong PMOS against an NMOS
#: weakened by length.
SENSE_P_W_P = 4.0
SENSE_P_W_N = 0.42
SENSE_P_L_N = 1.0

#: An ideal delay's characteristic impedance, matched at its far end so the
#: delayed edge arrives once and clean.
DELAY_IMPEDANCE = 50.0


def _delayed(source: str, out: str, delay: float) -> list[str]:
    """`out` follows `source` after `delay` seconds, through an ideal line."""
    if delay <= 0:
        return [f"E{out} {out} vss {source} vss 1"]
    return [
        f"T{out} {source} vss {out}_t vss Z0={DELAY_IMPEDANCE} TD={delay:.9g}",
        f"R{out}_t {out}_t vss {DELAY_IMPEDANCE}",
        f"E{out} {out} vss {out}_t vss 1",
    ]


def _inverter(dev, name: str, a: str, y: str, g: GateSizes, scale: float = 1.0) -> list[str]:
    return [
        dev.pmos(f"{name}p", y, a, "vdd", "vdd", g.w_p * scale, g.length),
        dev.nmos(f"{name}n", y, a, "vss", "vss", g.w_n * scale, g.length),
    ]


def _nor(dev, name: str, inputs: list[str], y: str, g: GateSizes) -> list[str]:
    """PMOS in series from the supply, one per input, and NMOS in parallel to
    ground: the output is high only when every input is low. Each PMOS is as
    many times wider as there are in the stack, so the stack pulls up as hard
    as one inverter's PMOS."""
    stack = len(inputs)
    lines, above = [], "vdd"
    for k, a in enumerate(inputs):
        below = y if k == stack - 1 else f"{name}_m{k}"
        lines.append(dev.pmos(f"{name}p{k}", below, a, above, "vdd", stack * g.w_p, g.length))
        above = below
    return lines + [
        dev.nmos(f"{name}n{k}", y, a, "vss", "vss", g.w_n, g.length) for k, a in enumerate(inputs)
    ]


def _buffer(dev, name: str, a: str, y: str, stages: int, g: GateSizes, first: int = 0) -> list[str]:
    """A tapered chain of `stages` inverters, the first `first` taper steps up."""
    lines, node = [], a
    for i in range(stages):
        nxt = y if i == stages - 1 else f"{name}_s{i}"
        lines += _inverter(dev, f"{name}{i}", node, nxt, g, g.fanout ** (first + i))
        node = nxt
    return lines


def _nor_input_width(inputs: int, g: GateSizes) -> float:
    """What one input of an `inputs`-input NOR presents, micrometres of gate.

    One device of the series pull-up and one of the parallel pull-down, and
    the pull-up's devices are each as many times wider as there are inputs,
    which is what makes the stack pull up as hard as a single inverter.
    """
    return inputs * g.w_p + g.w_n


def _taper_exponent(load: float, g: GateSizes) -> int:
    """Which taper step ends a chain that charges `load` micrometres of gate.

    A stage at step `e` is `fanout**e` unit gates wide, and what a stage
    charges within one taper step of itself is `fanout` times its own input.
    So the last step is the smallest `e` with `fanout**(e+1)` unit gates at
    least the load, which is the logarithm rounded up, and never below the
    unit stage however light the load.
    """
    unit = g.w_n + g.w_p
    return max(math.ceil(math.log(load / (g.fanout * unit), g.fanout)), 0)


def _taper_stages(load: float, g: GateSizes, odd: bool) -> int:
    """How many stages `_taper` puts between its ends. Separate from the chain
    itself because a caller has to name the node the chain starts on, and at
    zero stages that node is the chain's far end."""
    end = _taper_exponent(load, g)
    return end if end % 2 == int(odd) else end + 1


def _taper(dev, name: str, a: str, y: str, load: float, g: GateSizes, odd: bool) -> list[str]:
    """A chain from `a` to `y` sized for `load` micrometres of gate, ending at
    the polarity `odd` asks for.

    The depth is the load's taper step, and the parity is forced: an NMOS
    switch's line has to end high where the logic driving it is high, a PMOS
    switch's has to end low, and an inverter chain's polarity is its length.
    Where the depth the load asks for is the wrong parity the chain takes one
    extra stage **at the front**, where a stage is a unit inverter, rather
    than at the back, where it would be the widest device in the block. Which
    is the trick the phase generator's own complement line uses, mirrored:
    there the chain is shortened by one and started a step larger to end
    inverted at the same width.

    Zero stages is a real answer and means the logic drives the switch
    itself, which is what every low branch of the array wants.
    """
    end = _taper_exponent(load, g)
    stages = _taper_stages(load, g, odd)
    # The chain has to *end* at `end`, and `_buffer`'s steps run from `first`
    # upward: so a chain as long as `end` starts one step up and a chain one
    # longer starts at the unit stage. Both end on the same width, which is
    # what makes the extra stage cost a unit inverter instead of the widest
    # device in the block.
    return _buffer(dev, name, a, y, stages, g, first=end + 1 - stages)


def _still_on(dev, name: str, line: str, out: str, g: GateSizes) -> list[str]:
    """`out` is high until `line` has fallen to where its switch is off.

    A skewed inverter reads the line against its low switching point, and a
    plain one restores the polarity.
    """
    return [
        dev.pmos(f"{name}sp", f"{name}_lo", line, "vdd", "vdd", SENSE_W_P, SENSE_L_P),
        dev.nmos(f"{name}sn", f"{name}_lo", line, "vss", "vss", SENSE_W_N, g.length),
        *_inverter(dev, f"{name}r", f"{name}_lo", out, g),
    ]


def _still_on_p(dev, name: str, line: str, out: str, g: GateSizes) -> list[str]:
    """`out` is high until `line` has risen to where its PMOS switch is off.

    A skewed inverter reads the line against its high switching point; its
    output is already high while the switch is on, and two plain inverters
    sharpen it without changing that.
    """
    return [
        dev.pmos(f"{name}sp", f"{name}_hi", line, "vdd", "vdd", SENSE_P_W_P, g.length),
        dev.nmos(f"{name}sn", f"{name}_hi", line, "vss", "vss", SENSE_P_W_N, SENSE_P_L_N),
        *_buffer(dev, f"{name}r", f"{name}_hi", out, 2, g),
    ]


def generator_terminals() -> list[str]:
    """The phase generator's boundary, in the order its symbol declares it.

    Supplies first, then the one wire it times everything from and the
    forced-input enable that holds the input switches off, then the phases it
    makes, each named after the switches it drives. Frozen in this order for the
    reason every other boundary here is: a symbol's port order is the order
    of its pin records and a SPICE instance wires by position, so a symbol
    whose pins were ordered by where they looked best would hand the input
    switches the conversion phase and draw correctly doing it.

    The outputs are in the order the phases happen, which is also the order
    each one waits on the last: the top switch lets go, then the input
    switches, then the conversion switches take hold.
    """
    return ["vdd", "vss", "sample", "force_en", "phi_top", "phi_bot", "phi_bot_n", "phi_conv"]


def generator_devices(scheme: NonOverlap | None = None) -> list[str]:
    """The generator itself, as the benches build it.

    Here under a name rather than only inside `subckt` because the
    generator's schematic sheet is held to these very lines, netlisted back
    and compared element by element -- so what the drawing is compared
    against has to be what is simulated and not a second statement of it.
    """
    return _generator(NonOverlap() if scheme is None else scheme)


def top_switch_terminals() -> list[str]:
    """The top switch's boundary, in the order its symbol declares it.

    The device's own terminal order -- drain, gate, source, bulk -- because
    this block *is* one device and any other order would be a second opinion
    about it. Frozen for the reason every boundary here is frozen: a SPICE
    instance wires by position, so a symbol whose pins were ordered by where
    they looked best would tie the plate to the phase and draw correctly
    doing it.

    `top` and `vcm` are the two it connects and are not interchangeable even
    though a MOS switch conducts both ways: the plate is the floating node
    and `vcm` is driven, which is what decides where the channel charge goes
    when it opens (DD-11) and which side the layout must shield (DD-13).
    """
    return ["top", "phi_top", "vcm", "vss"]


def top_switch_devices(scheme: Gapped | NonOverlap | None = None) -> list[str]:
    """The top switch itself, as the benches build it.

    Here under a name rather than only inside `subckt` for the same reason
    `generator_devices` is: its sheet is netlisted back and compared against
    these very lines, so what the drawing is held to has to be what is
    simulated rather than a second statement of it.
    """
    sampling = NonOverlap() if scheme is None else scheme
    sw = sampling.switches
    return [sampling.devices.nmos("top", "top", "phi_top", "vcm", "vss", sw.w_top, sw.length)]


def input_switch_terminals(n_bits: int = N_BITS) -> list[str]:
    """The input switches' boundary, in the order its symbol declares it.

    The terminals every branch shares first, then one bottom plate per
    branch, LSB first with the dummy last -- the array's own order, because
    this block is that array's row of switches and the two sheets are read
    side by side. `vs` leads for the reason `top` leads the array: it is the
    one terminal here that is not a branch. Frozen in this order for the
    reason every boundary here is frozen -- a SPICE instance wires by
    position, so a symbol whose pins were ordered by where they looked best
    would hand a branch its neighbour's switch and draw correctly doing it.

    The two phases keep the order the generator makes them in
    (`generator_terminals`), and the part that depends on the resolution is
    last, so narrowing the resolution for a quick test renumbers nothing
    ahead of it -- which is what `plates.terminals` records about appending
    rather than inserting.

    `vs` and a bottom plate are not interchangeable even though a
    transmission gate conducts both ways: `vs` is driven, through the pin and
    the forced-input mux, and the plate is the node that keeps the branch's
    charge once the gate lets go. Which of the two the channel charge lands
    on is the whole of DD-11.
    """
    return ["vs", "phi_bot", "phi_bot_n", "vdd", "vss"] + [
        plates.branch_label(k, n_bits) for k in range(n_bits + 1)
    ]


def _input_switch(
    sampling: Gapped | NonOverlap, tag: str, bottom: str, units: int, source: str = "vs"
) -> list[str]:
    """One branch's input switch: a transmission gate, or an NMOS alone.

    Each device is `units` copies of one unit-width device rather than one
    device `units` times as wide, which is what the trailing multiplier says.
    That is not a detail of the netlister: `units` parallel copies of one
    geometry have exactly `R_unit / units` of on-resistance, so a branch's
    time constant is `R_unit * C_unit` whatever the branch weighs -- an
    identity, where a widened device would only approximate it, and the
    reason the top switch's measured R*W droop does not reach these.
    """
    sw = sampling.switches
    lines = [
        sampling.devices.nmos(
            f"in{tag}", bottom, "phi_bot", source, "vss", sw.w_unit, sw.length, units
        )
    ]
    if sw.w_unit_p:
        lines.append(
            sampling.devices.pmos(
                f"inp{tag}", bottom, "phi_bot_n", source, "vdd", sw.w_unit_p, sw.length, units
            )
        )
    return lines


def input_switch_devices(
    n_bits: int = N_BITS, scheme: Gapped | NonOverlap | None = None
) -> list[str]:
    """The input switches themselves, as the benches build them.

    Here under a name rather than only inside `subckt` for the reason
    `array_capacitors` and `top_switch_devices` are: this block's sheet is
    netlisted back and compared against these very lines, so what the drawing
    is held to has to be what is simulated rather than a second statement of
    the same circuit.

    One transmission gate per branch and not one per unit, the way the array
    is one element per branch: what a schematic carries here is the ratio and
    the pair, and which 1024 devices build the row is the layout's business.
    """
    sampling = NonOverlap() if scheme is None else scheme
    lines: list[str] = []
    for tag, units in zip(branch_tags(n_bits), branch_multipliers(n_bits), strict=True):
        lines += _input_switch(sampling, tag, f"{plates.BRANCH_PREFIX}{tag}", units)
    return lines


def _generator(scheme: NonOverlap) -> list[str]:
    """Three phases from `sample`, each able to change only after the one it
    must follow has finished, because it takes that one's own line as input.

    phi_top follows `sample` through a buffer. phi_bot is high while `sample`
    or phi_top is high and phi_conv is low: it cannot fall before the top
    switch's line has fallen, nor rise before phi_conv's has. phi_bot_n, the
    input switches' PMOS line, is its complement from the same source. phi_conv
    is high while `sample` is low and both input lines are off: it cannot rise
    before the input switches have let go on both sides. phi_bot and phi_conv,
    each gated by the other, are the cross-coupled pair.

    `force_en` holds both input lines off, at `bot_pre` and so ahead of their
    buffers: in forced-input mode the array samples a rail through the DAC
    switches and the pin must stay disconnected. With the input lines never
    moving, waiting on them orders nothing, so phi_conv also waits on the top
    line directly. In normal mode that input is redundant.

    Every "has fallen" is read by an off-detector on the line the switches'
    gates hang on, so a phase waits for the line itself -- its wire, its load,
    its corner -- to reach the level where its switch is off, not for a
    delay someone sized to be long enough.
    """
    dev, g = scheme.devices, scheme.gates
    loads = [
        (line, c)
        for line, c in (
            ("phi_top", scheme.top_line_load),
            ("phi_bot", scheme.bottom_line_load),
            ("phi_bot_n", scheme.bottom_n_line_load),
        )
        if c
    ]
    complement = (
        []
        if not scheme.switches.w_unit_p
        else [
            *_buffer(dev, "bbotn", "bot_pre", "phi_bot_n", BOTTOM_BUFFER_STAGES - 1, g, first=1),
            *_still_on_p(dev, "sbotn", "phi_bot_n", "botn_on", g),
        ]
    )
    lines_off = ["bot_on", "botn_on"] if scheme.switches.w_unit_p else ["bot_on"]
    conversion = _nor(dev, "nor_cnv", ["sample", *lines_off, "top_on"], "cnv_pre", g)
    return [
        *_buffer(dev, "btop", "sample", "phi_top", TOP_BUFFER_STAGES, g),
        *[f"C{line}_line {line} vss {c:.6e}" for line, c in loads],
        *_still_on(dev, "stop", "phi_top", "top_on", g),
        *_still_on(dev, "sbot", "phi_bot", "bot_on", g),
        *_still_on(dev, "scnv", "phi_conv", "cnv_on", g),
        *_nor(dev, "nor_held", ["sample", "top_on"], "held_n", g),
        *_nor(dev, "nor_bot", ["held_n", "cnv_on", "force_en"], "bot_pre", g),
        *_buffer(dev, "bbot", "bot_pre", "phi_bot", BOTTOM_BUFFER_STAGES, g),
        *complement,
        *conversion,
        *_buffer(dev, "bcnv", "cnv_pre", "phi_conv", CONVERT_BUFFER_STAGES, g),
    ]


def conversion_fan_in(n_bits: int = N_BITS, scheme: NonOverlap | None = None) -> float:
    """What the inverted conversion line charges, micrometres of gate.

    Two NOR inputs for each weighted branch -- one driver per switch -- and
    the first stage of the dummy's chain, which has no bit and so no NOR.
    Arithmetic on the gate sizes rather than a constant, because it is what
    that line's taper is read from, and a constant would stop agreeing with
    the sizes the moment either of them moved.
    """
    g = (NonOverlap() if scheme is None else scheme).gates
    return n_bits * 2 * _nor_input_width(2, g) + (g.w_n + g.w_p)


def bus_bit_load(scheme: NonOverlap | None = None) -> float:
    """What one bit of `dac_b` charges inside the analog block, micrometres of
    gate: the forced-input gates' own inverter, the same for every bit."""
    g = (NonOverlap() if scheme is None else scheme).gates
    return g.w_n + g.w_p


def dac_bit_load(scheme: NonOverlap | None = None) -> float:
    """What one bit charges at the DAC switches' own input, micrometres of
    gate -- the same for every bit.

    One input of the NOR that makes the switch to ground, and the inverter
    that makes the complement the other NOR reads. The 512-to-1 taper is
    behind both of them, on this side of the boundary, which is the whole
    point of the arrangement: what the digital half drives is a fixed small
    load per bit whatever the branch weighs, so its timing closes against one
    number rather than ten.
    """
    g = (NonOverlap() if scheme is None else scheme).gates
    return _nor_input_width(2, g) + (g.w_n + g.w_p)


def _dac_switches(scheme: NonOverlap, tag: str, bottom: str, bit: str | None, units: int):
    """A branch's bottom plate driven to the reference or to ground by
    transistors, and the logic and taper that drive their gates.

    An NMOS to ground and a PMOS to the reference, each its unit width times
    the branch's units -- so across ten bits the gate a driver has to charge
    spans 512 to 1, and each branch's chain is as deep as its own load asks
    rather than as deep as the widest branch needs.

    Static CMOS off two lines, the inverted conversion line and the branch's
    bit. The switch to ground wants the conversion up and the bit down, which
    is `NOR(cnv_n, bit)` and already the polarity its gate wants, so its taper
    is even and at the light branches is empty -- the NOR is the driver. The
    switch to the reference wants both up, which is the same NOR against the
    bit's complement, and its gate wants the opposite polarity, so that taper
    is odd. The dummy has only the switch to ground and no bit, so it follows
    the line alone, one inversion away.

    What this replaces is a pair of B-sources that computed each gate as a
    product of the two lines: a gate driven by arithmetic, with no width, no
    delay, and no load on the bus feeding it. Everything about the boundary
    was therefore unmeasured -- the 512-to-1 spread across `dac_b`, and the
    load the digital half's timing is closed against.
    """
    sw, dev, g = scheme.switches, scheme.devices, scheme.gates
    gate_n, gate_p = f"gate_n{tag}", f"gate_p{tag}"
    units_n = max(1, units // sw.dac_divisor_n)
    units_p = max(1, units // sw.dac_divisor_p)
    n_load = sw.w_dac_n * units_n

    if bit is None:
        lines = _taper(dev, f"tn{tag}", "cnv_n", gate_n, n_load, g, odd=True)
    else:
        pre_n = gate_n if _taper_stages(n_load, g, odd=False) == 0 else f"gn_pre{tag}"
        lines = [
            *_nor(dev, f"gn{tag}", ["cnv_n", bit], pre_n, g),
            *_taper(dev, f"tn{tag}", pre_n, gate_n, n_load, g, odd=False),
        ]
    lines.append(dev.nmos(f"dn{tag}", bottom, gate_n, "vss", "vss", sw.w_dac_n, sw.length, units_n))
    if bit is None:
        return lines

    bit_n = f"bit_n{tag}"
    return lines + [
        *_inverter(dev, f"bn{tag}", bit, bit_n, g),
        *_nor(dev, f"gp{tag}", ["cnv_n", bit_n], f"gp_pre{tag}", g),
        *_taper(dev, f"tp{tag}", f"gp_pre{tag}", gate_p, sw.w_dac_p * units_p, g, odd=True),
        dev.pmos(f"dp{tag}", bottom, gate_p, "vref", "vdd", sw.w_dac_p, sw.length, units_p),
    ]


def dac_switch_terminals(n_bits: int = N_BITS) -> list[str]:
    """The DAC switches' boundary, in the order its symbol declares it.

    The reference first, for the reason `vs` leads the input switches and
    `top` leads the array: it is the one terminal here that is neither a
    branch nor a rail. Then the one phase the block is given, then the
    supplies, then the two resolution-wide groups -- the bus the digital half
    drives, MSB-last the way `branch_multipliers` counts, and one bottom
    plate per branch with the dummy at the end.

    Frozen in this order for the reason every boundary here is frozen: a
    symbol's port order is the order of its pin records and a SPICE instance
    wires by position, so a symbol whose pins were ordered by where they
    looked best would hand a branch its neighbour's bit and draw correctly
    doing it. On this block that mistake is invisible in a way it is not
    elsewhere -- every branch has the same shape, so a sheet with two bits
    transposed converts, and converts wrong.

    The bus is given LSB first rather than the MSB-first order
    `interface.PORTS` expands it in, because here each bit is paired with the
    branch it drives and the branches are counted LSB first; the tile's sheet
    is where the two orders meet, and it meets them by name.

    `vss` is a rail and a switch terminal at once: the NMOS of every branch
    returns to it. That is why the block cannot be read as a row of
    two-terminal switches -- one side of half of them *is* the supply the
    drivers run on, which the layout pays for in ties rather than in routing.

    The resolution-wide groups come last so that narrowing the resolution for
    a quick test renumbers nothing ahead of them, and so that the ports the
    conversion off-detectors will want (the heaviest branch's two real gate
    lines, the open finding on DD-11's guarantee) append rather than insert.
    """
    return (
        ["vref", "phi_conv", "vdd", "vss"]
        + [f"dac_b[{k}]" for k in range(n_bits)]
        + [plates.branch_label(k, n_bits) for k in range(n_bits + 1)]
    )


def dac_switch_devices(n_bits: int = N_BITS, scheme: NonOverlap | None = None) -> list[str]:
    """The DAC switches, their drivers and the line that feeds them, as the
    benches build them.

    Here under a name rather than only inside `subckt` for the reason
    `input_switch_devices` and `top_switch_devices` are: this block's sheet is
    netlisted back and compared against these very lines, so what the drawing
    is held to is what is simulated rather than a second statement of it.

    **The inverted conversion line is inside this block and not a port of
    it.** It belongs to no other: one copy serves the whole array, it is
    tapered for the array's own fan-in (`conversion_fan_in`), and every one
    of its readers is a driver here. Drawn as an input the sheet would carry a
    line arriving from nowhere, and the generator -- which makes `phi_conv`
    and not its complement -- would appear to drive a node it has never
    heard of. So the port is `phi_conv` and the inversion is the block's
    first six devices.

    `NonOverlap` only, where `input_switch_devices` takes either scheme:
    `Gapped` keeps ideal bottom-plate switches, which are a `.model` and a
    control voltage rather than devices, so there is nothing for a sheet to
    be held to. That is not a gap in the drawing -- Gapped's results are
    verified and its switches are deliberately not what gets built.
    """
    sampling = NonOverlap() if scheme is None else scheme
    lines = _taper(
        sampling.devices,
        "bcnvn",
        "phi_conv",
        "cnv_n",
        conversion_fan_in(n_bits, sampling),
        sampling.gates,
        odd=True,
    )
    tags, units = branch_tags(n_bits), branch_multipliers(n_bits)
    for k, (tag, count) in enumerate(zip(tags, units, strict=True)):
        bit = None if k == n_bits else f"dac_b[{k}]"
        lines += _dac_switches(sampling, tag, plates.branch_label(k, n_bits), bit, count)
    return lines


def _bus(name: str, n_bits: int) -> list[str]:
    return [f"{name}[{k}]" for k in range(n_bits)]


def force_glue_terminals(n_bits: int = N_BITS) -> list[str]:
    """The forced-input glue's boundary: the controls, the generator's
    conversion line and the digital bus in, the line and bus the DAC switches
    are given out."""
    return (
        ["force_en", "force_hi", "phi_conv", "vdd", "vss"]
        + _bus("dac_b", n_bits)
        + ["phi_dac"]
        + _bus("bit_dac", n_bits)
    )


def force_glue_devices(n_bits: int = N_BITS, scheme: NonOverlap | None = None) -> list[str]:
    """Forced-input mode in gates, in front of the DAC switches:

        phi_dac    = phi_conv OR force_en
        bit_dac[k] = (force_en AND NOT phi_conv) ? force_hi : dac_b[k]

    So the array samples a rail through the switches that already exist, and
    nothing is added in series with `vin`. The dummy has no switch to the
    reference, so `force_hi` samples VREF less one LSB.

    With `force_en` low the select is low whatever `phi_conv` does, so the bus
    cannot be disturbed as the conversion line moves. The `sel_hi` term is
    made from `sel` and therefore lags it: as conversion starts, `dac_b` has
    taken over before `force_hi` lets go, and a bit that is high in both does
    not dip.
    """
    sampling = NonOverlap() if scheme is None else scheme
    dev, g = sampling.devices, sampling.gates
    shared = n_bits * _nor_input_width(2, g)

    def fanned(name: str, a: list[str], y: str) -> list[str]:
        """A NOR whose output every bit reads, buffered for that load."""
        pre = y if _taper_stages(shared, g, odd=False) == 0 else f"{y}_pre"
        return [*_nor(dev, name, a, pre, g), *_taper(dev, f"{name}t", pre, y, shared, g, False)]

    lines = [
        *_nor(dev, "for_or", ["phi_conv", "force_en"], "phi_dac_n", g),
        *_inverter(dev, "for_ori", "phi_dac_n", "phi_dac", g),
        *_inverter(dev, "for_en", "force_en", "force_en_n", g),
        *fanned("for_sel", ["force_en_n", "phi_conv"], "sel"),
        *_inverter(dev, "for_seli", "sel", "sel_n", g),
        *_inverter(dev, "for_hi", "force_hi", "force_hi_n", g),
        *fanned("for_selhi", ["sel_n", "force_hi_n"], "sel_hi"),
    ]
    for k in range(n_bits):
        lines += [
            *_inverter(dev, f"for_b{k}", f"dac_b[{k}]", f"for_bn{k}", g),
            *_nor(dev, f"for_a{k}", ["sel", f"for_bn{k}"], f"for_a{k}", g),
            *_nor(dev, f"for_o{k}", [f"for_a{k}", "sel_hi"], f"for_y{k}", g),
            *_inverter(dev, f"for_q{k}", f"for_y{k}", f"bit_dac[{k}]", g),
        ]
    return lines


def input_switch_nets(n_bits: int = N_BITS) -> dict[str, str]:
    """The tile net on each terminal of the input switches: what they sample is
    the pin itself, there being nothing in series with it."""
    return {t: "vin" if t == "vs" else t for t in input_switch_terminals(n_bits)}


def dac_switch_nets(n_bits: int = N_BITS) -> dict[str, str]:
    """The tile net on each terminal of the DAC switches: the conversion line
    and the bus reach them through the forced-input glue."""
    glued = {"phi_conv": "phi_dac"}
    glued.update(zip(_bus("dac_b", n_bits), _bus("bit_dac", n_bits), strict=True))
    return {t: glued.get(t, t) for t in dac_switch_terminals(n_bits)}


#: Ideal capacitors of a round size: with ideal switches only the ratios reach
#: a result, so the farads are arbitrary until a realism step makes them count.
DEFAULT_UNIT = Ideal(1e-15)

#: The on-resistance of an ideal bottom-plate switch sized for one unit. A
#: larger unit settles proportionally slower, and still far inside an edge.
IDEAL_RON_UNIT = IDEAL_UNIT_TAU / DEFAULT_UNIT.farads


def mim_sized(corner: str = "typical") -> Ideal:
    """An ideal unit the size of sky130's smallest MiM, fringe included, at
    one capacitance corner.

    Where transistors touch the array its size counts -- a switch's charge and
    resistance act against the array's capacitance -- and a unit too light for
    its switches exaggerates every effect. Which is why the corner is an
    argument and not a constant: the capacitance corner moves the array by a
    fifth either way (7.52 to 11.24 fF against 9.25 at the smallest unit the
    process draws), and the sampling loop is resistance times exactly this.

    Ideal rather than the PDK's device because a thousand of its subcircuits
    is not a deck that finishes, and faithful because the value is `tech`
    evaluating the PDK's own expression -- held to the device the simulator
    builds, at each corner, by `test_mim`.
    """
    return Ideal(sky130.mim_unit(corner))


#: The array at the capacitance the process is centred on.
MIM_SIZED = mim_sized()


#: The comparator instance, by the name the netlist and the sheet both give
#: it. The leading X is part of the name and not a prefix something adds: a
#: SPICE subcircuit call is spelled that way, and the editor writes an
#: instance's name verbatim -- its own default is `x1` for the same reason. An
#: instance called `cmp` netlists to a line no simulator will read.
COMPARATOR = "Xcmp"

#: Which of the block's nets each of the comparator's terminals carries.
#:
#: Vcm on the terminal the latch calls its greater input: the controller is
#: given a high `cmp_out` when the top plate sat *below* Vcm, and the latch
#: raises the output on the side whose input won. The two conventions meet
#: here, once, where both are known, rather than in the digital half or inside
#: the latch.
#:
#: A table rather than a line of a netlist because the schematic has to carry
#: the same wiring, and a drawing is the one reader that cannot be diffed
#: against a string. The instance line is built from this and
#: `strongarm.TERMINALS`, so the order cannot drift from the subcircuit's, and
#: the sheet is netlisted back and compared against it.
COMPARATOR_NETS = {
    "vdd": "vdd",
    "vss": "vss",
    "vref": "vref",
    "clk": "cmp_clk",
    "inp": "vcm",
    "inn": "top",
    "outp": "cmp_out",
    "outn": "cmp_out_n",
}

#: The capacitor array as a block: the name of its own subcircuit, and the
#: name the tile's sheet gives the one instance of it.
#:
#: A block and not eleven capacitors on the tile's sheet, because above the
#: device level that sheet is a block diagram -- the switches and the phase
#: generator arrive as blocks for the same reason. There is no table of which
#: net each terminal carries, unlike the comparator's above: the array's
#: terminals are named after the nets they carry, every one of them, because
#: those nets exist for the array and nothing else connects them. The sheet's
#: instance is held to `array_terminals()` directly, which is the stronger
#: check of the two -- a table can be written to agree with a mistake.
ARRAY_NAME = plates.BLOCK
ARRAY = "Xarray"

#: The phase generator as a block, the same way: its own subcircuit's name,
#: and the name the tile's sheet gives its one instance.
GENERATOR_NAME = "phase_gen"

#: The top switch, which is one transistor and still its own block: it is
#: the device DD-11 orders every other phase around and the one DD-13's top
#: plate hangs on, so it is drawn, laid out and extracted on its own.
TOP_SWITCH_NAME = "top_switch"
GENERATOR = "Xphases"

#: The top switch, as the tile's sheet names its instance.
TOP_SWITCH = "Xtopsw"

#: The input switches, which are one block for the reason the array is one:
#: eleven of the same thing in a binary row, whose ratio is the circuit. Each
#: is a transmission gate, because an NMOS alone cannot pass the top of the
#: input range -- measured at the slow cold corner, where it reads over a
#: thousand times the pair's resistance (`sim/tests/test_probe.py`).
INPUT_SWITCHES_NAME = "input_switches"

#: The input switches, as the tile's sheet names their instance. The leading
#: X is part of the name and not a prefix something adds: a SPICE subcircuit
#: call is spelled that way, and the editor writes an instance's name
#: verbatim, so a block named `insw` netlists to a line no simulator reads.
INPUT_SWITCHES = "Xinsw"

#: The DAC switches and their drivers, which are one block because the ratio
#: is the circuit here too -- but a different circuit from the input switches'
#: row, because each branch's switches are driven rather than passed through.
#: What that costs is a taper per branch as deep as that branch's own load
#: (DD-18), so the block is eleven branches of the same shape at eleven
#: different depths, and the 512-to-1 spread across `dac_b` lives entirely
#: inside it.
DAC_SWITCHES_NAME = "dac_switches"

#: The DAC switches, as the tile's sheet names their instance. The leading X
#: for the reason `INPUT_SWITCHES` carries it: a SPICE subcircuit call is
#: spelled that way and the editor writes an instance's name verbatim.
DAC_SWITCHES = "Xdacsw"

#: The forced-input glue, which is one block because it is one idea: DFT mode
#: 4 reaches the array through the switches that already exist, so nothing is
#: added in series with `vin`. It sits between the digital bus and the DAC
#: switches and gates both the bus and the conversion line
#: (`force_glue_devices`), which is why the tile's sheet shows the bus
#: arriving as `dac_b` and leaving as `bit_dac`.
FORCE_GLUE_NAME = "glue"

#: The glue, as the tile's sheet names its instance. The leading X for the
#: reason the two switch blocks carry it.
FORCE_GLUE = "Xglue"


def terminals(n_bits: int = N_BITS) -> list[str]:
    """Every terminal, in declaration order, the bus expanded MSB first.

    The bus is as wide as the resolution, so at a resolution other than the
    target's -- a small array a test can convert quickly -- it narrows with it.
    """
    names = []
    for port in PORTS:
        if port.width == 1:
            names.append(port.name)
        else:
            names.extend(f"{port.name}[{k}]" for k in reversed(range(n_bits)))
    return names


def branch_multipliers(n_bits: int = N_BITS) -> list[int]:
    """Units per branch, LSB branch first, then the dummy."""
    return [2**k for k in range(n_bits)] + [1]


def branch_tags(n_bits: int = N_BITS) -> list[str]:
    """What each branch is called, in the same order, the dummy last.

    The branch's index for the weighted ones, because that index is the bit
    that drives it, and a letter for the dummy, which no bit drives.
    """
    return plates.branch_tags(n_bits)


def array_terminals(n_bits: int = N_BITS) -> list[str]:
    """The array block's own boundary: the top plate, then every bottom.

    Frozen in this order for the reason the block's own terminals are
    (`interface.PORTS`): a symbol's port order is the order of its pin
    records, and a SPICE instance wires by position, so an array symbol whose
    records were laid out by where the pins looked best would wire a branch
    to its neighbour's switch and draw correctly while doing it.

    The top plate first because it is the one terminal the array has that is
    not a branch, and then the bottoms by weight, LSB first, which is the
    order `branch_multipliers` counts them in and the order the bits are
    numbered in.
    """
    return plates.terminals(n_bits)


def _capacitor(name: str, top: str, bottom: str, units: int, unit) -> str:
    if isinstance(unit, Ideal):
        return f"C{name} {top} {bottom} {unit.farads * units:.6e}"
    # `mult` as well as `m`, and the two kept equal, for the reason the
    # transistors carry both (`devices.Sky130._instance`): `m` is SPICE's
    # own multiplier and makes the copies, while the PDK's wrapper divides
    # its mismatch term by sqrt(w*l*mult) and so needs telling how many
    # units the branch is. With `m` alone a branch of 1024 units reports one
    # unit's matching -- measured, 0.22 % against the 0.05 % that 16 drawn
    # units give -- because the whole branch is then one draw of a unit's
    # spread. Nothing committed reads it today, since `mc_mm_switch` is off
    # by default and the array's matching study is done in `model/`, which is
    # exactly what makes it worth stating here rather than discovering it in
    # the first circuit-level Monte Carlo of the array.
    return (
        f"X{name} {top} {bottom} {sky130.MIM} "
        f"w={unit.side:.6g} l={unit.side:.6g} mult={units} m={units}"
    )


def array_capacitors(n_bits: int = N_BITS, unit: Ideal | Mim | None = None) -> list[str]:
    """The array itself, one element per branch, in `branch_tags` order.

    Here rather than inside `subckt` because the array's schematic sheet is
    held to these very lines: the sheet is netlisted back and compared
    element by element, so what it is compared against had better be what
    every bench simulates rather than a second statement of the same thing.

    One element per branch and not one per unit. A branch of 2^k units is 2^k
    identical capacitors in parallel, which is what `m` says, and that is
    also what a schematic says -- the drawing carries the ratio, and which
    1024 pieces build the largest branch is the layout's business. The
    matching that depends on there being 1024 of them is carried by `mult`.
    """
    unit = DEFAULT_UNIT if unit is None else unit
    branches = [
        _capacitor(f"u{tag}", "top", f"b{tag}", units, unit)
        for tag, units in zip(branch_tags(n_bits), branch_multipliers(n_bits), strict=True)
    ]
    return branches + [dummy_tie_capacitor(unit)]


#: What the dummies' element is called. Not `u<tag>` like the branches,
#: because it is not one: a reader scanning the row for weights must not find
#: it among them, and `check` keys on the difference.
DUMMY_TIE_ELEMENT = "udum"


def dummy_tie_capacitor(unit: Ideal | Mim | None = None) -> str:
    """The edge and filler dummies, as one element with both plates tied.

    Last in the list, so every branch keeps its index.

    Why it is in the netlist at all, when it conducts nothing: the sheet this
    netlist is compared against is the sheet LVS is handed, and LVS counts
    devices. The layout draws 149 complete MiM capacitors whose plates are
    shorted to each other and brought to `vss`, so a schematic that does not
    say so differs from the layout by 149 devices -- which is exactly the
    mismatch that opened this work.

    Both plates on one net, which is the layout and is also what makes it
    inert: with `c0 == c1` there is never a voltage across it, so it stores no
    charge and contributes exactly zero differential capacitance. The benches
    therefore simulate the same array they did before this element existed,
    and `test_the_tie_changes_no_decision` holds that rather than assuming it.
    """
    unit = DEFAULT_UNIT if unit is None else unit
    tie = plates.DUMMY_TIE
    return _capacitor(DUMMY_TIE_ELEMENT, tie, tie, plates.TIED_DUMMY_UNITS, unit)


def subckt(
    n_bits: int = N_BITS,
    unit: Ideal | Mim | None = None,
    c_par: float = 0.0,
    ron_unit: float = IDEAL_RON_UNIT,
    ron_top: float = IDEAL_RON,
    sampling: Gapped | NonOverlap | None = None,
    precharge_high: bool = True,
    latch: strongarm.Sizes | None = None,
) -> str:
    """The analog block, as one `.subckt`.

    `unit` is `Ideal(farads)` or `Mim()`. `c_par` adds that many farads from
    the top plate to `vss`, the parasitic the golden model's top-plate voltage
    accounts for.

    `ron_unit` is the on-resistance of a bottom-plate switch sized for one
    unit. Branch k's switches are 2^k units wide, so 2^k times less resistive:
    every branch then settles with the same time constant, the way a real
    array is sized, and no branch lags the rest. The dummy's are one unit.
    `ron_top` is the top-plate sampling switch, which charges the whole array.

    `sampling` replaces the ideal top and input switches with transistors and
    says how their two phases are made: by ideal delays (`Gapped`), or by the
    phase generator (`NonOverlap`). Left as None, every switch is ideal and
    opens on `sample` alone.

    `latch` replaces the behavioural comparator with the transistor one at
    that sizing, which is the only arrangement where the comparator's own
    input devices meet the floating top plate: an ideal source on a
    comparator input absorbs whatever the latch kicks back into it, and a
    comparator written as a function has nothing to kick with. It needs
    `sampling`, because the latch is drawn from the same devices the switches
    are. `precharge_high` then describes nothing, since the circuit rests
    where its own input pair puts it.

    `precharge_high` is which rail both outputs rest on between strobes. A
    latch whose input pair is one flavour rests them at one rail and the other
    flavour rests them at the other, so it is a consequence of a transistor
    choice rather than a free one, and the controller is held to deciding
    nothing by it.
    """
    if latch is not None and sampling is None:
        raise ValueError("a transistor latch needs the devices `sampling` carries")
    unit = DEFAULT_UNIT if unit is None else unit
    ports = terminals(n_bits)
    half = "0.5*v(vdd,vss)"
    high = lambda node: f"u(v({node},vss)-{half})"  # noqa: E731
    low = lambda node: f"u({half}-v({node},vss))"  # noqa: E731
    # The generator's lines are driven by transistors and cross a threshold
    # gradually. A step taken on one at one exact voltage turns every switch it
    # controls at one instant -- a discontinuity the solver cannot step past
    # when the jump it causes couples back to the line through the switches'
    # gates. Switches on such a line read it as a fraction of the supply, and
    # switch on their own hysteresis.
    level = lambda node: f"v({node},vss)/v(vdd,vss)"  # noqa: E731

    lines = [
        f"* {NAME}: ideal switches, behavioural comparator",
        f".subckt {NAME} {' '.join(ports)}",
        f".model sw_ideal sw vt={SWITCH_VT} vh={SWITCH_VH} ron={IDEAL_RON} roff={IDEAL_ROFF}",
        f".model sw_top sw vt={SWITCH_VT} vh={SWITCH_VH} ron={ron_top} roff={IDEAL_ROFF}",
    ]
    if not isinstance(sampling, NonOverlap):
        # Forced-input mode chooses what the array samples: the pin, or a
        # rail. Ideal here; the designed block does it in gates, below.
        lines += [
            f"Bc_vin c_vin vss V = {low('force_en')}",
            f"Bc_fhi c_fhi vss V = {high('force_en')}*{high('force_hi')}",
            f"Bc_flo c_flo vss V = {high('force_en')}*{low('force_hi')}",
            "S_vin vs vin c_vin vss sw_ideal",
            "S_fhi vs vref c_fhi vss sw_ideal",
            "S_flo vs vss c_flo vss sw_ideal",
        ]
    if sampling is None:
        converting = low("sample")
        lines += [
            # Sampling: top plate to Vcm, every bottom plate to the sampled input.
            f"Bc_smp c_smp vss V = {high('sample')}",
            "S_top top vcm c_smp vss sw_top",
        ]
    else:
        dev = sampling.devices
        lines += dev.models()
        if isinstance(sampling, Gapped):
            lines += _delayed("sample", "phi_top", -sampling.gap)
            lines += _delayed("sample", "phi_bot", sampling.gap)
            lines.append("Ephi_bot_n phi_bot_n vss vdd phi_bot 1")
            converting = low("phi_bot")
        else:
            lines += _generator(sampling)
            converting = level("phi_conv")
        lines += top_switch_devices(sampling)
    if isinstance(sampling, NonOverlap):
        # No ideal conversion level here: with real drivers the switches read
        # the line through logic of their own, so a copy of it as a number
        # would be a node nothing listens to.
        # The DAC drivers read the conversion line inverted, because a branch's
        # switch to ground is on while the line is up and its bit is down,
        # which is a NOR of the complement with the bit. One copy serves the
        # whole array, so it carries the array's whole fan-in and is tapered
        # for it like any other line here.
        lines += force_glue_devices(n_bits, sampling)
        lines += _taper(
            sampling.devices,
            "bcnvn",
            "phi_dac",
            "cnv_n",
            conversion_fan_in(n_bits, sampling),
            sampling.gates,
            odd=True,
        )
    else:
        lines.append(f"Bc_cnv c_cnv vss V = {converting}")

    capacitors = array_capacitors(n_bits, unit)
    for k, units in enumerate(branch_multipliers(n_bits)):
        is_dummy = k == n_bits
        tag = branch_tags(n_bits)[k]
        bottom = f"b{tag}"
        model = f"sw_b{tag}"
        lines.append(
            f".model {model} sw vt={SWITCH_VT} vh={SWITCH_VH} "
            f"ron={ron_unit / units:.9g} roff={IDEAL_ROFF}"
        )
        lines.append(capacitors[k])
        if sampling is None:
            lines.append(f"S_in{tag} {bottom} vs c_smp vss {model}")
        else:
            source = "vin" if isinstance(sampling, NonOverlap) else "vs"
            lines += _input_switch(sampling, tag, bottom, units, source)
        if isinstance(sampling, NonOverlap):
            lines += _dac_switches(
                sampling, tag, bottom, None if is_dummy else f"bit_dac[{k}]", units
            )
            continue
        if is_dummy:
            lines.append(f"S_gnd{tag} {bottom} vss c_cnv vss {model}")
            continue
        bit = f"dac_b[{k}]"
        lines += [
            f"Bc_ref{tag} c_ref{tag} vss V = v(c_cnv,vss)*{high(bit)}",
            f"Bc_gnd{tag} c_gnd{tag} vss V = v(c_cnv,vss)*{low(bit)}",
            f"S_ref{tag} {bottom} vref c_ref{tag} vss {model}",
            f"S_gnd{tag} {bottom} vss c_gnd{tag} vss {model}",
        ]

    # The edge and filler dummies, both plates on the tie. Inert -- no voltage
    # can appear across a capacitor whose terminals are one net -- and here so
    # that what the benches simulate is what the sheet draws and what LVS is
    # handed, which is the whole reason `array_capacitors` is read rather than
    # rebuilt.
    lines.append(capacitors[-1])

    if c_par:
        lines.append(f"Cpar top vss {c_par:.6e}")

    # The comparator: both outputs on the precharge rail while the strobe is
    # low, carrying no decision and reading as metastable, which is what both
    # of them resting on one rail means; while it is high, cmp_out is high when
    # the top plate sat below Vcm at the strobe's rising edge -- the guess was
    # still low, keep the bit. The
    # decision is taken on that edge and held, as a latch takes it: a
    # comparator that kept looking would give the array the evaluate phase to
    # settle in too, and hide exactly the settling a real one exposes. A top
    # plate exactly at Vcm is a decision no real comparator defines, so none
    # is promised here.
    if latch is not None:
        # Defined in here rather than beside the block: the device models are
        # declared in this scope, and a definition outside it cannot see them.
        lines += [
            strongarm.subckt(latch, sampling.devices),
            f"{COMPARATOR} "
            + " ".join(COMPARATOR_NETS[t] for t in strongarm.TERMINALS)
            + f" {strongarm.NAME}",
            ".ends",
        ]
        return "\n".join(lines) + "\n"

    strobe = high("cmp_clk")
    keep = "u(v(held,vss))"
    idle = f"(1-{strobe})" if precharge_high else "0"
    lines += [
        "Ediff diff vss vcm top 1",
        f"Bc_trk c_trk vss V = {low('cmp_clk')}",
        "S_trk diff held c_trk vss sw_ideal",
        f"Chold held vss {HOLD_FARADS:.6e}",
        f"Bcmp cmp_out vss V = v(vdd,vss)*({idle}+{strobe}*{keep})",
        f"Bcmpn cmp_out_n vss V = v(vdd,vss)*({idle}+{strobe}*(1-{keep}))",
        ".ends",
    ]
    return "\n".join(lines) + "\n"
