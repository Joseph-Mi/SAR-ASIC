"""The antenna baseline, and that the gate reading it can still fail.

A baseline is how a gate tells change from steady state, and it is also the
cheapest way to turn a red gate green by accident. So the thing under test
here is not the two recorded violations -- it is whether the grader would
notice if they moved, multiplied, vanished or stopped being measured.

The fourth of those is the one that matters most, because it is what actually
happened: CI built three of seven blocks, the gate printed "not drawn" for the
rest and passed, and two real violations in `dac_switches` sat unseen through
every green run. A block that is absent has to be an error.
"""

from __future__ import annotations

import pathlib
import re
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
BASELINE = REPO / "studies/output/antenna_baseline.txt"
GRADER = REPO / "scripts/antenna-baseline.py"

#: One block with violations and one without, which is all the grader needs to
#: be exercised both ways. The real set comes from the Makefile's DRAWN_BLOCKS.
BLOCKS = ("dac_switches", "glue")

CLEAN_LOG = "Running antenna checks.\nantennacheck finished.\n"


def rows() -> list[tuple[str, str, str, float, float]]:
    """The baseline's data rows: block, device, plane, ratio, limit."""
    found = []
    for line in BASELINE.read_text().splitlines():
        if body := line.split("#", 1)[0].strip():
            block, device, plane, ratio, limit = body.split()
            found.append((block, device, plane, float(ratio), float(limit)))
    return found


def violation(device: str, plane: str, ratio: float, limit: float) -> str:
    return (
        f"Cell: {device}\n"
        f"Antenna violation detected at plane {plane}\n"
        f"Effective antenna ratio {ratio:g} > limit {limit:g}\n"
    )


def logs_for(directory: pathlib.Path, dac: str, glue: str = CLEAN_LOG) -> pathlib.Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "dac_switches.antenna.log").write_text(dac)
    (directory / "glue.antenna.log").write_text(glue)
    return directory


def grade(directory: pathlib.Path, blocks=BLOCKS) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(GRADER), str(BASELINE), str(directory), *blocks],
        capture_output=True,
        text=True,
    )


def as_recorded() -> str:
    """A log holding exactly what the baseline records for `dac_switches`."""
    body = "Running antenna checks.\n"
    for block, device, plane, ratio, limit in rows():
        if block == "dac_switches":
            body += violation(device, plane, ratio, limit)
    return body + "antennacheck finished.\n"


def test_the_baseline_records_the_two_known_violations():
    """The control for every mutation below: if the grader stops seeing these
    it has to fail rather than report a clean design."""
    recorded = {(b, d, p) for b, d, p, _, _ in rows()}
    assert recorded == {
        ("dac_switches", "dnd", "metal4"),
        ("dac_switches", "dn0", "metal3"),
    }
    by_key = {(b, d, p): (r, cap) for b, d, p, r, cap in rows()}
    # Over the limit is what makes each a violation rather than a note.
    for key, (ratio, limit) in by_key.items():
        assert ratio > limit, f"{key} is recorded as a violation but is inside its limit"


def test_every_block_named_in_the_baseline_is_a_block_the_makefile_draws():
    """A row for a block nobody builds is a row nobody grades."""
    makefile = (REPO / "Makefile").read_text()
    declared = re.search(r"^DRAWN_BLOCKS\s*=\s*(.+)$", makefile, re.M)
    assert declared is not None, "DRAWN_BLOCKS is not declared in the Makefile"
    drawn = set(declared.group(1).split())
    assert {block for block, _, _, _, _ in rows()} <= drawn


def test_the_antenna_target_grades_through_the_baseline():
    """And not through `antenna-check.sh`'s own all-or-nothing status."""
    makefile = (REPO / "Makefile").read_text()
    target = makefile.split("\nantenna: check-controls\n", 1)[1].split("\n\n##", 1)[0]
    assert "antenna-baseline.py" in target
    assert "studies/output/antenna_baseline.txt" in target


