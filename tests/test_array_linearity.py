"""The array's linearity, which no gate graded until a code went missing.

`make verify-array` runs format-check, lint, the layout check, the model,
DRC on five decks, LVS and PEX. Every one of them passed while the committed
array folded a code, because **not one of them grades linearity**. DRC asks
whether the shapes are legal, LVS whether the netlist matches, PEX what the
capacitances are; whether the converter still emits every code is a
different question and nothing was asking it.

What happened, measured rather than recalled. PR #104 replaced the array's
row-bus routing -- the old scheme gave each electrical owner its own metal1
track, the new one reserves `ROW_LANES` per row and ranks branches within a
row -- in order to narrow the array from 274.170 to 199.170 um. It was
mutation-checked for routing *sufficiency*: six lanes fails four tests,
seven fails one. Nothing checked what the new routing did to the weights.

    pre-#104 routing, same grader     dnl -0.112   folded 0   inl 0.599
    committed baseline (#97)          dnl -0.268   folded 0   inl 0.643
    HEAD                              dnl -1.416   folded 1   inl 1.422

A folded code is not a degradation, it is a converter that skips an output.
DD-17's amendment exists because the full interleave lost codes 510 and 511;
this is the same failure returning through the routing term, which is the
half of DD-17 that has no closed form and can only be extracted.

So this file is the gate. It is deliberately cheap -- it reads the committed
artifact rather than re-extracting, which is the same trade
`threshold_baseline.txt` makes -- and the digest is what stops that trade
becoming the hole it is closing.
"""

from __future__ import annotations

import hashlib
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASELINE = ROOT / "studies" / "output" / "block_baseline.txt"

#: Half an LSB is what a code may be wrong by; a whole one is where it stops
#: existing. The array is graded against the tighter of the two, because the
#: routing term is only one contributor and the gradient has to fit beside it.
DNL_BUDGET_LSB = 0.5


def rows():
    """The committed sweep, as {block: {column: value}}."""
    out = {}
    header = None
    for line in BASELINE.read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        parts = line.split()
        if header is None:
            header = parts
            continue
        out[int(parts[0])] = dict(zip(header[1:], (float(v) for v in parts[1:]), strict=True))
    return out


def test_the_committed_placement_folds_no_code():
    """The gate itself: the array as placed emits every code.

    `PLACEMENT_BLOCK` is the chunk size DD-17 settles on, and the row for it
    is the one describing the array that is actually drawn. Every other row
    in the sweep is there to show the trade, and several of them legitimately
    fold codes -- the full interleave folds five -- so grading the whole
    table would assert the study away.
    """
    from mismatch import PLACEMENT_BLOCK

    table = rows()
    assert PLACEMENT_BLOCK in table, (
        f"the committed baseline has no row for PLACEMENT_BLOCK = "
        f"{PLACEMENT_BLOCK}, so nothing in it describes the drawn array"
    )
    row = table[PLACEMENT_BLOCK]

    assert row["folded"] == 0, (
        f"the array at B={PLACEMENT_BLOCK} folds {row['folded']:.0f} code(s). "
        "A folded code is a converter that skips an output -- this is DD-17's "
        "lost 510/511 returning, and no DRC, LVS or PEX gate can see it"
    )
    assert abs(row["dnl_lsb"]) < DNL_BUDGET_LSB, (
        f"the array's routing DNL is {row['dnl_lsb']:+.3f} LSB against a "
        f"{DNL_BUDGET_LSB} budget, which leaves the gradient term nothing"
    )


def test_the_baseline_describes_the_array_the_generator_draws_today():
    """The guard that would have caught #104, and the reason for the digest.

    Reading a committed artifact instead of re-extracting is the right trade
    -- the sweep is ten builds and ten extractions -- and it has exactly one
    failure mode: the artifact goes on describing a layout the generator no
    longer produces. That is not hypothetical here. It is what happened.

    So the artifact records a digest of every source that decides the drawn
    array, and this recomputes it. A routing change therefore fails a gate
    rather than passing one, and the failure names the re-run.
    """
    import block_study

    header = [ln for ln in BASELINE.read_text().splitlines() if ln.startswith("# generator ")]
    assert header, (
        "the committed baseline records no generator digest, so nothing can "
        "tell whether it describes today's array -- re-run `make blocks`"
    )
    recorded = header[0].split()[-1]

    h = hashlib.sha256()
    for name in block_study.GENERATOR_SOURCES:
        h.update((ROOT / name).read_bytes())
    assert recorded == h.hexdigest()[:16], (
        f"the baseline was taken from generator sources digesting {recorded} "
        f"and they now digest {h.hexdigest()[:16]}: the array has been redrawn "
        "since this table was measured, so its DNL figures describe a layout "
        "that no longer exists. Re-run `make blocks` and read the diff"
    )


def test_the_sweep_still_shows_the_failure_it_was_built_to_show():
    """The control, kept because a gate that only ever passes proves nothing.

    DD-17 rests on the full interleave being *broken* -- it folds codes
    before any gradient is applied, which is what makes B=1 unavailable and
    B=16 the answer. If the sweep ever reported every block clean, the
    instrument would have stopped measuring rather than the layout having
    improved, and this gate would be worthless while still green.
    """
    table = rows()
    assert table[1]["folded"] > 0, (
        "the full interleave no longer folds a code, so either the routing "
        "term has vanished or the grader has stopped seeing it -- DD-17's "
        "whole amendment rests on this row being broken"
    )
    assert table[1]["folded"] > table[max(table)]["folded"], (
        "the full interleave no longer folds more codes than grouped "
        "placement, which is the ordering the trade is built on"
    )
