"""Where the designed block's code transitions actually sit, at each corner.

The corner acceptance answers "are the codes right", which is the right
question for a gate and the wrong one for a diagnosis: when a code is wrong it
cannot say by how much, and when every code is right it cannot say how nearly
they were not. This locates the transitions themselves, by bisecting the real
controller running the real block, so the error has a magnitude and a shape.

It exists because a finding was built on a proxy and the proxy was wrong.
`measure.first_trial_error` reads the top plate at the *first* trial, where
the plate's excursion scales with the input -- so its error varies strongly
across the range and looks like a gain error of about 0.7 LSB. A threshold is
decided by the *last* trials, where the plate has converged to within an LSB
of Vcm, and there the error is nearly constant: measured end to end it moves
0.094 LSB, of which 0.055 survives a one-point calibration. The proxy
measures a real quantity that is not the one deciding codes, and reading it as
though it were cost this project a wrong diagnosis and two wrong fixes.

The quantity it is read for, beyond the thresholds themselves, is the *bend*
at full scale -- `error(1023) - error(512)`. Mid-scale is what a one-point
field calibration removes, so what is left at the top of the range is the
part no calibration reaches, and at a whole LSB of it the top code is
unreachable. It is the thinnest margin anywhere in the block, and it earned
that reputation from a figure taken on generic BSIM4 devices: 0.73 LSB,
1.36x. On sky130 at its worst corner it is 0.20 LSB and about 5x, so the
thin number was never a number for this chip. One digit, because re-running
this on another machine moved two of the sky130 rows by three and four
counts of the bisection's own bracket -- `law_clock` is measured from the
circuit each run, and the bend follows it.

The generic block is still run, as a control and labelled one. The sky130
bend at tt is four counts of this search's own final bracket, and this
project has twice believed a small number that was an instrument reporting
itself -- so a row where the same search, codes and grid read ninety-five
counts is what distinguishes "the circuit is good" from "the ruler is
blunt". See `CONTROL`.

Expensive: every bisection round is a batch of closed-loop conversions with
transistor switches and the controller compiled into the deck. It is a
committed artifact for that reason, and `make thresholds` regenerates it.
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib

import cosim
import loop
from bench import DESIGNED, NOMINAL_TEMP, SKY130_CORNERS, Block, Corner, at_corner
from interface import N_BITS
from measure import first_trial_error, law_clock
from ngspice import BATCH
from sar import VCM_FRACTION, ideal_units, sar_convert
from sweep import EDGE_OFFSET_LSB, VREF, lsb

REPO = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "pyproject.toml").exists())
CONTROLLER = REPO / "hdl" / "rtl" / "sar_fsm.v"
BASELINE = pathlib.Path(__file__).with_name("threshold_baseline.txt")

#: Where a single row's measurement is kept until the table is assembled.
#:
#: The sweep is six independent measurements run one after another, and the
#: whole of it used to be held in memory and written once at the end -- so a
#: run killed in its sixth hour left nothing at all, which is what a laptop
#: closing does to it. A row is the unit that is actually atomic: its clock,
#: its offset and its thresholds all come from one process measuring one
#: block, and no row reads anything from another. So each row may be measured
#: on its own and kept, which makes the sweep restartable and lets the rows
#: run at the same time.
PARTS = pathlib.Path("build/thresholds-parts")

#: How far either side of the model's threshold the search starts, in LSB.
#: Wider than the short loop's bench uses, because the offset at the slow
#: corner is about half an LSB on its own and a window that does not bracket
#: the answer reports its own edge, which reads exactly like a measurement.
WINDOW = 1.0

#: How finely it ends, in LSB. The floor under everything here: a claim finer
#: than this is reading the grid rather than the circuit.
RESOLUTION = 0.0125

#: The transitions located. Spread over the range rather than exhaustive --
#: every one of the 1023 would be a thousand conversions a round -- and
#: weighted to the ends, where a gain error would show if there were one.
#: 896 is here because the acceptance cannot reach it: `sweep.carry_codes` is
#: the powers of two and the top code, so it probes every carry *width* from
#: one bit to ten and every one of them with no upper branch already on.
#: 896 is 0b1110000000 -- eight bits changing while branches 8 and 9 are
#: already at the reference, which is the hardest case for the reference path
#: and outside that set.
CODES = (1, 64, 128, 256, 512, 768, 896, 1000, 1023)

#: Conversions per input, of which only the last is read.
#:
#: A conversion's code depends on the input of the conversion *before* it,
#: which Step 4b predicts (sampling kicks vcm by charge proportional to the
#: change in input) and which is measured here at ss/-40/typical on this
#: corner's own clock: a +895 LSB jump between conversions costs three codes,
#: +384 and +128 cost one each, and jumps of +0.125, -0.5 and -127 cost
#: nothing. The first conversion after a reset is always wrong, by three
#: codes at this input.
#:
#: Bisecting every code in one batch jumps hundreds of LSB between
#: neighbours, so the first version of this measured that kick layered on the
#: thresholds. A low reading walks the search upward, and it reported code
#: 896 at 896.125 -- 0.69 LSB away from every other threshold at that corner,
#: and over the half-LSB budget -- where the settled answer is 895.81.
#: Repeating each input makes it its own predecessor, so the kick is zero by
#: construction rather than by hope.
#:
#: Three rather than two because the last two are the check: they share a
#: predecessor, so they must agree, and `locate` raises when they do not
#: instead of averaging over an instrument that is still moving.
SETTLE = 3

#: The code the bend is read at, the code it is referred to, and where a
#: code is lost.
#:
#: Mid-scale is the reference because that is the point a one-point field
#: calibration is taken at (DFT mode 4), so subtracting it is what the part
#: itself will do. What is left at full scale is therefore the error no
#: calibration through mid-scale can remove -- INL at the top of the range,
#: and a code is unreachable at a whole LSB of it. Graded against 1.0 rather
#: than the half-LSB budget for that reason: half an LSB is what a code is
#: allowed to be *wrong* by, a whole one is where it stops existing.
FULL, MID, LOST = (1 << N_BITS) - 1, 1 << (N_BITS - 1), 1.0

#: The generic designed block, measured beside the sky130 corners as a
#: control rather than as a corner.
#:
#: It is not a figure for this chip and must never be read as one: generic
#: BSIM4 is not the process being taped out, and quoting its bend as the
#: design's margin is exactly the error this study's finding carried for
#: three weeks. What it is for is the opposite question -- whether the
#: sky130 column is a measurement at all.
#:
#: The bend at tt is 0.0313 LSB against a final bracket of 0.0078, which is
#: four counts. A small number out of a bounded search is the shape this
#: project has been fooled by more than once: it is indistinguishable from a
#: search that cannot see the quantity, and `locate` has reported its own
#: window before. On these devices the same search, the same codes and the
#: same grid read 0.74 LSB -- ninety-five counts -- so the instrument
#: demonstrably responds to a bend of this kind when one is in front of it,
#: and the sky130 rows are small because the circuit is good rather than
#: because the ruler is blunt.
#:
#: It is also the only measurement that holds DD-18's shape claim, which is a
#: separate result: the pre-driver module reads 0.6992 LSB here against this
#: one's 0.7383, so the per-branch drivers added 5.6% to the bend and did not
#: create it.
CONTROL = Corner("generic", DESIGNED.supplies.vdd, NOMINAL_TEMP)

#: Every row of the table: the corners, then the control.
ROWS = (*SKY130_CORNERS, CONTROL)

COLUMNS = ("corner", "vdd", "temp", "caps", "code", "loop_lsb", "model_lsb", "error_lsb")

SUMMARY_COLUMNS = (
    "corner",
    "vdd",
    "temp",
    "caps",
    "clock_ns",
    "offset_lsb",
    "residual_lsb",
    "bend_lsb",
    "bend_margin",
)


def locate(
    workdir: pathlib.Path,
    block: Block,
    library,
    clock: float,
    codes=CODES,
    n_bits: int = N_BITS,
    centre: float = 0.0,
) -> dict[int, float]:
    """Where each of `codes` transitions, in LSB, for this block.

    All of them are bisected at once, one batch of conversions per round
    rather than per threshold: what this costs is ngspice runs, and advancing
    every search together makes that the number of rounds instead of their
    product.

    Each input is converted `SETTLE` times and only the last read, because a
    conversion's code depends on the input before it and bisecting every code
    together is the worst case for that. See `SETTLE`.

    The search stops early for a code whose repeated readings straddle it,
    because that is what reaching the transition looks like from here: the
    loop repeats everywhere except within a couple of thousandths of an LSB
    of a boundary, so readings of `k-1` and `k` from one input mean the input
    is on the boundary and no further round can say more. Readings that
    disagree and are *not* that pair are a real failure to settle and raise.

    `centre` shifts the search, in LSB, and is how a block whose offset
    exceeds the window is measured at all -- pass the offset and the window
    brackets what is left of the error rather than the offset itself. The
    generic designed block sits 3.4 LSB low, so a search centred on the ideal
    grid never reaches it.

    Refuses an answer at the edge of its own window rather than returning it.
    A search that does not bracket its answer converges on whichever end it
    was walking toward, and reports a column of identical numbers with a
    spread of exactly zero -- which reads like a beautifully consistent
    measurement and is the shape of the window. This happened here before the
    check existed.
    """
    step = lsb(n_bits, VREF)
    low = {k: (k + centre - WINDOW) * step for k in codes}
    high = {k: (k + centre + WINDOW) * step for k in codes}
    if SETTLE < 3:
        raise ValueError(
            f"SETTLE is {SETTLE} and the settle check needs three: the first "
            "reading of an input sits behind the previous code's input and may "
            "differ from the rest for that reason, so the two that share a "
            "predecessor -- the last two -- are the only pair whose "
            "disagreement means anything."
        )
    per_round = 1 + SETTLE * len(codes)
    if per_round > BATCH:
        raise ValueError(
            f"a round is {per_round} conversions against a batch of {BATCH}: "
            "`loop.convert` runs each batch from reset, so a round split across "
            "two batches puts a reset in the middle of it and the conversion "
            "after that reset is read as a measurement. Shorten `codes`."
        )
    for _ in range(math.ceil(math.log2(2 * WINDOW / RESOLUTION))):
        mid = {k: (low[k] + high[k]) / 2 for k in codes}
        # One throwaway in front: the batch runs from reset and the first
        # conversion after a reset is wrong, so no reading sits in that slot.
        order = [mid[codes[0]]] + [mid[k] for k in codes for _ in range(SETTLE)]
        read = loop.convert(order, library, workdir, block, clock).codes[1:]
        for i, k in enumerate(codes):
            repeats = read[SETTLE * i : SETTLE * (i + 1)]
            if repeats[-1] != repeats[-2]:
                if set(repeats[-2:]) <= {k - 1, k}:
                    # The two readings share a predecessor and still differ,
                    # and they are this code's own pair: the input is sitting
                    # on the transition closer than the loop repeats, so the
                    # transition is here and there is nothing finer to find.
                    # Measured on the generic block: the loop is steady five
                    # thousandths of an LSB either side of its top transition
                    # and flips two thousandths from it, which is finer than
                    # RESOLUTION and so not reachable by bisecting further.
                    # Collapsing the bracket is how the answer is kept: later
                    # rounds re-ask the same input and land back here.
                    low[k] = high[k] = mid[k]
                    continue
                raise ValueError(
                    f"code {k} is not settled after {SETTLE} conversions of the "
                    f"same input: {repeats}. The last two share a predecessor -- "
                    "themselves -- so they can only differ if the input has not "
                    f"settled within the clock; and they are not {k - 1} and {k}, "
                    "so this is not the transition being straddled either. Raise "
                    "SETTLE, or the clock is too short for this corner."
                )
            # At or above the code means the transition is at or below here.
            if repeats[-1] >= k:
                high[k] = mid[k]
            else:
                low[k] = mid[k]
    found = {k: (low[k] + high[k]) / 2 / step for k in codes}
    stuck = {k: v - k for k, v in found.items() if abs(v - k - centre) > WINDOW - 2 * RESOLUTION}
    if stuck:
        raise ValueError(
            f"the search reached its own window at {sorted(stuck)}: thresholds "
            f"{ {k: round(v, 4) for k, v in stuck.items()} } LSB off the model against a "
            f"window of +-{WINDOW} LSB centred on {centre:+g}. Widen it, or centre it "
            "on the block's measured offset -- an answer at the edge is the edge."
        )
    return found


def model_threshold(k: int, n_bits: int = N_BITS) -> float:
    """Where the model puts the same transition, read the way the loop's is."""
    step = lsb(n_bits, VREF)
    units = ideal_units(n_bits)
    fine = RESOLUTION / 10
    points = int(2 * WINDOW / fine) + 1
    return next(
        k + (-WINDOW + i * fine)
        for i in range(points)
        if sar_convert((k + (-WINDOW + i * fine)) * step, units, VREF)[0] >= k
    )


