"""What a supply stripe can carry, and how much of the supply it spends.

TinyTapeout gives an analog project no power at all: the template declares
`VGND` and `VPWR` as names with no geometry under them, so the stripes are
the project's to draw (`tech/tinytapeout.py`, `docs/floorplan.md`). The
specification then states one number about them, a minimum width, and that
number is a *drawing* rule -- it says what the process will etch, not what a
wire will survive.

Two laws decide whether a stripe is adequate, and they are independent:

**Resistance.** A rectangle of metal is `rho * L / (W * t)` ohms, which the
process states as ohms per square so the thickness and resistivity never have
to be separated: `R = (L / W) * R_square`. The drop is then `I * R` scaled by
where the current enters and leaves, which is the part a single number hides:

    point load at the far end, fed one end      I * R
    load spread evenly, fed one end             I * R / 2
    point load at the centre, fed both ends     I * R / 4
    load spread evenly, fed both ends           I * R / 8

Each is an integral of `i(x) dR` over the line, and the factors are why a
stripe's adequacy is a statement about topology and not only about width. The
first is assumed here unless a caller says otherwise, because it is the only
one of the four that needs no claim about where TinyTapeout's own grid lands
on the tile.

**Electromigration.** Atoms move with the current, so a conductor has a
current per unit width it may average indefinitely, which the process states
at a junction temperature. This one does not care about topology: it is the
worst current anywhere along the line against the width there.

Contract: lengths and widths in micrometres, matching `tech`; currents in
amps and voltages in volts, matching every other electrical quantity in the
repository. The process states current limits in milliamps per micrometre and
resistance in ohms per square, and the conversion happens here rather than at
the call sites.
"""

from __future__ import annotations

import math

#: Drop as a fraction of `I * R`, by where the current enters and what the
#: load looks like. Derived in the module docstring.
FEED = {
    ("one", "end"): 1.0,
    ("one", "spread"): 0.5,
    ("both", "centre"): 0.25,
    ("both", "spread"): 0.125,
}


def squares(length: float, width: float) -> float:
    """How many squares of sheet a stripe is, both in micrometres."""
    if width <= 0 or length <= 0:
        raise ValueError(f"a stripe {length} x {width} um has no resistance to give")
    return length / width


def resistance(length: float, width: float, ohm_per_square: float) -> float:
    """End-to-end resistance of a stripe, ohms."""
    return squares(length, width) * ohm_per_square


def drop(
    current: float,
    length: float,
    width: float,
    ohm_per_square: float,
    feed: tuple[str, str] = ("one", "end"),
) -> float:
    """Volts lost along the stripe, for a feed and load arrangement.

    The default is the pessimistic one and deliberately so: it is the only
    arrangement that assumes nothing about where the platform's own grid
    connects to the tile, which is not a fact this project has.
    """
    if feed not in FEED:
        raise KeyError(f"{feed} is not an arrangement: {sorted(FEED)}")
    return current * resistance(length, width, ohm_per_square) * FEED[feed]


def width_for_drop(
    current: float,
    length: float,
    ohm_per_square: float,
    budget: float,
    feed: tuple[str, str] = ("one", "end"),
) -> float:
    """Narrowest stripe whose drop stays inside `budget` volts.

    `R` goes as `1/W`, so this inverts directly rather than searching.
    """
    if budget <= 0:
        raise ValueError("a drop budget of nothing is met by no width")
    return current * length * ohm_per_square * FEED[feed] / budget


def width_for_current(current: float, limit_ma_per_um: float) -> float:
    """Narrowest stripe that may carry `current` amps indefinitely.

    Electromigration, so no feed arrangement enters: the whole current passes
    the narrowest point whatever the topology.
    """
    if limit_ma_per_um <= 0:
        raise ValueError("a conductor with no current limit cannot be sized")
    return current * 1e3 / limit_ma_per_um


def stripes_for_current(current: float, width: float, limit_ma_per_um: float) -> int:
    """How many stripes of a given width it takes to carry `current`."""
    each = width * limit_ma_per_um * 1e-3
    if each <= 0:
        raise ValueError("a stripe of no width carries nothing")
    return math.ceil(current / each)


def vias_for_current(current: float, per_via_ma: float) -> int:
    """Cuts needed to bring `current` amps between two layers.

    A via's area is fixed, so the process states milliamps per cut and only
    the count varies -- which is why a wide stripe landing on a single via is
    the usual way a compliant width still fails.
    """
    if per_via_ma <= 0:
        raise ValueError("a via with no current limit cannot be counted")
    return math.ceil(current * 1e3 / per_via_ma)
