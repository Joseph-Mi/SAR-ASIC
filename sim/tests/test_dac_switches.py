"""The DAC switches' sheet, against the netlist its benches are built on.

`xschem/dac_switches.sch` is the eleven branches of bottom-plate switches and
their drivers as a drawing, and what holds it to the design is what holds the
array's, the comparator's and the input switches': the editor netlists it back,
and every device is compared against `sim/analog.py` -- flavour, terminals in
order, and the geometry each branch is built with.

This is the largest block in the tile by some way -- 205 devices against the
comparator's seventeen and the input switches' twenty-two -- and almost all of
that is logic rather than switches. So the questions here are not the ones the
switch sheets ask.

**Every branch has the same shape, which is what makes this sheet dangerous.**
Eleven rows of NOR-taper-switch, differing only in depth and in multiplier. A
sheet with two bits transposed, a switch in the wrong row, or a taper one stage
short netlists eleven well-formed branches of the right devices and converts
something else. None of that is visible on the page and none of it is visible
to an element-by-element comparison, because the drawing and the netlist are
generated from one source. So the weighting, each switch's own plate, each
switch's own gate line, and each taper's parity are asserted separately, and
each refusal is checked by making it happen.

**The taper depth is per branch and that is the decision.** DD-18 is a claim
about where the 512-to-1 spread lives, and the sheet is where it can be read:
zero stages on the four lightest branches, where the NOR is the driver, and
five on the MSB's reference switch. Asserted as a shape rather than as a table
of eleven numbers, because the numbers move with the gate sizes and the shape
is what the decision was.

**The conversion line is internal.** `cnv_n` is read by twenty-one gate inputs
and driven by three devices on this sheet; `phi_conv` is the port. A sheet that
brought `cnv_n` out instead would netlist the same devices and declare a
boundary the generator cannot drive.

**And the reference-side well is `vdd`, not `vref`.** Tying a PMOS's well to
the level it passes is the obvious thing to draw, and it is a different
circuit: a second well per branch, and 0.8 V of unconditional forward-bias
margin spent for on-resistance nobody asked for.
"""

from __future__ import annotations

import re
import shutil
import subprocess

import pytest

import analog
import dac_switches
import sheet
from devices import pdk_library

needs_xschem = pytest.mark.skipif(shutil.which("xschem") is None, reason="xschem not on PATH")
needs_pdk = pytest.mark.skipif(not pdk_library().exists(), reason="sky130 model library not found")

#: One terminal record in a symbol file, in the order the records appear --
#: which is the order an instance of the symbol wires its pins.
TERMINAL = re.compile(r"^B\s+\S+(?:\s+\S+){4}\s+\{name=(?P<name>\S+)\s+dir=(?P<dir>\w+)", re.M)

#: How the stage this sheet is at may be spelled.
STAGES = ("generated", "drawn")

#: What the block comes to, counted once here so that a device appearing or
#: disappearing is a failure with a number in it rather than a silent pass.
#: Six for the shared line's taper, then each branch's own.
DEVICES = 205


@pytest.fixture(scope="module")
def netlisted(tmp_path_factory) -> str:
    """The committed sheet as the editor netlists it."""
    if not dac_switches.SHEET.exists():
        pytest.skip(f"{dac_switches.SHEET.name} not drawn yet")
    return sheet.netlist(dac_switches.SHEET.name, tmp_path_factory.mktemp("dacsw"))


@pytest.fixture(scope="module")
def drawn(netlisted) -> dict[str, tuple[str, tuple[str, ...], dict[str, float]]]:
    return sheet.compared(netlisted)


@pytest.fixture(scope="module")
def built() -> dict[str, tuple[str, tuple[str, ...], dict[str, float]]]:
    return sheet.compared("\n".join(analog.dac_switch_devices(scheme=dac_switches.DRAWN_WITH)))


@needs_pdk
def test_the_block_is_the_size_the_record_says_it_is(built):
    """A count, so that a device gained or lost is a failure and not a diff.

    205 and not 199: the inverted conversion line is six devices of this block,
    which is the thing about the boundary that had to be decided before the
    sheet could be drawn at all.
    """
    assert len(built) == DEVICES


@needs_xschem
def test_the_sheet_holds_exactly_the_devices_the_benches_build(drawn, built):
    """Every device, no more and no fewer."""
    assert set(drawn) == set(built)


