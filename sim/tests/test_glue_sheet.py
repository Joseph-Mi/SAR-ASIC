"""The forced-input glue's sheet, against the netlist its benches are built on.

`xschem/glue.sch` is DFT mode 4 as a drawing, held to `sim/analog.py` the way
the generator's sheet is: the editor netlists it back and every device is
compared -- model, terminals in order, geometry.

**What this sheet has that the others do not is ten identical rows**, and
identical rows are where a drawing can be wrong while looking right. So the
row a cell goes in is derived from the bit in its name (`glue._bit_rows`)
rather than written out, which makes a transposition inexpressible rather
than merely absent.

`test_every_bit_is_gated_by_its_own_bus_bit_and_no_other` is the check on
top of that, and what it adds over the device comparison was measured rather
than assumed -- because the first version of this docstring asserted the
comparison "cannot" catch a transposition, and it can:

    two bus labels swapped in the sheet       both tests fail
    two bits swapped in `force_glue_devices`,
      the sheet regenerated from it           only this test fails

The second row is the one that matters. The comparison is sheet against
netlist, so when the netlist itself is wrong the sheet agrees with it and
nine of ten tests pass; this test is netlist against the naming convention,
and bit `k`'s chain has to begin at `dac_b[k]` and end at `bit_dac[k]`
whatever either side says.
"""

from __future__ import annotations

import re
import shutil

import pytest

import analog
import glue
import sheet
from devices import pdk_library

needs_xschem = pytest.mark.skipif(shutil.which("xschem") is None, reason="xschem not on PATH")
needs_pdk = pytest.mark.skipif(not pdk_library().exists(), reason="sky130 model library not found")

#: One terminal record in a symbol file, in the order the records appear --
#: which is the order an instance of the symbol wires its pins.
TERMINAL = re.compile(r"^B\s+\S+(?:\s+\S+){4}\s+\{name=(?P<name>\S+)\s+dir=(?P<dir>\w+)", re.M)

#: Where each kind of terminal sits in a device line, once it is parsed. An
#: inverter's NMOS has the gate's output on its drain, which is what makes
#: `DRAIN` readable as "what this gate drives" below.
DRAIN = 0
GATE = 1


@pytest.fixture(scope="module")
def netlisted(tmp_path_factory) -> str:
    """The committed sheet as the editor netlists it."""
    if not glue.SHEET.exists():
        pytest.skip(f"{glue.SHEET.name} not drawn yet")
    return sheet.netlist(glue.SHEET.name, tmp_path_factory.mktemp("glue"))


@pytest.fixture(scope="module")
def drawn(netlisted) -> dict[str, tuple]:
    return sheet.compared(netlisted)


@pytest.fixture(scope="module")
def built() -> dict[str, tuple]:
    return sheet.compared("\n".join(analog.force_glue_devices(scheme=glue.DRAWN_WITH)))


@needs_xschem
@needs_pdk
def test_the_sheet_holds_exactly_the_devices_the_benches_build(drawn, built):
    """A device on one side and not the other, by name."""
    assert set(drawn) == set(built)


@needs_xschem
@needs_pdk
def test_every_device_is_the_same_device_on_the_same_nets(drawn, built):
    """Model, terminals in order, and geometry, device by device.

    In order rather than as a set, because the two FET symbols are drawn
    opposite ways round -- a sheet built from one flavour's pin positions
    swaps the other's drain and source, which draws right and is wrong.
    """
    for name in sorted(built):
        assert drawn[name] == built[name], f"{name} differs"


@needs_xschem
@needs_pdk
def test_no_gate_is_held_at_a_rail(drawn):
    """Every transistor's gate reads a signal, which in this circuit they all
    do: nothing here is tied off, so a gate on a rail is a short that drew
    correctly. The defect the generator's first drawing had, asserted of the
    circuit rather than of the instance."""
    for name, (_, terminals, _) in sorted(drawn.items()):
        assert terminals[GATE] not in glue.RAILS, f"{name}'s gate sits on {terminals[GATE]}"


@needs_xschem
@needs_pdk
def test_every_bit_is_gated_by_its_own_bus_bit_and_no_other(drawn):
    """Bit `k` reads `dac_b[k]` and drives `bit_dac[k]`, read from the sheet.

    The two ends of each bit's chain, matched against the index in the cell's
    own name -- so this holds even where the device comparison agrees with a
    wrong netlist, which the module docstring's second mutation measures.
    """
    for k in range(analog.N_BITS):
        _, reads, _ = drawn[f"for_b{k}n"]
        assert reads[GATE] == f"dac_b[{k}]", f"bit {k}'s input inverter reads {reads[GATE]}"
        _, drives, _ = drawn[f"for_q{k}n"]
        assert drives[DRAIN] == f"bit_dac[{k}]", f"bit {k}'s output inverter drives {drives[DRAIN]}"


