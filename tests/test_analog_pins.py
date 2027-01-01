"""The analog pins, from the pad's declaration to the router's endpoint.

Three nets -- `vin`, `vref`, `vcm` -- leave the analog strip for `ua[0..2]`,
and before this branch the tile had **no `vin` net at all** while reporting
47 of 47 drawn. Nothing here was held by a test, so each of these is a gate
on one link of that chain, and each is written so it can fail.
"""

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
#: The drawn array, whose plates are what the corridor is measured against.
ARRAY_GDS = ROOT / "build/layout/cap_array.gds"
for part in ("tech", "reference", "model", "sim", "layout"):
    sys.path.insert(0, str(ROOT / part))

import crossing_nets  # noqa: E402
import floorplan  # noqa: E402
import pins  # noqa: E402
import sky130  # noqa: E402
import template  # noqa: E402

#: A DEF the parser should accept, written out rather than borrowed, so the
#: mutation below removes a rect from something whose parse is not in doubt.
ONE_PIN = """
UNITS DISTANCE MICRONS 1000 ;
PINS 1 ;
- ua[0] + NET ua[0] + DIRECTION INOUT + USE SIGNAL
  + LAYER met4 ( -450 -500 ) ( 450 500 )
  + PLACED ( 152260 500 ) N ;
END PINS
"""


def test_the_pin_parser_reads_each_pin_s_own_rectangle():
    (pin,) = template._pins_of(ONE_PIN, "a pin that declares its shape")
    assert (pin.x, pin.y) == (152.26, 0.5)
    assert pin.box == (-0.45, -0.5, 0.45, 0.5)
    assert pin.extent == pytest.approx((151.81, 0.0, 152.71, 1.0))


def test_a_pin_that_declares_no_rectangle_is_refused_rather_than_sized_zero():
    """The mutation this parser's count check exists to catch.

    An OPTIONAL rect group would have matched the `PLACED` point and
    returned a pin 0.0 x 0.0 um, which `pad_shapes` would have handed the
    router as a landing site of no cells -- the exact failure this branch
    already hit once, arriving silently instead of loudly.
    """
    without = ONE_PIN.replace("+ LAYER met4 ( -450 -500 ) ( 450 500 )", "+ LAYER met4")
    with pytest.raises(ValueError, match="1 pins and 0 were read"):
        template._pins_of(without, "a pin with no shape")


def test_every_analog_pin_is_a_net_the_router_is_asked_to_draw():
    """`vin` scored one reachable end and was never attempted.

    A net that was never attempted reads identically to one that was tried
    and lost, which is why this is asserted of all three rather than of the
    one that broke.
    """
    attempted = set(crossing_nets.crossings()) | set(crossing_nets.SETTLED)
    for net in pins.analog_pins():
        assert net in attempted, f"{net} is not a net any router would draw"


def test_each_analog_pin_has_exactly_one_pad_to_land_on():
    ports = crossing_nets.pad_ports()
    assert [p.net for p in ports] == sorted(pins.analog_pins())
    assert {p.terminal for p in ports} == {f"ua[{i}]" for i in range(len(pins.analog_pins()))}
    assert {p.block for p in ports} == {crossing_nets.PADS}
    # Read from `pins.UA`, so a reordering there moves the routes and this
    # follows it rather than restating an assignment that file calls
    # provisional.
    for port in ports:
        assert port.terminal == f"ua[{pins.UA.index(port.net)}]"


def test_a_pad_offers_the_router_metal_and_not_a_label_position():
    """The defect that failed all three pins with "no free metal near a port".

    `terminals()` builds a port's landing cells from its SHAPES. A point is
    zero cells, so a pad that is only a coordinate cannot be landed on at
    all -- and the router's refusal names the port, not the reason.
    """
    shapes = crossing_nets.pad_shapes()
    step = sky130.LAYOUT_GRID  # a lower bound on the router's own step
    for port in crossing_nets.pad_ports():
        by_layer = shapes(port)
        assert by_layer, f"{port.terminal} offers no metal at all"
        ((layer, rects),) = by_layer.items()
        assert layer == "met4"
        ((x0, y0, x1, y1),) = rects
        assert x1 - x0 > step and y1 - y0 > step, (
            f"{port.terminal} is {x1 - x0} x {y1 - y0} um, which rounds to no cells"
        )


def test_no_drawn_block_sits_on_top_of_an_analog_pad():
    """What the 1.0 um lift bought, held so it cannot be given back.

    Every pad is met4 at the die's bottom edge. `cap_array` spanned y 0
    before this branch, so all three sat inside it.
    """
    pads = [pin for pin in template.pins() if pin.name == "ua"]
    claimed = [p for p in pads if p.bit < len(pins.analog_pins())]
    assert claimed, "the template declares no ua pins"
    ceiling = max(p.extent[3] for p in claimed)
    for block in floorplan.drawn():
        x, y, _ = floorplan.PLACEMENT[block.name]
        w, h = block.drawn
        overlaps_x = any(x < p.extent[2] and p.extent[0] < x + w for p in claimed)
        if overlaps_x:
            assert y >= ceiling, f"{block.name} starts at y {y} and a pad reaches {ceiling}"


@pytest.mark.skipif(not ARRAY_GDS.exists(), reason="the array is not built in this checkout")
def test_the_band_under_the_array_holds_every_analog_pin_at_minimum_rules():
    """Why the lift is 1.0 um and not less.

    All three nets must run east past the array before they may turn north
    -- DD-13 bans routing over the plates -- so they share the band between
    the die edge and the array. Three met4 wires side by side need three
    widths and two spaces.

    THE CEILING IS THE PLATE, NOT THE BLOCK BOX, and the first version of
    this test used the box and failed on correct layout. met4 *below* a
    plate is not over it, and the array's own lowest met4 is higher still
    (1.695 in its own frame against the plates' 0.940), so what bounds the
    corridor is where `capm` starts -- which is measured off the drawn
    block here rather than recalled, because it is a property of the
    generator's output and not a constant.
    """
    db = pytest.importorskip("klayout.db")
    layout = db.Layout()
    layout.read(str(ARRAY_GDS))
    plates = db.Region(
        layout.top_cell().begin_shapes_rec(layout.layer(*sky130.MIM_GDS_PLATE))
    ).merged()
    assert not plates.is_empty(), "the array carries no MiM plates"
    ceiling = floorplan.PLACEMENT["cap_array"][1] + plates.bbox().bottom * layout.dbu
    n = len(pins.analog_pins())
    needed = n * sky130.METAL4_WIDTH_MIN + (n - 1) * sky130.METAL4_SPACING
    assert ceiling >= needed, (
        f"{n} met4 wires need {needed:.3f} um and the plates leave {ceiling:.3f}"
    )
