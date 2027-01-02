"""The tile's own supply stripes: what the project must draw, not what it clears.

`stripe_lanes` opens metal4-free corridors for these, and for a long time the
record said the platform would paint something into them. It does not. The
specification says "Power pins need to be vertical stripes on met4 layer" and
that a project saves "the resulting GDS file in the gds folder, and the LEF
file in the lef folder"; `magic_init_project.tcl` is offered as "a quick way
to get started" -- an init script a designer runs once to draw and label the
stripes, then builds on. Nothing runs at submission that could connect a
painted stripe to a project's own supplies, because nothing at submission
knows where they are.

Three facts already measured here point the same way, which is why this is a
correction rather than a guess: the analog templates declare `SPECIALNETS 2`
with **no geometry** and no supply among their pins
(`template.special_nets()`), the LEF the shuttle reads is the project's own,
and the extent rule exists so the tiles above and below can join -- none of
which works unless the geometry is ours.

So the tile draws them, and what that costs is stated rather than assumed:

  * **Where.** `stripe_lanes.STRIPE_X`, the corridor the DAC's lanes were cut
    to open. One declaration, so moving a stripe moves the lane, the gate and
    the drawn metal together.
  * **Which net on which stripe.** The platform's script lists
    `POWER_STRIPES { VDPWR 1um  VGND 4um }` -- supply first, ground second, by
    ascending x -- and this follows that ordering. It is a convention and not
    a rule, and it is worth following anyway: a reader comparing this tile
    against the platform's example should not have to notice a swap.
  * **How wide.** `stripe_lanes.STRIPE_WIDTH`, which is what this project's own
    electromigration budget asks of metal4 (`model/pdn.width_for_current`) and
    not the 1.2 um the process will etch. The platform's script draws 2.0, so
    the drawn figure here is wider than both and the narrower two are the ones
    a gate has to hold it against.
  * **How far.** The script runs every stripe y = 5 um to 220.76 um on a tile
    225.76 um tall, so 5 um clear at each end against a specification that
    allows 10. This uses the same inset at both ends, derived from the die
    rather than hard-coded, and the gate holds it to the specification's bound
    rather than to the script's habit.

**A stripe is a pin, and the pin is the whole stripe.** The specification says
the metal "can be larger or have a different shape, but the area defined as a
pin must comply with these constraints" -- so the declared pin cannot be the
small square a signal port gets here, because a square complies with none of
the extent rules. The pin rectangle and the drawn rectangle are the same
rectangle, which is what `port make` does to the box the script has just
painted.

What this module does not do is connect anything. A stripe drawn and a stripe
delivered are different claims, and this one is the first: the analog blocks'
`vdd`/`vss` and the macro's `VPWR`/`VGND` straps are still separate islands
after it runs. `tests/test_power_stripes.py` grades the geometry; connecting
it is graded by extraction, because a short to a supply is merged metal and
every DRC deck calls that clean (DD-20).
"""

from __future__ import annotations

import interface
import sky130
import stripe_lanes
import tinytapeout as tt

#: Net name per stripe, in the order `STRIPE_X` gives them. The platform's
#: own example lists the supply at the lower x and ground above it.
NETS = (tt.SUPPLY, tt.GROUND)

#: How far a stripe stops short of the die's bottom and top edges. The figure
#: the platform's script draws, which is half of what the specification
#: allows -- so a stripe drawn here satisfies the rule with 5 um to spare at
#: each end, and a reader who changes it has the bound to check against in
#: `tt.POWER_STRIPE_INSET_MAX`.
INSET = tt.POWER_STRIPE_INSET_DRAWN


#: The layer a stripe is on, by the name the router and the platform both
#: use for it. One declaration: `tinytapeout` states it because the
#: specification does, and nothing here restates it as a GDS number.
LAYER = tt.POWER_STRIPE_LAYER

#: Which analog net each stripe carries. The analog half calls its supplies
#: `vdd` and `vss`; the platform bonds `VDPWR` and `VGND`; the hardened macro
#: labels its own straps `VPWR` and `VGND`. Three vocabularies for two rails,
#: and this is the half of the mapping this project owns.
#:
#: Read from `interface.PLATFORM_RAIL` and inverted, rather than written out
#: again: the tile holds all three vocabularies at once and `reference` is the
#: one layer both `layout` and `sim` are allowed to read, so that is where the
#: table lives. `NETS` below is asserted against it, so a stripe order and a
#: rail mapping that disagree fail rather than drawing a supply onto ground.
ANALOG = {platform: net for net, platform in interface.PLATFORM_RAIL.items()}

#: How far a landing window stays inside the stripe's ends. A route reaching
#: a stripe puts a via3 on it, and a via3 at the very end of a stripe has its
#: metal4 enclosure running off the end -- so the window a router is offered
#: is the stripe shortened by more than that enclosure needs.
LANDING_MARGIN = 1.0


def _checked() -> dict:
    """`ANALOG`, after checking it names exactly the stripes `NETS` draws.

    The two are derived from different files -- `NETS` from `tinytapeout`'s
    platform names, `ANALOG` from `interface`'s rail table -- so they CAN
    disagree, and a disagreement is a stripe with no net or a net with no
    stripe. Either one silently drops a supply.
    """
    if set(ANALOG) != set(NETS):
        raise ValueError(
            f"the stripes draw {sorted(NETS)} and the rail table names "
            f"{sorted(ANALOG)}: one supply would go undrawn or unconnected"
        )
    return ANALOG


