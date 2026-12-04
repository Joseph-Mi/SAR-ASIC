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
from bench import Bench, Block, Phase, Supplies
from interface import N_BITS

needs_ngspice = pytest.mark.skipif(shutil.which("ngspice") is None, reason="ngspice not on PATH")

VDD = 1.8
VREF = 1.0

#: A word whose branches alternate, so neither rail is reached by every one.
ALTERNATING = 0b0101010101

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
#: one comfortably below it that does not. Measured, not chosen: the order
#: survives 2 pF and is lost by 5, which is where the mutation sits.
SURVIVES_LOAD = 2e-12
LOSES_LOAD = 5e-12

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
    """What the digital half drives is one number, not ten.

    The 512-to-1 spread is behind the drivers, on this side of the boundary,
    so the macro's timing closes against a single load per bit. The SDC's
    `set_load` is this figure in farads; here it is the width it comes from.
    """
    loads = gate_loads(netlist())
    per_bit = {k: loads[f"dac_b[{k}]"] for k in range(N_BITS)}
    assert len(set(per_bit.values())) == 1, f"the bus is not uniform: {per_bit}"
    assert per_bit[0] == pytest.approx(analog.dac_bit_load()), (
        f"the bus carries {per_bit[0]:g} um against the declared {analog.dac_bit_load():g}"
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


def order(tmp_path, vdd: float, temp: float, gate_load: float = 0.0) -> dict[str, float]:
    """When the heaviest branch's gates let go, against when the input
    switches turn back on."""
    crossings = [
        ("cnv_line_off", "phi_conv", analog.SWITCH_VT - analog.SWITCH_VH, "fall"),
        ("msb_n_off", f"gate_n{N_BITS - 1}", N_OFF, "fall"),
        ("msb_p_off", f"gate_p{N_BITS - 1}", P_OFF, "rise"),
        ("bot_on", "phi_bot", MOVING, "rise"),
        ("botn_on", "phi_bot_n", P_MOVING, "fall"),
    ]
    b = Bench(
        # Convert holding the top word, so every branch sits at the reference
        # and the MSB's PMOS is the switch that has to let go.
        [Phase(sample=1), Phase(dac_b=2**N_BITS - 1), Phase(sample=1)],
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
            f"meas tran {name} when v(xdut.{node})={level * vdd:.6g} {edge}=1"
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
    return {
        "lag": max(t["msb_n_off"], t["msb_p_off"]) - t["cnv_line_off"],
        "margin_n": t["bot_on"] - t["msb_n_off"],
        "margin_p": t["botn_on"] - t["msb_p_off"],
    }


@needs_ngspice
@pytest.mark.parametrize("vdd", SUPPLIES)
@pytest.mark.parametrize("temp", TEMPERATURES)
def test_the_switches_let_go_before_the_input_switches_turn_on(vdd, temp, tmp_path):
    """Read on the gate lines themselves, which is the only place the answer
    is. The generator's own order test reads `phi_conv`, and `phi_conv` is no
    longer the line these switches hang on -- so it would report this holding
    however late the gates were."""
    t = order(tmp_path, vdd, temp)
    assert t["margin_n"] > 0, (
        f"at {vdd:g} V and {temp:g} C the switch to ground is still on "
        f"{-t['margin_n'] * 1e12:.1f} ps after the input switches start turning on"
    )
    assert t["margin_p"] > 0, (
        f"at {vdd:g} V and {temp:g} C the switch to the reference is still on "
        f"{-t['margin_p'] * 1e12:.1f} ps after the input PMOS starts turning on"
    )


@needs_ngspice
def test_enough_load_on_a_gate_line_loses_the_order(tmp_path):
    """What the margin above is made of, and therefore what it is worth.

    The generator holds the input switches off until its detector says the
    conversion line is down, and that detector reads `phi_conv` while the
    switches hang on a taper behind it. So the separation is the difference
    of two independent delays and can be spent: a long enough wire out to the
    array edge wins the race. It survives twenty times a plausible wire and
    is lost by fifty, which is why nothing fails today -- but the order is a
    margin here and not the construction DD-11 provides everywhere else.

    This test exists to fail if that stops being true in either direction: if
    the surviving load stops surviving, the margin has been eaten; if the
    losing load stops losing, the mechanism has changed and the rest of this
    file is measuring something else.
    """
    survives = order(tmp_path, VDD, bench.NOMINAL_TEMP, gate_load=SURVIVES_LOAD)
    assert min(survives["margin_n"], survives["margin_p"]) > 0, (
        f"{SURVIVES_LOAD * 1e12:g} pF already loses the order: "
        f"{survives['margin_n'] * 1e12:.1f} ps and {survives['margin_p'] * 1e12:.1f} ps"
    )
    lost = order(tmp_path, VDD, bench.NOMINAL_TEMP, gate_load=LOSES_LOAD)
    assert lost["margin_n"] < 0, (
        f"{LOSES_LOAD * 1e12:g} pF on the gate lines no longer loses the order "
        f"({lost['margin_n'] * 1e12:+.1f} ps): either the drivers got faster or the "
        "detector moved onto the gate, and if it moved this is no longer a race"
    )
