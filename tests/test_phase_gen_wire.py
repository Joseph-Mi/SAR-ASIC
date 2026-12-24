"""DD-11's ordering, measured with the layout's own wire in it.

Every ordering figure in this repository is schematic-level: the
generator's lines carry no capacitance but the gates' own. The block is
drawn and extracted now, so the question can be asked properly --
**does the wire this layout actually has threaten the order?**

Measured, at 1.8 V and 27 C, loading each line with the capacitance
`make phase-gen-pex-table` reports for it:

    margin (follower starts - leader finished)   schematic   with wire
    top_off    -> bot_moving                       653.9       654.8
    bot_off    -> cnv_moving                       421.9       422.0
    cnv_off    -> bot_on_moving                    598.1       598.4
    top_off    -> botn_moving                      587.8       588.7
    botn_off   -> cnv_moving                       476.6       476.8
    cnv_off    -> botn_on_moving                   555.7       555.9

Worst margin 421.9 ps against 422.0 ps: the wire is worth **0.02%**,
and every margin moves the safe way, because a slower line delays the
detector watching it and the phase waiting on that detector together.
That is the baton of DD-11 behaving as designed rather than a
coincidence.

**What this licenses, and what it does not.** It says a repack cannot
threaten the ordering through capacitance on these lines -- the order
survives 200 pF, four orders above what is drawn. It says nothing
about coupling, which is a different mechanism: a neighbour's edge
injected onto a quiet line, whose figure is `worst_pair` in the
committed table and not this one.
"""

import pathlib
import shutil
import sys

import pytest

sys.path.insert(0, "studies")
sys.path.insert(0, "sim")
sys.path.insert(0, "sim/tests")

#: The extraction this reads its loads from, written by
#: `make pex-phase-gen`. Required by the guard and not merely assumed:
#: without it `pex_table.body` raises, so the test would ERROR
#: where it should skip, which is how an absent prerequisite comes to
#: look like a defect.
import sys

sys.path.insert(0, "studies")

import pex_table  # noqa: E402

BLOCK = pex_table.BLOCKS["phase_gen"]
EXTRACTION = BLOCK.netlist

needs_ngspice = pytest.mark.skipif(
    shutil.which("ngspice") is None or not EXTRACTION.exists(),
    reason="the ordering is measured in ngspice, on the extracted netlist",
)

#: Lines the detectors watch, and the `NonOverlap` knob that loads each.
LOADED = {
    "phi_top": "top_line_load",
    "phi_bot": "bottom_line_load",
    "phi_bot_n": "bottom_n_line_load",
}

#: The worst margin without wire, in picoseconds, and how much of it the
#: measured wire may cost. The measurement is 0.02%; a per-cent bound is
#: slack enough to survive a solver's noise and tight enough that a
#: repack which actually loaded these lines would fail here.
WORST_SCHEMATIC_PS = 421.9
ALLOWED_LOSS = 0.01

#: The control's load, and the least it must move a crossing. Chosen
#: from a sweep rather than picked, because the first value guessed here
#: was 1 pF and this line's turn-off is dominated by its driver, not by
#: its load -- so 1 pF moved it 1.04x and the control failed while the
#: knob was working perfectly well. Measured, on `bot_off` at 878.2 ps:
#:
#:     0.0149 pF (what is drawn)   1.001x
#:     1 pF                        1.037x
#:     5 pF                        1.182x
#:     20 pF                       1.729x
#:     50 pF                       2.824x
#:
#: About 32 ps per pF above a picofarad, and the drawn wire sits at the
#: bottom of that. 20 pF is unambiguous, still far under the 200 pF the
#: order is known to survive, and runs at the ordinary phase length.
CONTROL_LOAD = 20e-12
CONTROL_FACTOR = 1.5


def _measured_loads():
    per_net, _pairs = pex_table.capacitances(pex_table.body(BLOCK.netlist, BLOCK.name))
    return {knob: per_net[net] * 1e-15 for net, knob in LOADED.items()}


def _work(tmp_path) -> pathlib.Path:
    # Not `tmp_path`: a container temp path contains a newline, because
    # the account is `1000\ndesigner`, and Magic and ngspice both break
    # on it. `build/` is the repository's answer to that.
    out = pathlib.Path("build/phasegen/wire")
    out.mkdir(parents=True, exist_ok=True)
    return out


@needs_ngspice
def test_the_layouts_own_wire_does_not_threaten_the_order(tmp_path):
    import analog
    import test_sampling_phases as bench

    work = _work(tmp_path)
    bare = bench.crossings(work, bench.VDD, bench.NOMINAL_TEMP)
    wired = bench.crossings(
        work, bench.VDD, bench.NOMINAL_TEMP, analog.NonOverlap(**_measured_loads())
    )
    bench.assert_ordered(wired)

    pairs = [
        ("top_off", "bot_moving"),
        ("bot_off", "cnv_moving"),
        ("cnv_off", "bot_on_moving"),
        ("top_off", "botn_moving"),
        ("botn_off", "cnv_moving"),
        ("cnv_off", "botn_on_moving"),
    ]
    worst_bare = min((bare[b] - bare[a]) for a, b in pairs)
    worst_wired = min((wired[b] - wired[a]) for a, b in pairs)
    lost = (worst_bare - worst_wired) / worst_bare
    assert lost < ALLOWED_LOSS, (
        f"the measured wire costs {lost:.1%} of the worst ordering margin "
        f"({worst_bare * 1e12:.1f} ps -> {worst_wired * 1e12:.1f} ps)"
    )


@needs_ngspice
def test_a_load_that_is_really_applied_moves_the_crossings(tmp_path):
    """The control, and without it the test above means nothing.

    A knob that silently did nothing would report the wire costing
    0.0% and read as a resounding pass. So the same instrument is run
    with a load two orders above what is drawn, and has to say so.
    """
    import analog
    import bench as sim_bench
    import test_sampling_phases as bench

    work = _work(tmp_path)
    bare = bench.crossings(work, bench.VDD, bench.NOMINAL_TEMP)
    heavy = bench.crossings(
        work,
        bench.VDD,
        bench.NOMINAL_TEMP,
        analog.NonOverlap(bottom_line_load=CONTROL_LOAD),
    )
    # Measured from the phase edge, which is when the line is released.
    # `bench` here is the test module; the PHASE constant lives in the
    # sim module of the same name, which is why it is imported apart.
    moved = (heavy["bot_off"] - sim_bench.PHASE) / (bare["bot_off"] - sim_bench.PHASE)
    assert moved > CONTROL_FACTOR, (
        f"{CONTROL_LOAD * 1e12:.0f} pF moved the line's turn-off by only "
        f"{moved:.2f}x, so the load knob is not reaching the circuit and the "
        "measurement beside it is reporting the instrument"
    )
