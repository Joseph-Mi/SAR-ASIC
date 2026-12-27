"""The per-branch DAC drivers: the logic that drives each bottom-plate switch,
and the taper that lets it.

A branch's switches are its unit width times the units in the branch, so the
gate a driver charges spans 512 to 1 across ten bits. Three things have to
hold, and each is read back out of the netlist or out of a run rather than
out of the arithmetic that produced it:

* the taper is deep enough -- no stage, the last one included, charges more
  than `fanout` times its own input;
* the logic is right -- each gate lands on the rail that turns its switch on
  only in the one state that wants it, and both switches are off while the
  array samples;
* the switches let go before the input switches turn back on. That one is a
  margin and not a guarantee, which is the finding this file carries: the
  generator detects the conversion line on `phi_conv`, and the gates now sit
  behind the taper, so what separates them is the difference of two
  independent delays. `test_enough_load_on_a_gate_line_loses_the_order` is
  the measurement that says so, and it is the reason the margin is asserted
  per corner instead of being taken on trust.
"""

from __future__ import annotations

import re
import shutil

import pytest

import analog
import bench
import ngspice
import protocol
from bench import Bench, Block, Phase, Supplies
from interface import N_BITS

needs_ngspice = pytest.mark.skipif(shutil.which("ngspice") is None, reason="ngspice not on PATH")

VDD = 1.8
VREF = 1.0

#: A word whose branches alternate, so neither rail is reached by every one.
ALTERNATING = 0b0101010101

#: The word the controller holds while a sample is held, which is the one the
#: ordering runs below are driven with.
#:
#: **A default is not a condition, and this is what that cost here.**
#: `Phase.dac_b` defaults to zero, and DD-08 forbids zero at exactly this
#: moment: all-ground while a sample is held pulls the sealed top plate to
#: Vcm - Vin, where the top switch's junction forward-biases and leaks the
#: charge. `protocol.first_trial` is where that word is decided and its
#: docstring says "that is why it is this word and not zero".
#:
#: The bench here took the default for months, and the consequence was not a
#: slightly wrong number. With bit 9 falling, `bit_n9` *rises*, so the MSB's
#: reference pre-gate is pulled down by two NMOS instead of one -- and it is
#: pulled down by the **bus**, 290 ps before the conversion line has even
#: arrived. So the run timed a transition the controller never performs,
#: triggered by a signal that is not the one the ordering is about. Measured
#: at 1.8 V and 27 C: the reference switch let go 422.9 ps after the phase
#: edge against 775.2 ps with the word that is driven, for a margin of
#: 522.8 ps against 150.3 ps.
HELD = protocol.first_trial(N_BITS)

#: Where DD-08 says a switch junction on a bottom plate forward-biases and
#: leaks the held charge. DD-08's own figure, in volts.
FORWARD_BIAS = -0.5

#: What the solver can resolve on a node near half the reference: reltol times
#: that level. A residual below this is the solver and not the circuit, which
#: is the only reason the recovery below may be called complete.
SOLVER_FLOOR = float(ngspice.RELTOL) * 0.5 * VREF

#: The heaviest branch whose switch to ground actually has to let go.
#:
#: Derived rather than written down, because it follows from `HELD`: every
#: branch's bit is low in that word except the MSB's, so the MSB's switch to
#: ground is the one branch that never turns on at all and the next one down
#: is the heaviest that does. A ground-side margin read on the MSB is read on
#: a switch with no edge.
GROUND_BRANCH = max(k for k in range(N_BITS) if not HELD >> k & 1)

#: How close to a rail a static gate has to sit to count as driven there, as a
#: fraction of the supply. Static CMOS reaches the rail; the slack is for the
#: solver, not for a gate that nearly made it.
RAIL = 0.02

#: An NMOS to ground is off below its own threshold and a PMOS to the
#: reference above the supply less its own, as fractions of the supply. Wide
#: of either threshold, so what is timed is the switch letting go rather than
#: the last millivolt of a tail.
N_OFF, P_OFF = 0.25, 0.75

#: Where the input switches count as turning back on, the levels the order
#: test in `test_sampling_phases` uses for the same two lines.
MOVING, P_MOVING = 0.9, 0.1

#: The supply and temperature range the order is measured over.
SUPPLIES = (0.9 * VDD, VDD, 1.1 * VDD)
TEMPERATURES = (-40, bench.NOMINAL_TEMP, 125)

