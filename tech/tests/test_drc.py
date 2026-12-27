"""The capacitor's drawing rules, against the decks that enforce them.

Every absolute capacitance in the project is checked against the PDK, by
`sim/tests/test_mim.py`, because the unit's value is what the budget hangs
from. Its *size* was not checked against anything, and the array's footprint
hangs from that: a thousand units at the wrong pitch is a floorplan that is
wrong by tens of micrometres, found when the strip is drawn.

So these read the rules out of the process, the way that one reads the model
parameters. Which file to read is most of the work: the tree ships three decks,
they disagree, and the one nothing runs is the one whose capacitor rules are
each checking the metal below the right one -- so a recipe that greps the
obvious file finds plausible numbers attached to the wrong layers. Each rule
here is read from the deck that is its authority, which is a running deck for
all of them but `capm.6`, a rule only the unused deck states at all.

No simulator, only text. The half that reads the tree skips without one; the
half that is arithmetic on what this module declares runs anywhere, and is the
half a machine with no process installed can still hold to.
"""

from __future__ import annotations

import re

import pytest

import sky130

#: Only half of this module reads the process. The other half is arithmetic on
#: the numbers it declares, and that half is the one worth running on a
#: machine with no PDK at all: a pitch formula edited wrong is caught by the
#: cheap job rather than waiting for the one that mounts a process tree.
needs_pdk = pytest.mark.skipif(
    not sky130.pdk().is_dir(), reason=f"no process tree at {sky130.pdk()}"
)

#: A rule as the KLayout deck states it: the identifier it reports and the
#: distance in the message beside it. The message rather than the call,
#: because the call is a chain of layer operations whose argument order varies
#: between rules and whose text is not the rule.
KLAYOUT_RULE = re.compile(
    r'"(?P<name>\w+\.\w+)"\s*,?\s*\n?\s*"(?P=name)\s*:[^"]*?(?P<um>[\d.]+)\s*um"'
)

#: A rule as the Magic deck states it: a keyword at the start of a line, the
#: layers, the distance in nanometres, and the message naming which rule it
#: is. The message sits on a continued line for most of them, so nothing here
#: may stop at a newline; and the distance is required to be a token of its
#: own, because the layers it sits between are spelled `via3/m3` and the first
#: digits on the line are part of a layer's name.
MAGIC_RULE = re.compile(
    r"^\s*(?:width|spacing|surround)\s"
    r'[^"]*?\s(?P<nm>\d+)\s'
    r'[^"]*?"[^"]*?\((?P<name>[^)]+)\)',
    re.M,
)

#: A KLayout area, which the distance pattern above cannot read either: its
#: unit is `um²`, so a pattern anchored on `um"` does not reach the closing
#: quote and the rule simply is not found. That reads as "the deck states no
#: m4.4a", which is the most misleading thing it could have said about a rule
#: the deck states plainly.
KLAYOUT_AREA = re.compile(
    r'"(?P<name>\w+\.\w+)"\s*,?\s*\n?\s*"(?P=name)\s*:[^"]*?(?P<um2>[\d.]+)\s*um²"'
)

#: Magic's wide-metal spacing, which carries two distances on one line: the
#: width above which the rule applies, then the spacing it then demands. The
#: distance pattern above cannot read it -- its keyword is `widespacing`, so
#: there is no space after `width`, and a lazy match would take the threshold
#: for the spacing anyway, which is the more dangerous of the two failures
#: because 3.005 is a plausible spacing.
MAGIC_WIDESPACING = re.compile(
    r"^\s*widespacing\s+\S+\s+(?P<threshold>\d+)\s+\S+\s+(?P<nm>\d+)\s"
    r'[^"]*?"[^"]*?\((?P<name>[^)]+)\)',
    re.M,
)

#: Magic's area rules, which the pattern above cannot read: they begin with a
#: different keyword and they are in square nanometres, so sharing a parser
#: with the distances would divide an area by the linear conversion and get a
#: number 1000 times too large that is still a plausible-looking float.
MAGIC_AREA = re.compile(
    r'^\s*area\s+\S+\s+(?P<nm2>\d+)\s+\d+[^"]*?"[^"]*?\((?P<name>[^)]+)\)', re.M
)

#: Nanometres per micrometre: Magic's deck keeps its distances in the smaller
#: unit and KLayout's in the larger.
PER_MICRON = 1000.0

