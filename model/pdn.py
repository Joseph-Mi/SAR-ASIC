"""What a supply stripe can carry, and how much of the supply it spends.

TinyTapeout gives an analog project no power at all: the template declares
`VGND` and `VPWR` as names with no geometry under them, so the stripes are
the project's to draw. The specification states one number about them, a
minimum width, and that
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


#: Fraction of a via array's rung count that sets its crowding, by where the
#: current enters the upper layer and where it leaves the lower one. Same as
#: `FEED`'s reasoning one layer down: a current that enters and leaves at the
#: same end traverses the whole array, and one that crosses it sees each half.
VIA_FEED = {"same": 1.0, "opposite": 0.5}


def via_ladder_length(rung_ohm: float, series_ohm: float, layers: int = 2) -> float:
    """`lambda`, the array length over which a via array stops sharing, in rungs.

    A via array is a ladder: the two metal layers are the rails, each row of
    cuts a rung. Current entering the upper rail prefers the first rung it
    meets, because every later one costs two traverses of sheet metal to
    reach. `lambda` is where that preference becomes material -- an array
    shorter than it shares nearly equally, and one much longer than it is
    paying for cuts that carry almost nothing.

    `series_ohm` is the sheet resistance of ONE layer between two adjacent
    rungs, and `layers` how many rails carry the current (2 unless one of
    them is a plane stiff enough to ignore).

    Worth knowing, and why this takes resistances rather than a geometry:
    for an array as wide as its metal, `lambda` comes out
    `sqrt(rung_ohm_per_cut / (layers * sheet))` -- **independent of the
    pitch and of how many cuts are in a row**, because widening a row divides
    the rung resistance and the series resistance by the same factor. So
    widening an array is free of crowding and lengthening it is not, which is
    the whole design rule.
    """
    if rung_ohm <= 0 or series_ohm <= 0:
        raise ValueError("a ladder needs a rung and a rail with resistance")
    if layers < 1:
        raise ValueError("a ladder needs at least one rail")
    return math.sqrt(rung_ohm / (layers * series_ohm))


def via_crowding(rungs: int, ladder_length: float, feed: str = "same") -> float:
    """Worst rung's current over the average rung's, for a uniform array.

    The continuum solution of the ladder above: the rung current follows a
    `cosh` away from the far end, so with `u` the array's effective length in
    units of `lambda`,

        crowding = u * coth(u)

    which is 1 for a short array and grows linearly once `u` passes 1. The
    same expression serves both feeds and only `u` changes, exactly as
    `FEED`'s factors differ only in the effective length.

    Conservative by a few percent against a discrete nodal solve, because a
    continuum cannot see that a rung collects over its own width rather than
    at a point. That direction is deliberate.
    """
    if feed not in VIA_FEED:
        raise KeyError(f"{feed} is not a via feed: {sorted(VIA_FEED)}")
    if rungs < 1:
        raise ValueError("an array with no rungs carries nothing")
    if ladder_length <= 0:
        raise ValueError("a ladder with no length cannot be solved")
    u = rungs * VIA_FEED[feed] / ladder_length
    return u / math.tanh(u)


def via_array_for_current(
    current: float,
    per_via_ma: float,
    per_rung: int,
    rung_ohm: float,
    series_ohm: float,
    feed: str = "same",
    layers: int = 2,
    max_rungs: int = 1000,
) -> tuple[int, float]:
    """Rungs needed so the WORST cut is inside its limit, and the crowding.

    `vias_for_current` answers the same question assuming every cut carries
    the same current, which is the thing a ladder does not do. Because adding
    rungs adds crowding, the count is a fixed point rather than a division,
    and it is solved by walking up from the uniform answer.

    Raises at `max_rungs` rather than returning it: past `lambda` the array
    is adding cuts that carry nothing, and the fix is a wider array or a
    second tap, not a longer one.
    """
    if per_rung < 1:
        raise ValueError("a rung needs at least one cut")
    lam = via_ladder_length(rung_ohm, series_ohm, layers)
    rungs = max(1, math.ceil(vias_for_current(current, per_via_ma) / per_rung))
    while rungs <= max_rungs:
        crowd = via_crowding(rungs, lam, feed)
        if current * 1e3 * crowd / (rungs * per_rung) <= per_via_ma:
            return rungs, crowd
        rungs += 1
    raise ValueError(
        f"no array up to {max_rungs} rungs carries {current * 1e3:.3f} mA at "
        f"{per_rung} cuts a rung: crowding outruns the cuts past lambda = "
        f"{lam:.2f} rungs -- widen the array or add a tap"
    )