#: Load on the heaviest branch's gate lines that loses the order, farads, and
#: one comfortably below it that does not. Measured, not chosen.
#:
#: These were 2 pF and 5 pF, and that bar belonged to the glitch the old word
#: created rather than to the order: against the word that is driven, 5 pF
#: leaves +105.7 ps and loses nothing. Re-measured at 1.8 V and 27 C, the
#: reference side crosses zero between 17 and 18 pF -- about 17.3 pF -- so the
#: pair sits either side of that.
#:
#: For scale, and because this file once said "twenty times a plausible gate
#: wire" and was wrong by a factor of twenty-five: metal1 is 25.78 aF/um2 of
#: area and 40.57 aF/um of perimeter, so 95 um of micrometre-wide met1 is
#: about 10 fF. The losing load is therefore some seventeen hundred times a
#: plausible wire. What is thin here is not wire -- it is two independent
#: delays skewing over process and temperature, which is a weaker guarantee
#: than DD-11 provides anywhere else and is the whole point of the finding.
SURVIVES_LOAD = 10e-12
LOSES_LOAD = 20e-12

#: Phases long enough that every edge finishes inside one.
PHASE = 4 * bench.PHASE

DEVICE = re.compile(
    r"^M(?P<name>\S+)\s+(?P<d>\S+)\s+(?P<g>\S+)\s+(?P<s>\S+)\s+(?P<b>\S+)\s+"
    r"\S+\s+W=(?P<w>[0-9.eE+-]+)u\s+L=\S+\s+m=(?P<m>\d+)"
)


def netlist(n_bits: int = N_BITS) -> list[re.Match]:
    """The designed block's transistors, parsed. Generic devices, because what
    is being read here is widths and connectivity and those are the
    netlister's own rather than the PDK's."""
    text = analog.subckt(n_bits, sampling=analog.NonOverlap(), unit=analog.MIM_SIZED)
    found = [DEVICE.match(line) for line in text.splitlines()]
    return [m for m in found if m]


def gate_loads(devices: list[re.Match]) -> dict[str, float]:
    """Micrometres of gate hanging on each node -- what a driver charges."""
    loads: dict[str, float] = {}
    for m in devices:
        loads[m["g"]] = loads.get(m["g"], 0.0) + float(m["w"]) * int(m["m"])
    return loads


def driven_by(devices: list[re.Match]) -> dict[str, list[re.Match]]:
    """Which devices pull each node, by the node their drain sits on."""
    out: dict[str, list[re.Match]] = {}
    for m in devices:
        out.setdefault(m["d"], []).append(m)
    return out


def chain(gate: str, drivers: dict[str, list[re.Match]]) -> list[str]:
    """The nodes from a switch's gate back to the logic that forms it.

    Walked backwards through single-input stages: an inverter's drivers all
    share one gate node, so the walk is unambiguous until it reaches a gate
    with more than one input, which is where the chain starts.
    """
    nodes, at = [gate], gate
    while True:
        inputs = {m["g"] for m in drivers.get(at, [])}
        if len(inputs) != 1:
            return nodes
        at = inputs.pop()
        nodes.append(at)


def test_no_stage_charges_more_than_its_fanout():
    """Every node on every DAC gate chain, the switch's own gate included.

    The condition the taper exists to meet, read off the netlist rather than
    off `_taper_exponent`: a test against the formula would only say the
    formula is itself, and the off-by-one this caught lived between the
    formula and the chain `_buffer` emitted from it.
    """
    g = analog.GateSizes()
    unit = g.w_n + g.w_p
    devices = netlist()
    loads, drivers = gate_loads(devices), driven_by(devices)
    checked = 0
    for tag, units in zip(analog.branch_tags(), analog.branch_multipliers(), strict=True):
        lines = [f"gate_n{tag}"] + ([] if tag == "d" else [f"gate_p{tag}"])
        for line in lines:
            for node in chain(line, drivers):
                load = loads.get(node, 0.0)
                inputs = {m["g"] for m in drivers.get(node, [])}
                # A stage with one input drives as much as its own gate; a
                # gate with several is a NOR, whose stack is widened to pull
                # up as hard as one unit inverter.
                drive = loads[inputs.copy().pop()] if len(inputs) == 1 else unit
                assert load <= g.fanout * drive + 1e-9, (
                    f"branch {tag} ({units} units): {node} carries {load:g} um of gate "
                    f"behind a stage presenting {drive:g} um, which is a fanout of "
                    f"{load / drive:.1f} against {g.fanout}"
                )
                checked += 1
    assert checked > 2 * N_BITS, f"only {checked} nodes walked; the chains were not found"