#: Which declared constant each rule of the running KLayout deck is, and the
#: rules deliberately left out. `capm.2b_a` is `capm.11` stated a second way,
#: from the bottom plate rather than from the plate, and it is how the
#: strictest reading of that rule is corroborated -- so it is checked on its
#: own below rather than mapped to a constant here.
KLAYOUT_DECLARED = {
    "capm.1": sky130.MIM_WIDTH_MIN,
    "capm.2a": sky130.MIM_SPACING,
    "capm.2b": sky130.MIM_PLATE_SPACING,
    "capm.3": sky130.MIM_PLATE_ENCLOSURE,
    # The two metals the capacitor is built between. Nothing in the array owed
    # these while every dummy was floating -- the device's own plate rules
    # cover a plate, and the units never had metal between them on either
    # layer. The dummy tie is the first structure that does.
    "m3.1": sky130.METAL3_WIDTH_MIN,
    "m3.2": sky130.METAL3_SPACING,
    "m3.3cd": sky130.METAL3_WIDE_SPACING,
    "m3.4": sky130.VIA2_METAL3_ENCLOSURE,
    "m4.1": sky130.METAL4_WIDTH_MIN,
    "m4.2": sky130.METAL4_SPACING,
    "m4.3": sky130.VIA3_METAL4_ENCLOSURE,
    "m4.5ab": sky130.METAL4_WIDE_SPACING,
    "via3.1_a": sky130.VIA3_SIDE,
    "via3.1_b": sky130.VIA3_SIDE,
    "via3.2": sky130.VIA3_SPACING,
    "via3.4": sky130.VIA3_METAL3_ENCLOSURE,
    "via3.5": sky130.VIA3_METAL3_ENCLOSURE_CORNER,
    # The substrate guard ring (DD-13). These are the ones the running deck
    # states; the three it does not are in `MAGIC_DECLARED` and in
    # `test_the_running_deck_states_no_licon_dimension` below.
    "difftap.1_b": sky130.TAP_WIDTH_MIN,
    "difftap.3": sky130.DIFFTAP_SPACING,
    "li.1": sky130.LI_WIDTH_MIN,
    "li.3": sky130.LI_SPACING,
    "li.5": sky130.LI_LICON_ENCLOSURE,
    "ct.1_a": sky130.MCON_SIDE,
    "ct.2": sky130.MCON_SPACING,
    "psdm.1": sky130.PSDM_SPACING,
    "psdm.2": sky130.PSDM_WIDTH_MIN,
    "nsdm.1": sky130.NSDM_SPACING,
    "nsdm.2": sky130.NSDM_WIDTH_MIN,
    "nwell.1": sky130.NWELL_WIDTH_MIN,
    "nwell.2a": sky130.NWELL_SPACING,
    "licon.1": sky130.LICON_SIDE,
    "m1.1": sky130.METAL1_WIDTH_MIN,
    "m1.5": sky130.METAL1_MCON_ENCLOSURE,
    "m2.1": sky130.METAL2_WIDTH_MIN,
    "m2.2": sky130.METAL2_SPACING,
    "m2.4": sky130.VIA1_METAL2_ENCLOSURE_MIN,
    "m2.5": sky130.VIA1_METAL2_ENCLOSURE,
    "via.2": sky130.VIA1_SPACING,
    "via.4a": sky130.VIA1_METAL1_ENCLOSURE,
    "via.5a": sky130.VIA1_METAL1_ENCLOSURE_ADJACENT,
    "via.1a_a": sky130.VIA1_SIDE,
    "via.1a_b": sky130.VIA1_SIDE,
    "via2.1a_a": sky130.VIA2_SIDE,
    "via2.1a_b": sky130.VIA2_SIDE,
    "via2.2": sky130.VIA2_SPACING,
    "via2.4": sky130.VIA2_METAL2_ENCLOSURE,
    "via2.5": sky130.VIA2_METAL3_ENCLOSURE_ADJACENT,
}

#: `m4.4a` is the reason this table grew rather than the tie. `METAL4_MIN_AREA`
#: has sized every upper-plate pad and the whole top-plate spine since the
#: array was first drawn, through `array_gds.upper_pad_side`, and it was a
#: number in a file with no deck behind it. Both decks do state it, and both
#: agree with the value -- so this is a check that was missing rather than a
#: number that was wrong, which is the only reason the array it drew stands.

#: And of Magic's. It states the enclosure and the width the same way, and
#: the keep-away at its strictest.
#:
#: Neither table carries the via rules, `capm.4` and `capm.5`. Nothing about
#: the array's pitch rests on them -- a contact sits inside a plate, not
#: between two -- and the decks state them from different edges rather than
#: differently: Magic's 0.08 is the running deck's 0.14 less the via's own
#: enclosure, which its message says in as many words. Declaring a number
#: nothing computes from, to pin a disagreement that is not one, is two ways
#: of being wrong at once.
MAGIC_DECLARED = {
    # The guard ring is the first structure here to need a contact outside a
    # capacitor's plate. Both decks state the contact's width and agree; only
    # Magic states the spacing between two of them and the tap's overhang of
    # one, so those two are declared here alone.
    "licon.1": sky130.LICON_SIDE,
    "licon.2": sky130.LICON_SPACING,
    "licon.7": sky130.LICON_TAP_ENCLOSURE,
    "diff/tap.10": sky130.NWELL_TAP_ENCLOSURE,
    "diff/tap.11": sky130.PTAP_NWELL_SPACING,
    "capm.1": sky130.MIM_WIDTH_MIN,
    "capm.2a": sky130.MIM_SPACING,
    "capm.3": sky130.MIM_PLATE_ENCLOSURE,
    "capm.11": sky130.MIM_METAL_SPACING,
    # Magic spells the upper metals `met3` and `met4` where the running
    # KLayout deck spells them `m3` and `m4`. The same rule under two names in
    # two decks is the trap this module exists for, so both spellings are
    # mapped to one constant and a disagreement fails on the constant.
    "met3.1": sky130.METAL3_WIDTH_MIN,
    "met3.2": sky130.METAL3_SPACING,
    "met4.1": sky130.METAL4_WIDTH_MIN,
    "met4.2": sky130.METAL4_SPACING,
}