def block_at(corner: Corner) -> Block:
    """The block one row is measured on: the control's devices, or a corner's.

    Dispatched here and nowhere else because the control's whole value is
    being the *same instrument* pointed at different devices. A second
    construction of the block beside this one is a second experiment, which
    is the reason `at_corner` was moved into `bench` in the first place -- a
    figure of a slightly different block is worse than no figure.
    """
    return DESIGNED if corner.process == CONTROL.process else at_corner(corner)


#: Divide each branch's DAC switch unit count, as `MosSwitches` does.
#:
#: An experiment knob, 1:1 for every committed measurement. It is here
#: rather than in `bench` so that resizing the switches is a thing the
#: *study* does to one run, not a thing the block is: `DESIGNED` and
#: `at_corner` stay the block every other bench measures, and a resized
#: sweep cannot be mistaken for the baseline because `main` refuses to write
#: the committed table when this is not 1:1.
SWITCH_DIVISOR = (1, 1)


def resized(block: Block) -> Block:
    """`block` with `SWITCH_DIVISOR` applied to its DAC switches."""
    if SWITCH_DIVISOR == (1, 1):
        return block
    from dataclasses import replace as _replace

    return _replace(
        block,
        sampling=_replace(
            block.sampling,
            switches=_replace(
                block.sampling.switches,
                dac_divisor_n=SWITCH_DIVISOR[0],
                dac_divisor_p=SWITCH_DIVISOR[1],
            ),
        ),
    )