def test_the_lightest_branch_is_driven_by_its_logic_and_the_heaviest_by_a_taper():
    """The depth is each branch's own, which is the point of reading it off
    the load: the LSB branch needs no taper at all and the MSB needs four
    stages, and a single depth for the bus would be wrong at one end or the
    other."""
    devices = netlist()
    drivers = driven_by(devices)
    assert chain("gate_n0", drivers) == ["gate_n0"], (
        "the LSB branch's switch to ground should hang on its NOR directly"
    )
    msb = chain(f"gate_n{N_BITS - 1}", drivers)
    assert len(msb) == 5, f"the MSB's chain is {msb}, not four stages and the gate"


def test_every_bit_of_the_bus_carries_the_same_load():
    """What the digital half drives is one number, not ten, and so is what the
    forced-input gates drive into the DAC switches.

    The 512-to-1 spread is behind the drivers, on this side of the boundary,
    so the macro's timing closes against a single load per bit. The SDC's
    `set_load` is this figure in farads; here it is the width it comes from.
    """
    loads = gate_loads(netlist())
    for bus, declared in (("dac_b", analog.bus_bit_load()), ("bit_dac", analog.dac_bit_load())):
        per_bit = {k: loads[f"{bus}[{k}]"] for k in range(N_BITS)}
        assert len(set(per_bit.values())) == 1, f"{bus} is not uniform: {per_bit}"
        assert per_bit[0] == pytest.approx(declared), (
            f"{bus} carries {per_bit[0]:g} um against the declared {declared:g}"
        )


def levels(tmp_path, word: int, nodes: list[str], phase_index: int) -> dict[str, float]:
    """Each node at the end of one phase of a sample-then-convert run."""
    b = Bench(
        [Phase(sample=1), Phase(dac_b=word)],
        Block(
            Supplies(vdd=VDD, vref=VREF, vin=0.5 * VREF),
            N_BITS,
            unit=analog.MIM_SIZED,
            sampling=analog.NonOverlap(),
        ),
        probes={f"m_{n}": f"v(xdut.{n})" for n in nodes},
        read=[phase_index],
    )
    found = ngspice.run(bench.deck(b), tmp_path)
    return {n: found[f"m_{n}"][-1] for n in nodes}


@needs_ngspice
def test_each_gate_turns_its_own_switch_on_in_one_state_only(tmp_path):
    """The logic, at the rails, for a word whose branches alternate.

    A branch at the reference wants its PMOS on and its NMOS off, and a
    branch at ground the other way round. Getting this backwards draws a
    netlist that simulates and converts every code to its complement, so it
    is asserted per branch rather than inferred from a conversion.
    """
    nodes = [f"gate_{s}{k}" for k in range(N_BITS) for s in "np"]
    found = levels(tmp_path, ALTERNATING, nodes, phase_index=1)
    for k in range(N_BITS):
        at_reference = bool(ALTERNATING >> k & 1)
        n, p = found[f"gate_n{k}"] / VDD, found[f"gate_p{k}"] / VDD
        if at_reference:
            assert n < RAIL, f"branch {k} is at the reference and its switch to ground is on"
            assert p < RAIL, f"branch {k} is at the reference and its switch there is off"
        else:
            assert n > 1 - RAIL, f"branch {k} is at ground and its switch there is off"
            assert p > 1 - RAIL, f"branch {k} is at ground and its switch to the reference is on"


@needs_ngspice
def test_both_switches_of_every_branch_are_off_while_the_array_samples(tmp_path):
    """Including the dummy's, which has no bit and follows the line alone.

    While a sample is held the bottom plates belong to the input switches; a
    DAC switch still on there fights them for the plate, and on the MSB it
    would do it through the reference pin.
    """
    nodes = (
        [f"gate_n{k}" for k in range(N_BITS)] + ["gate_nd"] + [f"gate_p{k}" for k in range(N_BITS)]
    )
    found = levels(tmp_path, ALTERNATING, nodes, phase_index=0)
    for name, value in found.items():
        off_low = name.startswith("gate_n")
        fraction = value / VDD
        assert (fraction < RAIL) if off_low else (fraction > 1 - RAIL), (
            f"{name} sits at {fraction:.3f} of the supply while the array samples, which is not off"
        )