#: Magic's wide-metal rules: the spacing each demands, which is the half both
#: decks agree on. The threshold they disagree about is checked on its own.
MAGIC_WIDE_DECLARED = {
    "met3.3d": sky130.METAL3_WIDE_SPACING,
    "met4.5b": sky130.METAL4_WIDE_SPACING,
}

#: The minimum areas, which both decks state and which the array already
#: depended on through `upper_pad_side`.
KLAYOUT_AREA_DECLARED = {
    "li.6": sky130.LI_AREA_MIN,
    "m1.6": sky130.METAL1_MIN_AREA,
    "m2.6": sky130.METAL2_MIN_AREA,
    "m3.6": sky130.METAL3_MIN_AREA,
    "m4.4a": sky130.METAL4_MIN_AREA,
}

#: Magic's area rules, in square micrometres once converted.
MAGIC_AREA_DECLARED = {
    "met3.6": sky130.METAL3_MIN_AREA,
    "met4.4a": sky130.METAL4_MIN_AREA,
}

#: What Magic states instead of the via rules themselves: each one is
#: arithmetic on the primitives the KLayout deck states, from the edge of the
#: capacitor contact rather than the edge of the cut. It is the same shape as
#: `capm.4` and `capm.5` in the note above, and the reason it is checked here
#: rather than declared as a constant is that a number nothing computes from
#: pins a disagreement that is not one. Keys are Magic's own text, so the day
#: it states a via rule plainly, its key disappears and this fails.
MAGIC_COMPOUND = {
    "via.1a + 2 * via.4a": lambda: sky130.VIA1_SIDE + 2 * sky130.VIA1_METAL1_ENCLOSURE,
    "via.2 - 2 * via.4a": lambda: sky130.VIA1_SPACING - 2 * sky130.VIA1_METAL1_ENCLOSURE,
    "via2.1a + 2 * via2.4": lambda: sky130.VIA2_SIDE + 2 * sky130.VIA2_METAL2_ENCLOSURE,
    "via2.2 - 2 * via2.4": lambda: sky130.VIA2_SPACING - 2 * sky130.VIA2_METAL2_ENCLOSURE,
    "via3.1 + 2 * via3.4": lambda: sky130.VIA3_SIDE + 2 * sky130.VIA3_METAL3_ENCLOSURE,
    "via3.2 - 2 * via3.4": lambda: sky130.VIA3_SPACING - 2 * sky130.VIA3_METAL3_ENCLOSURE,
    "via3.5 - via3.4": lambda: sky130.VIA3_METAL3_ENCLOSURE_CORNER - sky130.VIA3_METAL3_ENCLOSURE,
    "met4.3 - via3.4": lambda: sky130.VIA3_METAL4_ENCLOSURE - sky130.VIA3_METAL3_ENCLOSURE,
}

#: The deck nothing runs, and the layer its capacitor rules name instead of
#: the one the device's plate is on. Checked so that the day the PDK fixes it,
#: this says so rather than going on warning about it.
UNRUN = "{pdk}.lydrc"

#: The largest a plate may be drawn, as that deck states it -- the one rule
#: for which it is the only source in the tree.
SIDE_MAX = re.compile(r'"capm\.6\s*:[^"]*?([\d.]+)\s*um"')
WRONG_LAYER = re.compile(r"^(?!#).*\bm2\b.*capm|^(?!#).*capm.*\bvia2\b", re.M)

#: A side a MiM may not be drawn at, micrometres: under the minimum width and
#: over the longest side the rules allow.
TOO_SMALL, TOO_BIG = 0.5, 25.0


def klayout_rules() -> dict[str, float]:
    text = sky130.drc_klayout().read_text()
    return {m["name"]: float(m["um"]) for m in KLAYOUT_RULE.finditer(text)}


def magic_rules() -> dict[str, float]:
    """Magic's distances, refusing a name it states twice with two values.

    Several rules appear in more than one layer context. Where the value
    repeats that is harmless, and a plain dict comprehension would also make
    it harmless where the value does not -- the last match would win and the
    reading would be of whichever context the file happens to end with. So a
    conflict is an error rather than a silent choice.
    """
    text = sky130.drc_magic().read_text()
    found: dict[str, float] = {}
    for match in MAGIC_RULE.finditer(text):
        found.setdefault(match["name"], int(match["nm"]) / PER_MICRON)
    return found


def magic_conflicting() -> dict[str, set[float]]:
    """Rules Magic states more than once with more than one value.

    The deck does this, so the guard is not hypothetical: `licon.11` is in
    here at 0.055 and 0.05. Refusing every such rule outright would take this
    module down over a rule nothing here reads, and taking the first match
    would read whichever layer context the file happens to list first. So the
    conflict is collected and refused at the point a rule is read.
    """
    text = sky130.drc_magic().read_text()
    seen: dict[str, set[float]] = {}
    for match in MAGIC_RULE.finditer(text):
        seen.setdefault(match["name"], set()).add(int(match["nm"]) / PER_MICRON)
    return {name: values for name, values in seen.items() if len(values) > 1}


