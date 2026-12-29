"""The tile template, read rather than transcribed.

Two jobs. The first is the reader itself: a regex that stops matching partway
through a file returns a short answer and no error, which is the failure mode
a parser like this has, so what it read is checked against the file's own
counts. The second is the floorplan budget, whose numbers were derived by hand
from this file and are the kind that stay right until the template moves.
"""

from __future__ import annotations

import pathlib
import re

import pytest

import template
from tinytapeout import (
    GROUND,
    POWER_STRIPE_INSET_MAX,
    POWER_STRIPE_LAYER,
    POWER_STRIPE_WIDTH_MIN,
    SUPPLY,
    SUPPLY_ANALOG,
)

REPO = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "pyproject.toml").exists())
FLOORPLAN = REPO / "docs" / "floorplan.md"

#: The die as the floorplan document states it, in micrometres: two numbers
#: written as a product. The document explains them at length; this finds the
#: pair to compare.
DOCUMENTED = re.compile(r"\*\*(\d+\.\d+) x (\d+\.\d+) um\*\*")

#: The split as that document states it: the digital half's height, which is
#: the one number in the budget that is a decision rather than a reading.
SPLIT = re.compile(r"^    digital\s+\d+\.\d+ x (\d+(?:\.\d+)?)\s", re.M)

#: Edges a pin may sit on, as a fraction of the die's height: the template
#: puts every pin on the top or the bottom, which is what decides that the
#: digital half goes at the top and the analog half at the bottom.
EDGE = 0.05


def test_the_template_is_vendored_where_the_reader_looks_for_it():
    """It is committed so that a shuttle-side change shows up as a diff rather
    than as a surprise at submission; `layout/PROVENANCE` says where from."""
    assert template.PATH.exists(), f"{template.PATH} is missing"


def test_the_pins_read_are_the_pins_the_file_says_it_holds():
    """The reader's own guard, asserted rather than trusted: this is the test
    that fails if the DEF's syntax ever drifts from what the pattern expects."""
    assert template.pins()
    assert len(template.pins()) == len({p.declaration for p in template.pins()})


def test_every_pin_is_on_one_of_the_two_edges():
    """Each half's pins are on its own edge, which is the whole reason the
    floorplan puts the digital half at the top and the analog at the bottom."""
    _, height = template.die_area()
    for pin in template.pins():
        near = min(pin.y, height - pin.y)
        assert near <= EDGE * height, f"{pin.declaration} sits {pin.y:g} um up a {height:g} um die"


def test_the_analog_pins_are_on_the_opposite_edge_to_the_digital_ones():
    """If they shared an edge the split would be a free choice; they do not."""
    _, height = template.die_area()
    analog = [p.y for p in template.pins() if p.name == template.analog_group().name]
    digital = [p.y for p in template.pins() if p.name != template.analog_group().name]
    assert max(analog) < height / 2 < min(digital)


def test_the_analog_pins_are_evenly_spaced():
    """A pitch is only a pitch if every gap is the same one."""
    assert template.analog_pitch() > 0


def test_the_floorplan_document_states_the_die_the_template_draws():
    """The budget's numbers were derived from this file by hand. A template
    that moves has to move them, and this is what says so."""
    found = DOCUMENTED.search(FLOORPLAN.read_text())
    assert found, f"{FLOORPLAN.name} states no die size to check"
    stated = tuple(float(v) for v in found.groups())
    assert stated == template.die_area(), f"the document says {stated}"


def test_the_floorplan_document_states_the_split_that_is_declared():
    """For the same reason as the die above, and it is the weaker of the two
    directions: the die moves only when the template is revendored, while the
    split is ours to change, and a document left behind by that is a budget
    argued from a number nothing uses."""
    found = SPLIT.search(FLOORPLAN.read_text())
    assert found, f"{FLOORPLAN.name} states no split to check"
    assert float(found.group(1)) == pytest.approx(template.DIGITAL_HEIGHT)


def test_the_split_leaves_a_strip_of_the_die():
    """And leaves it the full width, the two halves being stacked."""
    width, height = template.analog_strip()
    assert (width, height) == (
        template.die_area()[0],
        template.die_area()[1] - template.DIGITAL_HEIGHT,
    )


@pytest.mark.parametrize("height", [0.0, -1.0, 1e6])
def test_a_split_that_does_not_divide_the_die_is_refused(height, monkeypatch):
    """A strip of no height or of negative height is a budget that would pass
    every check below it while describing nothing."""
    monkeypatch.setattr(template, "DIGITAL_HEIGHT", height)
    with pytest.raises(ValueError):
        template.analog_strip()


def test_the_template_carries_no_supply_among_its_pins():
    """The supplies are special nets in the layout and ports in the platform's
    Verilog, which is why the port list is checked against both files and not
    against this one alone."""
    names = {p.name for p in template.pins()}
    assert not names & {GROUND, SUPPLY, SUPPLY_ANALOG}