def sweep(workdir: pathlib.Path, library, corners=ROWS) -> list[dict]:
    rows = []
    for corner in corners:
        block = resized(block_at(corner))
        step = lsb(N_BITS, VREF)
        clock = law_clock(workdir, block, EDGE_OFFSET_LSB * step)
        # Centred on this corner's own offset, so the window brackets what is
        # left of the error rather than the offset. Corners differ by several
        # LSB of offset and one window centred on the ideal grid does not fit
        # them all.
        offset = first_trial_error(workdir, block, VCM_FRACTION * VREF, clock) / step
        found = locate(workdir, block, library, clock, centre=offset)
        for k in CODES:
            rows.append(
                {
                    "corner": corner.process,
                    "vdd": corner.vdd,
                    "temp": corner.temp,
                    "caps": corner.caps,
                    "code": k,
                    "clock_ns": clock * 1e9,
                    "loop_lsb": found[k],
                    "model_lsb": model_threshold(k),
                    "error_lsb": found[k] - model_threshold(k),
                }
            )
        print(f"  {corner}: located {len(CODES)} thresholds at {clock * 1e9:.2f} ns", flush=True)
    return rows


def residual_after_offset(rows: list[dict], corner: str, caps: str) -> float:
    """What a one-point calibration at mid-scale leaves, in LSB.

    The quantity the acceptance's half-LSB criterion has to clear, and the
    one the record got wrong: it is the *spread* of the errors and not the
    errors themselves, because an offset common to every threshold is what
    the calibration removes.
    """
    here = [r for r in rows if r["corner"] == corner and r["caps"] == caps]
    mid = next(r["error_lsb"] for r in here if r["code"] == MID)
    return max(abs(r["error_lsb"] - mid) for r in here)


