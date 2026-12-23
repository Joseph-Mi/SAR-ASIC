"""The input switches' sheet, against the netlist its benches are built on.

`xschem/input_switches.sch` is the row of sampling switches as a drawing, and
what holds it to the design is what holds the array's and the comparator's:
the editor netlists it back, and every device is compared against
`sim/analog.py` -- flavour, terminals in order, and the geometry each branch
is built with.

Four things want more attention here than on a sheet of one device.

**The weighting**, which is the circuit. Eleven switches whose multipliers are
not powers of two settle a row of branches that no longer track each other,
and nothing downstream would say so -- the sheet would netlist, simulate and
lay out. So the weights are asserted against the arithmetic as well as against
the netlist, and a swapped pair is mutation-checked below.

**The pair**, which is the reason this block is not a row of NMOS devices. An
NMOS alone cannot pass the top of the input range: measured at the slow corner,
cold, on nine tenths of the supply it reads over a thousand times the pair's
resistance there, while at half the reference the PMOS contributes nothing at
all. A sheet whose two gates are on one line draws identically to one whose
gates are opposite and is a different circuit, so the gates are asserted by
role rather than as a set.

**The two flavours**, which are drawn opposite ways round: `pfet_01v8.sym`
keeps its drain where `nfet_01v8.sym` keeps its source. The drawing mirrors
the PMOS so the pair's terminals line up, and the mirroring is *measured*
against the symbols' own records below rather than taken on trust -- that is
the one assertion standing between this sheet and a swapped source and drain
that draws correctly.

**The multiplier**, because the editor suppresses `m=1` while emitting `m=3`.
Branch 0 and the dummy are the two branches where the multiplier is one, which
makes them the exact case that netlists without one -- the same quantity whose
absence once read as a reference switch five hundred times too small.
"""

from __future__ import annotations

import re
import shutil
import subprocess

import pytest

import analog
import input_switches
import sheet
from devices import pdk_library

needs_xschem = pytest.mark.skipif(shutil.which("xschem") is None, reason="xschem not on PATH")
needs_pdk = pytest.mark.skipif(not pdk_library().exists(), reason="sky130 model library not found")

#: One terminal record in a symbol file, in the order the records appear --
#: which is the order an instance of the symbol wires its pins.
TERMINAL = re.compile(r"^B\s+\S+(?:\s+\S+){4}\s+\{name=(?P<name>\S+)\s+dir=(?P<dir>\w+)", re.M)

#: How the stage this sheet is at may be spelled.
STAGES = ("generated", "drawn")


@pytest.fixture(scope="module")
def netlisted(tmp_path_factory) -> str:
    """The committed sheet as the editor netlists it."""
    if not input_switches.SHEET.exists():
        pytest.skip(f"{input_switches.SHEET.name} not drawn yet")
    return sheet.netlist(input_switches.SHEET.name, tmp_path_factory.mktemp("insw"))


@pytest.fixture(scope="module")
def drawn(netlisted) -> dict[str, tuple[str, tuple[str, ...], dict[str, float]]]:
    return sheet.compared(netlisted)


@pytest.fixture(scope="module")
def built() -> dict[str, tuple[str, tuple[str, ...], dict[str, float]]]:
    return sheet.compared("\n".join(analog.input_switch_devices(scheme=input_switches.DRAWN_WITH)))


@needs_xschem
def test_the_sheet_holds_exactly_the_switches_the_benches_build(drawn, built):
    """Two devices per branch, no more and no fewer."""
    assert set(drawn) == set(built)


@needs_xschem
def test_every_switch_is_the_same_device_on_the_same_nets(drawn, built):
    """Flavour, terminals in order, and size, for each of them.

    One at a time so that a failure names the device, and ordered rather than
    as a set because the two FET symbols are drawn opposite ways round: a
    comparison by set would pass a pair whose source and drain were exchanged.
    """
    for name in sorted(built):
        assert drawn[name] == built[name], name


@needs_xschem
def test_the_switches_on_the_sheet_are_a_binary_row_with_one_dummy(drawn):
    """The weighting, read off the sheet rather than off the generator.

    This is the one property no element-by-element comparison can establish,
    because this module generates both sides of that comparison. A row that is
    not binary samples an array whose branches no longer settle alike, and
    every device in it still compares equal.
    """
    weights = {}
    for tag in analog.branch_tags():
        sizes = {
            drawn[f"{prefix}{tag}"][2]["m"] for prefix in ("in", "inp") if f"{prefix}{tag}" in drawn
        }
        assert len(sizes) == 1, f"branch {tag}'s two devices disagree on their multiplier"
        weights[tag] = sizes.pop()
    assert weights.pop(analog.plates.DUMMY_TAG) == 1, "the dummy is one unit"
    assert sorted(weights.values()) == [2.0**k for k in range(analog.N_BITS)]