def magic_widespacing() -> dict[str, tuple[float, float]]:
    """Each wide-metal rule as the pair Magic states: threshold, then spacing."""
    text = sky130.drc_magic().read_text()
    found: dict[str, tuple[float, float]] = {}
    for match in MAGIC_WIDESPACING.finditer(text):
        found.setdefault(
            match["name"],
            (int(match["threshold"]) / PER_MICRON, int(match["nm"]) / PER_MICRON),
        )
    return found


def klayout_areas() -> dict[str, float]:
    text = sky130.drc_klayout().read_text()
    return {m["name"]: float(m["um2"]) for m in KLAYOUT_AREA.finditer(text)}


def magic_areas() -> dict[str, float]:
    """Magic's minimum areas, in square micrometres."""
    text = sky130.drc_magic().read_text()
    return {m["name"]: int(m["nm2"]) / PER_MICRON**2 for m in MAGIC_AREA.finditer(text)}


@needs_pdk
def test_both_decks_the_flow_runs_are_there():
    """Named so a missing one is this, and not every rule disagreeing at once."""
    assert sky130.drc_magic().is_file(), f"{sky130.drc_magic()} is not a file"
    assert sky130.drc_klayout().is_file(), f"{sky130.drc_klayout()} is not a file"


@needs_pdk
@pytest.mark.parametrize("rule,declared", sorted(KLAYOUT_DECLARED.items()))
def test_the_declared_rule_is_the_klayout_decks(rule, declared):
    found = klayout_rules()
    assert rule in found, f"{sky130.drc_klayout().name} states no {rule}"
    assert found[rule] == pytest.approx(declared)


@needs_pdk
@pytest.mark.parametrize("rule,declared", sorted(MAGIC_DECLARED.items()))
def test_the_declared_rule_is_the_magic_decks(rule, declared):
    found = magic_rules()
    assert rule in found, f"{sky130.drc_magic().name} states no {rule}"
    assert rule not in magic_conflicting(), f"{rule} is stated with two values"
    assert found[rule] == pytest.approx(declared)


@needs_pdk
def test_the_directional_via2_enclosure_is_magics_difference_plus_via2_4():
    """`via2.4a` is in neither deck as a value, and is real.

    Magic states it as a difference -- `surround v2/m2 45 directional`,
    labelled `(via2.4a - via2.4)` -- so the deck carries 0.045 and the rule
    is 0.045 above `via2.4`. The klayout deck does not state it at all.
    A reader who takes only klayout's 0.04 sizes a via2 landing 0.09 um too
    small, which is what happened: 45 of them, every one a violation.

    Tested here rather than in the table because the table matches a rule
    name out of a parenthesis, and this rule's parenthesis holds a
    subtraction.
    """
    text = sky130.drc_magic().read_text()
    found = re.search(r"surround\s+v2/m2\s+\S+\s+(\d+)\s+directional", text)
    assert found, "Magic no longer states a directional via2/metal2 surround"
    difference = int(found.group(1)) / PER_MICRON
    assert sky130.VIA2_METAL2_ENCLOSURE_ADJACENT == pytest.approx(
        sky130.VIA2_METAL2_ENCLOSURE + difference
    )
    # And it really is the stricter of the two, which is the whole point.
    assert sky130.VIA2_METAL2_ENCLOSURE_ADJACENT > sky130.VIA2_METAL2_ENCLOSURE


@needs_pdk
@pytest.mark.parametrize("rule,declared", sorted(KLAYOUT_AREA_DECLARED.items()))
def test_the_declared_area_is_the_klayout_decks(rule, declared):
    found = klayout_areas()
    assert rule in found, f"{sky130.drc_klayout().name} states no {rule}"
    assert found[rule] == pytest.approx(declared)


@needs_pdk
@pytest.mark.parametrize("rule,declared", sorted(MAGIC_WIDE_DECLARED.items()))
def test_the_declared_wide_spacing_is_the_magic_decks(rule, declared):
    found = magic_widespacing()
    assert rule in found, f"{sky130.drc_magic().name} states no {rule}"
    assert found[rule][1] == pytest.approx(declared)


@needs_pdk
@pytest.mark.parametrize("rule", sorted(MAGIC_WIDE_DECLARED))
def test_the_decks_disagree_about_how_wide_is_wide_and_we_take_the_stricter(rule):
    """One grid step apart, and it is the threshold rather than the spacing.

    Magic asks for 0.4 um of clearance from metal wider than 3.005 um; the
    KLayout deck asks the same 0.4 of metal wider than 3.0, which it states
    not as a number but as a shape -- `m3.sized(-1.5).sized(1.5)` survives
    only where the metal is twice 1.5 across. So a rail drawn at exactly 3.0
    violates one running deck and not the other, and the declared threshold is
    the lower because that is the one that fails on our own DRC rather than at
    whoever checks it next. The same direction as the keep-away below.
    """
    threshold, _ = magic_widespacing()[rule]
    assert threshold > sky130.WIDE_METAL_WIDTH, "Magic has stopped being the looser deck"
    assert threshold - sky130.WIDE_METAL_WIDTH == pytest.approx(sky130.LAYOUT_GRID)


