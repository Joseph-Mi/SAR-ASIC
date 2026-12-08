"""The instrument that locates thresholds, held to its own guards.

`locate` bisects the real controller running the real block, so every claim
it makes costs minutes of ngspice. These run against a stub converter
instead: the quantity under test is the search, not the circuit, and a search
can be handed a circuit whose answer is known. That is what lets the guards
be mutation-checked at all -- each one is given exactly the pathology it
exists to catch.

The last test is the one that matters. `locate` read one conversion per code
per round until a stub like `order_dependent` was written down: a converter
whose answer depends on the input before it, which is what the real loop is
(Step 4b's kick, measured at the loop level). Reading a single conversion
reports the kick layered on the threshold, and against the real block it put
one code 0.69 LSB from its neighbours where the settled answer is 0.38.
"""

from __future__ import annotations

import json
import math

import pytest

import loop
import threshold_study
from bench import DESIGNED, SKY130_CORNERS, Block
from interface import N_BITS
from sweep import VREF, lsb
from threshold_study import CONTROL, FULL, MID, RESOLUTION, SETTLE, WINDOW, locate

STEP = lsb(N_BITS, VREF)


def stub(answer):
    """A `loop.convert` that reports `answer(vin_in_lsb, previous_in_lsb)`."""

    def convert(inputs, library, workdir, block=None, clock=None):
        lsbs = [v / STEP for v in inputs]
        codes = [answer(v, p) for v, p in zip(lsbs, [None] + lsbs[:-1], strict=True)]
        return loop.Result(codes=codes, flags=[False] * len(codes), lows=[0.0] * len(codes))

    return convert


def planted(threshold_of):
    """A converter with no memory: code k above `threshold_of(k)`."""

    def answer(vin, _previous):
        return sum(1 for k in range(1, 1 << N_BITS) if vin >= threshold_of(k))

    return answer


def run(monkeypatch, answer, codes, centre=0.0):
    monkeypatch.setattr(loop, "convert", stub(answer))
    return locate(None, Block(), None, 1e-7, codes=codes, centre=centre)


def test_it_finds_a_planted_threshold(monkeypatch):
    # Offset every threshold by a quarter of an LSB and ask for it back.
    offset = 0.25
    found = run(monkeypatch, planted(lambda k: k + offset), (64, 512, 896))
    for k, v in found.items():
        assert abs(v - (k + offset)) <= RESOLUTION, f"code {k} located at {v}"


def test_it_refuses_an_answer_outside_its_window(monkeypatch):
    # Further off than the window reaches: the search can only walk to its
    # own edge, and the edge is not a measurement.
    with pytest.raises(ValueError, match="reached its own window"):
        run(monkeypatch, planted(lambda k: k + 2 * WINDOW), (512,))


def test_centring_the_window_reaches_what_the_window_alone_cannot(monkeypatch):
    # The same converter the previous test refuses, found once the search is
    # told roughly where to look. This is how a block whose offset exceeds
    # the window is measured at all.
    offset = 2 * WINDOW
    found = run(monkeypatch, planted(lambda k: k + offset), (512,), centre=offset)
    assert abs(found[512] - (512 + offset)) <= RESOLUTION


def test_it_refuses_a_batch_longer_than_one_run(monkeypatch):
    # `loop.convert` runs each batch from reset, so a round that does not fit
    # one batch puts a reset in the middle of itself.
    with pytest.raises(ValueError, match="against a batch of"):
        run(monkeypatch, planted(lambda k: k), tuple(range(1, 100)))


@pytest.mark.parametrize("settle", [1, 2])
def test_it_refuses_too_few_conversions_to_check_the_settling(monkeypatch, settle):
    # Two is not enough and the reason is not obvious: the first reading of
    # an input sits behind the *previous* code's input, so only the last two
    # share a predecessor and only their disagreement means anything.
    monkeypatch.setattr("threshold_study.SETTLE", settle)
    with pytest.raises(ValueError, match="settle check needs three"):
        run(monkeypatch, planted(lambda k: k), (512,))