def test_what_the_baseline_records_is_graded_as_unchanged(tmp_path):
    done = grade(logs_for(tmp_path / "same", as_recorded()))
    assert done.returncode == 0, done.stdout + done.stderr
    assert "none new, none worse" in done.stdout


@pytest.mark.parametrize(
    "name,dac,expected",
    [
        ("a worse ratio", None, "got worse"),
        ("a new violation on a known block", None, "NEW antenna violation"),
        ("a recorded violation that is fixed", None, "no longer reproduces"),
        ("a log the check never finished", None, "did not run"),
    ],
)
def test_the_grader_refuses_a_design_that_moved(tmp_path, name, dac, expected):
    """Four ways the design can move, each of which must be red.

    Without these the baseline is indistinguishable from deleting the gate:
    both report a pass on whatever is there.
    """
    recorded = as_recorded()
    if name == "a worse ratio":
        worst = max(r for *_, r, _ in rows())
        body = recorded.replace(f"ratio {worst:g} >", f"ratio {worst * 2:g} >")
    elif name == "a new violation on a known block":
        body = recorded.replace(
            "antennacheck finished",
            violation("gp4", "metal2", 812.5, 400) + "antennacheck finished",
        )
    elif name == "a recorded violation that is fixed":
        kept = [(r, cap) for _, d, _, r, cap in rows() if d == "dnd"][0]
        body = (
            "Running antenna checks.\n"
            + violation("dnd", "metal4", *kept)
            + "antennacheck finished.\n"
        )
    else:
        body = recorded.replace("antennacheck finished.", "")

    done = grade(logs_for(tmp_path / name.replace(" ", "_"), body))
    assert done.returncode == 1, f"{name} was graded as a pass:\n{done.stdout}"
    assert expected in done.stdout, done.stdout


def test_a_block_that_was_never_measured_is_an_error_and_not_a_skip(tmp_path):
    """The defect this whole gate exists because of.

    `antenna` used to print "not drawn" for a block with no GDS and carry on,
    so a job building three blocks of seven reported green while the one block
    with real violations was never asked. An absent block is now a failure.
    """
    directory = logs_for(tmp_path / "absent", as_recorded())
    (directory / "dac_switches.antenna.log").unlink()
    done = grade(directory)
    assert done.returncode == 1
    assert "no antenna log" in done.stdout
    assert "make layouts" in done.stdout


def test_the_baseline_says_what_it_was_measured_with(tmp_path):
    """A committed artifact states its conditions, or it becomes a memory of a
    layout that no longer exists."""
    text = BASELINE.read_text()
    for stated in ("iic-osic-tools", "Magic 8.3", "sky130A", "make antenna", "sidewall"):
        assert stated in text, f"the baseline does not record {stated!r}"


# --------------------------------------------------------------- the tile

TILE_BASELINE = REPO / "studies/output/tile_antenna_baseline.txt"
TILE_CELL = "sar_tile_routed"


def tile_rows() -> list[tuple[str, str, str, float, float]]:
    found = []
    for line in TILE_BASELINE.read_text().splitlines():
        if body := line.split("#", 1)[0].strip():
            block, device, plane, ratio, limit = body.split()
            found.append((block, device, plane, float(ratio), float(limit)))
    return found


def grade_with(baseline, directory, blocks):
    return subprocess.run(
        [sys.executable, str(GRADER), str(baseline), str(directory), *blocks],
        capture_output=True,
        text=True,
    )