@needs_xschem
def test_every_device_is_the_same_device_on_the_same_nets(drawn, built):
    """Flavour, terminals in order, and size, for each of them.

    One at a time so that a failure names the device, and ordered rather than
    as a set because the two FET symbols are drawn opposite ways round: a
    comparison by set would pass a device whose source and drain were
    exchanged.
    """
    for name in sorted(built):
        assert drawn[name] == built[name], name


@needs_xschem
def test_the_switches_on_the_sheet_are_a_binary_row_with_one_dummy(drawn):
    """The weighting, read off the sheet rather than off the generator.

    This is the property no element-by-element comparison can establish,
    because `dac_switches` generates both sides of that comparison. A row that
    is not binary drives an array whose branch weights no longer match its
    capacitors, which is a different transfer function, and every device in it
    still compares equal.
    """
    weights = {}
    for tag in analog.branch_tags():
        sizes = {
            drawn[f"{prefix}{tag}"][2]["m"]
            for prefix in dac_switches.SWITCHES
            if f"{prefix}{tag}" in drawn
        }
        assert len(sizes) == 1, f"branch {tag}'s switches disagree on their multiplier"
        weights[tag] = sizes.pop()
    assert weights.pop(analog.plates.DUMMY_TAG) == 1, "the terminating unit is one unit"
    assert sorted(weights.values()) == [2.0**k for k in range(analog.N_BITS)]


@needs_xschem
def test_every_branch_states_the_multiplier_its_switches_need(drawn):
    """The editor suppresses `m=1` and emits `m=3`, so branch 0 and the dummy
    are the case that netlists without one.

    `sheet.compared` reads a missing multiplier as one on both sides, which is
    correct and is also why this cannot be left to the comparison: a sheet that
    had quietly lost every multiplier would agree with a generator that had
    too. So the largest branch is asserted outright -- and it is the one whose
    absence once read as a reference switch five hundred times too small.
    """
    top = analog.N_BITS - 1
    assert drawn[f"dn{top}"][2]["m"] == 2.0**top
    assert drawn[f"dp{top}"][2]["m"] == 2.0**top
    assert drawn["dn0"][2]["m"] == 1.0
    assert drawn[f"dn{analog.plates.DUMMY_TAG}"][2]["m"] == 1.0


@needs_xschem
def test_each_switch_is_on_its_own_plate_and_its_own_gate_line(drawn):
    """A switch in the wrong row, which is the error this page cannot show.

    Every row looks like every other, so a switch drawn one row off holds a
    branch at its neighbour's level, or hangs it on a gate line driven by a
    taper sized for a different load. Both draw correctly.
    """
    for index, tag in enumerate(analog.branch_tags()):
        plate = analog.plates.branch_label(index)
        for prefix, flavour in dac_switches.SWITCHES.items():
            if f"{prefix}{tag}" not in drawn:
                continue
            drain, line, _, _ = drawn[f"{prefix}{tag}"][1]
            assert drain == plate, f"{prefix}{tag} is on {drain}, not {plate}"
            assert line == f"gate_{flavour}{tag}", f"{prefix}{tag}'s gate is on {line}"


@needs_xschem
def test_the_two_switches_of_a_branch_are_driven_by_different_lines(drawn):
    """One line cannot drive both, and the failure is not subtle.

    The NMOS conducts with its gate high and the PMOS with its gate low, so at
    any level where one is on the other is too -- the branch becomes a short
    from the reference to ground, through 512 units of switch on the MSB. A
    sheet with the two gate labels the same draws identically to this one.
    """
    for tag in analog.branch_tags():
        if f"dp{tag}" not in drawn:
            continue
        assert drawn[f"dn{tag}"][1][1] != drawn[f"dp{tag}"][1][1]


@needs_xschem
def test_the_ground_switch_returns_to_ground_and_the_other_to_the_reference(drawn):
    """Swapped, every bit of the converter is inverted and nothing else moves.

    The codes come out complemented, the settling is identical, the DRC is
    clean and the LVS matches -- a netlist of the right devices on the right
    kinds of net.
    """
    for tag in analog.branch_tags():
        assert drawn[f"dn{tag}"][1][2] == "vss", f"dn{tag} does not return to ground"
        if f"dp{tag}" in drawn:
            assert drawn[f"dp{tag}"][1][2] == "vref", f"dp{tag} does not reach the reference"