def order(
    tmp_path, vdd: float, temp: float, gate_load: float = 0.0, result: int | None = None
) -> dict[str, float]:
    """When the heaviest branch's gates let go, against when the input
    switches turn back on.

    Three phases: a sample, a conversion holding `result`, and the sample that
    follows it. Both sampling phases hold `HELD`, because that is the word the
    controller drives there -- the thing this bench got wrong, and the reason
    every figure it used to report belonged to a transition that does not
    occur.

    `result` defaults to `HELD` as well, which makes the word identical across
    the boundary. That is the **worst case by construction** rather than by
    argument: with no bit moving, every pre-gate in the block is pulled by the
    conversion line alone, which is the one NMOS case. Measured at 1.8 V and
    27 C, the three word pairs the converter really produces -- a result of
    1023, of 512 and of 0, each followed by `first_trial` -- give 150.3,
    150.3 and 150.7 ps, so the result does not matter and what matters is that
    `first_trial` holds bit 9 high.

    Every crossing is windowed from the start of that last phase with `td`.
    Without it, `when ... edge=1` takes the first crossing anywhere in the run
    and these happened to land in the right phase by the shape of the
    sequence, which is luck rather than measurement -- and the assertion below
    is what turns the luck into a check.
    """
    result = HELD if result is None else result
    start = 2 * PHASE
    crossings = [
        ("cnv_line_off", "phi_conv", analog.SWITCH_VT - analog.SWITCH_VH, "fall"),
        ("msb_p_off", f"gate_p{N_BITS - 1}", P_OFF, "rise"),
        (f"b{GROUND_BRANCH}_n_off", f"gate_n{GROUND_BRANCH}", N_OFF, "fall"),
        ("bot_on", "phi_bot", MOVING, "rise"),
        ("botn_on", "phi_bot_n", P_MOVING, "fall"),
    ]
    b = Bench(
        [Phase(sample=1, dac_b=HELD), Phase(dac_b=result), Phase(sample=1, dac_b=HELD)],
        Block(
            Supplies(vdd=vdd, vref=VREF, vin=0.5 * VREF),
            N_BITS,
            unit=analog.MIM_SIZED,
            sampling=analog.NonOverlap(),
            temp=temp,
        ),
        probes={},
        read=[],
        phase=PHASE,
        extra_control=[
            f"meas tran {name} when v(xdut.{node})={level * vdd:.6g} {edge}=1 td={start:.6e}"
            for name, node, level, edge in crossings
        ],
    )
    deck = bench.deck(b)
    if gate_load:
        msb = N_BITS - 1
        deck = deck.replace(
            f"Mdn{msb} ",
            f"Cload_n gate_n{msb} vss {gate_load:.6e}\n"
            f"Cload_p gate_p{msb} vss {gate_load:.6e}\nMdn{msb} ",
            1,
        )
        assert f"Cload_n gate_n{msb}" in deck, "the load never reached the gate line"
    t = {k: v[0] for k, v in ngspice.run(deck, tmp_path).items()}
    missing = [name for name, *_ in crossings if name not in t]
    assert not missing, (
        f"{missing} never crossed in the sampling phase that follows the conversion. "
        "A margin derived from a crossing that did not happen is what this bench was "
        "reporting before, so an absent one is refused rather than defaulted"
    )
    for name, *_ in crossings:
        assert start <= t[name] <= 3 * PHASE, (
            f"{name} crossed at {t[name] * 1e9:.3f} ns, outside the "
            f"{start * 1e9:g}-{3 * PHASE * 1e9:g} ns phase this is measuring"
        )
    return {
        "lag": t["msb_p_off"] - t["cnv_line_off"],
        "margin_n": t["bot_on"] - t[f"b{GROUND_BRANCH}_n_off"],
        "margin_p": t["botn_on"] - t["msb_p_off"],
    }


