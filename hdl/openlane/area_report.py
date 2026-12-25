#!/usr/bin/env python3
"""Measure the digital half's area, per module, into a committed baseline.

Why a committed artifact and not a number in a document: every figure and
every argument about the floorplan wants the digital half's size, and
`yosys stat` needs the PDK's liberty file, which CI's bare runner does not
have. So the measurement is taken in the container, written here, and read
everywhere else -- the same arrangement `threshold_baseline.txt` has, and for
the same reason.

What the numbers are, exactly, because the distinction has bitten this
project before:

* The per-module figures are **synthesis** area -- the sum of the standard
  cells yosys mapped, before placement. They move with synthesis options, so
  they are honest as *proportions* and not as a footprint.
* `placed` is the measurement: the cell area the hardened design actually
  occupies, read out of a LibreLane run's own `final/metrics.json`. The ratio
  between the two is the thing nobody should guess -- it was guessed at 1.4x
  once and measures about 2.1x.

Run `make digital-area`.
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = pathlib.Path(__file__).resolve().parent / "area_baseline.txt"

#: Read out of a yosys `stat -liberty` run. Captures the name verbatim,
#: because a parameterised module's name contains both backslashes and single
#: quotes (`$paramod\\sar_tick\\DIVISOR_WIDTH=s32'00000...`) and a pattern that
#: tries to be clever about it silently drops those modules -- which is what
#: the first version of this file did, reporting three of eight.
AREA = re.compile(r"Chip area for (top )?module '(.+)': ([0-9.]+)\s*$", re.M)


def _module_name(raw: str) -> str:
    """The plain module name inside yosys's decorated one.

    `$paramod$<hash>\\sar_regfile` and `$paramod\\sar_tick\\DIVISOR_WIDTH=...`
    both name a module this project wrote; the decoration is the parameter
    set. Take the first backslash-delimited part that is neither the
    `$paramod` marker nor a parameter assignment.
    """
    parts = [
        part
        for part in raw.split("\\")
        if part and not part.startswith("$paramod") and "=" not in part
    ]
    return parts[0] if parts else raw


def synthesis_areas(top: str = "sar_top") -> dict[str, float]:
    """Per-module cell area after mapping, micrometres squared."""
    pdk_root, pdk = os.environ.get("PDK_ROOT"), os.environ.get("PDK", "sky130A")
    if not pdk_root:
        raise RuntimeError("PDK_ROOT is unset: run this in the container")
    liberty = (
        pathlib.Path(pdk_root)
        / pdk
        / "libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"
    )
    if not liberty.is_file():
        raise RuntimeError(f"no liberty at {liberty}")
    script = (
        f"read_verilog {ROOT}/hdl/rtl/*.v; synth -top {top}; "
        f"dfflibmap -liberty {liberty}; abc -liberty {liberty}; stat -liberty {liberty}"
    )
    out = subprocess.run(["yosys", "-p", script], capture_output=True, text=True, check=True).stdout
    areas: dict[str, float] = {}
    for is_top, raw, value in AREA.findall(out):
        # The top appears twice: once as an ordinary module, where the figure
        # is only its own glue logic, and once as "top module", where it is
        # the flattened total. They are different quantities and adding them
        # would double-count, so the total gets a key of its own.
        name = f"{top} (flattened)" if is_top else _module_name(raw)
        areas[name] = float(value)
    if f"{top} (flattened)" not in areas:
        raise RuntimeError("yosys reported no flattened area for the top module")
    missing = {"sar_regfile", "sar_fsm", "sar_spi"} - areas.keys()
    if missing:
        raise RuntimeError(f"yosys reported no area for {sorted(missing)}: the parse is wrong")
    return areas


def placed_area(run: pathlib.Path) -> tuple[float, float] | None:
    """Cell area and utilisation from a hardened run, or None if absent."""
    metrics = run / "final/metrics.json"
    if not metrics.is_file():
        return None
    data = json.loads(metrics.read_text())
    return data["design__instance__area"], data["design__instance__utilization"]


def report(top: str = "sar_top", run: pathlib.Path | None = None) -> str:
    areas = synthesis_areas(top)
    total = areas.pop(f"{top} (flattened)")
    parts = sorted(areas.items(), key=lambda kv: -kv[1])
    lines = [
        f"# {top} area, per module. Synthesis area, NOT a footprint -- see",
        "# hdl/openlane/area_report.py for what each column is and is not.",
        "",
        f"{'module':24s} {'synth_um2':>12s} {'share':>8s}",
    ]
    for name, area in parts:
        lines.append(f"{name:24s} {area:12.3f} {100 * area / total:7.2f}%")
    lines.append(f"{'-' * 24} {'-' * 12} {'-' * 8}")
    lines.append(f"{top + ' (flattened)':24s} {total:12.3f} {100.0:7.2f}%")
    if run is not None and (measured := placed_area(run)) is not None:
        area, utilisation = measured
        lines += [
            "",
            f"placed_um2 {area:.3f}",
            f"placed_utilisation {utilisation:.4f}",
            f"placed_over_synth {area / total:.3f}",
            f"# placed from {run.name}/final/metrics.json",
        ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    run = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
    OUT.write_text(report(run=run))
    print(OUT)