@needs_xschem
def test_the_reference_switchs_well_is_the_supply_and_not_the_level_it_passes(drawn):
    """Tying a PMOS's well to its source is the obvious thing to draw.

    It would buy 1.36 to 4.29 times the on-resistance and spend 0.8 V of
    unconditional forward-bias margin, plus a second well per branch for the
    layout to isolate. `vdd` is what the netlist states; this is the assertion
    that the sheet did not improve on it.
    """
    for tag in analog.branch_tags():
        if f"dp{tag}" in drawn:
            assert drawn[f"dp{tag}"][1][3] == "vdd", f"dp{tag}'s well is not the supply"
        assert drawn[f"dn{tag}"][1][3] == "vss"


@needs_pdk
def test_each_branchs_taper_is_as_deep_as_its_own_load_and_no_deeper():
    """DD-18's claim, read off the block rather than restated.

    Asserted as a shape and not as eleven numbers: the depths move with the
    gate sizes, and what the decision was is that they are *not all the same* --
    the light branches want none and the MSB wants several. A table of numbers
    here would have to be rewritten whenever a size moved and would agree with
    the netlist until it did not.
    """
    built = dac_switches.cells()
    ground = {
        tag: len(dac_switches._taper(tag, "tn", built))
        for tag in analog.branch_tags()
        if tag != analog.plates.DUMMY_TAG
    }
    reference = {
        tag: len(dac_switches._taper(tag, "tp", built))
        for tag in analog.branch_tags()
        if tag != analog.plates.DUMMY_TAG
    }
    assert len(set(ground.values())) > 1, (
        "every branch's ground-side taper is the same depth, so the drivers are sized "
        "for the bus and not for each branch -- which is the arrangement DD-18 rejected"
    )
    assert min(ground.values()) == 0, (
        "no branch is driven by its NOR alone, so the lightest branches are carrying "
        "stages they have no load for"
    )
    assert max(reference.values()) >= max(ground.values()), (
        "the reference side charges twice the gate the ground side does, so it cannot "
        "be the shallower of the two"
    )
    # Monotone in the weight: a heavier branch never gets a shallower chain.
    for side in (ground, reference):
        depths = [side[str(k)] for k in range(analog.N_BITS)]
        assert depths == sorted(depths), f"a heavier branch has a shallower taper: {depths}"


@needs_pdk
def test_each_taper_ends_at_the_polarity_its_switch_wants():
    """The parity, which is the one property of a chain that its length *is*.

    `NOR(cnv_n, bit)` is already what the ground switch's gate wants, so that
    chain is even; the reference switch wants the opposite, so its chain is
    odd. One stage out either way and the switch is on exactly when it should
    be off -- the array holds every plate at the wrong rail and settles
    beautifully doing it.
    """
    built = dac_switches.cells()
    for tag in analog.branch_tags():
        if tag == analog.plates.DUMMY_TAG:
            continue
        assert len(dac_switches._taper(tag, "tn", built)) % 2 == 0
        assert len(dac_switches._taper(tag, "tp", built)) % 2 == 1


@needs_xschem
def test_the_sheet_declares_exactly_the_blocks_terminals(netlisted):
    """The boundary, in the order an instance of the symbol would wire it."""
    # Folded first. Twenty-five terminals is the first boundary here long
    # enough for the editor to wrap, and it wraps as `*+` because the header
    # is a comment -- so an unfolded read declares a port list that stops
    # wherever the line happened to break, and reports it as a short boundary
    # rather than as an error.
    joined = sheet.joined(netlisted)
    header = re.search(r"^\*\*\.subckt\s+(?P<name>\S+)\s+(?P<ports>.+)$", joined, re.M)
    assert header is not None, "the editor wrote no subcircuit header"
    assert header["name"] == analog.DAC_SWITCHES_NAME
    assert header["ports"].split() == analog.dac_switch_terminals()


@needs_xschem
def test_the_conversion_line_is_inside_the_block_and_the_phase_is_the_port(netlisted):
    """`cnv_n` belongs to no other block, so it is not a terminal of this one.

    Brought out as an input instead, the sheet would netlist exactly these 205
    devices and declare a boundary nothing can drive: the generator makes
    `phi_conv` and has never heard of its complement. The whole array's copy of
    that inversion is this block's first three cells.
    """
    carried = {net for _, nets, _ in sheet.compared(netlisted).values() for net in nets}
    assert "cnv_n" in carried, "the sheet does not carry the inverted conversion line at all"
    assert "cnv_n" not in analog.dac_switch_terminals()
    assert "phi_conv" in analog.dac_switch_terminals()
    assert "phi_conv" in carried, "the phase arrives on no device, so the inversion is not drawn"


