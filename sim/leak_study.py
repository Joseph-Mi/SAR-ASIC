"""What an off switch leaks, and what the netlister's finger split costs it.

The leakage finding this regenerates had an explanation attached, and the
explanation was wrong. It said the superlinear growth of leakage with width
was an artifact of the netlisting -- a split device gives every finger its own
source and drain diffusions, where a drawn one shares them between neighbours
-- and that therefore the direction was safe and the exponent was not.

Measured, the diffusions cost nothing: the same total width built as separate
devices and as one multi-finger device leaks the same to four decimals at room
temperature and within 5% at the hot corner, despite carrying 1.9 times the
junction area. The leak is subthreshold channel current. It scales with width
and does not care what the junctions look like.

What the split really decides is which width each finger is, and that matters
enormously: per micrometre, leakage climbs to a peak near 5 um and then falls
about twelvefold to a plateau above 7 um. `W_FINGER_MAX` is 5.0, so every
finger the netlister makes lands on or just below that peak, and a wide switch
drawn as one device would sit on the plateau. The bands the models declare are
continuous at their edges -- the steps across them are within 15% -- so this is
a modelled dependence and not a binning seam.

Whether it is a physical one is not settled here, and there is a reason to
doubt it: over the same 2 to 12 um span the on-state resistance-width product
is flat to 5% (1372, 1304, 1308 ohm.um, the top switch's own sizing run). An
off state that moves twelvefold while the on state does not move at all is a
coherent model feature and a poor thing to spend margin on. So this table
reports the numbers and the decision stays open at M7, where an extracted
switch can be measured instead of a model asked.

Cheap by the standards of this project's studies -- single devices, DC sweeps,
a few minutes -- but committed because a number in a sentence is what went
wrong here the first time, twice: once reading the solver's own floor instead
of the device, and once explaining a real exponent with a mechanism that
contributes none of it.
"""

from __future__ import annotations

import argparse
import math
import pathlib

import probe
import sky130
from devices import Sky130

BASELINE = pathlib.Path(__file__).with_name("leakage_baseline.txt")

#: Picoamperes per ampere: the currents here are tens of picoamperes at room
#: temperature, and a table in amperes is a column of exponents.
PA = 1e12

#: Gate length the switches use, micrometres.
LENGTH = 0.15

#: What the off switch holds off, volts: the common mode the top switch passes.
#: The plate side sits at ground, which is where the device has the whole of
#: this across it and conducts hardest -- the worst case and not a sample of
#: the range.
PASSING = 0.5

#: Corners to report. The specified temperature first (DD-15: this is a bench
#: part), then the hot fast corner the industrial range would ask for, which is
#: where every margin here is thinnest.
CORNERS = (("tt", 27.0), ("ff", 125.0))

#: Widths the construction comparison runs at: the top switch, and the DAC
#: branches that need 4, 10 and 103 fingers.
CONSTRUCTION_WIDTHS = (8.0, 20.0, 50.0, 512.0)

#: Widths the per-micrometre curve is walked at, straddling every band edge
#: the model files declare so a step at one would show as a step.
CURVE_WIDTHS = (0.95, 2.0, 2.9, 3.1, 4.0, 4.9, 5.1, 6.0, 6.9, 7.1, 8.0, 10.0, 20.0)

#: Solver floors the worst case is re-measured at. A current this small is
#: worth quoting only once it has been shown not to follow the shunt ngspice
#: adds across every junction to help it converge -- which is what the first
#: version of this measurement actually reported.
GMINS = (1e-12, 1e-15, 1e-18)

#: How far apart two readings may be and still count as the same number, for
#: the band-edge check. The bands are continuous, so a real seam would be an
#: order of magnitude and not this.
EDGE_TOLERANCE = 0.2


def fingers(width: float) -> int:
    """How many devices the netlister splits a width into."""
    return math.ceil(width / sky130.W_FINGER_MAX)


