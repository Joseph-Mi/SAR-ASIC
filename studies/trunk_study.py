"""Measure each branch's trunk parasitic, for both placements.

The array's weights are set by area, and a trunk is a wire running past the
top plate for its whole length -- so each branch's weight is its units plus
its trunk:

    C_k = 2**k * u + p_k

`u` is the MiM unit and `p_k` is what this measures. If `p_k` were
proportional to `2**k` the array would still be binary and the trunks would
cost only a little speed; it is not, because a one-unit branch still needs a
whole trunk.

Writes `studies/trunk_baseline.txt`. Needs the PDK and Magic, so it runs in
the container; `trunk_plots.py` draws the committed table and needs neither.
"""

from __future__ import annotations

import collections
import hashlib
import os
import pathlib
import re
import subprocess
import sys

import plates
import sky130

#: Magic's coupling threshold. Swept when this was first run: 0.1, 0.01 and
#: 0.001 fF all read the same 70 couplings and 3701.855 fF, and 0.5 misses
#: 11%. So the figure is converged and this is the setting, not a guess.
CTHRESH = 0.01

#: SPICE writes `0.10861f`. float() refuses the suffix, and the first version
#: of this parser caught that and skipped the line -- reading a parasitic
#: extraction as having no parasitics in it.
SUFFIX = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1.0}

PLACEMENTS = ("interleaved", "grouped")
OUT = pathlib.Path("studies/trunk_baseline.txt")


def farads(token: str) -> float:
    m = re.fullmatch(r"([-+0-9.eE]+)([a-zA-Z]*)", token)
    if not m or m.group(2).lower() not in SUFFIX:
        raise ValueError(f"not a SPICE value: {token!r}")
    return float(m.group(1)) * SUFFIX[m.group(2).lower()]


def read(netlist: pathlib.Path) -> tuple[dict[str, int], dict[str, float]]:
    """Units per branch and trunk parasitic per branch, from one extraction.

    Only the units with a plate on the top plate are the array. The dummies
    netlist with both plates tied, and counting them as array capacitance was
    this analysis's first error.
    """
    top = plates.TOP_PLATE
    units: collections.Counter[str] = collections.Counter()
    par: collections.Counter[str] = collections.Counter()
    for line in netlist.read_text().splitlines():
        f = line.split()
        if line.startswith("X") and "cap_mim" in line and top in (f[1], f[2]):
            units[f[2] if f[1] == top else f[1]] += 1
        elif len(f) >= 4 and f[0].startswith("C") and not line.startswith("."):
            if top in (f[1], f[2]):
                par[f[1] if f[2] == top else f[2]] += farads(f[3])
    return dict(units), dict(par)


def extract(placement: str, work: pathlib.Path) -> pathlib.Path:
    """Draw the array with this placement and extract it."""
    gds = work / f"cap_array_{placement}.gds"
    script = work / f"draw_{placement}.py"
    patch = (
        ""
        if placement == "interleaved"
        else (
            "import numpy as np, array_place\n"
            "array_place.interleaved = lambda n: np.arange(2 ** n)\n"
        )
    )
    script.write_text(
        "import sys\n"
        f"sys.path[:0] = {['tech', 'reference', 'model', 'layout']!r}\n"
        f"{patch}"
        "import array_gds\n"
        f"sys.argv = ['array_gds.py', '--out', {str(gds)!r}]\n"
        "array_gds.main()\n"
    )
    subprocess.run(
        [sys.executable, str(script)],
        check=True,
        env={**os.environ, "PYTHONPATH": "tech:reference:model:layout"},
    )
    out = work / placement
    subprocess.run(
        ["sh", "scripts/array-pex.sh"],
        check=True,
        env={**os.environ, "OUT": str(out), "GDS": str(gds), "CTHRESH": str(CTHRESH)},
        stdout=subprocess.DEVNULL,
    )
    return out / f"{plates.BLOCK}.pex.spice"


def main() -> None:
    work = pathlib.Path("build/trunk")
    work.mkdir(parents=True, exist_ok=True)
    unit = sky130.mim_unit()
    rows = []
    for placement in PLACEMENTS:
        netlist = extract(placement, work)
        units, par = read(netlist)
        for branch in sorted(units, key=lambda b: -units[b]):
            rows.append((placement, branch, units[branch], par.get(branch, 0.0)))

    digest = hashlib.sha256(pathlib.Path("layout/array_place.py").read_bytes()).hexdigest()[:16]
    with OUT.open("w") as fh:
        print(f"# trunk parasitic per branch, both placements, cthresh={CTHRESH} fF", file=fh)
        print(f"# mim_unit={unit * 1e15:.4f} fF  array_place.py sha256[:16]={digest}", file=fh)
        print("# a branch's weight is C_k = units*mim_unit + par_fF", file=fh)
        head = f"{'placement':>12} {'branch':>7} {'units':>6} {'par_fF':>10}"
        print(f"{head} {'par_per_unit_fF':>16}", file=fh)
        for placement, branch, n, p in rows:
            row = f"{placement:>12} {branch:>7} {n:6d} {p * 1e15:10.4f}"
            print(f"{row} {p * 1e15 / n:16.4f}", file=fh)
    print(f"wrote {OUT} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
