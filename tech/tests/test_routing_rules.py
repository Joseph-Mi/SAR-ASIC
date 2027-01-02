"""Lower-metal routing constants held to the running process decks.

Contract: contact geometry uses the strictest enclosure on every side and
translates Magic's effective contact edge back to the drawn via edge.
"""

from __future__ import annotations

import re

import pytest

import sky130

PER_MICRON = 1000.0
needs_pdk = pytest.mark.skipif(not sky130.pdk().is_dir(), reason="no process tree")

RULES = (
    (r"via_not_mt\.width\(([\d.]+),", sky130.VIA1_SIDE),
    (r"via2_not_mt\.width\(([\d.]+),", sky130.VIA2_SIDE),
    (r'"via.5a :[^"\n]*: ([\d.]+)um"', sky130.VIA_LANDING_ENCLOSURE),
    (r"m2\.enclosing\(via_outside_periphery, ([\d.]+), projection", sky130.VIA_LANDING_ENCLOSURE),
    (r"m2\.enclosing\(via2, ([\d.]+), projection", sky130.VIA_LANDING_ENCLOSURE),
    (r"m3\.enclosing\(via2, ([\d.]+),", sky130.VIA2_METAL3_ENCLOSURE),
    (r"non_huge_m1\.space\(([\d.]+),", sky130.METAL1_SPACING),
    (r"non_huge_m2\.space\(([\d.]+),", sky130.METAL2_SPACING),
)


@needs_pdk
@pytest.mark.parametrize("pattern, expected", RULES)
def test_lower_metal_dimensions_match_the_deck(pattern, expected):
    match = re.search(pattern, sky130.drc_klayout().read_text())
    assert match
    assert float(match.group(1)) == pytest.approx(expected)


@needs_pdk
def test_bottom_contact_stays_outside_the_capacitor():
    magic = sky130.drc_magic().read_text()
    clearance = re.search(r"spacing via2 \*mimcap (\d+)", magic)
    enclosure = re.search(r"m2\.enclosing\(via2, ([\d.]+),", sky130.drc_klayout().read_text())
    assert clearance and enclosure
    assert sky130.MIM_VIA2_SPACING == pytest.approx(
        float(clearance.group(1)) / PER_MICRON + float(enclosure.group(1))
    )


@needs_pdk
def test_lower_metal_stream_layers_match_the_process():
    deck = sky130.drc_klayout().read_text()
    for name, spec in (
        ("m1", sky130.METAL1_GDS),
        ("via", sky130.VIA1_GDS),
        ("m2", sky130.METAL2_GDS),
        ("via2", sky130.VIA2_GDS),
    ):
        found = re.search(rf'{name}_wildcard = "(\d+)/(\d+)"', deck)
        assert found and tuple(int(v) for v in found.groups()) == spec
    layer, purpose = sky130.METAL2_LABEL_GDS
    path = sky130.pdk() / "libs.tech/klayout/tech" / f"{sky130.pdk().name}.lyp"
    assert f"<name>met2.label - {layer}/{purpose}</name>" in path.read_text()


@needs_pdk
@pytest.mark.parametrize(
    ("layer", "ohm_per_square", "dc", "rms"),
    [
        ("met1", 0.145, 2.8, 6.1),
        ("met3", 0.056, 6.8, 14.9),
        ("met4", 0.056, 6.8, 14.9),
        ("met5", 0.0358, 10.17, 22.34),
    ],
)
def test_the_metal_stack_states_what_it_can_carry(layer, ohm_per_square, dc, rms):
    """Read back, because these are the only numbers in the tree a melted
    stripe would violate and no rule deck states them.

    Corroborated against a second file before being trusted: the Magic
    technology file gives the same sheet resistances in milliohms per square
    (`resist (allm4)/metal4 56`), which is how the LEF's units were settled
    rather than guessed.
    """
    found = sky130.conductor(layer)
    assert found.ohm_per_square == ohm_per_square
    assert found.dc == dc
    assert found.rms == rms


@needs_pdk
def test_a_via_states_a_current_per_cut_and_not_per_micrometre():
    """Which is why a wide stripe on one via still fails: the area is fixed
    and only the count varies."""
    assert sky130.via_current_limit("via3") == 0.48
    assert sky130.conductor("via3").ohm_per_square is None