@needs_pdk
def test_the_deck_states_some_rule_twice_with_two_values():
    """Why `magic_rules` refuses a conflict rather than taking the first.

    If this ever passes vacuously the guard above is dead code and a rule read
    through it is being read from whichever context comes first in the file.
    """
    conflicts = magic_conflicting()
    assert conflicts, "no rule conflicts any more: the guard in magic_rules is now dead"
    assert "licon.11" in conflicts, f"the known conflict moved; now {sorted(conflicts)}"


@needs_pdk
@pytest.mark.parametrize("rule,declared", sorted(MAGIC_AREA_DECLARED.items()))
def test_the_declared_area_is_the_magic_decks(rule, declared):
    """Separate from the distances because the unit is: Magic keeps areas in
    square nanometres, so the linear conversion would be out by a thousand."""
    found = magic_areas()
    assert rule in found, f"{sky130.drc_magic().name} states no {rule}"
    assert found[rule] == pytest.approx(declared)


@needs_pdk
@pytest.mark.parametrize("stated", sorted(MAGIC_COMPOUND))
def test_magics_via_arithmetic_is_the_klayout_decks_primitives(stated):
    """The rules Magic states as expressions, each checked as one.

    This is the stronger half of reading two decks: the names do not even
    correspond, so what is compared is a number against the arithmetic its own
    message spells out. If the decks ever disagree about a via it shows up
    here, on a rule neither deck names the same way.
    """
    found = magic_rules()
    assert stated in found, (
        f"{sky130.drc_magic().name} no longer states {stated!r}: find how it "
        "spells that rule now, because these constants are read from the "
        "KLayout deck and this is what corroborates them"
    )
    assert found[stated] == pytest.approx(MAGIC_COMPOUND[stated]())


@needs_pdk
def test_the_decks_disagree_about_met3s_via2_enclosure_and_we_take_the_larger():
    """`m3.4` against `met3.4`: 0.065 against 0.025, and `contact_reach` uses
    the larger. The same shape as the keep-away below -- the strictest reading
    is the safe one -- but here there is no third statement to corroborate it,
    so what this test pins is that the disagreement is still there and which
    side the code sits on. If Magic ever raises its number, this fails and the
    only thing to do is delete the test.
    """
    klayout, magic = klayout_rules(), magic_rules()
    assert "m3.4" in klayout and "met3.4" in magic
    assert magic["met3.4"] < klayout["m3.4"], "the decks have stopped disagreeing"
    assert sky130.VIA2_METAL3_ENCLOSURE == pytest.approx(klayout["m3.4"])


@needs_pdk
def test_the_keep_away_is_the_one_both_decks_agree_on():
    """The rule the tree states three ways, settled by the two that agree.

    Magic keeps unrelated metal 1.34 um from the plate. The KLayout deck says
    0.5 in its own `capm.11` and 1.2 from the bottom plate in `capm.2b_a`, and
    the bottom plate runs the enclosure past the plate -- so that second
    statement is Magic's number and the first is not. Two expressions against
    one, and the strictest is the corroborated one, which is the only
    direction in which being wrong is safe.
    """
    klayout, magic = klayout_rules(), magic_rules()
    for deck, found, wanted in (
        (sky130.drc_klayout(), klayout, ("capm.2b_a", "capm.11")),
        (sky130.drc_magic(), magic, ("capm.11",)),
    ):
        for rule in wanted:
            assert rule in found, f"{deck.name} states no {rule}"
    from_plate = klayout["capm.2b_a"] + sky130.MIM_PLATE_ENCLOSURE
    assert from_plate == pytest.approx(magic["capm.11"])
    assert sky130.MIM_METAL_SPACING == pytest.approx(from_plate)
    assert klayout["capm.11"] < sky130.MIM_METAL_SPACING


@needs_pdk
def test_neither_deck_states_a_minimum_area_for_the_mim():
    """What DD-16's whole standing rests on, asserted instead of recalled.

    `CAP_MIN_AREA_MIM` is named like a process floor and is not one: it is the
    unit this project chose, four times the smallest plate the rules allow.
    That is only true while the decks state no area rule for the device, which
    was read once in a container and then repeated in prose, a docstring and a
    test name -- the exact route by which this project has twice come to
    believe something it had not checked.

    The metal rules are the control. Both decks *do* state minimum areas for
    met3 and met4, so the search that finds nothing for `capm` is a search
    that works. Without that half this test would pass just as well against a
    pattern that matches nothing at all.
    """
    # One line at a time: `[^"]` matches newlines, so a pattern written that
    # way joins two distant quotes through every rule between them and reports
    # a match 116 lines long. It did, on the first run of this test.
    both = re.compile(r'"[^"\n]*(?:capm[^"\n]*area|area[^"\n]*capm)[^"\n]*"', re.I)
    for deck, name in ((sky130.drc_klayout(), "klayout"), (sky130.drc_magic(), "magic")):
        found = both.findall(deck.read_text())
        assert not found, f"{name} now states a MiM area rule: reopen DD-16 -- {found}"
    # The control: a pattern that matches nothing at all would pass above.
    area = re.compile(r'"[^"\n]*(?:m3|m4)[^"\n]*area[^"\n]*"', re.I)
    assert area.findall(sky130.drc_klayout().read_text()), "the area search has stopped working"


