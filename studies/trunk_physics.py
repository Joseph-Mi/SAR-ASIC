"""Decompose each branch's trunk parasitic into terms with a physical meaning.

`trunk_study` measures `p_k` and shows it is not proportional to `2**k`. That
is the defect, but it is not a mechanism: a number out of an extractor says
nothing about which piece of metal produced it, and the layout cannot be
fixed until that is known.

A wire over a plane has `C = c_area * w * L + fringe * L`, so at fixed width
it is proportional to LENGTH. Each unit also needs a via stack and a contact
to reach its row track, and that is a cost per unit rather than per
micrometre. So the model with two terms is:

    p_k = a * L_k  +  b * 2**k  +  c

`L_k` is geometry -- it follows from the placement permutation and the
`array_place` pitches, with no extraction involved -- so fitting this against
the extracted `p_k` is a real test and not a restatement.

What makes it worth running: the second term is proportional to `2**k`, so it
is a change of UNIT and not a change of shape, and it contributes no DNL at
all. Only the track term is non-binary. The two are of very different sizes,
and the large one is the harmless one, so a reader who sizes the problem by
the total gets the wrong target.

Writes `studies/output/trunk_physics_baseline.txt`. Needs the PDK and the
extractions `trunk_study`/`block_study` leave under `build/blocks`, so it
runs in the container.
"""

from __future__ import annotations

import collections
import json
import os
import pathlib
import re
import subprocess
import sys

import numpy as np

import block_study
import plates
import sky130
import study_points
from interface import N_BITS

#: The placements to fit through at once. One coefficient pair has to explain
#: both, which is what stops the fit from being a two-point curve through two
#: free parameters.
PLACEMENTS = (1, 16)
OUT = study_points.OUTPUT / "trunk_physics_baseline.txt"
SUFFIX = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1.0}


def farads(token: str) -> float:
    m = re.fullmatch(r"([-+0-9.eE]+)([a-zA-Z]*)", token)
    if not m or m.group(2).lower() not in SUFFIX:
        raise ValueError(f"not a SPICE value: {token!r}")
    return float(m.group(1)) * SUFFIX[m.group(2).lower()]


def extracted(block: int) -> tuple[dict[int, float], dict[int, int]]:
    """`p_k` in farads and the unit count, read from that placement's netlist."""
    netlist = pathlib.Path(f"build/blocks/pex_B{block}/{plates.BLOCK}.pex.spice")
    if not netlist.exists():
        raise FileNotFoundError(f"{netlist} -- run `make blocks` first")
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
    counts = {k: units[f"b{k}"] for k in range(N_BITS)}
    return {k: par.get(f"b{k}", 0.0) for k in range(N_BITS)}, counts


def track_length(block: int) -> dict[int, float]:
    """Each branch's row track plus spine, in micrometres, from geometry alone.

    The met2 trunks collect at the right edge, so a row track runs from this
    branch's leftmost unit in that row out to the trunk -- not merely from its
    leftmost unit to its rightmost.

    Run in a subprocess because the pitches live in `layout`, which `studies`
    sits above and may not import; `block_study.draw` shells out for the same
    reason. What crosses the boundary is a table of numbers, not a module.
    """
    script = block_study.WORK / f"length_B{block}.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(
        "import json\n"
        "import numpy as np\n"
        "import array_place, mismatch, sky130, template, block_study\n"
        "from interface import N_BITS\n"
        f"block = {block}\n"
        "side = sky130.mim_side()\n"
        "horizontal = array_place.pitch_x(side)\n"
        "vertical = array_place.pitch_y(N_BITS, side)\n"
        "height = template.analog_strip()[1]\n"
        "count = 2 ** N_BITS\n"
        "rows = int((height - 2 * sky130.MIM_METAL_SPACING - side) // vertical) + 1\n"
        "per_row = -(-count // (rows - 2 * array_place.DUMMY_RING))\n"
        "perm = block_study.permutation(block)\n"
        "owners = np.empty(count, dtype=int)\n"
        "for branch, sl in enumerate(mismatch.branch_slices(N_BITS)):\n"
        "    owners[sl] = branch\n"
        "out = {}\n"
        "for k in range(N_BITS):\n"
        "    physical = perm[np.where(owners == k)[0]]\n"
        "    row, column = physical // per_row, physical % per_row\n"
        "    track = sum((per_row - column[row == r].min()) * horizontal + side\n"
        "                for r in np.unique(row))\n"
        "    out[k] = float(track + (row.max() - row.min()) * vertical)\n"
        "print(json.dumps(out))\n"
    )
    done = subprocess.run(
        [sys.executable, str(script)],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": f"{block_study.PATHS}:studies"},
    )
    return {int(k): v for k, v in json.loads(done.stdout).items()}


