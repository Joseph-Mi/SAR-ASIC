"""What the phase generator's layout added, per net and per pair.

**The total is not the quantity.** 379 fF across the block says
nothing a repack could be judged on, because most of it is the two
guard rings facing each other -- 163.6 fF between `vdd` and `vss`,
which is decoupling and is welcome. What a repack can spoil is the
other kind: capacitance on a signal, and coupling between two signals.

DD-11's whole correctness property is an ordering race, and DD-18
measures its margin in picoseconds between two gate lines. Every such
figure in this repository is schematic-level and has no wire in it at
all. This table is the wire.

So the figure of merit is stated here rather than left to a reader:

  * `worst_pair` -- the largest capacitance between two *signal* nets.
    Packing tracks closer is the one thing a repack certainly does, and
    this is what it costs.
  * `worst_net` -- the largest capacitance on a single signal net.
    Shortening wires is the one thing a repack certainly buys, and this
    is what it buys.

A repack that lowers `worst_net` and raises `worst_pair` has traded one
for the other, which is the honest description of what track packing
is, and the trade has to be read rather than assumed to be a win.

The supplies are excluded from both, and that exclusion is the reason
the table reports them anyway: a number that leaves something out has
to show what it left out, or a reader cannot tell an exclusion from an
instrument that cannot see large numbers. `vdd` against `vss` is the
control row.
"""

from __future__ import annotations

import collections
import pathlib
import re

#: Nets that are rails rather than signals. Coupling to and between
#: these is decoupling, not crosstalk.
RAILS = frozenset({"vdd", "vss", "0"})

#: Where the extraction is written by `make pex-phase-gen`.
NETLIST = pathlib.Path("build/phasegen/pex/phase_gen.pex.spice")

#: The committed table.
BASELINE = pathlib.Path("studies/phase_gen_pex_baseline.txt")

_VALUE = re.compile(r"^([0-9.eE+-]+)\s*([fFpPaA]?)")


def femtofarads(text: str) -> float:
    """A SPICE capacitance in fF, whatever unit Magic wrote it in."""
    match = _VALUE.match(text.strip())
    if match is None:
        raise ValueError(f"not a capacitance: {text!r}")
    value, unit = float(match.group(1)), match.group(2).lower()
    if unit == "p":
        return value * 1000.0
    if unit == "a":
        return value / 1000.0
    return value


def body(path: pathlib.Path = NETLIST) -> list[str]:
    """The top subcircuit's lines, without its header or its `.ends`."""
    lines, inside = [], False
    for line in path.read_text().splitlines():
        if line.startswith(".subckt phase_gen"):
            inside = True
            continue
        if line.startswith(".ends"):
            inside = False
        if inside:
            lines.append(line.rstrip())
    if not lines:
        raise SystemExit(f"{path} has no phase_gen subcircuit to read")
    return lines


def capacitances(lines) -> tuple[collections.Counter, collections.Counter]:
    """Per net, and per unordered pair of nets, in femtofarads."""
    per_net: collections.Counter = collections.Counter()
    per_pair: collections.Counter = collections.Counter()
    for line in lines:
        if not line.startswith("C"):
            continue
        field = line.split()
        one, two, value = field[1], field[2], femtofarads(field[3])
        per_net[one] += value
        per_net[two] += value
        per_pair[tuple(sorted((one, two)))] += value
    if not per_pair:
        raise SystemExit(
            "no capacitors in the extraction: `cthresh` never took effect, so "
            "this is the device-only netlist wearing the parasitic one's name"
        )
    return per_net, per_pair


def signals(counter) -> list:
    """Rows with no rail in them, largest first."""
    out = []
    for key, value in counter.items():
        names = key if isinstance(key, tuple) else (key,)
        if any(name in RAILS for name in names):
            continue
        out.append((key, value))
    return sorted(out, key=lambda row: -row[1])


def table(path: pathlib.Path = NETLIST) -> str:
    lines = body(path)
    per_net, per_pair = capacitances(lines)
    nets, pairs = signals(per_net), signals(per_pair)
    total = sum(per_pair.values())
    rails = per_pair[tuple(sorted(("vdd", "vss")))]

    text = [
        "phase generator -- extracted capacitance, by net and by pair",
        "",
        f"capacitors            {sum(1 for line in lines if line.startswith('C')):>12}",
        f"total              {total:>12.3f} fF",
        f"worst_net          {nets[0][1]:>12.3f} fF   {nets[0][0]}",
        f"worst_pair         {pairs[0][1]:>12.3f} fF   {pairs[0][0][0]} <-> {pairs[0][0][1]}",
        "",
        "control -- the rails, excluded from both figures above. A table",
        "that leaves something out has to show what it left out, or an",
        "exclusion cannot be told from an instrument blind to large numbers.",
        f"vdd <-> vss        {rails:>12.3f} fF",
        "",
        "the ten largest signal nets (fF)",
    ]
    text += [f"  {name:<22}{value:>10.3f}" for name, value in nets[:10]]
    text += ["", "the ten largest signal pairs (fF)"]
    text += [f"  {one:<16}{two:<16}{value:>10.3f}" for (one, two), value in pairs[:10]]
    return "\n".join(text) + "\n"


if __name__ == "__main__":
    BASELINE.write_text(table())
    print(f"  wrote {BASELINE}")
    print("\n".join(table().splitlines()[:7]))
