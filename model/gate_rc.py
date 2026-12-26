"""How much a wide gate's own poly resistance slows it.

A gate contacted at one point is not an equipotential: the poly between the
contact and the far end of the width is a resistor, so the far end turns on
late. The practice this answers -- contact along the whole width unless the
node is a stack's internal one -- is about that lateral R, and whether it
matters here is arithmetic on two PDK numbers rather than a judgement.

The distributed RC of a uniform line is the standard Elmore result: driven
from one end the effective resistance is `R/3`, driven from both ends `R/12`,
and with `n` evenly spaced contacts each of the `n` segments is `1/n` as long
and they are in parallel, giving `R / (12 n**2)` for `n >= 2`.

What the number is compared against matters more than the number. Gate
resistance does NOT add to a switch's on-resistance -- that is the channel,
measured separately -- so it cannot move the settling law. What it can move is
how fast the gate itself reaches threshold, which is DD-11's phase ordering
and DD-18's gate margins, both quoted in picoseconds.
"""

#: Poly sheet resistance, ohm/square. Magic states it in milliohms as
#: `resist (allpolynonres)/active 48200`.
POLY_OHM_SQ = 48.2

#: Gate oxide capacitance per square micrometre, from the PDK's own `toxe`.
#: eps_ox = 3.9 * 8.854e-12 F/m.
EPS_OX = 3.9 * 8.854e-12
TOXE = 4.148e-9


#: What the density must come to, as an independent check on the units.
#: `.claude/CLAUDE.md` quotes the MOS capacitor at 8.33 fF/um2 against the
#: MiM's 2.00, computed from this same `toxe`. The first version of the
#: conversion below returned 8.3e-9 and the error was invisible until that
#: figure was printed beside it -- F/m2 to fF/um2 is a single factor of 1e3
#: (1e15 fF per F, 1e12 um2 per m2), and it had been applied three times.
COX_FF_UM2 = 8.33
COX_TOLERANCE = 0.01


def cox_ff_per_um2() -> float:
    """Gate capacitance density, fF/um2, from the PDK's own `toxe`.

    Refuses rather than returns if it disagrees with the figure the rest of
    the project uses, because a units slip here is silent: every tau below
    would simply be small, which is the answer one hopes for.
    """
    value = EPS_OX / TOXE * 1e3
    if abs(value - COX_FF_UM2) > COX_TOLERANCE:
        raise ValueError(
            f"gate oxide density came to {value:.4g} fF/um2 against the "
            f"{COX_FF_UM2} this project uses elsewhere: the units are wrong, "
            "or toxe has moved"
        )
    return value


def gate_resistance(w_um: float, l_um: float, contacts: int = 1) -> float:
    """Effective series resistance of the poly across a gate's width, ohms.

    `contacts` is how many places along the width the gate is strapped.
    """
    if contacts < 1:
        raise ValueError("a gate with no contact is not driven at all")
    total = POLY_OHM_SQ * w_um / l_um
    if contacts == 1:
        return total / 3.0
    return total / (12.0 * contacts**2)


def gate_capacitance_ff(w_um: float, l_um: float) -> float:
    """Oxide capacitance of the gate, fF."""
    return w_um * l_um * cox_ff_per_um2()


def gate_tau_ps(w_um: float, l_um: float, contacts: int = 1) -> float:
    """The gate's own RC time constant, picoseconds.

    This is what has to be small against the phase-ordering margins. It is
    not a term in the settling law, which the channel sets.
    """
    r = gate_resistance(w_um, l_um, contacts)
    c = gate_capacitance_ff(w_um, l_um) * 1e-15
    return r * c * 1e12


def contacts_for_tau(w_um: float, l_um: float, budget_ps: float) -> int:
    """Fewest evenly spaced contacts whose gate tau fits a budget."""
    for n in range(1, 1000):
        if gate_tau_ps(w_um, l_um, n) <= budget_ps:
            return n
    raise ValueError(f"no contact count reaches {budget_ps} ps")


def top_switch_tau_ps(contacts: int = 2) -> float:
    """The top switch as drawn: `W_TOP_UM` wide at the minimum length."""
    return gate_tau_ps(W_TOP_UM, L_UM, contacts)


#: The top switch's width, from M3 Step 6's on-resistance sizing: 2 um
#: measured 686 ohm at tt and 1438 at the worst corner, 8 um gives 163/326,
#: and 8 keeps it under one pin's 500 ohm everywhere.
W_TOP_UM = 8.0

#: The drawn gate length every device in the block uses. Counted out of the
#: generated netlists rather than recalled: 441 device lines at `l=0.15`,
#: against 111 at `l=2`, which are the off-detectors' deliberately weakened
#: devices (DD-11 lengthens rather than narrows, since no model exists below
#: W = 0.42 um).
L_UM = 0.15
