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

import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / p) for p in ("tech", "reference", "model", "sim", "layout")]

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
