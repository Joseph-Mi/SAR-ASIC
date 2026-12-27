"""The block's ports: which nets, and that each pin is inside its metal.

Two claims, and the second is the one that has caught something here
before. **The order is the whole point and the set is not**: netgen
matches a top cell's pins by name and is blind to their order, while a
SPICE instance wires by position, so a port list whose set is right and
whose order is wrong draws correctly and simulates a different circuit.
This project has been bitten by that three times. And **a pin must sit
inside the shape it names** -- a pin hanging off the end of its own
metal was reported by the pin deck alone, with Magic and the other
three calling it clean.
"""

import functools
import os
import pathlib
import sys

import pytest

sys.path.insert(0, "layout")
sys.path.insert(0, "tech")
sys.path.insert(0, "sim")

gdspy = pytest.importorskip("gdspy")

import sky130  # noqa: E402

GDS = pathlib.Path("build/layout/phase_gen.gds")

needs_pdk = pytest.mark.skipif(
    not (
        os.environ.get("PDK_ROOT")
        and pathlib.Path(os.environ["PDK_ROOT"]).exists()
        and GDS.exists()
    ),
    reason="the ports need the process and a generated layout",
)

#: The label layers a port is written on, as against the li label
#: layer every gencell uses for its own terminals.
PORT_LABELS = frozenset({sky130.METAL4_LABEL_GDS, sky130.METAL1_LABEL_GDS})

#: Each pin layer and the drawing layer it has to sit inside.
INSIDE = {
    sky130.METAL4_PIN_GDS: sky130.METAL4_GDS,
    sky130.METAL1_PIN_GDS: sky130.METAL1_GDS,
}


@functools.cache
def _flat():
    """Read once and cached.

    gdspy keeps **one global cell registry**, so a second copy under
    the same name raises -- and the result has to be immutable, or a
    test that mutates it changes what the next one reads.
    """
    library = gdspy.GdsLibrary(infile=str(GDS))
    flat = library.cells["phase_gen"].copy("ports_flat", deep_copy=True).flatten()
    polygons = flat.get_polygons(by_spec=True)
    boxes = {
        spec: tuple(
            (poly[:, 0].min(), poly[:, 0].max(), poly[:, 1].min(), poly[:, 1].max())
            for poly in polygons.get(spec, [])
        )
        for spec in (*INSIDE, *INSIDE.values())
    }
    # **Only the port label layers.** Every gencell labels its own
    # D, G and S on the li label layer -- 253 labels in this block, of
    # which 7 are ports. A test that read them all would be asserting
    # what Magic's device generator writes.
    ports = tuple(
        label.text for label in flat.labels if (label.layer, label.texttype) in PORT_LABELS
    )
    return ports, boxes


def _boxes(spec):
    return _flat()[1][spec]


def _inside(pin, box) -> bool:
    return box[0] <= pin[0] and pin[1] <= box[1] and box[2] <= pin[2] and pin[3] <= box[3]


@needs_pdk
def test_the_ports_are_exactly_the_nets_the_netlist_declares():
    """No more and no fewer -- 23 internal nodes also reach metal4."""
    import analog

    labelled = set(_flat()[0])
    assert labelled == set(analog.generator_terminals()), (
        f"ports {sorted(labelled)} against the netlist's {sorted(analog.generator_terminals())}"
    )


@needs_pdk
def test_every_pin_sits_inside_the_metal_it_names():
    """The defect only the pin deck sees, asserted here as geometry."""
    for pin_spec, metal_spec in INSIDE.items():
        metal = _boxes(metal_spec)
        for pin in _boxes(pin_spec):
            assert any(_inside(pin, box) for box in metal), (
                f"a pin at {pin} on layer {pin_spec} is not inside any shape "
                f"of layer {metal_spec} -- it hangs off its own metal"
            )


@needs_pdk
def test_a_pin_moved_off_its_metal_would_be_caught():
    """The control: the same check, reading the other answer.

    Containment is satisfied trivially by a block with no pins, and by
    one whose metal is everywhere. Shifting each pin by a micrometre is
    what shows the check is reading the pin's position and not simply
    finding metal somewhere.
    """
    escaped = 0
    for pin_spec, metal_spec in INSIDE.items():
        metal = _boxes(metal_spec)
        for pin in _boxes(pin_spec):
            moved = (pin[0], pin[1], pin[2] + 1.0, pin[3] + 1.0)
            if not any(_inside(moved, box) for box in metal):
                escaped += 1
    assert escaped > 0, (
        "every pin is still inside some metal after being moved a whole "
        "micrometre, so this check cannot tell a placed pin from a stray one"
    )