def construction_rows(workdir, corner: str, temp: float) -> list[dict]:
    """The same total width built three ways, at one corner."""
    rows = []
    for width in CONSTRUCTION_WIDTHS:
        row = {"width": width, "fingers": fingers(width)}
        for how in probe.CONSTRUCTIONS:
            row[how] = (
                probe.off_leakage(
                    workdir, Sky130(corner), width, LENGTH, PASSING, temp=temp, construction=how
                )
                * PA
            )
        rows.append(row)
    return rows


def curve_rows(workdir, corner: str, temp: float) -> list[dict]:
    """Leakage per micrometre against width, construction held at one finger."""
    rows = []
    for width in CURVE_WIDTHS:
        leak = (
            probe.off_leakage(
                workdir, Sky130(corner), width, LENGTH, PASSING, temp=temp, construction="single"
            )
            * PA
        )
        rows.append({"width": width, "leak": leak, "per_um": leak / width})
    return rows


def gmin_rows(workdir, corner: str, temp: float) -> list[dict]:
    """The worst case re-measured at three solver floors."""
    return [
        {
            "gmin": gmin,
            "leak": probe.off_leakage(
                workdir, Sky130(corner), 8.0, LENGTH, PASSING, temp=temp, gmin=gmin
            )
            * PA,
        }
        for gmin in GMINS
    ]


def format_table(measured: dict) -> str:
    out = [
        "# an off switch's leakage, picoamperes, and what the finger split costs it",
        "# gate and body at ground, the plate side at ground, the other at"
        f" {PASSING} V -- the worst bias",
        f"# L = {LENGTH} um, W_FINGER_MAX = {sky130.W_FINGER_MAX} um",
        "",
        "# the same total width, three constructions. netlister = what the benches",
        "# run; shared = one multi-finger device, which is what a drawn switch is;",
        "# single = one finger at the full width",
        f"# {'corner':>10} {'W um':>8} {'fing':>5} {'netlister':>12} "
        f"{'shared':>12} {'single':>12} {'net/shared':>11}",
    ]
    for corner, temp, rows in measured["construction"]:
        for row in rows:
            out.append(
                f"  {corner + '/' + format(temp, '.0f'):>10} {row['width']:8.2f} "
                f"{row['fingers']:5d} {row['netlister']:12.4f} {row['shared']:12.4f} "
                f"{row['single']:12.4f} {row['netlister'] / row['shared']:10.4f}x"
            )
    out += [
        "",
        "# leakage per micrometre against width, every point one finger, so only",
        "# the model band moves. The widths straddle every band edge declared.",
        f"# {'corner':>10} {'W um':>8} {'leak pA':>12} {'per um':>12} {'step':>9}",
    ]
    for corner, temp, rows in measured["curve"]:
        previous = None
        for row in rows:
            step = "" if previous is None else f"{row['per_um'] / previous:8.3f}x"
            out.append(
                f"  {corner + '/' + format(temp, '.0f'):>10} {row['width']:8.2f} "
                f"{row['leak']:12.4f} {row['per_um']:12.5f} {step:>9}"
            )
            previous = row["per_um"]
    out += [
        "",
        "# the worst case against the solver's own floor. A current that follows",
        "# this column is the shunt and not the device.",
        f"# {'corner':>10} {'gmin':>10} {'leak pA':>12}",
    ]
    for corner, temp, rows in measured["gmin"]:
        for row in rows:
            out.append(
                f"  {corner + '/' + format(temp, '.0f'):>10} {row['gmin']:10.0e} "
                f"{row['leak']:12.4f}"
            )
    return "\n".join(out) + "\n"


def measure(workdir) -> dict:
    return {
        "construction": [(c, t, construction_rows(workdir, c, t)) for c, t in CORNERS],
        "curve": [(c, t, curve_rows(workdir, c, t)) for c, t in CORNERS],
        "gmin": [(c, t, gmin_rows(workdir, c, t)) for c, t in CORNERS],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work", type=pathlib.Path, default=pathlib.Path("build/leakage"))
    parser.add_argument("--out", type=pathlib.Path, default=BASELINE)
    args = parser.parse_args()

    args.work.mkdir(parents=True, exist_ok=True)
    table = format_table(measure(args.work))
    args.out.write_text(table)
    print(table, end="")
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()
