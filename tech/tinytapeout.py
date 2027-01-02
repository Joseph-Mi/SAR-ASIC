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
#: sources outside share one node on the board.
#:
#: These are the specification's names. The vendored DEF calls the 1.8 V rail
#: `VPWR` instead, which reads as two upstream repositories contradicting each
#: other and is not one, because the DEF does not place power at all:
#:
#:   * all four analog templates declare `SPECIALNETS 2 ;` -- `VGND + USE
#:     GROUND` and `VPWR + USE POWER` -- with **no geometry** under either
#:     name, and **no supply among the 51 `PINS`**. Both halves are read out
#:     of the file by `template.special_nets()` and `template.pins()` rather
#:     than trusted here, and asserted in `tech/tests/test_template.py`.
#:   * the platform's own Magic script is where the names on the drawn metal
#:     come from. It reads the template for what its comment calls "the pin
#:     positions", then paints met4 and labels it itself, from
#:     `POWER_STRIPES { VDPWR 1um  VGND 4um }` with `VAPWR` on a commented
#:     line for the 3.3 V templates.
#:
#:     **It is an init script, not a submission step, and reading it as the
#:     latter was wrong.** The specification offers it as "a quick way to get
#:     started" and then says a project saves "the resulting GDS file in the
#:     gds folder, and the LEF file in the lef folder" -- so a designer runs
#:     it once to draw and label the stripes and builds on them. Nothing at
#:     submission could do this instead, because nothing at submission knows
#:     where a project's own supplies are; and the LEF the shuttle reads is
#:     the project's, written from those ports. The local reading of it is
#:     corroborated by the line below it: a template declaring power with no
#:     geometry is a template that expects the geometry from the project.
#:     `layout/power_stripes.py` draws them and says what it costs.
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
#: above; met5 is the platform's own grid and is not a project's to use.
POWER_STRIPE_LAYER = "met4"

#: Narrowest a supply stripe may be drawn, micrometres. The specification's
#: bound; the platform's script draws 2.0 and says so beside it.
POWER_STRIPE_WIDTH_MIN = 1.2

#: How far from the tile's top and bottom edge a stripe may stop,
#: micrometres -- it has to start within this of the bottom and reach within
#: this of the top, so that the tile above and below can join it. The
#: specification's bound.
POWER_STRIPE_INSET_MAX = 10.0

#: What the platform's own script actually draws, read from it rather than
#: from the specification: `magic_init_project.tcl` on the `tt10` branch of
#: `tt-support-tools` (the file 404s on `main`). It runs every stripe from
#: y = 5 um to y = 220.76 um, hard-coded, for every template -- so a project
#: clearing only the specification's 10 um leaves the bottom and top 5 um
#: unchecked, and the stripe is painted there regardless.
POWER_STRIPE_INSET_DRAWN = 5.0

#: Width that script sets, micrometres. Its own comment beside the value
#: records the 1.2 minimum above, so the platform draws comfortably over it.
POWER_STRIPE_WIDTH_DRAWN = 2.0

#: **The x positions are the project's to choose, not the platform's.** The
#: script's `POWER_STRIPES { VDPWR 1um  VGND 4um }` is a list of *net name and
#: x position* -- the 1 and 4 are coordinates, and the width is the separate
#: value above -- with the comment "You can add additional power stripes for
#: each net, as needed". So the defaults are an example's placement and not a
#: platform requirement, and a project may put its stripes wherever its own
#: routing leaves room, as many as it likes, subject only to the rules above.
#:
#: Worth stating here because the local record of it was one second-hand
#: comment quoting `{ VDPWR 1um  VGND 4um }` beside a note that the script
#: "draws 2.0", which read as a contradiction and is not one: they are
#: different parameters. Reading 1 um as a width would have had this project
#: clearing a lane too narrow for the stripe the platform paints, and reading
#: the positions as fixed would have had it opening lanes at the tile's left
#: edge instead of where its own blocks make a lane cheap.
POWER_STRIPES_ARE_THE_PROJECTS_TO_PLACE = True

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
