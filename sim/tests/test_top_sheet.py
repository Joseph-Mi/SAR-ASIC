"""The analog block's own sheet, against the netlist its benches are built on.

`xschem/sar_analog.sch` is the tile's analog half as a drawing. It is drawn by
hand -- there is no generator for it, because above the device level a sheet is
a block diagram and a block diagram is a drawing -- so what holds it to the
design is the same thing that holds the comparator's: the editor netlists it
back, and what comes out is compared against `sim/analog.py`, which is what
every closed-loop measurement was taken on.

The sheet is incomplete on purpose. The comparator and the array are drawn;
the switches and the phase generator arrive as each is laid out. So what is
checked here is the boundary and whatever is drawn, and a block that is not on
the sheet yet is not an error. What would be an error is the boundary
drifting, or a block that *is* drawn being wired a way the measurements were
never taken at.

Each block is held to the design twice over: here, where the instance's own
wiring is compared against the netlist the benches use, and on the block's own
sheet, where every device in it is (`test_schematic.py`, `test_cap_array.py`).
That chain is what makes this drawing worth trusting rather than just worth
reading -- an instance of the right symbol wired to the right nets is the
measured circuit, whatever is inside it.
"""

from __future__ import annotations

import re
import shutil
import subprocess

import pytest

import analog
import dac_switches
import glue
import input_switches
import phase_gen
import sheet
import strongarm
import top_switch
from devices import Sky130

needs_xschem = pytest.mark.skipif(shutil.which("xschem") is None, reason="xschem not on PATH")

SHEET = "sar_analog.sch"

#: Nets that reach one thing because what else would reach them is not a
#: block. **Empty, and that is the whole of this sheet's progress**: it held
#: the line and bus the forced-input gates make for the DAC switches, which
#: arrived from nowhere while those gates were devices in the netlist with no
#: symbol. `glue.sym` is that block now, so the expression evaluates to
#: nothing -- kept as an expression rather than deleted, because a net that
#: goes back to arriving from nowhere should reappear here rather than fail
#: somewhere a reader has to work out why.
UNDRAWN = (
    set(analog.dac_switch_nets().values())
    - set(analog.dac_switch_terminals())
    - set(analog.force_glue_terminals())
)

#: The header the editor writes for the sheet it was asked for: commented,
#: because a top-level sheet is a deck rather than a subcircuit, and carrying
#: the terminals in the order an instance of its symbol would wire them.
HEADER = re.compile(r"^\*\*\.subckt\s+(?P<name>\S+)\s+(?P<ports>.+)$", re.M)

#: How the editor separates the bits of a bus in that header.
BITS = ","


#: A block's subcircuit on this sheet, header to `.ends`. Written rather than
#: assumed because of what it measured: **a symbol whose sheet is missing
#: netlists as an EMPTY subcircuit, not as an error** (`sheet.netlist` says
#: so, and this is the number). Deleting `xschem/glue.sch` leaves
#: `.subckt glue` in place with 2 body lines and 0 devices, against 176 and
#: 148 with it -- so the six tests below, which counted the header, passed on
#: a block that had vanished. They assert the devices now, from one
#: definition, which is the rule the authority file states: the failure mode
#: is a fix applied to one of several callers.
BODY = "^\\.subckt {name} .*?^\\.ends"


def subcircuit(netlisted: str, name: str, devices: int) -> None:
    """Assert the sheet descended into `name`'s own sheet and got its devices."""
    found = re.findall(BODY.format(name=re.escape(name)), sheet.joined(netlisted), re.M | re.S)
    assert len(found) == 1, f"{name} is defined {len(found)} times on this sheet"
    drawn = sum(line.startswith("X") for line in found[0].splitlines())
    assert drawn == devices, (
        f"{name}'s subcircuit holds {drawn} devices where its block builds {devices}"
        " -- a symbol whose sheet is missing netlists as an empty subcircuit"
    )


#: Elements and how many of their leading fields are nets. A subcircuit call
#: carries nets between its name and the subcircuit's; a two-terminal device
#: carries two and then a value. Anything else in the block fails the parse
#: rather than being counted wrong, so the array arriving on the sheet is a
#: deliberate edit here and not a silently weaker check.
TWO_TERMINAL = ("C", "R", "L")


def _block(netlisted: str) -> list[str]:
    """The lines of the sheet's own subcircuit, not what it expands into."""
    lines = netlisted.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("**.subckt"))
    end = next(i for i, line in enumerate(lines) if line.startswith("**.ends"))
    return lines[start + 1 : end]


def _ports(netlisted: str) -> set[str]:
    """Every terminal the sheet declares, the bus split into its bits."""
    return {
        bit
        for line in _block(netlisted)
        if line.startswith("*.")
        for name in line.split()[1:]
        for bit in name.split(BITS)
    }