@pytest.mark.parametrize("call", [template.die_area, template.pins, template.groups])
def test_a_missing_template_is_refused_rather_than_read_as_empty(call, monkeypatch):
    """A reader that answers from a file that is not there answers zero pins
    on a die of no size, and every test above would pass."""
    monkeypatch.setattr(template, "PATH", template.PATH.with_name("absent.def"))
    with pytest.raises(FileNotFoundError):
        call()


def test_the_template_declares_power_as_a_name_with_no_geometry():
    """The whole resolution of the supply-naming question rests on this.

    The template declares `VGND` and `VPWR`, and the specification, the
    Verilog template and the platform's Magic script all call the 1.8 V rail
    `VDPWR`. That read as two upstream repositories contradicting each other
    until someone asked what this file actually *places*: nothing. Both
    entries are a name and a `USE`, with no routing under either, and the 51
    pins include no supply -- so the file binds no supply geometry and cannot
    be the authority on what a supply is called.

    Asserted rather than remembered, because a template refresh that began
    placing supplies would make the question live again and nothing else
    would notice.
    """
    nets = template.special_nets()
    assert {name: net.use for name, net in nets.items()} == {
        "VGND": "GROUND",
        "VPWR": "POWER",
    }
    carried = sorted(name for name, net in nets.items() if net.routed)
    assert not carried, (
        f"{carried} now carry geometry in {template.PATH}. The supplies were "
        "settled on the grounds that this file places none, so that reasoning "
        "has to be redone -- see tech/tinytapeout.py"
    )


def test_the_declared_supply_is_deliberately_not_the_templates_power_net():
    """A disagreement that is expected, so it is pinned rather than fixed.

    If someone later 'corrects' `SUPPLY` to the DEF's name, every port of the
    tile top stops matching the shuttle's Verilog and the labels on the drawn
    met4 stop matching the platform's script. The names differing is the
    right state, and this is what says so out loud.
    """
    power = {net.name for net in template.special_nets().values() if net.use == "POWER"}
    assert SUPPLY not in power, (
        f"{SUPPLY} is now the template's power net. Either the template was "
        "refreshed and upstream fixed the name, in which case delete this "
        "test, or SUPPLY was changed to match a file that places no supplies"
    )
    assert GROUND in {net.name for net in template.special_nets().values()}, (
        "ground is the one name the two sources always agreed on, and it is a "
        "control: if even this stopped matching, the reader is at fault "
        "rather than the naming"
    )
    assert SUPPLY_ANALOG not in {net.name for net in template.special_nets().values()}, (
        "the 3.3 V rail is named by the specification and the Magic script "
        "and by none of the four DEFs, including the two _3v3 ones"
    )


def test_a_special_net_carrying_geometry_is_seen_as_carrying_it(monkeypatch):
    """The control for the test above.

    `routed` being False for both entries is only evidence if it could have
    come back True. A reader that never sets it would report a template
    placing no supplies whatever the file said, which is precisely the answer
    the resolution wants and must not be free to invent.
    """
    routed = template._text().replace(
        "    - VPWR + USE POWER ;",
        "    - VPWR + USE POWER\n      + ROUTED met4 ( 1000 5000 ) ( 1000 220760 ) ;",
    )
    monkeypatch.setattr(template, "_text", lambda: routed)
    nets = template.special_nets()
    assert nets["VPWR"].routed, "geometry in the entry was not noticed"
    assert not nets["VGND"].routed, "the untouched entry changed too"


def test_a_special_nets_section_that_does_not_parse_is_refused(monkeypatch):
    """Short answers are this parser's failure mode, and a short answer here
    reads as a template with fewer supplies than it has."""
    # Read before patching: a lambda that calls `_text` after it has been
    # replaced by that same lambda recurses, which is how the first version
    # of these two tests failed.
    without = template._text().replace("    - VPWR + USE POWER ;\n", "")
    monkeypatch.setattr(template, "_text", lambda: without)
    with pytest.raises(ValueError, match="SPECIALNETS 2 and 1 parsed"):
        template.special_nets()


def test_a_template_without_the_section_is_refused_rather_than_read_as_empty(monkeypatch):
    stripped = re.sub(r"SPECIALNETS.*?END SPECIALNETS", "", template._text(), flags=re.S)
    monkeypatch.setattr(template, "_text", lambda: stripped)
    with pytest.raises(ValueError, match="no SPECIALNETS"):
        template.special_nets()


#: The stripe rule as the floorplan document states it: the minimum width and
#: how far from each edge a stripe may stop.
STRIPES = re.compile(r"at\s+least\s+([\d.]+) um wide running from\s+(\d+) um above the bottom")


