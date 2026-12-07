"""What a device is, measured rather than read off a model card.

A compact model states hundreds of parameters and uses a subset of them in
ways no name makes obvious. Several of the numbers this project needs -- what
an off diffusion presents to the node it sits on, what a switch's resistance
is at the bias it really runs at -- are emergent, not declared, and a grep that
finds a plausible value finds one the simulator does not use.

So they are measured from the device the simulator builds, through the same
netlister the benches use. That last part is not incidental: a device written
out by hand is a device without the finger splitting the models need, and it
answers a different question at the same bias.

Contract: every function here builds a deck, runs it, and returns a number.
Nothing is cached and nothing is asserted; the tests that call these decide
what the numbers have to be.
"""

from __future__ import annotations

import math

import numpy as np

import ngspice
import sky130

#: Frequency a capacitance is read at. The devices are linear at the
#: amplitudes used here, so one frequency is the whole measurement.
PROBE_HZ = 1e6

#: Volts across a switch while its resistance is read: small enough to keep it
#: in triode, large enough to leave the solver's floor.
TRIODE_STEP = 0.01

#: Where the depletion fit searches for a built-in potential, volts, and how
#: finely. Silicon's is a few tenths; the range is wide enough to find a value
#: outside that without being told to expect one.
POTENTIAL_RANGE = (0.1, 2.0)
POTENTIAL_STEPS = 381


def _run(lines: list[str], workdir, name: str) -> float:
    return ngspice.run("\n".join(lines) + "\n", workdir)[name][0]


def on_resistance(
    workdir,
    devices,
    width: float,
    length: float,
    passing: float,
    supply: float,
    temp: float = 27.0,
    width_p: float = 0.0,
) -> float:
    """A pass switch's resistance while it passes `passing`, ohms.

    An NMOS alone, or a transmission gate when `width_p` is given: the PMOS
    sits across it with its gate at ground and its well at the supply, so the
    two conduct over opposite halves of the range.

    The gate is at the supply and the body at ground, so the voltage being
    passed sets both the gate drive left over and the body effect against it.
    That is why the bias matters: the same switch passing a different level is
    a different resistance, and at the slow corner the difference is orders.
    """
    lines = [
        "* pass switch resistance at the level it passes",
        *devices.header(),
        *devices.models(),
        devices.nmos("swn", "d", "g", "s", "0", width, length),
        f"Vg g 0 {supply:g}",
        f"Vs s 0 {passing:g}",
        f"Vd d 0 {passing + TRIODE_STEP:g}",
    ]
    if width_p > 0.0:
        lines += [
            devices.pmos("swp", "d", "gp", "s", "vdd", width_p, length),
            "Vgp gp 0 0",
            f"Vdd vdd 0 {supply:g}",
        ]
    lines += [
        f".temp {temp:g}",
        ".control",
        "set nomodcheck",
        "op",
        f"let ron = {TRIODE_STEP:g}/abs(i(Vd))",
        "print ron",
        ".endc",
        ".end",
    ]
    return _run(lines, workdir, "ron")


def diffusion_curve(
    workdir,
    devices,
    width: float,
    length: float,
    biases,
    temp: float = 27.0,
) -> list[float]:
    """What an off device's drain presents, farads, at each reverse bias.

    Gate and source are held at the body's potential, so the device is off and
    what remains on the drain is the diffusion and whatever is permanently
    tied to it. That total is what a node connected there actually sees, which
    is the quantity a charge budget needs.
    """
    lines = [
        "* drain-node capacitance of an off device against reverse bias",
        *devices.header(),
        *devices.models(),
        devices.nmos("sw", "d", "g", "s", "0", width, length),
        "Vg g 0 0",
        "Vs s 0 0",
        "Vd d 0 dc 0 ac 1",
        f".temp {temp:g}",
        ".control",
        "set nomodcheck",
    ]
    for i, bias in enumerate(biases):
        lines += [
            f"alter Vd dc = {bias:g}",
            f"ac lin 1 {PROBE_HZ:g} {PROBE_HZ:g}",
            f"let c{i} = abs(i(Vd))/(2*pi*{PROBE_HZ:g})",
            f"print c{i}",
        ]
    lines += [".endc", ".end"]
    found = ngspice.run("\n".join(lines) + "\n", workdir)
    return [found[f"c{i}"][0] for i in range(len(biases))]