@needs_ngspice
@pytest.mark.parametrize("vdd", SUPPLIES)
@pytest.mark.parametrize("temp", TEMPERATURES)
def test_the_switches_let_go_before_the_input_switches_turn_on(vdd, temp, tmp_path):
    """Read on the gate lines themselves, which is the only place the answer
    is. The generator's own order test reads `phi_conv`, and `phi_conv` is no
    longer the line these switches hang on -- so it would report this holding
    however late the gates were.

    Measured with `HELD` across the boundary: the reference side runs 92.5 to
    254.4 ps and the ground side 136.5 to 359.5 ps over these nine corners,
    worst at high supply and cold, so the reference switch on the heaviest
    branch governs. Both are asserted anyway, because which of the two
    conducts during a conversion depends on the bit.
    """
    t = order(tmp_path, vdd, temp)
    assert t["margin_n"] > 0, (
        f"at {vdd:g} V and {temp:g} C branch {GROUND_BRANCH}'s switch to ground is still "
        f"on {-t['margin_n'] * 1e12:.1f} ps after the input switches start turning on"
    )
    assert t["margin_p"] > 0, (
        f"at {vdd:g} V and {temp:g} C the switch to the reference is still on "
        f"{-t['margin_p'] * 1e12:.1f} ps after the input PMOS starts turning on"
    )


@needs_ngspice
def test_the_msbs_switch_to_ground_never_turns_on_under_the_word_that_is_driven(tmp_path):
    """The transition the committed bench used to time does not exist.

    `HELD` holds bit 9 high, so the MSB's ground pre-gate is pinned low by
    the bit's own NMOS for the whole of the sample and through the first
    trial. Its gate line therefore never rises and has no falling edge to
    measure -- which is why `GROUND_BRANCH` is the next branch down.

    Asserted rather than left to `order`'s absence check, because an absent
    crossing and a crossing nobody asked for look the same in a measurement
    and only one of them is a property of the circuit.
    """
    msb = N_BITS - 1
    start = 2 * PHASE
    b = Bench(
        [Phase(sample=1, dac_b=HELD), Phase(dac_b=HELD), Phase(sample=1, dac_b=HELD)],
        Block(
            Supplies(vdd=VDD, vref=VREF, vin=0.5 * VREF),
            N_BITS,
            unit=analog.MIM_SIZED,
            sampling=analog.NonOverlap(),
        ),
        probes={},
        read=[],
        phase=PHASE,
        extra_control=[
            f"meas tran msb_peak MAX v(xdut.gate_n{msb}) from={start:.6e} to={3 * PHASE:.6e}",
            f"meas tran ref_peak MAX v(xdut.gate_n{GROUND_BRANCH}) "
            f"from={start:.6e} to={3 * PHASE:.6e}",
        ],
    )
    t = {k: v[0] for k, v in ngspice.run(bench.deck(b), tmp_path).items()}
    assert t["ref_peak"] / VDD > 1 - RAIL, (
        f"branch {GROUND_BRANCH}'s switch to ground peaks at {t['ref_peak'] / VDD:.3f} of "
        "the supply, so this run is not reaching the gate lines at all and the MSB "
        "reading below would be vacuous"
    )
    assert t["msb_peak"] / VDD < RAIL, (
        f"the MSB's switch to ground reaches {t['msb_peak'] / VDD:.3f} of the supply "
        f"with bit {msb} held high, which {HELD} is supposed to make impossible"
    )