@needs_xschem
@needs_pdk
def test_nothing_on_the_sheet_floats(netlisted, built):
    """Every net reaches at least two terminals, or is one of the block's own.

    The editor exits 10 when something floats, but that is a flag and not a
    name. This says which net.
    """
    counted: dict[str, int] = {}
    for _, terminals, _ in built.values():
        for net in terminals:
            counted[net] = counted.get(net, 0) + 1
    reached: dict[str, int] = {}
    for _, terminals, _ in sheet.compared(netlisted).values():
        for net in terminals:
            reached[net] = reached.get(net, 0) + 1
    once = {net for net, count in reached.items() if count == 1}
    assert once <= set(analog.force_glue_terminals()), f"{sorted(once)} reach one terminal"
    assert reached == counted, "the sheet's nets do not reach what the netlist's do"


@needs_xschem
def test_the_sheet_declares_exactly_the_blocks_terminals(netlisted):
    """The boundary, in the order an instance of the symbol would wire it.

    Joined first, because the editor wraps the header onto a `*+` line once
    it is long enough -- and at twenty-six terminals this one is. Read
    unjoined it reports fourteen ports in the right order, which is a subset
    and looks like a shorter block rather than a wrapped line.
    """
    header = re.search(
        r"^\*\*\.subckt\s+(?P<name>\S+)\s+(?P<ports>.+)$", sheet.joined(netlisted), re.M
    )
    assert header is not None, "the editor wrote no subcircuit header"
    assert header["name"] == analog.FORCE_GLUE_NAME
    assert header["ports"].replace(",", " ").split() == analog.force_glue_terminals()


def test_the_symbol_declares_exactly_the_blocks_terminals_in_order():
    """A symbol's port order is the order of its pin records, and a SPICE
    instance wires by position, so this is electrical and not cosmetic: a
    symbol ordered otherwise hands the DAC switches a supply."""
    if not glue.SYMBOL.exists():
        pytest.skip(f"{glue.SYMBOL.name} not generated yet")
    records = [
        (found["name"], found["dir"]) for found in TERMINAL.finditer(glue.SYMBOL.read_text())
    ]
    directions = glue._directions()
    assert records == [(name, directions[name]) for name in analog.force_glue_terminals()]


def test_the_symbol_is_the_generators_current_output():
    """It carries the interface and no arrangement, so it is generated in
    every stage and the committed file is held to the generator."""
    if not glue.SYMBOL.exists():
        pytest.skip(f"{glue.SYMBOL.name} not generated yet")
    assert glue.SYMBOL.read_text() == glue.symbol()


@needs_pdk
def test_every_gate_the_netlist_builds_is_placed_once():
    """The arrangement against the circuit, without the editor.

    `glue._columns` refuses a cell the netlist does not build and a cell the
    drawing does not place, so this is that refusal exercised rather than
    trusted -- and it is what would fail if a bit were added to the bus and
    the rows did not follow.
    """
    built = glue.cells(glue.DRAWN_WITH)
    places = glue._columns(glue.DRAWN_WITH)
    assert set(places) == set(built)

    # Four cells a bit -- the bus bit inverted, gated twice, inverted out --
    # and whatever the three shared rows hold, counted from the drawing
    # rather than stated, so this is the circuit's shape against the
    # arrangement and not arithmetic restating itself.
    shared = sum(len(row) for _, row in glue.SHARED)
    assert len(built) == shared + 4 * analog.N_BITS
    assert [len(row) for _, row in glue._bit_rows(analog.N_BITS)] == [4] * analog.N_BITS


@needs_pdk
def test_a_cell_the_drawing_does_not_place_is_refused():
    """The control for the refusal above, in both directions."""
    rows = glue.SHARED
    try:
        glue.SHARED = rows[:-1]
        with pytest.raises(ValueError, match="gates this drawing does not place"):
            glue._columns(glue.DRAWN_WITH)
        glue.SHARED = (*rows, ("invented", ("for_nosuchgate",)))
        with pytest.raises(ValueError, match="places gates the glue does not have"):
            glue._columns(glue.DRAWN_WITH)
    finally:
        glue.SHARED = rows