@needs_xschem
def test_every_branch_states_the_multiplier_its_devices_need(drawn):
    """The editor suppresses `m=1` and emits `m=3`, so the two branches whose
    multiplier is one are the case that netlists without one.

    `sheet.compared` reads a missing multiplier as one on both sides, which is
    correct and is also why this cannot be left to the comparison: a sheet that
    had quietly lost every multiplier would agree with a generator that had
    too. So the largest branch is asserted outright.
    """
    assert drawn[f"in{analog.N_BITS - 1}"][2]["m"] == 2.0 ** (analog.N_BITS - 1)
    assert drawn[f"inp{analog.N_BITS - 1}"][2]["m"] == 2.0 ** (analog.N_BITS - 1)
    assert drawn["in0"][2]["m"] == 1.0


@needs_xschem
def test_every_branch_is_a_pair_and_not_an_nmos_alone(drawn):
    """Both flavours, every branch, because neither device covers the range.

    `MosSwitches.w_unit_p` can be set to zero, and a bench does that on
    purpose to show what the order costs with one channel. A *sheet* drawn
    that way is a converter that cannot sample the top of its input range.
    """
    for tag in analog.branch_tags():
        assert "nfet" in drawn[f"in{tag}"][0], f"branch {tag}'s in{tag} is not an NMOS"
        assert "pfet" in drawn[f"inp{tag}"][0], f"branch {tag} has no PMOS beside its NMOS"


@needs_xschem
def test_the_nmos_reads_the_sampling_phase_and_the_pmos_its_complement(drawn):
    """Asserted by role, because swapping the two draws identically.

    A pair whose gates are exchanged is off across the whole range rather than
    on across it, and a pair whose gates are the same line has one device
    permanently off -- in both cases the page looks exactly like this one.
    """
    for tag in analog.branch_tags():
        nmos = drawn[f"in{tag}"][1]
        pmos = drawn[f"inp{tag}"][1]
        assert nmos[1] == "phi_bot", f"in{tag}'s gate is on {nmos[1]}"
        assert pmos[1] == "phi_bot_n", f"inp{tag}'s gate is on {pmos[1]}"
        assert nmos[1] != pmos[1]


@needs_xschem
def test_every_switch_shares_the_one_sampled_input(drawn):
    """Source on `vs` and drain on the branch's own plate, every device.

    A transmission gate conducts both ways, so these two are interchangeable
    to the circuit and not to the drawing: `vs` is driven, through the pin and
    the forced-input mux, and the plate is the node that keeps the charge. A
    switch on its neighbour's plate wires one branch's weight to another's and
    draws correctly doing it.
    """
    for tag in analog.branch_tags():
        plate = f"{analog.plates.BRANCH_PREFIX}{tag}"
        for prefix in ("in", "inp"):
            drain, _, source, _ = drawn[f"{prefix}{tag}"][1]
            assert drain == plate, f"{prefix}{tag} is on {drain}, not {plate}"
            assert source == "vs", f"{prefix}{tag} samples {source}, not vs"


@needs_pdk
def test_the_mirrored_pmos_lands_on_the_nmoss_own_terminals():
    """The flavour trap, measured against the symbols rather than tabulated.

    `pfet_01v8.sym` keeps its drain where `nfet_01v8.sym` keeps its source, so
    a pair drawn by copying one flavour's pin offsets to the other swaps the
    PMOS's source and drain -- a circuit that is wrong and draws right, and
    invisible without netlisting it back. The drawing mirrors the PMOS instead;
    this is the assertion that the mirroring it uses is the one that works, and
    it fails if either symbol is ever redrawn.
    """
    nmos = sheet.placed("sky130_fd_pr/nfet_01v8.sym", 0, 0, 0, 0)
    bare = sheet.placed("sky130_fd_pr/pfet_01v8.sym", 0, 0, 0, 0)
    assert bare["D"] == nmos["S"] and bare["S"] == nmos["D"], (
        "the two flavours agree on drain and source now, so the mirroring below "
        "is no longer what makes this sheet correct -- re-read both symbols"
    )
    mirrored = sheet.placed(
        "sky130_fd_pr/pfet_01v8.sym", 0, 0, input_switches.PMOS_ROT, input_switches.PMOS_FLIP
    )
    for terminal in ("D", "G", "S"):
        assert mirrored[terminal] == nmos[terminal], (
            f"mirrored the PMOS puts {terminal} at {mirrored[terminal]}, "
            f"where the NMOS keeps it at {nmos[terminal]}"
        )


