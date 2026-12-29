"""The forced-input glue, from its netlist through to its drawn ports.

`layout/tests/test_glue_place.py` holds the placer's arithmetic against
fabricated devices. This is where the same rule meets the netlist the benches
are measured on, and where the drawn block is asked the only question the tile
router cares about: can every terminal be found by name on metal it owns?

The block is the blocker it is because of the rename at its boundary.
`analog.dac_switch_nets` gives the DAC switches `bit_dac[k]` where the digital
half drives `dac_b[k]`, and `phi_dac` where the generator drives `phi_conv`.
Nothing drew the gates that perform that rename, so ten of the sixteen
digital-to-analog nets had an output port and no input port.
"""

from __future__ import annotations

import math
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / p) for p in ("tech", "reference", "model", "sim", "layout")]


def _glue_driver():
    """`scripts/glue-layout.py` is the driver, and it is a script, not a module."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "glue_layout", REPO / "scripts" / "glue-layout.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


import analog  # noqa: E402
import comparator_layout  # noqa: E402
import crossing_nets  # noqa: E402
import devices  # noqa: E402
import glue_cells  # noqa: E402
import glue_place as place  # noqa: E402
import phase_gen_place as logic  # noqa: E402
import sky130  # noqa: E402
from interface import N_BITS  # noqa: E402

GDS = REPO / "build" / "layout" / "glue.gds"


def body() -> list[str]:
    return [line for line in analog.force_glue_devices() if line.strip()]


def test_every_device_of_the_glue_lands_in_a_column_with_both_flavours():
    """Read off the real netlist, not off a miniature of it.

    The rule is `glue_place.column_of`, and what it has to survive is the
    block's four naming shapes at once: `for_orp0` (a NOR leg), `for_orip`
    (an inverter), `for_selt1n` (a taper stage, whose gate name already ends
    in a digit) and `for_q9n` (a per-bit inverter, likewise).
    """
    lines = body()
    held = place.columns(lines)
    assert sum(len(v) for v in held.values()) == len(lines)
    for gate, lines_of in held.items():
        found = {logic.flavour_of(line) for line in lines_of}
        assert found == {"p", "n"}, f"{gate} holds only {sorted(found)}"


def test_the_column_rule_halves_what_gate_of_would_make_of_this_block():
    """The control: `gate_of` is what the generator's own placer uses, and on
    this block it splits every NOR, so the comparison is the measurement."""
    lines = body()
    assert len(place.columns(lines)) < len(logic.gates(lines))


def test_the_slice_order_accounts_for_every_gate_the_netlist_has():
    """`slice_order` refuses an unknown gate, so this is the assertion that
    `SHARED` and `SLICE` still name what the circuit is made of."""
    lines = body()
    order = place.slice_order(sorted(place.columns(lines)))
    assert sorted(order) == sorted(place.columns(lines))
    assert len(order) == len(set(order))


def test_the_glue_renames_exactly_the_nets_the_dac_switches_are_given():
    """What makes this block the routing blocker, stated as the netlist has it.

    Not a list: the bus and the line are taken from `analog.dac_switch_nets`,
    which is where the rename is declared, so a rename added or dropped there
    fails here rather than leaving a port nobody drew.
    """
    renamed = {
        terminal: net for terminal, net in analog.dac_switch_nets().items() if terminal != net
    }
    assert renamed == {
        "phi_conv": "phi_dac",
        **{f"dac_b[{k}]": f"bit_dac[{k}]" for k in range(N_BITS)},
    }
    boundary = set(renamed) | set(renamed.values())
    assert boundary <= set(analog.force_glue_terminals())


def test_the_glue_is_reachable_by_name_without_being_on_the_sheet():
    """The registry that lets the router read its ports, and its control.

    The glue has a netlist and a layout and no sheet, so it cannot join
    `INSTANCES` -- that set is the sheet's, and a block in it with no instance
    fails `test_every_block_on_the_sheet_is_wired_as_declared`. The control is
    that it really is absent from `INSTANCES`: a registry that duplicated the
    sheet's would pass while asserting nothing.
    """
    assert "glue" not in crossing_nets.INSTANCES
    assert "glue" in crossing_nets.UNSHEETED
    wiring = crossing_nets.terminals("glue")
    assert list(wiring) == analog.force_glue_terminals()
    assert all(terminal == net for terminal, net in wiring.items())


@pytest.mark.skipif(not GDS.exists(), reason="glue.gds is not built")
def test_every_terminal_of_the_glue_is_labelled_on_its_own_metal_once():
    """The gate the router actually depends on.

    `crossing_nets.ports` probes the net under each label through a klayout
    extraction, so a label floating beside its wire rather than on it raises
    rather than being reported as a port. A port the router cannot see is the
    same as no port, which is the state this block existed to end.
    """
    pytest.importorskip("klayout.db")
    drawn = crossing_nets.ports("glue", GDS)
    assert sorted(p.terminal for p in drawn) == sorted(analog.force_glue_terminals())
    assert [p.terminal for p in drawn].count("phi_dac") == 1


@pytest.mark.skipif(not GDS.exists(), reason="glue.gds is not built")
def test_every_signal_terminal_of_the_glue_can_leave_the_block():
    """A port with no clear face is a port the tile router cannot reach.

    The supplies are exempt: they are labelled on their row's guard ring,
    which is the only metal either of them has, and the platform paints
    stripes for them rather than routing them.
    """
    pytest.importorskip("klayout.db")
    stuck = [
        p.terminal
        for p in crossing_nets.ports("glue", GDS)
        if p.terminal not in {"vdd", "vss"} and not any(p.escapes.values())
    ]
    assert not stuck, f"these terminals reach no face of the block: {stuck}"


def test_drawing_the_glue_as_cells_keeps_every_transistor_width():
    """Folding a wide device into fingers must not change the circuit.

    Per gate and flavour, the fingers drawn add up to the widths the netlist
    states, and no finger is narrower than the process draws.
    """
    drawn = analog.force_glue_devices(scheme=analog.NonOverlap(devices=devices.Sky130("tt")))
    netlist = "\n".join(line for line in drawn if line.strip())
    found = comparator_layout.devices_from(netlist)
    for name, cell in glue_cells.cells_of(found).items():
        for kind, fingers in (("n", cell.n), ("p", cell.p)):
            stated = sum(
                d.total_width
                for d in found
                if d.kind == kind and place.column_of("X" + d.name) == name
            )
            assert sum(f.width for f in fingers) == pytest.approx(stated), (name, kind)
            assert min(f.width for f in fingers) >= sky130.W_MIN - 1e-9, (name, kind)


def test_a_cut_is_only_crowded_by_a_cut_on_its_own_layer():
    """The rule that made the block undrawable, held as arithmetic.

    An access node is contacted with `MCON_GDS` and a z transition with
    `VIA1_GDS`. sky130 states a spacing between two mcons and between two
    via1s and none at all between an mcon and a via1, so `own_faults` asks
    each population about itself. Asking them as one refused a via beside the
    very pin that via was reaching -- a pin cannot move, so the refusal could
    never be satisfied and the router ran out of iterations: measured, 18 of
    18 (rows, seed) trials failed before this split and 8 of 8 converge after
    it, every residual fault having been an mcon against a via1.

    Drawn, the two configurations are the control for each other: a via1 one
    grid step from another via1 fires `via.2` on the BEOL deck, and a via1
    one grid step from an mcon is clean on all five.
    """
    # a net with one pin, and a path that vias one step away from it
    pin = (0, 10, 10)
    path = [(0, 10, 10), (0, 11, 10), (1, 11, 10)]
    assert glue_cells.cut_layers([path], [pin]) == ({(10, 10)}, {(11, 10)})
    assert glue_cells.own_faults([path], [pin]) == []

    # two vias of one net a step apart: a real via.2 violation
    crowded_vias = [[(0, 10, 10), (1, 10, 10)], [(0, 11, 10), (1, 11, 10)]]
    assert glue_cells.own_faults(crowded_vias, []), "via1 beside via1 must be a fault"

    # two pins a step apart: a real mcon spacing violation
    assert glue_cells.own_faults([], [(0, 10, 10), (0, 11, 10)]), "mcon beside mcon must be a fault"


def test_the_spacing_between_two_cuts_on_the_grid_is_a_violation_both_ways():
    """Why `crowded` tests the eight neighbours and not the four.

    Both populations are squares and the grid is 0.24, so the nearest
    approach of a diagonal pair is corner to corner. Against sky130's own
    figures every one of the eight is short of the rule, which is the reason
    the diagonal is included -- not a safety margin.
    """
    diagonal = math.hypot(glue_cells.GRID, glue_cells.GRID)
    for side, spacing in (
        (sky130.MCON_SIDE, sky130.MCON_SPACING),
        (sky130.VIA1_SIDE, sky130.VIA1_SPACING),
    ):
        gap = glue_cells.GRID - side
        assert gap < spacing, (side, spacing, gap)
        corner = math.hypot(gap, gap)
        assert corner < spacing, (side, spacing, corner)
    # and two steps apart clears it, which is what makes the fault escapable
    assert 2 * glue_cells.GRID - sky130.MCON_SIDE > sky130.MCON_SPACING
    assert diagonal > glue_cells.GRID


@pytest.fixture(scope="module")
def shipped():
    """The block the driver ships, routed once for the tests that need it.

    Routed rather than read, for the reason the first of those tests gives,
    and routed once because it is a minute: two tests that each build it
    are two minutes of pull request to answer one question about one block.
    """
    pytest.importorskip("gdspy")
    driver = _glue_driver()
    drawn = analog.force_glue_devices(scheme=driver.scheme())
    found = comparator_layout.devices_from("\n".join(line for line in drawn if line.strip()))
    return driver, glue_cells.build(
        found,
        analog.force_glue_terminals(),
        driver.faces(),
        driver.ROWS,
        top="glue",
        margin=driver.MARGIN,
        channel=driver.CHANNEL,
        port_order={"top": driver.top_order()},
    )


def test_the_block_the_driver_ships_still_routes(shipped):
    """The gate that was missing, and the reason the defect above shipped.

    Every other drawn-block test here is `skipif(not GDS.exists())`, so a
    generator that converges on nothing writes no file and the suite reads
    clean -- which is what happened: `make glue-layout` failed 18 of 18
    (rows, seed) trials on main and no gate disagreed. A skip no other gate
    covers is not a skip, it is a test that does not exist.

    So this routes the block itself rather than reading a file, at the row
    count the driver ships rather than at a count named here, and it needs
    gdspy and no PDK -- the router is arithmetic on a netlist of device
    names. It costs about a minute, which is what the only question this
    layout has to answer is worth.

    The other row counts are a measurement and not a gate: 2, 3 and 5 route
    to 370.3, 360.3 and 385.4 um2 against this count's 368.0 -- all four
    before the face was ordered, which is the comparison that was being
    made and is recorded that way in `docs/glue-layout.md`. Routing them
    again costs four minutes a pull request to re-establish a figure that
    only moves when the router does.

    The size here is the ordered block's, so it is 23.120 tall where the
    unordered one is 20.240: the fan-out channel `scripts/glue-layout.py`
    measures is 12 grid rows of metal1 between the cells and the face, and
    the width is unchanged at 18.180.
    """
    _driver, built = shipped
    assert (round(built.width, 3), round(built.height, 3)) == (18.180, 23.120)


#: What the top face presented before it was ordered, left to right, as the
#: control for the crossing count below. Measured, not invented: this is the
#: order `make glue-layout` drew when the face predicate accepted any column
#: of the top row.
SCRAMBLED = (
    "force_hi",
    "dac_b[0]",
    "dac_b[9]",
    "dac_b[1]",
    "force_en",
    "dac_b[2]",
    "dac_b[5]",
    "dac_b[8]",
    "dac_b[6]",
    "dac_b[7]",
    "dac_b[3]",
    "dac_b[4]",
)


def crossings(have, want) -> int:
    """How many pairs of nets must cross between two faces.

    Two faces presenting the same nets in different orders force exactly one
    crossing per inverted pair, whatever the router does in between -- so
    this is a lower bound on the tile's crossings at this boundary and not a
    property of any particular route.
    """
    rank = {net: k for k, net in enumerate(want)}
    return sum(
        1
        for a in range(len(have))
        for b in range(a + 1, len(have))
        if rank[have[a]] > rank[have[b]]
    )


def test_the_crossing_count_sees_the_order_this_replaced():
    """The control, so that a zero below is a measurement and not a blind count.

    A metric that cannot report a large number is indistinguishable from one
    that reports nothing, and this repository has believed such a number
    twice. `SCRAMBLED` is what the face really presented, so the same
    function that grades the drawn block has to read 36 crossings of a
    possible 66 on it -- and nothing on its own order.
    """
    want = _glue_driver().top_order()
    assert sorted(SCRAMBLED) == sorted(want), "the control is not over the same twelve nets"
    assert crossings(SCRAMBLED, want) == 36
    assert crossings(want, want) == 0


def test_an_ordered_face_gives_every_port_a_band_of_its_own():
    """`ordered_bands` is what makes the order a property of the goal.

    Disjoint and ascending, because that is the order itself; at least two
    steps wide, because the router claims a 3x3 halo around every node it
    uses, so two ports one step apart are in conflict and the negotiation
    would end up deciding the order at the band boundaries. And a face too
    narrow for the ports asked of it is refused rather than squeezed, which
    is the control: the alternative is bands of one step that silently stop
    ordering anything.
    """
    names = [f"n{k}" for k in range(12)]
    bands = glue_cells.ordered_bands(names, 3, 77)
    assert [bands[n] for n in names] == sorted(bands[n] for n in names)
    for name, (low, high) in bands.items():
        assert high - low + 1 >= 2, f"{name} got a band of one step"
    for a, b in zip(names, names[1:], strict=False):
        assert bands[a][1] < bands[b][0], f"{a} and {b} share a step"
    with pytest.raises(SystemExit, match="ordered ports want"):
        glue_cells.ordered_bands(names, 3, 20)


def test_the_top_face_presents_its_ports_in_the_macros_pin_order(shipped):
    """Zero crossings at the boundary the glue exists to serve.

    The glue's twelve top ports face the hardened macro's twelve bottom
    pins, and before this they were in two unrelated orders -- 36 of the 66
    pairs inverted, every one of them a crossing the tile router had to
    find a layer and a via pair for. The order is not written down at
    either end: the macro's is read from the pin template it was hardened
    from, and the glue's is what the drawn block emits.

    This routes the block rather than reading the committed GDS, for the
    reason `test_the_block_the_driver_ships_still_routes` gives: a
    generator that converges on nothing writes no file, and a suite of
    `skipif(not GDS.exists())` reads clean.
    """
    driver, built = shipped
    top = {net: x for net, (face, x, _y) in built.ports.items() if face == "top"}
    want = driver.top_order()
    assert set(top) == set(want)
    have = sorted(top, key=lambda net: top[net])
    assert have == want, f"the face presents {have}"
    assert crossings(have, want) == 0