def _connections(netlisted: str) -> dict[str, int]:
    """How many element terminals each net carries."""
    counted: dict[str, int] = {}
    for line in _block(netlisted):
        if line.startswith("*") or not line.strip():
            continue
        fields = line.split()
        if fields[0][0].upper() == "X":
            nets = fields[1:-1]
        elif fields[0][0].upper() in TWO_TERMINAL:
            nets = fields[1:3]
        else:
            raise AssertionError(f"this parse does not know what {fields[0]} is: {line!r}")
        for net in nets:
            counted[net] = counted.get(net, 0) + 1
    return counted


@pytest.fixture(scope="module")
def netlisted(tmp_path_factory) -> str:
    """The committed sheet as the editor netlists it."""
    drawn = sheet.SHEET_DIR / SHEET
    if not drawn.exists():
        pytest.skip(f"{SHEET} not drawn yet")
    return sheet.joined(sheet.netlist(SHEET, tmp_path_factory.mktemp("top")))


def instance(netlisted: str, name: str) -> list[str]:
    """One instance's nets, in the order it wires them.

    Case-insensitively, because SPICE is and the editor writes a name through
    unchanged, so the sheet and the netlist may spell it differently and mean
    the same element.
    """
    line = next(
        (
            text
            for text in netlisted.splitlines()
            if text.split()[:1] and text.split()[0].lower() == name.lower()
        ),
        None,
    )
    assert line is not None, f"{name} is not on the sheet"
    return line.split()[1:-1]


@needs_xschem
def test_the_sheet_declares_exactly_the_blocks_terminals(netlisted):
    """The boundary, in the order an instance of the symbol would wire it.

    Against `analog.terminals()` rather than against the contract directly,
    because that function is what builds the `.subckt` line the benches
    simulate: if the drawing and the bench disagree about the boundary, the
    two are not the same block however much they agree with the contract.
    """
    header = HEADER.search(netlisted)
    assert header is not None, "the editor wrote no subcircuit header"
    assert header["name"] == analog.NAME
    drawn = [bit for port in header["ports"].split() for bit in port.split(BITS)]
    assert drawn == analog.terminals()


@needs_xschem
def test_the_comparator_is_wired_the_way_the_measurements_were_taken(netlisted):
    """Every terminal of the latch, against the one table that declares them.

    This is the check the sheet exists for. The latch's terminals are not
    symmetric -- `inp` carries Vcm and `inn` the top plate, which is what
    makes a high `cmp_out` mean the plate sat *below* Vcm -- so swapping the
    pair draws a sheet that looks right and inverts every decision the
    converter makes.
    """
    assert instance(netlisted, analog.COMPARATOR) == [
        analog.COMPARATOR_NETS[terminal] for terminal in strongarm.TERMINALS
    ]


@needs_xschem
def test_the_comparator_instance_is_a_subcircuit_call(netlisted):
    """Its name begins with the letter that makes the line one.

    The editor writes an instance's name verbatim and its own default is
    `x1`, so a comparator named `cmp` on the sheet netlists to `cmp vdd vss
    ...`, which is not a subcircuit call and not an element any simulator
    knows. It netlists without complaint, and the sheet looks correct.
    """
    name = next(
        text.split()[0]
        for text in netlisted.splitlines()
        if text.lower().startswith(analog.COMPARATOR.lower())
    )
    assert name.lower().startswith("x")
    assert name.lower() == analog.COMPARATOR.lower()


@needs_xschem
def test_the_comparator_on_the_sheet_is_the_comparators_own_sheet(netlisted):
    """The instance resolves to the latch, not to a symbol of the same shape.

    The sheet instantiates `strongarm.sym`, whose own sheet is the one held
    element by element to `strongarm.subckt`. So the latch inside this block
    is the measured circuit by construction, and that chain is what makes a
    drawing of the whole tile worth trusting rather than just worth reading.
    """
    subcircuit(
        netlisted, strongarm.NAME, len(sheet.calls(strongarm.subckt(strongarm.DESIGNED, Sky130())))
    )


@needs_xschem
def test_the_array_is_wired_the_way_the_benches_are(netlisted):
    """Every plate of the array, against the order its block declares.

    There is no table of nets for this one, unlike the comparator's: the
    array's terminals carry the nets they are named after. So the check is
    against `analog.array_terminals()` itself, which is also what the array's
    symbol published its pin records in -- the two have to agree, because a
    SPICE instance wires by position, and a bottom plate wired to its
    neighbour's switch is a converter whose code is a permutation.
    """
    assert instance(netlisted, analog.ARRAY) == analog.array_terminals()