@needs_xschem
def test_the_sheet_declares_exactly_the_blocks_terminals(netlisted):
    """The boundary, in the order an instance of the symbol would wire it."""
    # Folded first: this boundary is sixteen ports and does not wrap today, so
    # the unfolded read agrees with it and cannot fail. The DAC switches'
    # twenty-five do wrap, which is where that was found.
    joined = sheet.joined(netlisted)
    header = re.search(r"^\*\*\.subckt\s+(?P<name>\S+)\s+(?P<ports>.+)$", joined, re.M)
    assert header is not None, "the editor wrote no subcircuit header"
    assert header["name"] == analog.INPUT_SWITCHES_NAME
    assert header["ports"].split() == analog.input_switch_terminals()


@needs_xschem
def test_nothing_on_the_sheet_floats(netlisted):
    """Every terminal of every device reaches a terminal of the block.

    This block is whole -- unlike the tile's sheet it waits for nothing -- so
    the assertion can be made outright: a device wired to nothing nets to a
    name of the editor's own invention, which is how the dummy's PMOS hanging
    one pin short of the `vs` trunk was found rather than reasoned about.
    """
    carried = {net for _, nets, _ in sheet.compared(netlisted).values() for net in nets}
    assert carried == set(analog.input_switch_terminals())


@needs_xschem
@pytest.mark.parametrize(
    ("old", "new", "complaint"),
    [
        ("phi_bot_n", "phi_bot", "not a transmission gate"),
        ("Xinp9 b9 phi_bot_n vs vdd", "Xinp9 b8 phi_bot_n vs vdd", "neighbour's plate"),
        ("Xin9 b9 phi_bot vs vss", "Xin9 b9 phi_bot vdd vss", "source is vdd, not vs"),
    ],
)
def test_the_generator_refuses_a_row_that_is_not_this_one(old, new, complaint, monkeypatch):
    """The refusals, checked by making each of them happen.

    Built by editing the real netlist rather than by writing a wrong one, so a
    mutation that has gone stale says so instead of passing.
    """
    real = analog.input_switch_devices(scheme=input_switches.DRAWN_WITH)
    assert any(old in line for line in real), f"{old!r} is not in the netlist, so this is stale"
    monkeypatch.setattr(
        analog,
        "input_switch_devices",
        lambda n_bits=analog.N_BITS, scheme=None: [line.replace(old, new) for line in real],
    )
    with pytest.raises(ValueError, match=complaint):
        input_switches.check()


@needs_xschem
def test_a_swapped_pair_of_weights_is_refused(monkeypatch):
    """The weighting is compared branch by branch, checked by breaking it.

    A row drawn with two branches' multipliers exchanged samples an array whose
    settling no longer tracks its weights, and a check that compared the
    multipliers as a set would pass it.
    """
    real = analog.input_switch_devices(scheme=input_switches.DRAWN_WITH)
    swapped = [
        line.replace("mult=256 m=256", "mult=512 m=512")
        if "mult=256" in line
        else line.replace("mult=512 m=512", "mult=256 m=256")
        for line in real
    ]
    assert swapped != real, "the mutation changed nothing, so it is stale"
    monkeypatch.setattr(
        analog, "input_switch_devices", lambda n_bits=analog.N_BITS, scheme=None: swapped
    )
    with pytest.raises(ValueError, match="binary row"):
        input_switches.check()


def test_the_symbols_pin_order_is_the_blocks_terminal_order():
    """A symbol's port order is the order of its pin records, and a SPICE
    instance wires by position, so this is electrical and not cosmetic."""
    if not input_switches.SYMBOL.exists():
        pytest.skip(f"{input_switches.SYMBOL.name} not generated yet")
    declared = TERMINAL.finditer(input_switches.SYMBOL.read_text())
    records = [(found["name"], found["dir"]) for found in declared]
    assert records == list(input_switches.directions().items())