def bend(rows: list[dict], corner: str, caps: str) -> float:
    """The error at full scale that a calibration through mid-scale leaves.

    `error(FULL) - error(MID)`, in LSB, which is the quantity the finding
    this study closes is about. Distinct from `residual_after_offset` in a
    way worth stating, because the two were conflated once: that is the
    *worst* departure from mid-scale anywhere in the sweep, graded against
    the half-LSB budget, while this is the departure at one end, graded
    against a whole LSB because that is where the code stops existing.

    Signed on purpose. A positive bend widens the top step and a negative
    one narrows it, and only the narrowing direction loses a code -- the same
    asymmetry DD-17 found in the gradient, where a one-sided sweep measured
    the gentle half and passed a placement that scraps wafers. The margin
    below takes the magnitude; this returns what was measured.
    """
    here = {r["code"]: r["error_lsb"] for r in rows if r["corner"] == corner and r["caps"] == caps}
    return here[FULL] - here[MID]


def summarise(rows: list[dict]) -> list[dict]:
    """One row a corner: the conditions it was measured at and what it cost.

    The clock is in here because the table claimed `law_clock per corner`
    without ever recording the values, so nothing could check the artifact
    against its own stated condition without re-running it -- and the
    finding this study closes went wrong in exactly that gap, by attributing
    the acceptance's 225 ns clock to this sweep, which has never used it.
    A committed measurement states the setting it was taken at.
    """
    out = []
    for key in dict.fromkeys((r["corner"], r["caps"]) for r in rows):
        corner, caps = key
        here = [r for r in rows if r["corner"] == corner and r["caps"] == caps]
        shape = bend(rows, corner, caps)
        out.append(
            {
                "corner": corner,
                "vdd": here[0]["vdd"],
                "temp": here[0]["temp"],
                "caps": caps,
                "clock_ns": here[0]["clock_ns"],
                "offset_lsb": next(r["error_lsb"] for r in here if r["code"] == MID),
                "residual_lsb": residual_after_offset(rows, corner, caps),
                "bend_lsb": shape,
                "bend_margin": LOST / abs(shape) if shape else math.inf,
            }
        )
    return out