def fit_depletion(biases, capacitances) -> tuple[float, float, float, float]:
    """Fit C(V) = c_zero / (1 + V/phi_b)**grading to a measured curve.

    Returns the three parameters and the relative error left over, so a caller
    can refuse a fit that did not work rather than quoting one that did not.

    The law is linear in its logarithm once the built-in potential is fixed,
    so the potential is searched and the other two fall out of a straight-line
    fit at each candidate. That needs no starting guess and cannot wander off,
    which matters because the result is a declared constant.
    """
    bias = np.asarray(biases, dtype=float)
    measured = np.asarray(capacitances, dtype=float)
    if np.any(measured <= 0.0):
        raise ValueError("a capacitance curve cannot pass through zero")

    best = None
    for potential in np.linspace(*POTENTIAL_RANGE, POTENTIAL_STEPS):
        x = np.log1p(bias / potential)
        slope, intercept = np.polyfit(x, np.log(measured), 1)
        predicted = np.exp(intercept) * np.exp(slope * x)
        error = float(np.sqrt(np.mean((predicted - measured) ** 2)) / measured.mean())
        if best is None or error < best[3]:
            best = (float(np.exp(intercept)), float(potential), float(-slope), error)
    return best


#: How an off switch's width is turned into devices. `netlister` is what the
#: benches run: `devices.Sky130` splits anything wider than a model bin into
#: that many separate single-finger devices. `shared` is the same total width
#: as one multi-finger device, which is what a drawn switch is -- adjacent
#: fingers share a diffusion, so the junction geometry is about half.
#: `single` is one finger at the full width, which the models do resolve.
CONSTRUCTIONS = ("netlister", "shared", "single")

#: Steps the sweep walks to its bias. An `.op` at these currents takes about a
#: hundred seconds a point and a sweep reaches the same place in one.
LEAK_STEPS = 40


def off_leakage(
    workdir,
    devices,
    width: float,
    length: float,
    passing: float,
    temp: float = 27.0,
    construction: str = "netlister",
    gmin: float | None = None,
) -> float:
    """Current through an off switch, amperes, at its worst bias.

    The gate and the body are at ground and the plate side is at ground too,
    which is the worst case rather than an arbitrary one: that is where the
    switch has the whole of `passing` across it and conducts subthreshold,
    the same mechanism an all-zeros array showed when it drove the plate below
    ground.

    `construction` asks for the same total width built three ways, because
    what the benches measure is not the only thing the width could mean. The
    difference is not small and it is not a modelling subtlety: splitting into
    separate devices gives every finger its own source and drain, which is
    twice the junction a drawn switch has.

    `gmin` sets the solver's own shunt conductance. It is a parameter and not
    a constant because this measurement was wrong once by reading that shunt
    instead of the device -- so a caller can vary it and show the answer does
    not follow it, which is the only thing that makes a current this small
    worth quoting.
    """
    if construction not in CONSTRUCTIONS:
        raise ValueError(f"construction={construction!r} is not one of {CONSTRUCTIONS}")
    if construction == "netlister":
        device = devices.nmos("sw", "plate", "g", "vcm", "0", width, length)
    else:
        from devices import instance

        fingers = math.ceil(width / sky130.W_FINGER_MAX) if construction == "shared" else 1
        device = instance(sky130.NFET, "sw", "plate", "g", "vcm", "0", width, length, 1, nf=fingers)
    lines = [
        "* an off switch's leakage at the bias that maximises it",
        *devices.header(),
        *devices.models(),
        device,
        "Vg g 0 0",
        "Vplate plate 0 0",
        "Vvcm vcm 0 0",
        f".temp {temp:g}",
    ]
    if gmin is not None:
        lines.append(f".option gmin={gmin:g}")
    lines += [
        ".control",
        "set nomodcheck",
        # Walked rather than solved at the point: an operating point at these
        # currents is a hundred seconds, and the sweep's last row is the same
        # bias. The current is read at the plate, which is the node whose
        # charge the leak is spending.
        f"dc Vvcm 0 {passing:g} {passing / LEAK_STEPS:.12g}",
        "let leak = abs(i(Vplate))",
        "let last = leak[length(leak) - 1]",
        "print last",
        ".endc",
        ".end",
    ]
    return _run(lines, workdir, "last")
