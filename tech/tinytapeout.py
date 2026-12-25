"""What the TinyTapeout platform gives an analog project at its pins.

Contract: facts of the platform, from its analog specification, that more than
one layer needs. Nothing here depends on anything else in the repository.
Each is the specification's bound, not a typical value: a design that works
at the bound works on every chip the platform promises.
"""

from __future__ import annotations

#: The supplies the platform's Verilog template declares as ports, and the
#: ground both halves share. There is one ground and no analog counterpart to
#: it: an analog return is the tile's own ground, star-routed inside, and the
#: sources outside share one node on the board (`docs/topology.md`).
#:
#: These are the specification's names. The vendored DEF calls the 1.8 V rail
#: `VPWR` instead, which was recorded here for months as two upstream
#: repositories contradicting each other, to be settled against the shuttle at
#: submission. It is not a contradiction, and the resolution is that the DEF
#: does not place power at all:
#:
#:   * all four analog templates declare `SPECIALNETS 2 ;` -- `VGND + USE
#:     GROUND` and `VPWR + USE POWER` -- with **no geometry** under either
#:     name, and **no supply among the 51 `PINS`**. Both halves are read out
#:     of the file by `template.special_nets()` and `template.pins()` rather
#:     than trusted here, and asserted in `tech/tests/test_template.py`.
#:   * the platform's own Magic script is what puts supplies on a submitted
#:     layout. It reads the template for what its comment calls "the pin
#:     positions", then paints met4 and labels it itself, from
#:     `POWER_STRIPES { VDPWR 1um  VGND 4um }` with `VAPWR` on a commented
#:     line for the 3.3 V templates.
#:
#: So `VPWR` never reaches a layout, and nothing downstream has to choose: the
#: Verilog ports, the specification's pin list and the labels on the drawn
#: metal are one set of names. The DEF's is vestigial -- it is the sky130
#: standard cells' own rail name, which is what a digital tile's PDN is built
#: from and what this analog template inherited.
#:
#: Worth keeping because it is the same error shape as `capm.11` and the MiM's
#: area rule: a name found in the authoritative-looking file, correct for the
#: layer it came from and wrong for the one it was read into. The check that
#: it stays resolved is that power here is a name without geometry, which is
#: why that is parsed on every run instead of remembered.
GROUND = "VGND"
SUPPLY = "VDPWR"

#: The second, 3.3 V analog supply. A project asks for it and must then use a
#: different template; this one does not, every device in it being a 1.8 V
#: core device. The templates that carry it do not declare it either -- the
#: 3.3 V DEFs have the same two special nets as the 1.8 V ones -- so it is the
#: specification's name and the Magic script's, like the other two.
SUPPLY_ANALOG = "VAPWR"

#: What a project must draw for each supply, because the template does not.
#: Vertical stripes on this layer, spanning the tile, labelled with the names
#: above; met5 is the platform's own grid and is not a project's to use
#: (`docs/floorplan.md`).
POWER_STRIPE_LAYER = "met4"

#: Narrowest a supply stripe may be drawn, micrometres. The specification's
#: bound; the platform's script draws 2.0 and says so beside it.
POWER_STRIPE_WIDTH_MIN = 1.2

#: How far from the tile's top and bottom edge a stripe may stop,
#: micrometres -- it has to start within this of the bottom and reach within
#: this of the top, so that the tile above and below can join it. The
#: specification's bound again: the script insets 5.0 from a 225.76 um tile,
#: which is inside it twice over.
POWER_STRIPE_INSET_MAX = 10.0

#: Series resistance between an analog pad and the project's pin, ohms: the
#: analog switch, the bond wire and the trace. The specification gives an
#: upper bound.
R_PIN = 500.0

#: Capacitance an analog pin presents, farads. It sits at the pad, outside the
#: series resistance, so it loads whatever drives the pin rather than adding to
#: what the pin charges through that resistance.
C_PIN = 5e-12

#: Current a pin may carry, amps. Applies to the analog pins and to a digital
#: pin's drive alike.
I_PIN = 4e-3

#: Supply current, amps, that drops the on-chip supply by V_PDN_DROP volts
#: through the power network. A budget for everything the project switches at
#: once, not a limit on any one device.
I_PDN_DROP = 20e-3
V_PDN_DROP = 0.1