def test_a_reading_that_straddles_its_own_code_is_the_transition(monkeypatch):
    """Readings of `k-1` and `k` from one input end that code's search.

    The real block flips within about two thousandths of an LSB of a
    transition and repeats everywhere else, which is finer than `RESOLUTION`,
    so a bisection that lands there cannot be rescued by another round. What
    it has found is the transition. The stub plants one at a known place and
    makes the input within a thousandth of it ambiguous, the way the circuit
    is.
    """
    # Wider than the bisection's final bracket (2 * WINDOW / 2**rounds), or
    # no midpoint ever lands in it and the test asserts nothing.
    threshold, blur = 512.4, 0.01
    seen = {"n": 0}

    def answer(vin, _previous):
        if abs(vin - threshold) < blur:
            seen["n"] += 1
            return 512 if seen["n"] % 2 else 511
        return 512 if vin >= threshold else 511

    found = run(monkeypatch, answer, (512,))
    assert seen["n"], "the stub was never asked an ambiguous input"
    assert abs(found[512] - threshold) <= RESOLUTION, f"located at {found[512]}"


def test_a_reading_that_straddles_something_else_still_raises(monkeypatch):
    # Two readings that disagree and are not this code's own pair are a
    # failure to settle, not a transition, and must not be read as one.
    flip = {"n": 0}

    def answer(vin, _previous):
        flip["n"] += 1
        return 500 if flip["n"] % 2 else 400

    with pytest.raises(ValueError, match="not settled"):
        run(monkeypatch, answer, (512,))


def test_it_reports_the_settled_threshold_and_not_the_previous_input(monkeypatch):
    """The fix, mutation-checked: `SETTLE` must be what defeats the memory.

    `order_dependent` is the real loop's defect in miniature -- a threshold
    0.25 LSB off, which drifts a further 0.5 LSB when the conversion before
    it came from far away, exactly the direction the measured block drifts.
    Reading the last of `SETTLE` conversions of the same input makes every
    reading its own predecessor, so the memory term is zero and the settled
    0.25 is what comes back. At `SETTLE = 1` the kick is what comes back
    instead, which is the bug this test exists to keep fixed.
    """
    settled, kicked = 0.25, 0.75

    def order_dependent(vin, previous):
        far = previous is not None and abs(vin - previous) > 1.0
        shift = kicked if far else settled
        return sum(1 for k in range(1, 1 << N_BITS) if vin >= k + shift)

    assert SETTLE >= 3, "the last two readings are the settle check"
    found = run(monkeypatch, order_dependent, (64, 512, 896))
    for k, v in found.items():
        assert abs(v - (k + settled)) <= RESOLUTION, (
            f"code {k} located at {v - k:+.4f} LSB, not the settled {settled}: "
            "the search is reporting the input before it"
        )


# --- The bend, and the control that says the search can see one -------------
#
# These read the committed table rather than running anything: the artifact is
# the claim, and a number in a file nothing checks is how this finding came to
# quote a clock the sweep has never used.

#: The bisection's final bracket, in LSB -- `2 * WINDOW` halved once per round.
#: Every error in the table is a multiple of it, and a bend of a few of these
#: is the search's grid rather than the circuit.
GRID = 2 * WINDOW / 2 ** math.ceil(math.log2(2 * WINDOW / RESOLUTION))

#: How many counts of `GRID` a bend has to be before it is a measurement of
#: anything. Four is what sky130's tt row comes to, so the control has to
#: clear this by a wide margin or it is not a control.
RESOLVED = 10


def baseline() -> tuple[list[dict], list[dict]]:
    """The committed table, as its two sections' rows.

    It says what is wrong with the file rather than failing on the shape of
    the parse. A table written before this module's sections existed reads as
    zero sections here, and `not enough values to unpack` names neither the
    file nor the reason -- which is the whole complaint this study just
    withdrew a finding over: a failure has to say what it saw.
    """
    sections: dict[str, list[dict]] = {}
    current = columns = None
    for line in threshold_study.BASELINE.read_text().splitlines():
        if line.startswith("---"):
            current, columns = line.strip("- "), None
            sections[current] = []
        elif line.startswith("#") or not line.strip() or current is None:
            continue
        elif columns is None:
            columns = line.split()
        else:
            sections[current].append(dict(zip(columns, line.split(), strict=True)))
    if len(sections) != 2:
        raise AssertionError(
            f"{threshold_study.BASELINE} has {len(sections)} sections and this "
            f"module expects two ({sorted(sections) or 'none found'}). A table "
            "written before the per-corner summary existed has only the located "
            "thresholds and carries no clock, bend or control row. Regenerate "
            "it with `make thresholds` -- it needs the PDK and takes hours."
        )
    located, summary = sections.values()
    return located, summary