@needs_pdk
def test_every_corner_agrees_with_the_magic_technology_file():
    """Two files, independently written, or the unit is a guess.

    Nothing in either states a unit: the LEF says `RESISTANCE RPERSQ 0.056`
    and Magic says `resist (allm4)/metal4 56`, so the only thing establishing
    that the LEF's figure is ohms and Magic's milliohms is that the two agree
    once converted -- and they agree across all three corners, which no
    coincidence of one number would give. Magic ships its three `resist`
    blocks in the same order as the LEF's three files.

    Magic rounds to whole milliohms, which is why the comparison has a
    tolerance of half of one and why the LEF is the source the sizing reads:
    met5 is 0.0358 there and an indistinguishable 36 here.
    """
    blocks = re.findall(
        r"resist\s+\(allm4\)/metal4\s+([\d.]+).*?resist\s+\(allm5\)/metal5\s+([\d.]+)",
        sky130.drc_magic().read_text(errors="ignore"),
        re.S,
    )
    assert len(blocks) == len(sky130.TECH_LEF_CORNERS), (
        f"Magic states {len(blocks)} corners and the LEF ships "
        f"{len(sky130.TECH_LEF_CORNERS)}; the pairing below is no longer sound"
    )
    for corner, (m4, m5) in zip(sky130.TECH_LEF_CORNERS, blocks, strict=True):
        for layer, magic in (("met4", m4), ("met5", m5)):
            lef = sky130.sheet_resistance(layer, corner) * 1e3
            assert lef == pytest.approx(float(magic), abs=0.5), (
                f"{layer} at {corner}: {lef} mohm/sq in the LEF and {magic} in Magic"
            )


@needs_pdk
def test_a_cut_states_its_resistance_outright_and_magic_agrees():
    """A via's resistance is the same keyword as a metal's and a different
    quantity, so the parser has to tell them apart by what follows it.

    Corroborated the way met4's sheet is: Magic states contact resistance in
    milliohms per cut and the LEF in ohms, nothing in either names the unit,
    and the two agree across all THREE corners -- exactly here rather than
    within a rounding, because the figures are whole milliohms. A regex that
    matched the metal keyword too would read 0.056 as ohms a cut and size
    every via farm 143 times too small.
    """
    magic = re.findall(r"contact\s+via3\s+([\d.]+)", sky130.drc_magic().read_text(errors="ignore"))
    assert len(magic) == len(sky130.TECH_LEF_CORNERS), (
        f"Magic states {len(magic)} via3 resistances and the LEF ships "
        f"{len(sky130.TECH_LEF_CORNERS)} corners; the pairing is no longer sound"
    )
    for corner, milli in zip(sky130.TECH_LEF_CORNERS, magic, strict=True):
        lef = sky130.via_resistance("via3") if corner == "max" else None
        read = sky130.conductor("via3", corner).via_ohm
        assert read * 1e3 == pytest.approx(float(milli), abs=0.5), (
            f"via3 at {corner}: {read} ohm in the LEF and {milli} mohm in Magic"
        )
        if lef is not None:
            assert lef == read, "`via_resistance` does not read the `max` corner"


@needs_pdk
def test_a_metal_has_no_per_cut_resistance_and_a_cut_no_sheet():
    """The control for the regex above: the two quantities are spelled with
    the same keyword, so the only thing proving they were told apart is that
    neither layer claims the other's figure."""
    assert sky130.conductor("met4").via_ohm is None
    assert sky130.conductor("via3").ohm_per_square is None
    with pytest.raises(ValueError, match="no per-cut resistance"):
        sky130.via_resistance("met4")


@needs_pdk
def test_the_corners_are_ordered_so_that_max_is_the_most_resistive():
    """The sizing reads `max`, and that is only pessimistic if it is the
    largest. A mislabelled corner would size every stripe optimistically."""
    by_corner = {c: sky130.sheet_resistance("met4", c) for c in sky130.TECH_LEF_CORNERS}
    assert by_corner["max"] == max(by_corner.values())
    assert by_corner["min"] == min(by_corner.values())


@needs_pdk
def test_an_unknown_lef_corner_is_refused():
    with pytest.raises(KeyError):
        sky130.tech_lef("typical")


@needs_pdk
@pytest.mark.parametrize("name", ["met9", "poly_is_not_here"])
def test_a_layer_the_process_gives_no_properties_is_refused(name):
    """A reader that answered zero would size every stripe at no width."""
    with pytest.raises(KeyError):
        sky130.conductor(name)


def test_a_missing_technology_lef_is_refused_rather_than_read_as_empty(monkeypatch):
    monkeypatch.setenv(sky130.PDK_ROOT, "/nonexistent")
    with pytest.raises(FileNotFoundError):
        sky130.conductors()