def test_no_glue_gate_is_left_without_a_discharge_path():
    """The six that routing exposed are fixed, and this is what holds it.

    Antenna is a ROUTING quantity, so the two scopes ask different questions:
    the glue block ALONE reported nothing -- its own log says `antennacheck
    finished`, so the check ran -- while the tile reported six on its gates,
    because their conductor is inter-block route metal the block does not
    contain. That is why `make tile-antenna` exists and why its baseline is
    separate, and none of it stops being true now that the rows are gone.

    What closed them is twelve n+ islands in the glue
    (`layout/antenna_diode.py`, `tests/test_antenna_diode.py`), each a
    junction reachable at met1 and therefore attached from the first metal
    etch onward -- where the macro's own output driver, their only other
    junction, is reachable only by climbing to met4.

    This test fails if a glue row comes back, which is the right way for it
    to fail: twelve nets are protected and only the six with the longest runs
    ever showed, so a re-route can expose a different one, and that would
    mean an island is not doing its job rather than that a new net needs one.
    """
    assert not [r for r in tile_rows() if "glue" in r[1]], (
        "a glue gate is over the antenna limit again. Every net the macro "
        "drives into that block already has an island, so this is an island "
        "failing rather than a net needing one: check that the band is still "
        "clear of n-well and still contacted, with `make antenna-model` and "
        "tests/test_antenna_diode.py"
    )
    assert not [r for r in rows() if "glue" in r[0]], (
        "the per-block baseline now records a glue violation, so the two scopes "
        "no longer differ the way this file says they do"
    )


def test_the_two_scopes_agree_on_the_violations_they_share():
    """The control: `dac_switches`' two rows carry over unchanged.

    A tile run that measured something subtly different -- a scale, a rule
    set, a layer map -- would move these as well, and then the six new ones
    would say nothing about routing.
    """
    block = {(d, p): (r, lim) for b, d, p, r, lim in rows() if b == "dac_switches"}
    tile = {(d, p): (r, lim) for b, d, p, r, lim in tile_rows() if d in {"dnd", "dn0"}}
    assert block, "the per-block baseline records no dac_switches rows"
    assert block == tile, f"the shared rows disagree: block {block} against tile {tile}"


def test_the_tile_baseline_names_only_the_tile():
    named = {block for block, *_ in tile_rows()}
    assert named == {TILE_CELL}, f"unexpected cell names in the tile baseline: {named}"


def test_the_grader_takes_repeats_as_separate_violations(tmp_path):
    """Six violations on one device and plane are six, not a typo.

    `baseline()` used to refuse a repeated (block, device, plane) as a
    duplicated row, which the tile's glue block disproves. The protection
    that refusal gave is kept by comparing the ratios as a sorted list:
    a row recorded twice expects two violations, so one of them then fails
    to reproduce.
    """
    log = tmp_path / "logs"
    log.mkdir()
    body = "Running antenna checks.\n"
    for ratio in (900.0, 800.0):
        body += violation("gg", "metal3", ratio, 400.0)
    (log / "blk.antenna.log").write_text(body + "antennacheck finished.\n")

    both = tmp_path / "both.txt"
    both.write_text("blk gg metal3 900.0 400\nblk gg metal3 800.0 400\n")
    done = grade_with(both, log, ["blk"])
    assert done.returncode == 0, done.stdout + done.stderr
    assert "2 known violation(s)" in done.stdout, done.stdout

    one = tmp_path / "one.txt"
    one.write_text("blk gg metal3 900.0 400\n")
    done = grade_with(one, log, ["blk"])
    assert done.returncode == 1
    assert "1 NEW antenna violation(s)" in done.stdout, done.stdout

    three = tmp_path / "three.txt"
    three.write_text("blk gg metal3 900.0 400\nblk gg metal3 800.0 400\nblk gg metal3 700.0 400\n")
    done = grade_with(three, log, ["blk"])
    assert done.returncode == 1
    assert "no longer reproduce" in done.stdout, done.stdout


def test_the_tile_baseline_says_what_it_was_measured_with():
    """Normalised first, because a comment block wraps where it likes.

    Searching the raw text for "gates analysed" failed on a line break
    between the two words -- a brittle test rather than a missing fact,
    which is worth not repeating: a provenance check that depends on where
    prose happens to wrap reports the formatting.
    """
    text = re.sub(r"\s+", " ", TILE_BASELINE.read_text().replace("#", " "))
    for needed in ("iic-osic-tools", "Magic", "sky130A", "gates analysed", "0.005 um"):
        assert needed in text, f"the tile baseline does not record {needed!r}"