def _section(columns: tuple[str, ...], rows: list[dict]) -> list[str]:
    """Fixed-width and fixed-precision, because this file is diffed."""
    widths = {c: max(len(c), len("-0.000000")) for c in columns}
    out = ["  ".join(c.rjust(widths[c]) for c in columns)]
    for r in rows:
        cells = []
        for c in columns:
            v = r[c]
            cell = v if isinstance(v, str) else f"{v:d}" if isinstance(v, int) else f"{v:.6f}"
            cells.append(cell.rjust(widths[c]))
        out.append("  ".join(cells))
    return out


def format_table(rows: list[dict]) -> str:
    """The located thresholds, then what they come to per corner."""
    out = [
        f"# bits={N_BITS} window={WINDOW} resolution={RESOLUTION} clock=law_clock per corner",
        "# `generic` is a control and not a corner: generic BSIM4 devices are not",
        "# the process being taped out, and its bend is not this design's margin.",
        "# It is here because the bend at tt is four counts of this search's own",
        "# final bracket, and a small number out of a bounded search cannot be",
        "# told from a search that is blind to the quantity. See `CONTROL`.",
        "",
        "--- thresholds located ---",
        *_section(COLUMNS, rows),
        "",
        "--- per corner: what the thresholds come to ---",
        "# offset_lsb   the error at mid-scale, which the field removes (DFT mode 4)",
        "# residual_lsb the worst departure from mid-scale anywhere: budget 0.5 LSB",
        "# bend_lsb     the departure at full scale, which no mid-scale calibration",
        "#              removes: a code is lost at 1.0, and bend_margin is 1.0/|bend|",
        *_section(SUMMARY_COLUMNS, summarise(rows)),
    ]
    return "\n".join(out) + "\n"


