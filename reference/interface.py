"""The contract between the two halves of the chip.

Contract: this module is the only place the analog/digital boundary is
declared. The Xschem symbol, the RTL port list and the testbenches all derive
from it, and a test asserts the symbol still agrees. Adding or renaming a wire
is an edit here plus a redrawn symbol, and the test fails until both are done.

Resolution is a parameter rather than a constant everywhere else because the
array's area, its settling time and the comparator's least significant bit all
scale with it, and the choice is not settled until a tile budget and a measured
comparator exist. Nothing downstream may restate the width.
"""

from __future__ import annotations

from dataclasses import dataclass

N_BITS = 10


@dataclass(frozen=True)
class Port:
    """One terminal of the analog block, as the symbol must declare it."""

    name: str
    direction: str
    width: int = 1

    @property
    def declaration(self) -> str:
        """How the name appears on the symbol: a bus carries its range."""
        return self.name if self.width == 1 else f"{self.name}[{self.width - 1}:0]"


#: Driven by the digital half. The array's bottom plates, the sampling phase,
#: the comparator strobe, and the forced-input controls.
#:
#: Forcing is an enable plus a level rather than one control per rail. Two
#: independent controls can both be asserted, which shorts the reference to
#: ground; with a level there is no encoding that does so. Both low is the
#: reset state and is normal operation, so the mode is only ever entered
#: deliberately.
TO_ANALOG = (
    Port("dac_b", "in", N_BITS),
    Port("sample", "in"),
    Port("cmp_clk", "in"),
    Port("force_en", "in"),
    Port("force_hi", "in"),
)

#: Returned to the digital half. Both latch outputs cross, so that the two
#: being equal is a metastability flag the FSM can act on.
TO_DIGITAL = (
    Port("cmp_out", "out"),
    Port("cmp_out_n", "out"),
)

#: The analog block's own terminals. The reference is a pin of its own rather
#: than a tap off the supply: the array draws charge from it on every bit
#: trial, and a shared pin has not recovered by the time the comparator fires.
#:
#: The common mode is a pin too. Sampling pushes charge into it, and every
#: on-chip way of absorbing that costs static current, reference accuracy or a
#: capacitor the tile cannot hold; off-chip a large capacitor is free, and the
#: level can be moved on the bench to characterise the comparator.
ANALOG_ONLY = (
    Port("vin", "in"),
    Port("vref", "in"),
    Port("vcm", "in"),
    Port("vdd", "inout"),
    Port("vss", "inout"),
)

#: Every terminal, and the order is part of the freeze.
#:
#: It was not, and the reasoning for leaving it out was that consumers wire by
#: name. A SPICE subcircuit instance does not: it wires by position, and the
#: symbol is there to be instantiated. The editor assigns a symbol's port
#: order from the order of its pin records, which a person drawing one assigns
#: by where the pins looked best -- so the committed symbol published
#: `dac_b[9:0] cmp_out sample cmp_out_n vdd cmp_clk vss ...` against the
#: netlist's `dac_b[9:0] sample cmp_clk force_en force_hi cmp_out ...`, and an
#: instance of it tied the strobe to the sampling phase and a supply to an
#: output. Nothing failed, because the two agreed on the set and the test
#: compared sets.
#:
#: So this order is the one order, the symbol's records are in it, a test
#: holds them to it, and the bus expands most significant bit first the way
#: the editor expands a range. Where a pin sits on the symbol stays free.
PORTS = TO_ANALOG + TO_DIGITAL + ANALOG_ONLY


def declarations() -> dict[str, str]:
    """Port names as the symbol declares them, keyed by name."""
    return {p.declaration: p.direction for p in PORTS}


#: The two supply rails, in each of the three vocabularies that name them.
#:
#: Reconciled here, once, because the tile holds all three at the same time
#: and nothing else can see all three: `tech/tinytapeout.py` knows what the
#: platform bonds but not what this project calls its nets, `layout/` may not
#: import `sim/` and `sim/` may not import `layout/`, and the hardened macro's
#: own rail names come from the sky130 standard cells rather than from either.
#: `reference` is the one layer both halves are allowed to read.
#:
#: Why a table and not a rule. `VGND` and `vss` are the same rail spelled
#: differently; `VPWR` and `VDPWR` differ by one letter and are the standard
#: cells' rail and the platform's pin respectively. Anything deriving one
#: name from another gets supply right by luck and is one rename away from
#: tying the analog half to ground -- which is a dead chip that passes DRC,
#: since merged metal of two supplies is one legal polygon.
#:
#: Measured on the tile before they were joined: ground was ONE NAME on two
#: disjoint conductors, which an extraction reads as an open, and supply was
#: TWO NAMES on two disjoint conductors, which reads as two unrelated nets.
#: Neither failed any gate, because no gate knew the names were the same rail.
PLATFORM_RAIL = {"vdd": "VDPWR", "vss": "VGND"}

#: What LibreLane's own power grid calls them inside the hardened macro. Not
#: derived from the above: `vss` and `vdd` map to names that agree on ground
#: and disagree on supply, which is the whole reason this is written down.
MACRO_RAIL = {"vdd": "VPWR", "vss": "VGND"}