def landing(die_height: float, strip_top: float) -> dict[str, tuple[float, float, float, float]]:
    """The part of each stripe a route may land on, per analog net.

    **Not the whole stripe, and the difference is the macro.** A stripe runs
    the full die height, so two thirds of it lies over a hardened macro whose
    internals this project does not own; a via3 dropped there would put metal3
    in the middle of somebody else's placement. The window is therefore the
    stripe below the analog strip's top, which is the half of the tile whose
    geometry is ours.

    Keyed by the ANALOG net name, because that is what the router asks by.
    """
    out = {}
    for supply, (x0, y0, x1, y1) in geometry(die_height).items():
        top = min(y1, strip_top) - LANDING_MARGIN
        low = y0 + LANDING_MARGIN
        if top <= low:
            raise ValueError(f"{supply}'s stripe leaves no landing window below y {strip_top:.3f}")
        out[_checked()[supply]] = (x0, low, x1, top)
    return out


def geometry(die_height: float) -> dict[str, tuple[float, float, float, float]]:
    """Each supply's stripe as (x0, y0, x1, y1) in tile coordinates.

    Derived rather than tabulated: the x positions are the lane module's and
    the y span is the die's, so neither can drift from what the rest of the
    repository believes. Raises where the declaration itself is inconsistent,
    because a stripe too narrow or a die too short is a wrong drawing and not
    a wrong placement.
    """
    if len(NETS) != len(stripe_lanes.STRIPE_X):
        raise ValueError(
            f"{len(NETS)} supply name(s) against {len(stripe_lanes.STRIPE_X)} "
            "stripe position(s): every stripe carries exactly one net"
        )
    if stripe_lanes.STRIPE_WIDTH < tt.POWER_STRIPE_WIDTH_MIN - 1e-9:
        raise ValueError(
            f"a stripe is {stripe_lanes.STRIPE_WIDTH:.3f} um wide against the "
            f"platform's {tt.POWER_STRIPE_WIDTH_MIN:.3f} minimum"
        )
    if die_height <= 2 * INSET:
        raise ValueError(f"a die {die_height:.3f} um tall has no room for a {INSET} um inset")
    return {
        net: (x, INSET, x + stripe_lanes.STRIPE_WIDTH, die_height - INSET)
        for net, x in zip(NETS, stripe_lanes.STRIPE_X, strict=True)
    }


def spacing(die_height: float) -> float:
    """The narrowest gap between two stripes, for the caller that has to
    compare it against `METAL4_SPACING`. Reported rather than asserted here so
    the number appears in the run that draws them."""
    spans = sorted((x0, x1) for x0, _, x1, _ in geometry(die_height).values())
    # Ragged on purpose: pairs of neighbours, so the last stripe has no
    # successor and `strict` would raise on every call.
    gaps = (b[0] - a[1] for a, b in zip(spans, spans[1:], strict=False))
    return min(gaps, default=float("inf"))


def draw(cell, die_height: float) -> dict[str, tuple[float, float, float, float]]:
    """Paint every stripe into `cell`, each as metal, pin and one label.

    The pin rectangle is the drawn rectangle: see the module docstring. The
    label sits at the stripe's centre, which is a point inside the pin on
    every stripe this can produce, so it cannot stand proud of the metal it
    names -- the failure `dac_switch_route` guards for lanes narrower than a
    pin square.
    """
    # Imported here and not at the top: `tests/test_layers.py` bars a layout
    # module from importing the geometry package at module level, because a
    # test module that reaches it then cannot skip on a runner without it.
    import gdspy

    boxes = geometry(die_height)
    for net, (x0, y0, x1, y1) in sorted(boxes.items()):
        rect = [(x0, y0), (x1, y1)]
        cell.add(gdspy.Rectangle(*rect, layer=sky130.METAL4_GDS[0], datatype=sky130.METAL4_GDS[1]))
        cell.add(
            gdspy.Rectangle(
                *rect, layer=sky130.METAL4_PIN_GDS[0], datatype=sky130.METAL4_PIN_GDS[1]
            )
        )
        cell.add(
            gdspy.Label(
                net,
                ((x0 + x1) / 2, (y0 + y1) / 2),
                layer=sky130.METAL4_LABEL_GDS[0],
                texttype=sky130.METAL4_LABEL_GDS[1],
            )
        )
    return boxes


#: Name of the pseudo-block the tile router places these under, for
#: `pad_ports`' reason: `PLACE` offsets a port by its block's origin and a
#: stripe is already in tile coordinates, so the router puts it at (0, 0).
#:
#: The ports themselves are built in `scripts/route-two-layer.py` and not
#: here, because `tests/test_layers.py` makes `layout` and `sim` siblings --
#: neither may import the other -- and `Port` is `sim`'s. A script is in no
#: layer, so it is the one place that may hold both. The first attempt put
#: them in `crossing_nets` and the second put them here, and the layer gate
#: refused each in turn, correctly: what they are is a join between a piece
#: of this project's geometry and this project's netlist, which is what a
#: script is for.
STRIPES = "supply_stripes"