@needs_xschem
def test_the_array_on_the_sheet_is_the_arrays_own_sheet(netlisted):
    """The instance resolves to the drawing that is held to the netlist."""
    subcircuit(
        netlisted,
        analog.ARRAY_NAME,
        len(sheet.calls("\n".join(analog.array_capacitors(analog.N_BITS, analog.Mim())))),
    )


@needs_xschem
def test_the_generator_is_wired_the_way_the_benches_are(netlisted):
    """Every terminal of the phase generator, against the order it declares.

    No table here either, for the array's reason: the phases are named after
    the switches they drive and nothing else makes them. The order is what
    matters and is what is checked -- the outputs differ only in which
    switches they let go of, so a symbol wired a place out hands the input
    switches the conversion phase and draws correctly.
    """
    assert instance(netlisted, analog.GENERATOR) == analog.generator_terminals()


@needs_xschem
def test_the_generator_on_the_sheet_is_the_generators_own_sheet(netlisted):
    """The instance resolves to the drawing that is held to the netlist."""
    subcircuit(
        netlisted,
        analog.GENERATOR_NAME,
        len(sheet.calls("\n".join(analog.generator_devices(phase_gen.DRAWN_WITH)))),
    )


@needs_xschem
def test_the_top_switch_is_wired_the_way_the_benches_are(netlisted):
    """The one instance whose nets are not interchangeable by inspection.

    A MOS switch conducts both ways, so `top` and `vcm` swapped is a sheet
    that draws identically and a circuit that dumps the switch's channel
    charge on the driven node instead of the floating one -- which is the
    whole of DD-11's reason for letting this switch go first, and which side
    DD-13 has to shield. Checked as an order rather than as a set for the
    reason `sar_analog.sym` was wrong once: an instance wires by position.
    """
    assert instance(netlisted, analog.TOP_SWITCH) == analog.top_switch_terminals()


@needs_xschem
def test_the_top_switch_on_the_sheet_is_the_top_switchs_own_sheet(netlisted):
    """The instance resolves to the drawing that is held to the netlist."""
    subcircuit(
        netlisted,
        analog.TOP_SWITCH_NAME,
        len(sheet.calls("\n".join(analog.top_switch_devices(top_switch.DRAWN_WITH)))),
    )


@needs_xschem
def test_the_input_switches_are_wired_the_way_the_benches_are(netlisted):
    """The instance's own wiring, against the block's terminal list.

    Every terminal of this block is named after the net it carries but one:
    `vs` sits on the `vin` pin, nothing being in series with it.
    """
    assert instance(netlisted, analog.INPUT_SWITCHES) == list(analog.input_switch_nets().values())


@needs_xschem
def test_the_input_switches_on_the_sheet_are_the_input_switches_own_sheet(netlisted):
    """One subcircuit, from the block's own drawing, not a second copy of it."""
    subcircuit(
        netlisted,
        analog.INPUT_SWITCHES_NAME,
        len(sheet.calls("\n".join(analog.input_switch_devices(scheme=input_switches.DRAWN_WITH)))),
    )


@needs_xschem
def test_the_dac_switches_are_wired_the_way_the_benches_are(netlisted):
    """The instance's own wiring, against the block's terminal list.

    The block's conversion line and bus come from the forced-input gates and
    every other terminal is named after its net. It matters more here than on
    any other instance, because ten of these twenty-five terminals are one bus
    whose members are interchangeable to look at -- two of them transposed is a
    converter with two bits swapped, and every other check on the sheet passes.
    """
    assert instance(netlisted, analog.DAC_SWITCHES) == list(analog.dac_switch_nets().values())


@needs_xschem
def test_the_dac_switches_on_the_sheet_are_the_dac_switches_own_sheet(netlisted):
    """One subcircuit, from the block's own drawing, not a second copy of it."""
    subcircuit(
        netlisted,
        analog.DAC_SWITCHES_NAME,
        len(sheet.calls("\n".join(analog.dac_switch_devices(scheme=dac_switches.DRAWN_WITH)))),
    )


@needs_xschem
def test_the_glue_is_wired_the_way_the_benches_are(netlisted):
    """Every terminal of the forced-input glue, against the order it declares.

    No table of nets for this one, as there is none for the array: the glue's
    terminals carry the nets they are named after, because those nets exist
    for it and nothing else connects them. So the check is against
    `analog.force_glue_terminals()` itself, which is also the order its
    symbol published its pin records in -- the two have to agree, since a
    SPICE instance wires by position and a bus bit wired to its neighbour's
    gate is a converter whose code is a permutation.
    """
    assert instance(netlisted, analog.FORCE_GLUE) == analog.force_glue_terminals()