@needs_ngspice
def test_every_branch_but_the_msbs_shorts_its_plate_to_ground_entering_a_sample(tmp_path):
    """A glitch, measured, harmless, and previously unrecorded.

    `cnv_n` cannot rise until the conversion line has fallen and the shared
    taper has run, while the bus changes on the phase edge. So for every
    branch whose bit goes from one to zero there is a window where the NOR
    sees both inputs low and its switch to ground turns fully on -- nine of
    ten under `HELD`, for 424 to 457 ps, peaking slightly above the supply.
    The plates are pulled to about -0.1 V, 599 mV below the sampled level and
    613 LSB, and recover to it with 1.0 uV left, which is fifty times below
    what reltol resolves on that node. The deepest excursion over the nine
    corners is -115.9 mV, which is 4.3x clear of the roughly -0.5 V where
    DD-08 says a junction on the plate forward-biases.

    So nothing fails and nothing needs fixing. It is pinned because it was
    invisible: `test_both_switches_of_every_branch_are_off_while_the_array_
    samples` reads the *end* of a phase, and its phase 0 has no conversion
    before it, so neither half of that bench can see a glitch at the start of
    a sample that follows one.
    """
    start = 2 * PHASE
    b = Bench(
        [Phase(sample=1, dac_b=HELD), Phase(dac_b=2**N_BITS - 1), Phase(sample=1, dac_b=HELD)],
        Block(
            Supplies(vdd=VDD, vref=VREF, vin=0.5 * VREF),
            N_BITS,
            unit=analog.MIM_SIZED,
            sampling=analog.NonOverlap(),
        ),
        probes={},
        read=[],
        phase=PHASE,
        extra_control=[
            f"meas tran dip MIN v(xdut.b{GROUND_BRANCH}) from={start:.6e} to={start + 2e-9:.6e}",
            f"meas tran plate_end FIND v(xdut.b{GROUND_BRANCH}) AT={3 * PHASE - 1e-12:.6e}",
            f"meas tran vs_end FIND v(vin) AT={3 * PHASE - 1e-12:.6e}",
        ]
        + [
            f"meas tran pk{k} MAX v(xdut.gate_n{k}) from={start:.6e} to={3 * PHASE:.6e}"
            for k in range(N_BITS)
        ],
    )
    t = {k: v[0] for k, v in ngspice.run(bench.deck(b), tmp_path).items()}
    on = [k for k in range(N_BITS) if t[f"pk{k}"] / VDD > 1 - RAIL]
    assert on == list(range(N_BITS - 1)), (
        f"branches {on} short their plate to ground entering the sample, against every "
        f"branch but the MSB's. The MSB's bit is the one `{HELD}` holds high, so a "
        "change here means either the word or the gate's inputs have moved"
    )
    assert t["dip"] < 0, (
        f"the plate's lowest point is {t['dip'] * 1e3:.1f} mV, not below ground: the "
        "glitch this test is named for is not happening and the assertion above is "
        "reading something else"
    )
    assert t["dip"] > FORWARD_BIAS, (
        f"the plate reaches {t['dip'] * 1e3:.1f} mV, past the {FORWARD_BIAS * 1e3:.0f} mV "
        "where DD-08 says the switch junction forward-biases and leaks the held charge"
    )
    left = abs(t["plate_end"] - t["vs_end"])
    assert left < SOLVER_FLOOR, (
        f"{left * 1e6:.3f} uV of the glitch is still on the plate at the end of the "
        f"sample, above the {SOLVER_FLOOR * 1e6:.0f} uV the solver resolves there, so it "
        "reaches the decision rather than being absorbed by the driven sources"
    )


@needs_ngspice
def test_enough_load_on_a_gate_line_loses_the_order(tmp_path):
    """What the margin above is made of, and therefore what it is worth.

    The generator holds the input switches off until its detector says the
    conversion line is down, and that detector reads `phi_conv` while the
    switches hang on a taper behind it. So the separation is the difference
    of two independent delays and can be spent -- and that, rather than wire,
    is what is thin: the load it takes is some seventeen hundred times a
    plausible gate wire, so no route loses this. What could is the two delays
    skewing further apart than they have been measured to, which is a weaker
    guarantee than the construction DD-11 provides everywhere else.

    This test exists to fail if that stops being true in either direction: if
    the surviving load stops surviving, the margin has been eaten; if the
    losing load stops losing, the mechanism has changed and the rest of this
    file is measuring something else.

    It is the **reference** side that is asserted lost. It used to be the
    ground side, and that bar belonged to a glitch rather than to the order:
    see `HELD`.
    """
    survives = order(tmp_path, VDD, bench.NOMINAL_TEMP, gate_load=SURVIVES_LOAD)
    assert min(survives["margin_n"], survives["margin_p"]) > 0, (
        f"{SURVIVES_LOAD * 1e12:g} pF already loses the order: "
        f"{survives['margin_n'] * 1e12:.1f} ps and {survives['margin_p'] * 1e12:.1f} ps"
    )
    lost = order(tmp_path, VDD, bench.NOMINAL_TEMP, gate_load=LOSES_LOAD)
    assert lost["margin_p"] < 0, (
        f"{LOSES_LOAD * 1e12:g} pF on the gate lines no longer loses the order "
        f"({lost['margin_p'] * 1e12:+.1f} ps): either the drivers got faster or the "
        "detector moved onto the gate, and if it moved this is no longer a race"
    )