def row_identity(corner: Corner) -> dict:
    """Which row of the table a part file claims to be.

    Written into the part and compared on merge, so a part left over from a
    different corner set cannot be read as this one. The index alone would
    not catch it: `ROWS` is a tuple whose order is free to change.
    """
    return {
        "process": corner.process,
        "vdd": corner.vdd,
        "temp": corner.temp,
        "caps": corner.caps,
    }


def row_settings() -> dict:
    """The settings every row of one table has to share.

    These are exactly what the artifact's own header states, which is why
    they are checked rather than assumed: a table assembled from parts taken
    at two resolutions would carry one `resolution=` over rows measured at
    two, and the header would be a lie about some of them. The whole point of
    recording a condition is that something can disagree with it.
    """
    return {
        "n_bits": N_BITS,
        "window": WINDOW,
        "resolution": RESOLUTION,
        "settle": SETTLE,
        "codes": list(CODES),
    }


def part_path(parts: pathlib.Path, index: int) -> pathlib.Path:
    return parts / f"row-{index:02d}.json"


def measure_row(workdir: pathlib.Path, parts: pathlib.Path, index: int) -> None:
    """Measure one row of the table and keep it.

    `workdir` must be this row's own: the controller is compiled into it, and
    two rows sharing one would race over the build and over the decks.
    """
    corner = ROWS[index]
    workdir.mkdir(parents=True, exist_ok=True)
    library = cosim.build(CONTROLLER, workdir / "rtl", {"N_BITS": N_BITS})
    rows = sweep(workdir, library, corners=(corner,))
    parts.mkdir(parents=True, exist_ok=True)
    body = {
        "index": index,
        "corner": row_identity(corner),
        "settings": row_settings(),
        "rows": rows,
    }
    part_path(parts, index).write_text(json.dumps(body, indent=1) + "\n")
    print(f"-> {part_path(parts, index)}", flush=True)


def merge_rows(parts: pathlib.Path) -> list[dict]:
    """Every row's own measurement, in `ROWS` order, or a refusal saying why.

    Splitting the sweep by corner is sound because a row is wholly one run.
    What would not be sound is a table that looks whole and is not, so this
    refuses a missing row rather than writing the rows it has -- a five-row
    table in the committed format is indistinguishable from a six-row one
    unless something counts them, and the pessimistic row could be the
    absent one.
    """
    want = row_settings()
    rows: list[dict] = []
    missing = []
    for index, corner in enumerate(ROWS):
        path = part_path(parts, index)
        if not path.exists():
            missing.append(f"{index} ({corner.process}/{corner.temp}C/{corner.caps})")
            continue
        part = json.loads(path.read_text())
        if part["corner"] != row_identity(corner):
            raise AssertionError(
                f"{path} was measured on {part['corner']} and row {index} of this "
                f"corner set is {row_identity(corner)}. The parts are from a "
                "different corner set; delete them and measure again."
            )
        if part["settings"] != want:
            raise AssertionError(
                f"{path} was measured at {part['settings']} and this module now "
                f"states {want}. Rows taken at different settings cannot share "
                "one table: its header states the settings once. Delete the "
                "parts and measure again."
            )
        rows.extend(part["rows"])
    if missing:
        raise AssertionError(
            f"{len(missing)} of {len(ROWS)} rows have no measurement under {parts}: "
            + ", ".join(missing)
            + ". Measure them with `make thresholds ARGS='--rows <i> --work "
            "build/thresholds-<i>'` -- each row is about eighty minutes."
        )
    return rows