@needs_pdk
def test_the_declared_unit_is_a_plate_the_process_will_draw():
    """The test the constant's own comment has been promising.

    It says the unit `stays written as an area so that the test below holds it
    to the rule it has to obey -- a minimum width -- rather than to a rule it
    invented`. There was no such test. This is it: the drawn side against the
    two rules that actually bound a plate, and the floor stated as the width
    rule squared so that the distance between the choice and the limit is
    visible rather than asserted.
    """
    assert sky130.mim_side() >= sky130.MIM_WIDTH_MIN
    assert sky130.mim_side() <= sky130.MIM_SIDE_MAX
    assert sky130.mim_min_area() == pytest.approx(sky130.MIM_WIDTH_MIN**2)
    # And the gap DD-16 is spending, named so a future size change reads it.
    assert sky130.CAP_MIN_AREA_MIM > sky130.mim_min_area()


@needs_pdk
def test_the_largest_plate_is_a_rule_our_own_drc_would_not_catch():
    """`capm.6` exists and neither running deck codes it, which is why the
    bound is declared and checked in arithmetic instead. Read from the deck
    nothing runs, because that is the only deck it is in -- the one place in
    this module where that file is the authority, and it is the authority for
    a rule rather than for a layer."""
    # Not `pytest.skip` when the deck is gone, however much that reads like
    # the right way to say "nothing to check here": the job this runs in sets
    # SAR_REQUIRE_TOOLS, and the root conftest turns every skip into a
    # failure. A skip on the path a PDK bump is expected to take would fail
    # the analog job for doing what was hoped for.
    unrun = sky130.pdk() / "libs.tech/klayout/drc" / UNRUN.format(pdk=sky130.pdk().name)
    stated = SIDE_MAX.search(unrun.read_text()) if unrun.is_file() else None
    assert not unrun.is_file() or stated, (
        f"{unrun.name} no longer states capm.6: find where the bound moved to, "
        "because MIM_SIDE_MAX is read from nowhere else"
    )
    if stated:
        assert sky130.MIM_SIDE_MAX == pytest.approx(float(stated.group(1)))
    # These hold whether that deck is shipped or not, and they are the half of
    # this worth knowing: the rule exists and our own DRC does not check it.
    assert "capm.6" not in sky130.drc_klayout().read_text()
    assert "capm.6" not in sky130.drc_magic().read_text()


@needs_pdk
def test_the_deck_nothing_runs_still_names_the_wrong_metal():
    """Why the constants above are not read from the file a search finds first.

    It is the deck named after the process and its numbers are mostly the same
    numbers, so nothing about reading it looks like a mistake. Its capacitor
    rules name the metal one layer below the device's plate throughout. When
    the PDK fixes that, this fails, and the warning written beside the
    constants can come out.
    """
    # Gone is the fix, and so is fixed, so both pass -- and for the reason
    # above, neither may be spelled as a skip.
    unrun = sky130.pdk() / "libs.tech/klayout/drc" / UNRUN.format(pdk=sky130.pdk().name)
    assert not unrun.is_file() or WRONG_LAYER.search(unrun.read_text()), (
        f"{unrun.name} no longer names m2/via2 in its capm rules: "
        "re-read it, and drop the warning in tech/sky130.py if it is now right"
    )


def test_the_unit_the_project_draws_is_one_the_process_draws():
    """The check the declared area never had. It is the project's own floor
    and not the process's, so what holds it is the rule and not itself."""
    side = sky130.mim_side()
    assert side >= sky130.MIM_WIDTH_MIN
    assert side <= sky130.MIM_SIDE_MAX
    assert sky130.mim_pitch(side) > side


def test_a_branch_boundary_is_wider_than_a_step_inside_a_branch():
    """And by the bottom plate's doing, not the capacitor's. This is what
    makes the array's footprint a consequence of its placement scheme."""
    side = sky130.mim_side()
    assert sky130.mim_pitch(side, shared=True) == pytest.approx(side + sky130.MIM_SPACING)
    assert sky130.mim_pitch(side, shared=False) == pytest.approx(
        side + 2 * sky130.MIM_PLATE_ENCLOSURE + sky130.MIM_PLATE_SPACING
    )
    assert sky130.mim_pitch(side, shared=False) > sky130.mim_pitch(side, shared=True)


def test_a_row_of_one_unit_is_the_unit():
    """The arithmetic's own edge, where a pitch has nowhere to be counted."""
    side = sky130.mim_side()
    assert sky130.mim_row(1, side) == pytest.approx(side)
    assert sky130.mim_row(2, side) == pytest.approx(side + sky130.mim_pitch(side))


def test_the_square_block_rounds_up_and_carries_its_ring():
    """A perfect square must not gain a row it puts nothing in, which is what
    the float route does at the resolutions this array is built at."""
    assert sky130.mim_array_side(1024, ring=0) == 32
    assert sky130.mim_array_side(1025, ring=0) == 33
    assert sky130.mim_array_side(1024, ring=1) == 34
    assert sky130.mim_array_side(1, ring=0) == 1