def fit() -> dict:
    """One `a`, `b`, `c` through every branch of every placement."""
    lengths, pars, counts = {}, {}, {}
    for block in PLACEMENTS:
        pars[block], counts[block] = extracted(block)
        lengths[block] = track_length(block)
    length = np.array([lengths[b][k] for b in PLACEMENTS for k in range(N_BITS)])
    units = np.array([float(2**k) for _b in PLACEMENTS for k in range(N_BITS)])
    par = np.array([pars[b][k] * 1e15 for b in PLACEMENTS for k in range(N_BITS)])

    def one(columns):
        design = np.vstack([*columns, np.ones_like(length)]).T
        coef, *_ = np.linalg.lstsq(design, par, rcond=None)
        residual = par - design @ coef
        r2 = 1 - (residual**2).sum() / ((par - par.mean()) ** 2).sum()
        return coef, r2, float(np.sqrt((residual**2).mean()))

    track_only = one([length])
    both = one([length, units])
    return {
        "lengths": lengths,
        "pars": pars,
        "counts": counts,
        "track_only": track_only,
        "both": both,
    }


def dnl_from(weights_fF: np.ndarray, term_fF: float) -> float:
    total = weights_fF.sum() + term_fF
    codes = np.arange(2**N_BITS)
    bits = ((codes[:, None] >> np.arange(N_BITS)) & 1).astype(float)
    return float(np.diff(bits @ weights_fF / (total / 2**N_BITS)).min() - 1.0)


def main() -> None:
    r = fit()
    (a, b, c), r2, rms = r["both"]
    _track_coef, tr2, trms = r["track_only"]
    unit = sky130.mim_unit() * 1e15

    with OUT.open("w") as fh:
        print(
            "# p_k = a*L_k + b*2^k + c, fitted through every branch of every placement at once",
            file=fh,
        )
        print("# L_k is geometry from array_place, not from the extraction", file=fh)
        print(f"# a = {a:.6f} fF/um   b = {b:.6f} fF/unit   c = {c:+.6f} fF", file=fh)
        print(
            f"# R^2 = {r2:.5f}  rms = {rms:.4f} fF   "
            f"(length alone: R^2 = {tr2:.5f}, rms = {trms:.4f} fF)",
            file=fh,
        )
        print(f"# mim_unit = {unit:.4f} fF", file=fh)
        print(
            f"{'block':>6} {'branch':>7} {'units':>6} {'length_um':>10} "
            f"{'par_fF':>9} {'fit_fF':>9} {'resid_fF':>9}",
            file=fh,
        )
        for block in PLACEMENTS:
            for k in reversed(range(N_BITS)):
                length, par = r["lengths"][block][k], r["pars"][block][k] * 1e15
                model = a * length + b * 2**k + c
                print(
                    f"{block:6d} {'b' + str(k):>7} {2**k:6d} {length:10.1f} "
                    f"{par:9.3f} {model:9.3f} {par - model:+9.3f}",
                    file=fh,
                )
        print("#", file=fh)
        print("# DNL with each term alone: a term proportional to 2^k is a change of unit", file=fh)
        print(f"{'block':>6} {'full':>9} {'track_only':>12} {'per_unit_only':>14}", file=fh)
        for block in PLACEMENTS:
            counts, pars = r["counts"][block], r["pars"][block]
            lengths = r["lengths"][block]
            rows = []
            for value in (
                lambda k, p=pars: p[k] * 1e15,
                lambda k, lk=lengths: a * lk[k] + c,
                lambda k: b * 2**k,
            ):
                weights = np.array([counts[k] * unit + value(k) for k in range(N_BITS)])
                rows.append(dnl_from(weights, unit))
            print(f"{block:6d} {rows[0]:9.3f} {rows[1]:12.3f} {rows[2]:14.3f}", file=fh)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