def test_the_bend_is_the_error_a_mid_scale_calibration_cannot_remove():
    """Planted rather than read: `bend` has to be `error(FULL) - error(MID)`
    and not the worst departure anywhere, which is `residual_after_offset`.
    The two were one number in the record once, graded against two different
    budgets, so they are checked here for being different functions."""
    rows = [
        {"corner": "x", "caps": "typical", "code": k, "error_lsb": e}
        for k, e in {MID: -0.5, 896: -0.9, FULL: -0.2}.items()
    ]
    assert threshold_study.bend(rows, "x", "typical") == pytest.approx(0.3)
    # The worst departure is at 896 and is larger, and in the other direction.
    assert threshold_study.residual_after_offset(rows, "x", "typical") == pytest.approx(0.4)


def test_the_bend_keeps_its_sign():
    """Only a narrowing top step loses a code. DD-17 learned this on the
    gradient, where a one-sided sweep measured the gentle half and passed a
    placement that scraps whole wafers."""
    rows = [
        {"corner": "x", "caps": "typical", "code": k, "error_lsb": e}
        for k, e in {MID: -0.2, FULL: -0.9}.items()
    ]
    assert threshold_study.bend(rows, "x", "typical") == pytest.approx(-0.7)


def test_the_control_is_run_on_the_control_block_and_the_corners_are_not():
    """One dispatch, because the control's value is being the same instrument
    on different devices and a second construction of the block is a second
    experiment."""
    assert threshold_study.block_at(CONTROL) is DESIGNED
    for corner in SKY130_CORNERS:
        assert corner.process != CONTROL.process, "the control would shadow a corner"
        assert threshold_study.block_at(corner) is not DESIGNED


def test_every_row_records_the_clock_it_was_taken_at():
    """The header has always claimed `law_clock per corner` and never said
    what those were, which is the gap the withdrawn finding fell into: it
    attributed the acceptance's 225 ns to this sweep. A committed measurement
    states its own setting."""
    _, summary = baseline()
    assert summary, "the committed table has no summary section"
    for row in summary:
        assert float(row["clock_ns"]) > 0.0, f"{row['corner']}/{row['caps']} has no clock"


def test_the_processs_bend_stays_well_inside_a_lost_code():
    """The finding this closes called 1.35x the design's thinnest margin. That
    was a generic-BSIM4 figure; on the devices being taped out the worst
    corner is several times looser, and this is the assertion that keeps it
    from drifting back without anyone noticing."""
    _, summary = baseline()
    silicon = [r for r in summary if r["corner"] != CONTROL.process]
    assert silicon, "the committed table has no sky130 rows"
    worst = min(float(r["bend_margin"]) for r in silicon)
    assert worst > 3.0, f"the worst sky130 bend margin is {worst:.2f}x to a lost code"


def test_the_control_sees_a_bend_the_sky130_rows_do_not():
    """The reason the control exists, and the only test here that would fail
    if it were dropped.

    sky130's tt bend is a few counts of `GRID`, and this project has twice
    believed a small number that was an instrument reporting itself --
    `locate` returning its own window, and a leakage run returning the
    solver's `gmin`. A row where the same search, the same codes and the same
    grid read many counts is what distinguishes a good circuit from a blunt
    ruler. If the control's bend ever falls to the sky130 rows' size, this
    table has stopped being able to show a bend at all and its small numbers
    mean nothing.
    """
    _, summary = baseline()
    control = next(r for r in summary if r["corner"] == CONTROL.process)
    counts = abs(float(control["bend_lsb"])) / GRID
    assert counts > RESOLVED, (
        f"the control's bend is {counts:.1f} counts of the {GRID:g} LSB grid: "
        "the search can no longer demonstrate that it resolves a bend, so the "
        "sky130 rows cannot be read as small rather than unresolved"
    )
    # And it is not a corner: its devices are not the ones being taped out.
    assert float(control["bend_margin"]) < min(
        float(r["bend_margin"]) for r in summary if r["corner"] != CONTROL.process
    ), "the control is no longer the pessimistic row, which is what it is for"