@needs_xschem
def test_the_glue_on_the_sheet_is_the_glues_own_sheet(netlisted):
    """The instance resolves to the drawing that is held to the netlist.

    `glue.sym` is `type=subcircuit`, so the editor descends into `glue.sch`
    and writes its devices out as a subcircuit here -- which is what makes
    this sheet a netlist of the whole analog half rather than a picture of
    one. A symbol with no sheet behind it netlists as a call to nothing.
    """
    subcircuit(
        netlisted,
        analog.FORCE_GLUE_NAME,
        len(sheet.calls("\n".join(analog.force_glue_devices(scheme=glue.DRAWN_WITH)))),
    )


@needs_xschem
def test_the_conversion_line_the_generator_makes_reaches_the_drivers(netlisted):
    """The line or-ed with the forced-input enable crosses this boundary, and
    its complement does not.

    The generator makes `phi_conv`; the drivers read it, gated, inverted, and that
    inversion is one copy for the whole array, tapered for the array's own
    fan-in. Keeping it inside the DAC block is what makes this sheet's wiring
    say so -- a tile that carried `cnv_n` between two blocks would have the
    generator driving a node it has never heard of.
    """
    assert "phi_dac" in instance(netlisted, analog.DAC_SWITCHES)
    assert "cnv_n" not in _connections(netlisted), (
        "the inverted conversion line is a net of the tile, so it is drawn between "
        "blocks rather than inside the one block that makes and reads it"
    )


@needs_xschem
def test_nothing_floats_but_the_switches_that_are_not_drawn_yet(netlisted):
    """Every internal net reaches something at both ends, or is named here.

    This is the sheet's own electrical rule check, and the editor runs one
    too: it exits 10 when a net has nothing driving it, which is how the
    floating top plate below was found rather than reasoned about. The status
    is a flag and says only that one net floats somewhere, so the check is
    made here instead, where it can say which -- and where it tightens by
    itself, because a net stops being listed the moment something else on the
    sheet connects to it.

    **Nothing is left.** The top plate stopped floating when the array
    arrived, `sample` and `phi_top` when the top switch did, every bottom
    plate and both sampling phases when the input switches did -- eleven nets
    and two at once -- `phi_conv` when the DAC switches did, and the line and
    bus they are driven by when the forced-input glue did. `UNDRAWN` is the
    empty set, which is the assertion this docstring said to leave behind,
    and every block of the analog half is on the sheet.

    Every net that has stopped floating is subtracted by naming the *block*
    that reaches it rather than the net, so that drawing the next block moves
    this expectation on its own and a net that quietly stopped being driven
    still fails here.
    """
    once = {
        net
        for net, count in _connections(netlisted).items()
        if count == 1 and net not in _ports(netlisted)
    }
    # The array's own terminals less the two that are not waiting on a switch:
    # the upper plate, which the comparator and the top switch reach, and the
    # dummies' tie, which is a rail the tile drives rather than a plate. The
    # tie is named through `analog` rather than listed, so that a tie which
    # quietly stopped being driven fails here instead of being expected.
    bottoms = (
        set(analog.array_terminals()) - {analog.COMPARATOR_NETS["inn"]} - {analog.plates.DUMMY_TIE}
    )
    driven = (
        set(analog.top_switch_terminals())
        | set(analog.input_switch_nets().values())
        | set(analog.dac_switch_nets().values())
        | set(analog.force_glue_terminals())
    )
    bottoms -= driven
    phases = set(analog.generator_terminals()) - {"vdd", "vss", "sample", "force_en"} - driven
    assert once == bottoms | phases | UNDRAWN


@needs_xschem
def test_every_terminal_the_block_declares_is_a_net_or_waits_for_its_block(netlisted):
    """A declared terminal that reaches nothing is named, so it cannot be a typo.

    A port whose net is spelled one way on the symbol and another on a wire
    netlists as two nets, and the sheet looks wired. So the ones nothing
    touches yet are listed by name: each belongs to a block that is not drawn,
    and a name appearing here that is not in that list is a mistake.
    """
    # Empty, for the first time. `dac_b` left this set when the DAC switches
    # arrived -- ten bits at once, the same tightening the eleven plates did
    # on the input switches -- `vin` on the input switches, `force_en` on the
    # generator, and the bus and `force_hi` on the forced-input glue, which
    # was the last block the sheet was missing. A name reappearing here is a
    # terminal that stopped being read, not a block waiting to be drawn.
    waiting: set[str] = set()
    connected = set(_connections(netlisted))
    loose = {port for port in _ports(netlisted) if port not in connected}
    assert {port.split("[")[0] for port in loose} == waiting


def test_the_sheet_is_committed():
    """A drawing nobody committed is a drawing the next checkout does not have."""
    tracked = subprocess.run(
        ["git", "ls-files", "xschem"],
        cwd=sheet.REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert f"xschem/{SHEET}" in tracked