@needs_xschem
def test_nothing_on_the_sheet_floats(netlisted):
    """Every net is either a terminal of the block or driven and read inside it.

    This block is whole -- unlike the tile's sheet it waits for nothing -- so
    the assertion can be made outright. A device wired to nothing nets to a
    name of the editor's own invention, which is how a PMOS hanging one pin
    short of a trunk was found on the input switches' sheet rather than
    reasoned about.
    """
    compared = sheet.compared(netlisted)
    reached: dict[str, int] = {}
    for _, nets, _ in compared.values():
        for net in set(nets):
            reached[net] = reached.get(net, 0) + 1
    declared = set(analog.dac_switch_terminals())
    lonely = sorted(net for net, count in reached.items() if count < 2 and net not in declared)
    assert lonely == [], f"{lonely} is reached by one device and is not a terminal"
    assert declared <= set(reached), f"{sorted(declared - set(reached))} reaches no device"


@needs_xschem
def test_no_gate_on_the_sheet_is_held_at_a_rail(netlisted):
    """Nothing in this block is tied off, so a gate on a rail is a mistake.

    It is the shape of the defect that once netlisted a NOR whose second input
    was the ground rail -- a gate that can never go high, from a name drawn on
    a stub that reached onto the neighbour's body tie. Asserted as the general
    property rather than against that instance, because the instance is fixed
    and the property is what keeps it fixed.
    """
    for name, (_, nets, _) in sorted(sheet.compared(netlisted).items()):
        assert nets[1] not in dac_switches.RAILS, f"{name}'s gate is held at {nets[1]}"


@needs_pdk
@pytest.mark.parametrize(
    ("old", "new", "complaint"),
    [
        ("Xdp9 b9 gate_p9 vref vdd", "Xdp9 b8 gate_p9 vref vdd", "neighbour's level"),
        ("Xdp9 b9 gate_p9 vref vdd", "Xdp9 b9 gate_p9 vref vref", "forward-bias"),
        ("Xdp9 b9 gate_p9 vref vdd", "Xdp9 b9 gate_n9 vref vdd", "gate is on gate_n9"),
        ("Xdn9 b9 gate_n9 vss vss", "Xdn9 b9 gate_n9 vdd vss", "NMOS of a"),
    ],
)
def test_the_generator_refuses_a_block_that_is_not_this_one(old, new, complaint, monkeypatch):
    """The refusals, checked by making each of them happen.

    Built by editing the real netlist rather than by writing a wrong one, so a
    mutation that has gone stale says so instead of passing.
    """
    real = analog.dac_switch_devices(scheme=dac_switches.DRAWN_WITH)
    assert any(old in line for line in real), f"{old!r} is not in the netlist, so this is stale"
    monkeypatch.setattr(
        analog,
        "dac_switch_devices",
        lambda n_bits=analog.N_BITS, scheme=None: [line.replace(old, new) for line in real],
    )
    with pytest.raises(ValueError, match=complaint):
        dac_switches.check()


@needs_pdk
def test_a_swapped_pair_of_weights_is_refused(monkeypatch):
    """The weighting is compared branch by branch, checked by breaking it.

    A block drawn with two branches' multipliers exchanged drives an array
    whose weights no longer match its capacitors, and a check comparing the
    multipliers as a set would pass it.
    """
    real = analog.dac_switch_devices(scheme=dac_switches.DRAWN_WITH)
    swapped = [
        line.replace("mult=256 m=256", "mult=512 m=512")
        if "mult=256" in line
        else line.replace("mult=512 m=512", "mult=256 m=256")
        for line in real
    ]
    assert swapped != real, "the mutation changed nothing, so it is stale"
    monkeypatch.setattr(
        analog, "dac_switch_devices", lambda n_bits=analog.N_BITS, scheme=None: swapped
    )
    with pytest.raises(ValueError, match="units each"):
        dac_switches.check()


