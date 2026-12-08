"""The top switch's sheet, against the netlist its benches are built on.

One transistor, so the element comparison is short and the things worth
asserting are the ones a short comparison does not reach.

The boundary is the first. A net keeps its name from the wire it was drawn
on, so a sheet that has lost a port symbol netlists exactly the same element
and declares a different block -- which is how `sar_analog.sym` once
published its pins in the order they looked best and an instance of it tied
the strobe to the sampling phase. The port list is therefore asserted on its
own, and so is the order of the symbol's own records, because a SPICE
instance wires by position.

The second is that this device's three nets are not interchangeable even
though a MOS switch conducts both ways. `top` is the floating plate and
`vcm` is driven, which is what decides where the channel charge goes when it
opens (DD-11) and which side the layout has to shield (DD-13); `phi_top` is
the phase whose entire purpose is that this switch lets go before the input
switches do. A sheet with any two of them swapped draws correctly.
"""

from __future__ import annotations

import re
import shutil

import pytest

import analog
import sheet
import top_switch

needs_xschem = pytest.mark.skipif(shutil.which("xschem") is None, reason="xschem not on PATH")

#: One terminal record in a symbol file, in the order the records appear --
#: which is the order an instance of the symbol wires its pins.
TERMINAL = re.compile(r"^B\s+\S+(?:\s+\S+){4}\s+\{name=(?P<name>\S+)\s+dir=(?P<dir>\w+)", re.M)

#: A port the editor declares on a netlisted sheet, whichever way it points.
PORT_RECORD = re.compile(r"^\*\.(?:io|i|o)pin (\S+)", re.M)


@pytest.fixture(scope="module")
def netlisted(tmp_path_factory) -> str:
    """The committed sheet as the editor netlists it."""
    if not top_switch.SHEET.exists():
        pytest.skip(f"{top_switch.SHEET.name} not drawn yet")
    return sheet.netlist(top_switch.SHEET.name, tmp_path_factory.mktemp("top_switch"))


@needs_xschem
def test_the_sheet_is_the_switch_the_benches_simulate(netlisted):
    """Model, terminals in order, and every geometry parameter.

    `ad`, `as`, `pd` and `ps` are in here and are not decoration: they are
    the junction areas and perimeters the netlister computes from the finger
    split, and they are the quantity the open finding about `nf` is about. A
    sheet that drew one two-finger device instead of two parallel
    single-finger ones would land here, which is the point -- it would be a
    decision and not a redraw.
    """
    drawn = sheet.compared(netlisted)
    expected = sheet.compared("\n".join(analog.top_switch_devices(top_switch.DRAWN_WITH)))
    assert drawn == expected


@needs_xschem
def test_the_sheet_declares_exactly_the_blocks_terminals(netlisted):
    """The check the element comparison cannot make.

    A port symbol dropped from the sheet leaves the net named by the wire it
    was drawn on, so the elements still match and the block's boundary has
    quietly changed. The bulk is the one at risk here: its pin sits between
    the two vertical runs, so it is named where it stands and declared
    separately, and nothing but this would notice if the declaration went.
    """
    assert set(PORT_RECORD.findall(netlisted)) == set(analog.top_switch_terminals())


def test_the_symbols_pin_order_is_the_blocks_terminal_order():
    """A symbol's port order is the order of its pin records, and an instance
    wires by position -- so this is electrical and not a drawing choice."""
    records = [m.group("name") for m in TERMINAL.finditer(top_switch.SYMBOL.read_text())]
    assert records == analog.top_switch_terminals()


@needs_xschem
def test_the_gate_is_the_phase_that_opens_first(netlisted):
    """DD-11's ordering rests on this gate, because the generator's
    off-detector watches this very line to know the switch is really off."""
    call = next(iter(sheet.calls(netlisted).values()))
    assert call.nets["G"] == "phi_top"


@needs_xschem
def test_the_plate_is_on_the_drain_and_the_driven_node_on_the_source(netlisted):
    """Not a formality: `top` floats and `vcm` is driven, and swapping them
    draws an identical page."""
    call = next(iter(sheet.calls(netlisted).values()))
    assert call.nets["D"] == "top"
    assert call.nets["S"] == "vcm"
    assert call.nets["B"] == "vss"


@pytest.mark.parametrize(
    "old, new, complaint",
    [
        ("Xtop top ", "Xtop stray ", "does not bring out"),
        ("nfet_01v8", "pfet_01v8", "NMOS passes well"),
        # On vcm and not on some net the block has never heard of: an
        # undeclared net trips the terminal guard first, so that mutation
        # would never reach this one. The plausible miswiring is a gate tied
        # to a node the block really does bring out.
        (" phi_top ", " vcm ", "not phi_top"),
    ],
)
def test_the_generator_refuses_a_switch_that_is_not_this_one(monkeypatch, old, new, complaint):
    """Each guard is given the pathology it exists to catch.

    The pathologies are made by editing the real netlist line rather than by
    writing a short one here, so each differs from the true switch in
    exactly the one way under test and in nothing else -- a hand-written
    line would also be missing the junction geometry, and would then fail
    for that instead and look like a pass.

    Without these guards the generator would draw whatever the netlist said
    and the element comparison would agree with it, because both sides come
    from the same line.
    """
    real = analog.top_switch_devices(top_switch.DRAWN_WITH)[0]
    assert old in real, f"{old!r} is not in the netlist line any more, so this mutation is stale"
    monkeypatch.setattr(analog, "top_switch_devices", lambda scheme=None: [real.replace(old, new)])
    with pytest.raises(ValueError, match=complaint):
        top_switch.check()


def test_a_switch_of_more_than_one_device_is_refused(monkeypatch):
    """The sheet places one device. If the netlister ever splits the top
    switch across separate lines -- which is what it does for width today,
    one `m=` short of doing it for real -- this is a different drawing."""
    one = analog.top_switch_devices(top_switch.DRAWN_WITH)[0]
    monkeypatch.setattr(
        analog, "top_switch_devices", lambda scheme=None: [one, one.replace("Xtop", "Xtop2")]
    )
    with pytest.raises(ValueError, match="netlists as 2 devices"):
        top_switch.check()


def test_the_sheet_and_symbol_are_committed():
    """A generated sheet still has to be in the tree: it is what LVS is
    handed, and a reader cannot review a file that regenerates on demand."""
    assert top_switch.SHEET.exists(), f"{top_switch.SHEET} is missing; run `make schematic`"
    assert top_switch.SYMBOL.exists(), f"{top_switch.SYMBOL} is missing; run `make schematic`"