def test_the_symbol_is_the_generators_current_output():
    """The symbol carries the interface and no arrangement, so it is generated
    in every stage and the committed file is held to the generator."""
    if not input_switches.SYMBOL.exists():
        pytest.skip(f"{input_switches.SYMBOL.name} not generated yet")
    assert input_switches.SYMBOL.read_text() == input_switches.symbol()


@needs_pdk
def test_which_side_a_plate_is_drawn_on_does_not_change_the_port_order():
    """The lesson that cost this project a miswired symbol twice."""
    moved = dict.fromkeys(analog.input_switch_terminals(), "left")
    rearranged = input_switches.symbol()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(input_switches, "sides", lambda n_bits=analog.N_BITS: moved)
        assert input_switches.symbol() != rearranged
        order = [found["name"] for found in TERMINAL.finditer(input_switches.symbol())]
    assert order == analog.input_switch_terminals()


@needs_pdk
def test_the_stage_the_sheet_is_at_holds_its_own_contract():
    """While the generator owns the arrangement, the committed sheet is its
    output byte for byte; once a person owns it, it is held by the netlist
    comparison above instead.

    What byte-equality catches and the comparison cannot: the generator moving
    on while the sheet it wrote stays behind. The old sheet still netlists to
    the same circuit, and the two files have quietly stopped being one artifact.
    """
    assert input_switches.ARRANGEMENT in STAGES, f"unknown stage, not one of {STAGES}"
    if input_switches.ARRANGEMENT == "generated":
        assert input_switches.SHEET.read_text() == input_switches.sheet()


@needs_pdk
def test_regenerating_leaves_a_hand_drawn_sheet_alone(tmp_path, monkeypatch):
    """Once the arrangement is a person's, `make schematic` does not throw it
    away; what it would have written goes under build/ to be read."""
    drawing = tmp_path / input_switches.SHEET.name
    symbol = tmp_path / input_switches.SYMBOL.name
    drawing.write_text("drawn by hand\n")
    monkeypatch.setattr(input_switches, "SHEET", drawing)
    monkeypatch.setattr(input_switches, "SYMBOL", symbol)
    monkeypatch.setattr(input_switches, "PROPOSED", tmp_path / "build" / drawing.name)
    monkeypatch.setattr(input_switches, "ARRANGEMENT", "drawn")

    assert input_switches.main([]) == 0
    assert drawing.read_text() == "drawn by hand\n"
    assert (tmp_path / "build" / drawing.name).read_text() == input_switches.sheet()
    assert symbol.read_text() == input_switches.symbol(), "the symbol is generated in every stage"

    assert input_switches.main(["--force"]) == 0
    assert drawing.read_text() == input_switches.sheet(), "--force did not regenerate"


@needs_pdk
def test_a_missing_sheet_is_generated_even_once_the_stage_is_drawn(tmp_path, monkeypatch):
    """The bootstrap has to keep working after the stage has moved on, or a
    fresh checkout of a sheet nobody committed has no way back."""
    drawing = tmp_path / input_switches.SHEET.name
    monkeypatch.setattr(input_switches, "SHEET", drawing)
    monkeypatch.setattr(input_switches, "SYMBOL", tmp_path / input_switches.SYMBOL.name)
    monkeypatch.setattr(input_switches, "PROPOSED", tmp_path / "build" / drawing.name)
    monkeypatch.setattr(input_switches, "ARRANGEMENT", "drawn")

    assert input_switches.main([]) == 0
    assert drawing.read_text() == input_switches.sheet()


def test_no_two_names_sit_on_one_point():
    """Two symbols on one point is one net named twice, which the netlist does
    not notice and the editor's own check reports without saying where.

    It is also how a name drawn on a stub once landed on the neighbour's body
    tie and merged two nets. Here every name sits on its own pin, and the two
    devices of a pair are far enough apart that the NMOS's bulk and the PMOS's
    gate cannot meet.
    """
    assert sheet.stacked(input_switches.SHEET.read_text()) == {}


def test_the_sheet_and_its_symbol_are_committed():
    """A drawing nobody committed is a drawing the next checkout does not have."""
    tracked = subprocess.run(
        ["git", "ls-files", "xschem"],
        cwd=sheet.REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert f"xschem/{input_switches.SHEET.name}" in tracked
    assert f"xschem/{input_switches.SYMBOL.name}" in tracked