@needs_pdk
def test_a_branch_reading_the_wrong_sense_of_its_bit_is_refused(monkeypatch):
    """The ground side reads the bit and the reference side its complement.

    Exchanged, the branch holds its plate at the wrong rail for every code --
    which is the same observable as a swapped pair of rails and arrives by a
    different route, so it is refused separately.
    """
    real = analog.dac_switch_devices(scheme=dac_switches.DRAWN_WITH)
    # The NOR reads its two inputs on two separate device lines -- the gate is
    # the second field of each -- so the mutation is on one device and not on a
    # pair of net names sitting side by side.
    mutated = [line.replace("Xgp9p1 gp_pre9 bit_n9", "Xgp9p1 gp_pre9 dac_b[9]") for line in real]
    assert mutated != real, "the mutation changed nothing, so it is stale"
    monkeypatch.setattr(
        analog, "dac_switch_devices", lambda n_bits=analog.N_BITS, scheme=None: mutated
    )
    with pytest.raises(ValueError, match="complement"):
        dac_switches.check()


@needs_pdk
def test_a_device_this_drawing_cannot_place_is_refused():
    """A name the block does not build is a device the page would place
    nowhere, or on top of another one."""
    with pytest.raises(ValueError, match="0 cells"):
        dac_switches._part("qq7x", analog.branch_tags())


@needs_pdk
def test_the_phase_generators_own_pattern_cannot_name_these_devices():
    """Why this module has an attribution of its own, asserted rather than
    explained.

    The generator reads a flavour and an index off the *end* of a cell name.
    These switches put the flavour in the middle: `dn9` is branch nine's switch
    to ground, which that pattern reads as device nine of a cell called `d`, so
    all twenty switches collapse onto one point -- and `dnd` it cannot read at
    all. Neither failure looks like a failure; the first draws twenty devices
    on top of each other and the second raises somewhere else.
    """
    import phase_gen

    collapsed = {
        phase_gen.CELL.match(f"{prefix}{tag}")["cell"]
        for tag in analog.branch_tags()
        if tag != analog.plates.DUMMY_TAG
        for prefix in dac_switches.SWITCHES
    }
    assert len(collapsed) == 1, (
        "the generator's pattern now tells these switches apart, so this module's own "
        "attribution may no longer be what keeps them off one point"
    )
    assert phase_gen.CELL.match(f"dn{analog.plates.DUMMY_TAG}") is None

    # And the control: this module's attribution does tell them apart.
    named = {
        dac_switches._part(f"{prefix}{tag}", analog.branch_tags())[1]
        for tag in analog.branch_tags()
        for prefix in dac_switches.SWITCHES
        if not (prefix == "dp" and tag == analog.plates.DUMMY_TAG)
    }
    assert len(named) == 2 * analog.N_BITS + 1


@needs_pdk
def test_every_cell_the_netlist_builds_lands_in_exactly_one_row():
    """A gate the page leaves out is a gate the circuit still has.

    `rows` refuses a stranded cell rather than drawing the rest, because the
    rest would be a complete-looking sheet of 204 devices.
    """
    built = dac_switches.cells()
    placed = [c.name for _, row in dac_switches.rows() for c in row]
    assert sorted(placed) == sorted(built), "a cell is placed twice or not at all"
    assert len(placed) == len(set(placed))
    assert sum(len(built[name].place) for name in placed) == DEVICES


def test_the_symbols_pin_order_is_the_blocks_terminal_order():
    """A symbol's port order is the order of its pin records, and a SPICE
    instance wires by position, so this is electrical and not cosmetic.

    It matters more here than anywhere: this symbol has twenty-five pins, ten
    of which are one bus whose members are interchangeable to look at. Two of
    them transposed is a converter with two bits swapped.
    """
    if not dac_switches.SYMBOL.exists():
        pytest.skip(f"{dac_switches.SYMBOL.name} not generated yet")
    declared = TERMINAL.finditer(dac_switches.SYMBOL.read_text())
    records = [(found["name"], found["dir"]) for found in declared]
    assert records == list(dac_switches.directions().items())


def test_the_symbol_is_the_generators_current_output():
    """The symbol carries the interface and no arrangement, so it is generated
    in every stage and the committed file is held to the generator."""
    if not dac_switches.SYMBOL.exists():
        pytest.skip(f"{dac_switches.SYMBOL.name} not generated yet")
    assert dac_switches.SYMBOL.read_text() == dac_switches.symbol()