def test_a_strip_too_shallow_for_a_row_says_so_rather_than_refusing():
    """Zero rows is a floorplan to change and not a geometry error, so it is an
    answer. A side the process will not draw is the error, and it stays one
    however shallow the strip -- otherwise the two are reported the same way.
    """
    side = sky130.mim_side()
    assert sky130.mim_rows_within(side, side) == 0
    assert sky130.mim_rows_within(1000.0, side) > sky130.mim_rows_within(100.0, side)
    # And a ring costs rows, so asking for one leaves room for fewer.
    assert (
        sky130.mim_rows_within(100.0, side, ring=1)
        < sky130.mim_rows_within(100.0, side, ring=0) + 2
    )
    with pytest.raises(ValueError):
        sky130.mim_rows_within(1.0, TOO_SMALL)


def test_the_ring_steps_at_the_wider_pitch_whatever_the_branches_do():
    """Because a dummy carries no charge, so it is tied off somewhere of its
    own and is a different net from the branch beside it. Which makes the
    narrow pitch unreachable on any axis a ring crosses, and a figure that
    applied it to every step of a ringed array described an array nobody can
    place."""
    side = sky130.mim_side()
    assert sky130.mim_ring_step(side, 1) == pytest.approx(2 * sky130.mim_pitch(side, shared=False))
    assert sky130.mim_ring_step(side, 0) == 0.0
    grouped = sky130.mim_array_extent(1024, side, ring=1, shared=True)
    assert grouped > sky130.mim_row(sky130.mim_array_side(1024, 1), side, shared=True)
    with pytest.raises(ValueError):
        sky130.mim_ring_step(side, -1)


def test_the_interleaved_block_is_the_one_figure_a_ring_does_not_move():
    """Its every step is already the wider one, the ring's included, so the
    two expressions have to agree -- which is what says the ring is being
    charged at that pitch and not at some third thing."""
    side = sky130.mim_side()
    assert sky130.mim_array_extent(1024, side, ring=1, shared=False) == pytest.approx(
        sky130.mim_row(sky130.mim_array_side(1024, 1), side, shared=False)
    )


def test_the_keep_out_is_the_block_plus_the_rule_on_both_sides():
    extent = sky130.mim_array_extent(1024, sky130.mim_side())
    assert sky130.mim_keep_out(extent) == pytest.approx(extent + 2 * sky130.MIM_METAL_SPACING)


@pytest.mark.parametrize(
    "call",
    [
        lambda: sky130.mim_pitch(TOO_SMALL),
        lambda: sky130.mim_pitch(TOO_BIG),
        lambda: sky130.mim_row(0, 2.0),
        lambda: sky130.mim_array_side(0),
        lambda: sky130.mim_array_side(1024, ring=-1),
        lambda: sky130.mim_keep_out(0.0),
    ],
)
def test_a_geometry_the_rules_do_not_allow_is_refused(call):
    """Refused rather than extrapolated, the way the capacitance expressions
    are. A pitch returned for a plate the process will not draw is a number
    that looks like every other number and a floorplan built on nothing."""
    with pytest.raises(ValueError):
        call()


def test_the_fit_and_the_square_bound_are_different_answers():
    """And the fit is the smaller one, which is the whole reason it exists.

    `mim_array_extent` is the array drawn square; `mim_fit` is the array drawn
    to a strip. Where the strip is shallower than the square array is wide,
    the fit trades height for length and reaches further along the strip while
    needing less of its height -- so a square figure read against a strip
    height answers a question nobody asked. Reversing a size decision once was
    the cost of not having this (DD-16).
    """
    side = sky130.mim_side()
    height = 95.76  # the declared split's strip, named here as the case that bit
    square = sky130.mim_keep_out(sky130.mim_array_extent(1024, side, ring=1, shared=False))
    placed = sky130.mim_fit(1024, side, height, ring=1, shared=False)
    assert placed is not None, "the strip that the array was drawn for holds no row"
    rows, per_row, reach = placed
    assert square > height, "the square array fits; this test's premise is stale"
    assert reach > square, "trading height for length should reach further"
    assert rows * per_row >= 1024
    assert sky130.mim_rows_within(height, side, ring=1, shared=False) == rows


def test_a_strip_too_shallow_for_a_row_has_no_fit():
    """Rather than a row nobody can draw. `mim_rows_within` answers zero for
    the same case and this composes it, so the two agree about a floorplan
    that does not work."""
    side = sky130.mim_side()
    assert sky130.mim_fit(1024, side, side) is None
    assert sky130.mim_rows_within(side, side) == 0


@needs_pdk
def test_the_contact_and_upper_pad_rules_are_read_from_the_running_deck():
    deck = sky130.drc_klayout().read_text()
    contact = re.search(r"via3_not_mt\.width\(([\d.]+),", deck)
    area = re.search(r"m4\.with_area\(0\.\.([\d.]+)\)", deck)
    grid = re.search(r"^\s*gridlimit\s+(\d+)", sky130.drc_magic().read_text(), re.M)
    assert contact and area and grid
    assert sky130.MIM_CONTACT_SIDE == pytest.approx(float(contact.group(1)))
    assert sky130.METAL4_MIN_AREA == pytest.approx(float(area.group(1)))
    assert sky130.LAYOUT_GRID == pytest.approx(float(grid.group(1)) / PER_MICRON)
    for name, spec in (
        ("m3", sky130.MIM_GDS_BOTTOM),
        ("via3", sky130.MIM_GDS_CONTACT),
        ("m4", sky130.MIM_GDS_UPPER),
    ):
        found = re.search(rf'{name}_wildcard = "(\d+)/(\d+)"', deck)
        assert found and tuple(int(v) for v in found.groups()) == spec
    assert f"capm = polygons{sky130.MIM_GDS_PLATE}" in deck