def write_table(rows: list[dict], out: pathlib.Path) -> None:
    table = format_table(rows)
    out.write_text(table)
    print(table, end="")
    for row in summarise(rows):
        which = "control" if row["corner"] == CONTROL.process else "corner "
        print(
            f"{which} {row['corner']}/{row['caps']}: "
            f"{row['residual_lsb']:.4f} LSB survives a one-point calibration, "
            f"bend {row['bend_lsb']:+.4f} LSB ({row['bend_margin']:.2f}x to a lost code)"
        )
    print(f"-> {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work", type=pathlib.Path, default=pathlib.Path("build/thresholds"))
    parser.add_argument("--out", type=pathlib.Path, default=BASELINE)
    parser.add_argument(
        "--parts",
        type=pathlib.Path,
        default=PARTS,
        help="where a single row's measurement is kept (see --rows and --merge)",
    )
    parser.add_argument(
        "--rows",
        help="measure only these rows of the table, by index, comma separated, "
        "and keep each under --parts instead of writing the table. Give each "
        "its own --work. --list prints the indices",
    )
    parser.add_argument(
        "--merge",
        action="store_true",
        help="assemble the table from the rows kept under --parts, refusing "
        "any that are missing or were measured at other settings",
    )
    parser.add_argument("--list", action="store_true", help="print the rows and their indices")
    parser.add_argument(
        "--switch-divisor",
        default="1:1",
        metavar="N:P",
        help="divide each branch's DAC switch unit count by these, flooring at "
        "one unit. The default 1:1 is the committed sizing; anything else is an "
        "experiment and refuses to write the committed table",
    )
    args = parser.parse_args()

    global SWITCH_DIVISOR
    try:
        n, _, pdiv = args.switch_divisor.partition(":")
        SWITCH_DIVISOR = (int(n), int(pdiv))
    except ValueError:
        raise SystemExit(f"--switch-divisor wants N:P, got {args.switch_divisor!r}") from None
    if min(SWITCH_DIVISOR) < 1:
        raise SystemExit("a divisor below one would widen the switches, not narrow them")
    if SWITCH_DIVISOR != (1, 1):
        # The committed table is what every linearity claim in the repository
        # is drawn from, and a resized block is a different circuit. Refusing
        # here is the whole reason the knob is in the study rather than in
        # `bench`: an experiment that can overwrite the control is not a
        # control.
        if args.out == BASELINE:
            raise SystemExit(
                f"--switch-divisor {args.switch_divisor} is not the committed sizing, "
                f"so it must not write {BASELINE}: give --out somewhere under build/"
            )
        print(f"  DAC switch unit counts divided by {SWITCH_DIVISOR[0]}/{SWITCH_DIVISOR[1]}")

    if args.list:
        for index, corner in enumerate(ROWS):
            which = "control" if corner.process == CONTROL.process else "corner "
            print(f"{index}  {which}  {corner.process}/{corner.temp}C/{corner.caps}")
        return

    if args.merge:
        write_table(merge_rows(args.parts), args.out)
        return

    if args.rows is not None:
        for index in [int(i) for i in args.rows.split(",")]:
            measure_row(args.work, args.parts, index)
        return

    # No row selected: the whole sweep in one process, which is what
    # `make thresholds` has always meant.
    args.work.mkdir(parents=True, exist_ok=True)
    library = cosim.build(CONTROLLER, args.work / "rtl", {"N_BITS": N_BITS})
    write_table(sweep(args.work, library), args.out)


if __name__ == "__main__":
    main()
