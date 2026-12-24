"""`verify-array` runs a subset of `verify`, and that subset is a claim.

The claim is that a change to the array's LAYOUT cannot alter what the
circuit benches measure, because those benches do not build the array out
of drawn geometry -- they use `analog.MIM_SIZED`, an ideal capacitor whose
value `tech` computes from the PDK's own expression. Being true today, it
saves about two and a half hours a run: the integration stage alone is
eighty minutes of Verilator-inside-ngspice that is structurally blind to
where a plate sits.

Being false later would be silent, which is the whole reason this file
exists. The day someone substitutes an extracted netlist into a bench --
which the record already names as the natural regression target for the
full-scale bend -- the narrow target would quietly stop covering the thing
it was built to cover, and every run of it would still pass. So the subset
is not asserted to be correct; the *reason* it is correct is asserted, and
it fails loudly when that reason stops holding.
"""

from __future__ import annotations

import pathlib
import re
import subprocess

REPO = pathlib.Path(__file__).resolve().parents[1]

#: The names that carry the array's physical ordering. A bench mentioning
#: any of them is reading the placement, whatever it does with it.
PLACEMENT = ("block_interleaved", "PLACEMENT_BLOCK", "array_place", "array_check")

#: Where the benches live -- the half of the tree `verify-array` leaves out.
BENCHES = ("sim/", "hdl/verification/")

#: Where the placement legitimately lives, and so the control for the scan.
OWNERS = ("layout/", "studies/", "model/")


def tracked(prefixes: tuple[str, ...]) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "*.py"], cwd=REPO, capture_output=True, text=True, check=True
    ).stdout.split()
    return [p for p in out if p.startswith(prefixes)]


def mentions(path: str) -> set[str]:
    text = (REPO / path).read_text()
    return {n for n in PLACEMENT if re.search(rf"\b{n}\b", text)}


def test_no_bench_reads_the_array_placement():
    """The reason `verify-array` may skip the circuit benches."""
    guilty = {p: m for p in tracked(BENCHES) if (m := mentions(p))}
    assert not guilty, (
        "a bench now reads the array's placement, so a layout change can move "
        "what it measures and `verify-array` no longer covers one:\n"
        + "\n".join(f"  {p}: {', '.join(sorted(m))}" for p, m in guilty.items())
        + "\n\nEither run the full `make verify` for layout changes, or add the "
        "bench that reads it to `verify-array`'s prerequisites."
    )


def test_the_scan_would_find_the_placement_if_it_were_there():
    """The control. A scan that matches nothing anywhere proves nothing, and
    this project has shipped that exact failure more than once -- a search
    reporting its own window, a regex joining two quotes through 116 lines.
    So the same scan must read a large number where the placement does live."""
    found: set[str] = set()
    for path in tracked(OWNERS):
        found |= mentions(path)
    assert found == set(PLACEMENT), (
        f"the scan found only {sorted(found)} where the placement is defined "
        f"and used, so a name in {sorted(set(PLACEMENT) - found)} has been "
        "renamed and the check above is matching nothing"
    )


def test_verify_array_covers_every_gate_a_layout_change_can_move():
    makefile = (REPO / "Makefile").read_text()
    line = re.search(r"^verify-array:(.*)$", makefile, re.M)
    assert line, "the `verify-array` target is gone, but its tests are not"
    runs = set(line.group(1).split())
    # Each of these reads the drawn geometry, the generator that places it,
    # or a committed artifact derived from one of the two.
    required = {"verify-layout", "drc-array", "lvs-array", "pex-array", "model"}
    assert required <= runs, (
        f"`verify-array` no longer runs {sorted(required - runs)}, which read "
        "the layout or something derived from it"
    )