@needs_pdk
def test_the_upper_net_label_uses_the_process_label_purpose():
    path = sky130.pdk() / "libs.tech/klayout/tech" / f"{sky130.pdk().name}.lyp"
    layer, purpose = sky130.MIM_GDS_UPPER_LABEL
    assert f"<name>met4.label - {layer}/{purpose}</name>" in path.read_text()


@needs_pdk
def test_the_contact_rules_split_between_the_decks_as_declared():
    """Which deck is each contact rule's authority, asserted rather than
    assumed.

    This is the third thing on this branch to be believed from a search that
    found nothing. The first version of this test claimed the running deck
    states no licon dimension at all, which is false -- it states `licon.1`,
    across two lines, where a single-line grep does not see it. What it does
    not state is the spacing between two contacts and the tap's overhang of
    one, and those are the two the guard ring is sized by.

    So the control here is `licon.1` itself: the same reader finds a licon
    rule in the running deck, which is what makes the other two absences the
    deck's silence rather than the pattern's.
    """
    klayout, magic = klayout_rules(), magic_rules()
    assert klayout["licon.1"] == pytest.approx(magic["licon.1"])
    for rule in ("licon.2", "licon.7"):
        assert rule in magic, f"{sky130.drc_magic().name} states no {rule}"
        assert rule not in klayout, (
            f"{sky130.drc_klayout().name} now states {rule}; declare it in KLAYOUT_DECLARED too"
        )


@needs_pdk
def test_the_tap_is_sized_by_its_own_overhang_and_not_lis():
    """The two mistakes `guard_ring_width` made, pinned so neither comes back.

    The tap's overhang of its contact was taken first from `li.5`, which is a
    different layer's overhang of the same contact, and then from `licon.5c`,
    which is the right layer and the wrong row -- that one is diffusion's and
    this is a p-tap, whose rule is `licon.7` at twice the figure. The first
    error was 0.04 um in the safe direction; the second was 0.12 um in the
    unsafe one, and Magic's DRC is what caught it.
    """
    assert sky130.LICON_TAP_ENCLOSURE != sky130.LI_LICON_ENCLOSURE
    # And it is the p-tap's rule, not diffusion's: `licon.7` against
    # `licon.5c`. Magic's DRC is what told these apart, so the deck is asked
    # for both here and the tap is held to the larger.
    magic = magic_rules()
    assert magic["licon.7"] > magic["licon.5c"]
    assert sky130.LICON_TAP_ENCLOSURE == pytest.approx(magic["licon.7"])
    assert sky130.LICON_SIDE + 2 * sky130.LICON_TAP_ENCLOSURE == pytest.approx(0.41)


@needs_pdk
def test_the_implant_overhangs_the_tap_by_what_magic_grows_it():
    """`PSDM_TAP_ENCLOSURE` is the number that sizes the ring, and neither
    deck states it as a rule.

    Magic *generates* the implant from the tap rather than checking it, so
    the quantity lives in a `bloat-or` in the layer-generation section. A
    hand-built GDS draws psdm itself, so this is the overhang the generator
    has to reproduce -- and it is read back here because a number taken from
    a generation step rather than a rule is the easiest kind to mistype.
    """
    text = sky130.drc_magic().read_text()
    for tap, declared in (
        ("allpactivetap", sky130.PSDM_TAP_ENCLOSURE),
        ("allnactivetap", sky130.NSDM_TAP_ENCLOSURE),
    ):
        grown = re.search(rf"bloat-or\s+{tap}\s+\*\s+(\d+)\s", text)
        assert grown, f"Magic no longer grows an implant from {tap}"
        assert int(grown.group(1)) / PER_MICRON == pytest.approx(declared)
    # The two are equal, and the ring generator relies on that rather than
    # asserting it in a comment.
    assert sky130.NSDM_TAP_ENCLOSURE == pytest.approx(sky130.PSDM_TAP_ENCLOSURE)


def test_guard_ring_width_covers_contact_and_implant_rules():
    assert sky130.TAP_MUST_BE_CONTACTED is True
    tap = max(sky130.TAP_WIDTH_MIN, sky130.LICON_SIDE + 2 * sky130.LICON_TAP_ENCLOSURE)
    li = max(sky130.LI_WIDTH_MIN, sky130.LICON_SIDE + 2 * sky130.LI_LICON_ENCLOSURE)
    implant = max(sky130.PSDM_WIDTH_MIN, tap + 2 * sky130.PSDM_TAP_ENCLOSURE)
    assert sky130.guard_ring_width() == pytest.approx(max(tap, li, implant))
    # The implant binds, and by enough that neither other shape is close.
    assert sky130.guard_ring_width() == pytest.approx(implant)
    assert sky130.guard_ring_width() == pytest.approx(0.66)