def test_the_floorplan_document_states_the_power_stripe_rule():
    """The numbers are declared beside the code and restated in prose here.

    `tech/tinytapeout.py` is the authority -- a budget checked against a
    number in a sentence is checked against nothing, which is the standing
    finding this repository keeps against its own documents. The document is
    allowed to explain them and is held to them.
    """
    found = STRIPES.search(FLOORPLAN.read_text())
    assert found, f"{FLOORPLAN} no longer states the stripe rule"
    assert float(found.group(1)) == POWER_STRIPE_WIDTH_MIN
    assert float(found.group(2)) == POWER_STRIPE_INSET_MAX
    assert POWER_STRIPE_LAYER in FLOORPLAN.read_text()


def test_the_floorplan_document_resolves_the_supply_naming_rather_than_deferring_it():
    """The document a reader is sent to has to discuss what they were sent for.

    A deferral whose target is silent is worse than no deferral: it reads as
    an answer existing somewhere. A pointer to a document is worth exactly
    what the document says, so this asserts that it says it.
    """
    text = FLOORPLAN.read_text()
    for name in (GROUND, SUPPLY, "VPWR"):
        assert name in text, f"{name} is not discussed in {FLOORPLAN}"
    assert "SPECIALNETS" in text, (
        "the resolution rests on what the DEF declares and does not place, so "
        "the document has to show the block rather than assert a conclusion"
    )


def _fake_macro(root: pathlib.Path, run: str, height: float) -> None:
    """A GDS with one rectangle, so only its height is under test."""
    gdspy = pytest.importorskip("gdspy")
    where = root / "build/lane2/runs" / run / "54-klayout-streamout"
    where.mkdir(parents=True)
    # `exclude_from_current` keeps gdspy's global registry out of it, so the
    # cell can carry the macro's real name in every fake rather than a
    # unique one -- the name is not what is under test, and a test whose
    # fixture differs from the real article in a second way is a worse test.
    cell = gdspy.Cell("sar_top", exclude_from_current=True)
    cell.add(gdspy.Rectangle((0.0, 0.0), (334.88, height)))
    library = gdspy.GdsLibrary()
    library.add(cell)
    library.write_gds(str(where / "sar_top.klayout.gds"))


def test_the_macro_is_chosen_by_its_height_and_a_near_miss_is_refused(tmp_path):
    """Three callers each carried a literal path and two named the 70 um run.

    A path that exists, opens, and has sixty pins on it looks exactly like
    the right one, which is why this is chosen by the declared height instead
    of by a name. The control is the second half: a tree holding only a run
    of the wrong height must **raise** rather than return the nearest thing,
    because returning a near miss is how the wrong macro got read for a
    month.
    """
    want = template.DIGITAL_HEIGHT
    _fake_macro(tmp_path, "right", want)
    _fake_macro(tmp_path, "committed", want + 5.0)
    chosen = template.macro_gds(tmp_path)
    assert "right" in str(chosen), f"chose {chosen} over the run at the declared height"

    empty = tmp_path / "none"
    empty.mkdir()
    with pytest.raises(FileNotFoundError):
        template.macro_gds(empty)

    wrong = tmp_path / "wrong"
    _fake_macro(wrong, "committed", want + 5.0)
    with pytest.raises(ValueError, match=f"{want}"):
        template.macro_gds(wrong)


def test_the_pin_template_is_the_file_the_hardening_config_names(tmp_path):
    """Which DEF the macro's pins came from is read, never written down twice.

    The name of that file is a fact the flow already holds -- LibreLane is
    handed it as `FP_DEF_TEMPLATE` -- so a checker that carried its own copy
    could be graded against a file the harden does not use, which is this
    repository's most repeated defect and the one `macro_gds` above exists
    to undo. The `dir::` prefix resolves against the config's own directory,
    which is the half that a hand-written path gets wrong.

    The controls are the two ways the pair can be broken: a config that
    names nothing, and a config that names a file which is not there. Both
    must raise rather than return a path, because a reader that falls back
    to a default reports on whatever it found.
    """
    root = pathlib.Path(template.__file__).resolve().parent.parent
    named = template.macro_pin_template(root)
    assert named.exists() and named.suffix == ".def"
    assert named.parent == (root / template.MACRO_CONFIG).parent, (
        f"{named} was not resolved against the config's own directory"
    )
    assert len(template.macro_pins(root)) > 0

    (tmp_path / "hdl/openlane").mkdir(parents=True)
    config = tmp_path / template.MACRO_CONFIG
    config.write_text('{"DESIGN_NAME": "sar_top"}')
    with pytest.raises(FileNotFoundError, match="FP_DEF_TEMPLATE"):
        template.macro_pin_template(tmp_path)

    config.write_text('{"FP_DEF_TEMPLATE": "dir::absent.def"}')
    with pytest.raises(FileNotFoundError, match="absent.def"):
        template.macro_pin_template(tmp_path)