@needs_pdk
def test_which_side_a_pin_is_drawn_on_does_not_change_the_port_order():
    """The lesson that cost this project a miswired symbol twice."""
    moved = dict.fromkeys(analog.dac_switch_terminals(), "left")
    rearranged = dac_switches.symbol()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(dac_switches, "sides", lambda n_bits=analog.N_BITS: moved)
        assert dac_switches.symbol() != rearranged
        order = [found["name"] for found in TERMINAL.finditer(dac_switches.symbol())]
    assert order == analog.dac_switch_terminals()


@needs_pdk
def test_the_stage_the_sheet_is_at_holds_its_own_contract():
    """While the generator owns the arrangement, the committed sheet is its
    output byte for byte; once a person owns it, it is held by the netlist
    comparison above instead.

    What byte-equality catches and the comparison cannot: the generator moving
    on while the sheet it wrote stays behind. The old sheet still netlists to
    the same circuit, and the two files have quietly stopped being one artifact.
    """
    assert dac_switches.ARRANGEMENT in STAGES, f"unknown stage, not one of {STAGES}"
    if dac_switches.ARRANGEMENT == "generated":
        assert dac_switches.SHEET.read_text() == dac_switches.sheet()


@needs_pdk
def test_regenerating_leaves_a_hand_drawn_sheet_alone(tmp_path, monkeypatch):
    """Once the arrangement is a person's, `make schematic` does not throw it
    away; what it would have written goes under build/ to be read."""
    drawing = tmp_path / dac_switches.SHEET.name
    symbol = tmp_path / dac_switches.SYMBOL.name
    drawing.write_text("drawn by hand\n")
    monkeypatch.setattr(dac_switches, "SHEET", drawing)
    monkeypatch.setattr(dac_switches, "SYMBOL", symbol)
    monkeypatch.setattr(dac_switches, "PROPOSED", tmp_path / "build" / drawing.name)
    monkeypatch.setattr(dac_switches, "ARRANGEMENT", "drawn")

    assert dac_switches.main([]) == 0
    assert drawing.read_text() == "drawn by hand\n"
    assert (tmp_path / "build" / drawing.name).read_text() == dac_switches.sheet()
    assert symbol.read_text() == dac_switches.symbol(), "the symbol is generated in every stage"

    assert dac_switches.main(["--force"]) == 0
    assert drawing.read_text() == dac_switches.sheet(), "--force did not regenerate"


@needs_pdk
def test_a_missing_sheet_is_generated_even_once_the_stage_is_drawn(tmp_path, monkeypatch):
    """The bootstrap has to keep working after the stage has moved on, or a
    fresh checkout of a sheet nobody committed has no way back."""
    drawing = tmp_path / dac_switches.SHEET.name
    monkeypatch.setattr(dac_switches, "SHEET", drawing)
    monkeypatch.setattr(dac_switches, "SYMBOL", tmp_path / dac_switches.SYMBOL.name)
    monkeypatch.setattr(dac_switches, "PROPOSED", tmp_path / "build" / drawing.name)
    monkeypatch.setattr(dac_switches, "ARRANGEMENT", "drawn")

    assert dac_switches.main([]) == 0
    assert drawing.read_text() == dac_switches.sheet()


def test_no_two_names_sit_on_one_point():
    """Two symbols on one point is one net named twice, which the netlist does
    not notice and the editor's own check reports without saying where.

    It carries more weight on this sheet than on any other here, because
    `cnv_n` is drawn twenty-one times at the leg pitch where a label once
    landed on its neighbour's body tie.
    """
    text = dac_switches.SHEET.read_text()
    placed = len(list(sheet.PLACED.finditer(text)))
    assert placed > 400, "the pattern is not reading this sheet, so finding no pile means nothing"
    assert sheet.stacked(text) == {}
    # The control: the checker can see a pile on this very sheet when there is one.
    doubled = text + sheet.PLACED.search(text).group(0) + "\n"
    assert len(sheet.stacked(doubled)) == 1


def test_the_sheet_and_its_symbol_are_committed():
    """A drawing nobody committed is a drawing the next checkout does not have."""
    tracked = subprocess.run(
        ["git", "ls-files", "xschem"],
        cwd=sheet.REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert f"xschem/{dac_switches.SHEET.name}" in tracked
    assert f"xschem/{dac_switches.SYMBOL.name}" in tracked
