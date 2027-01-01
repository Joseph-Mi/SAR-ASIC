"""Grade every block-interleave granularity, by extraction rather than by law.

A branch's weight is `C_k = 2**k * u + p_k`, and `p_k` is the wire that
collects it. Two placements were measured first -- fully interleaved, which
folds five codes, and grouped, which folds none but amplifies a process
gradient by a quarter of the array. Neither is the only choice: scattering
can be done in blocks, and the block size `B` is a continuum between them.

What this sweeps is that continuum, and what it grades it on is the only
figure of merit that combines both failures:

    s* = (budget - |DNL_routing|) / gradient_coefficient

the widest end-to-end gradient the array survives. `DNL_routing` is measured
from an extraction of that exact placement; the coefficient is
`mismatch.gradient_dnl_msb`, which is exact arithmetic. Writes
`studies/output/block_baseline.txt`.

Needs the PDK, Magic and gdspy, so it runs in the container.
"""

from __future__ import annotations

import collections
import os
import pathlib
import re
import subprocess
import sys

import numpy as np

import mismatch
import plates
import sky130
import study_points

N_BITS = 10
#: Powers of two from one unit a block (fully interleaved) to the whole array
#: (grouped). Only powers of two: the construction bit-reverses block indices.
BLOCKS = (1, 2, 4, 8, 16, 32, 64, 128, 256, 1024)
#: Where a code stops existing, and the design's own accuracy budget. Both are
#: reported because they choose different block sizes in general.
BUDGETS = (1.0, 0.5)
GUARD_PATCH = (
    "if not hasattr(array_place, 'block_interleaved'):\n"
    "    raise SystemExit('array_place has no block_interleaved to patch -- "
    "every row of this study would silently be the default placement')\n"
)
WORK = pathlib.Path("build/blocks")
OUT = study_points.OUTPUT / "block_baseline.txt"
PATHS = "tech:reference:model:layout"
SUFFIX = {"f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1.0}


def farads(token: str) -> float:
    m = re.fullmatch(r"([-+0-9.eE]+)([a-zA-Z]*)", token)
    if not m or m.group(2).lower() not in SUFFIX:
        raise ValueError(f"not a SPICE value: {token!r}")
    return float(m.group(1)) * SUFFIX[m.group(2).lower()]


def permutation(block: int, n_bits: int = N_BITS) -> np.ndarray:
    """Branch-order slot -> physical position, scattering in blocks of `block`.

    `block=1` is the full bit reversal `mismatch.interleaved` gives, and
    `block=2**n_bits` is the identity, which is grouped. In between, the
    block indices are bit-reversed and each block stays contiguous -- so a
    branch with no more units than a block lands contiguous, and those are
    exactly the branches whose wire per unit is worst.
    """
    count = 2**n_bits
    blocks = count // block
    order = mismatch.interleaved(int(np.log2(blocks))) if blocks > 1 else np.array([0])
    return np.concatenate([np.arange(int(b) * block, int(b) * block + block) for b in order])


def draw(block: int) -> pathlib.Path:
    gds = WORK / f"arr_B{block}.gds"
    if gds.exists():
        return gds
    script = WORK / f"gen_B{block}.py"
    script.write_text(
        "import sys\n"
        "import block_study, array_place\n"
        + GUARD_PATCH
        + f"array_place.block_interleaved = lambda n, b=None: block_study.permutation({block}, n)\n"
        "import array_gds\n"
        f"sys.argv = ['array_gds.py', '--out', {str(gds)!r}]\n"
        "array_gds.main()\n"
    )
    subprocess.run(
        [sys.executable, str(script)],
        check=True,
        capture_output=True,
        env={**os.environ, "PYTHONPATH": f"{PATHS}:studies"},
    )
    return gds


def extract(block: int, gds: pathlib.Path) -> pathlib.Path:
    out = WORK / f"pex_B{block}"
    netlist = out / f"{plates.BLOCK}.pex.spice"
    if not netlist.exists():
        subprocess.run(
            ["sh", "scripts/array-pex.sh"],
            check=True,
            capture_output=True,
            env={**os.environ, "OUT": str(out), "GDS": str(gds), "CTHRESH": "0.01"},
        )
    return netlist


def grade(netlist: pathlib.Path) -> dict[str, float]:
    """DNL, folded codes and loads, from one extraction."""
    top, unit = plates.TOP_PLATE, sky130.mim_unit()
    units: collections.Counter[str] = collections.Counter()
    par: collections.Counter[str] = collections.Counter()
    load = 0.0
    for line in netlist.read_text().splitlines():
        f = line.split()
        if line.startswith("X") and "cap_mim" in line and top in (f[1], f[2]):
            units[f[2] if f[1] == top else f[1]] += 1
        elif len(f) >= 4 and f[0].startswith("C") and not line.startswith("."):
            if top in (f[1], f[2]):
                par[f[1] if f[2] == top else f[2]] += farads(f[3])
            else:
                load += farads(f[3])
    weights = np.array([units[f"b{k}"] * unit + par.get(f"b{k}", 0.0) for k in range(N_BITS)])
    total = weights.sum() + units["bd"] * unit + par.get("bd", 0.0)
    codes = np.arange(2**N_BITS)
    bits = ((codes[:, None] >> np.arange(N_BITS)) & 1).astype(float)
    levels = bits @ weights / (total / 2**N_BITS)
    dnl = np.diff(levels) - 1.0
    inl = levels - codes
    return {
        "dnl": float(dnl.min()),
        "folded": int((dnl < -1.0).sum()),
        "inl_pp": float(inl.max() - inl.min()),
        "load_fF": load * 1e15,
    }


#: The sources that decide what the array is drawn as. Their digest goes into
#: the artifact's header, because the defect this guards against has already
#: happened: PR #104 rewrote the row-bus routing, left this baseline
#: untouched, and the committed array went from no folded code to one -- with
#: `make verify-array` green throughout, since it runs DRC, LVS and PEX and
#: grades no linearity at all. A number that is expensive to measure has to
#: say what it was measured from, or it becomes a memory of a layout that no
#: longer exists.
GENERATOR_SOURCES: tuple[str, ...] = (
    "layout/array_geometry.py",
    "layout/array_place.py",
    "layout/array_bottom.py",
    "layout/array_gds.py",
    "reference/plates.py",
)

#: `model/mismatch.py` is deliberately **not** in that list, and leaving it in
#: was a real defect for one commit. This sweep overrides the permutation --
#: `draw` rebinds `array_place.block_interleaved` to the block under test --
#: so `PLACEMENT_BLOCK` cannot change a single row here. What it changes is
#: which row the gate *reads*, and that selection is live rather than
#: committed. Digesting it anyway made the sweep look stale whenever the
#: constant moved, which is twenty minutes of rebuild to alter one header
#: line, and a guard that fires on changes it is not watching is a guard
#: people learn to re-run without reading.


def generator_digest() -> str:
    """A digest of every source the drawn array depends on."""
    import hashlib

    h = hashlib.sha256()
    for name in GENERATOR_SOURCES:
        h.update(pathlib.Path(name).read_bytes())
    return h.hexdigest()[:16]


def main() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    rows = []
    for block in BLOCKS:
        gds = draw(block)
        result = grade(extract(block, gds))
        result["grad"] = abs(mismatch.gradient_dnl_msb(N_BITS, permutation(block)))
        result["block"] = block
        rows.append(result)

    with OUT.open("w") as fh:
        print(
            "# block-interleave sweep: routing DNL from extraction, gradient from "
            "mismatch.gradient_dnl_msb",
            file=fh,
        )
        print(
            "# s_star_N = widest end-to-end gradient surviving budget N LSB, "
            "= (N - |dnl|)/grad; negative means already broken",
            file=fh,
        )
        print(f"# generator {generator_digest()}", file=fh)
        head = f"{'block':>6} {'dnl_lsb':>9} {'folded':>7} {'inl_pp':>8}"
        print(
            f"{head} {'grad_per_s':>11} {'s_star_1.0':>11} {'s_star_0.5':>11} {'load_fF':>9}",
            file=fh,
        )
        for r in rows:
            s = [(b - abs(r["dnl"])) / r["grad"] for b in BUDGETS]
            line = f"{r['block']:6d} {r['dnl']:9.3f} {r['folded']:7d} {r['inl_pp']:8.3f}"
            print(
                f"{line} {r['grad']:11.3f} {s[0]:11.5f} {s[1]:11.5f} {r['load_fF']:9.1f}", file=fh
            )
    print(f"wrote {OUT} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