def fabricate(parts, index, settings=None, corner=None):
    """One row's part file, with no circuit run.

    What these tests are about is the assembly, not the measurement: whether
    six rows measured apart come back as one table, and whether a table that
    is not whole can be written. Both are answerable from fabricated rows,
    and the real ones cost eighty minutes each.
    """
    here = threshold_study.ROWS[index]
    rows = [
        {
            "corner": here.process,
            "vdd": here.vdd,
            "temp": here.temp,
            "caps": here.caps,
            "code": k,
            "clock_ns": 100.0 + index,
            "loop_lsb": float(k) - 0.5,
            "model_lsb": float(k),
            "error_lsb": -0.5,
        }
        for k in threshold_study.CODES
    ]
    body = {
        "index": index,
        "corner": corner or threshold_study.row_identity(here),
        "settings": settings or threshold_study.row_settings(),
        "rows": rows,
    }
    threshold_study.part_path(parts, index).write_text(json.dumps(body))


def test_the_rows_measured_apart_assemble_into_the_whole_table(tmp_path):
    """Six independent runs are one table, in the corner set's own order.

    A row is the unit that is atomic: its clock, its offset and its
    thresholds all come from one process measuring one block, and no row
    reads anything from another. That is what makes measuring them apart --
    and at the same time -- the same experiment as measuring them in
    sequence, which a split finer than a row would not be.
    """
    for index in range(len(threshold_study.ROWS)):
        fabricate(tmp_path, index)
    rows = threshold_study.merge_rows(tmp_path)
    assert len(rows) == len(threshold_study.ROWS) * len(threshold_study.CODES)
    assert [r["corner"] for r in rows[:: len(threshold_study.CODES)]] == [
        c.process for c in threshold_study.ROWS
    ], "the merged rows are not in the corner set's order"


def test_a_table_missing_a_row_is_refused_rather_than_written(tmp_path):
    """The failure this mechanism could introduce, and the guard against it.

    A five-row table in the committed format is indistinguishable from a
    six-row one unless something counts them -- and the row most likely to be
    missing is the slowest, which is the pessimistic one. So a merge that
    wrote what it had would quietly publish a table whose worst corner is
    absent, which is the shape of every failure this project has had to
    withdraw: a result that is a property of the run rather than the circuit.
    """
    for index in range(len(threshold_study.ROWS)):
        fabricate(tmp_path, index)
    threshold_study.part_path(tmp_path, 4).unlink()
    with pytest.raises(AssertionError, match="no measurement"):
        threshold_study.merge_rows(tmp_path)


def test_rows_measured_at_different_settings_do_not_share_a_table(tmp_path):
    """The artifact states its settings once, so every row must share them.

    This is the rule the withdrawn bend finding was a lesson in: a committed
    table said `clock=law_clock per corner` and nothing could check a row
    against it. A header stating one resolution over rows bisected at two
    would be the same defect with a different column, so the settings travel
    with each row and a disagreement is refused.
    """
    for index in range(len(threshold_study.ROWS)):
        fabricate(tmp_path, index)
    coarse = threshold_study.row_settings() | {"resolution": RESOLUTION * 4}
    fabricate(tmp_path, 2, settings=coarse)
    with pytest.raises(AssertionError, match="settings"):
        threshold_study.merge_rows(tmp_path)


def test_a_part_measured_on_another_corner_is_refused(tmp_path):
    """The index is not what identifies a row, because the order is free.

    `ROWS` is a tuple this module may reorder or extend, so parts left under
    the directory from an earlier corner set would be read into the wrong
    rows by index alone -- a table of real measurements attributed to the
    wrong corners, which is worse than no table.
    """
    for index in range(len(threshold_study.ROWS)):
        fabricate(tmp_path, index)
    wrong = threshold_study.row_identity(threshold_study.ROWS[3]) | {"temp": 125}
    fabricate(tmp_path, 3, corner=wrong)
    with pytest.raises(AssertionError, match="corner set"):
        threshold_study.merge_rows(tmp_path)
