"""What a layout added, per net and per pair, for any block that extracts.

**The total is not the quantity.** A few hundred femtofarads across a
block says nothing a layout change could be judged on, because most of
it is usually the guard rings facing each other -- which is decoupling
and is welcome. What a layout change can spoil is the other kind:
capacitance on a signal, and coupling between two signals.

So the figures of merit are stated here rather than left to a reader:

  * `worst_pair` -- the largest capacitance between two *signal* nets.
    Packing tracks closer is the one thing a repack certainly does, and
    this is what it costs.
  * `worst_net` -- the largest capacitance on a single signal net.
    Shortening wires is the one thing a repack certainly buys, and this
    is what it buys.

A change that lowers `worst_net` and raises `worst_pair` has traded one
for the other, which is the honest description of what track packing
is, and the trade has to be read rather than assumed to be a win. The
phase generator's repack did exactly that and the committed table is
what showed it.

**The two treat a rail differently, and the difference is the
physics.** `worst_pair` drops any pair touching a rail: coupling to a
guard ring is decoupling, and it would swamp the figure. `worst_net`
drops the rails as *nets* -- `vss`'s own total is meaningless -- but
keeps what a signal couples to them, because that capacitance is
load. It is what slows an edge, and it is the number each generator
line is hung with in `tests/test_phase_gen_wire.py`. On the phase
generator the distinction is 36.262 fF against 32.016.

That exclusion is the reason the table reports the rails anyway: a
number that leaves something out has to show what it left out, or a
reader cannot tell an exclusion from an instrument that cannot see
large numbers. The control row is the **largest excluded pair**,
computed rather than named -- naming it `vdd <-> vss` would be a guess
about which pair is largest, and the control only works if it is the
large one.

**Why every block and not just the one.** All five blocks have a
`pex-*` target and until now exactly one committed its numbers; the
other four ran, printed and evaporated. This repository's own rule is
that the expensive measurements are committed artifacts, because a
device-model change, a netlister fix or a sizing change can move a
layout's parasitics with nothing to notice it. Four extractions that
are not artifacts cannot notice anything -- including the array's,
which is the extraction that found codes 510 and 511 missing.
"""

from __future__ import annotations

import collections
import dataclasses
import pathlib
import re

#: Nets that are rails rather than signals. Coupling to and between
#: these is decoupling, not crosstalk.
RAILS = frozenset({"vdd", "vss", "0", "VPWR", "VGND", "vdda", "vssa"})


#: The repository root, found the way `tests/test_layers.py` finds it.
#: Every path below hangs off this rather than off the current
#: directory, because the first version used bare relative paths and
#: that made the whole registry a function of where pytest was
#: started: from `tests/` the committed tables were invisible, which
#: emptied the parametrised suites, and reading the Makefile raised a
#: `FileNotFoundError` at import -- a collection error, which takes
#: the entire run with it rather than failing one test. This file's
#: own notes name that failure as one the repository has had before.
ROOT = next(p for p in pathlib.Path(__file__).resolve().parents if (p / "pyproject.toml").exists())


@dataclasses.dataclass(frozen=True)
class Block:
    """A block that extracts, and where its extraction and table live."""

    name: str
    title: str
    out: str
    target: str
    #: The subcircuit the extraction actually lands in, when it is not
    #: the block's own name. `scripts/array-pex.sh` flattens the array
    #: first, so its netlist holds `cap_array_flat` and nothing else.
    #: This was invisible while `.subckt` was matched as a *prefix*:
    #: that bug was load-bearing for exactly one block, so fixing it
    #: refused the array outright. Stated per block now rather than
    #: guessed from the name.
    subckt: str | None = None
    #: Where this block's tree is rooted. The default is the
    #: repository; a test points it at a temporary directory so that
    #: exercising `main()` cannot write over the committed tables.
    root: pathlib.Path | None = None

    @property
    def cell(self) -> str:
        """The subcircuit to read: the override, or the block's name."""
        return self.subckt or self.name

    @property
    def base(self) -> pathlib.Path:
        return ROOT if self.root is None else pathlib.Path(self.root)

    def _at(self, path) -> pathlib.Path:
        """Resolve against this block's base, leaving absolutes alone."""
        here = pathlib.Path(path)
        return here if here.is_absolute() else self.base / here

    @property
    def netlist(self) -> pathlib.Path:
        return self._at(self.out) / f"{self.name}.pex.spice"

    @property
    def baseline(self) -> pathlib.Path:
        return self.base / "studies" / f"{self.name}_pex_baseline.txt"

    @property
    def gds(self) -> pathlib.Path:
        """The layout the extraction should have come from.

        Every `pex-*` target passes or defaults to this path, so it is
        derived here rather than stored, like the other two.
        """
        return self.base / "build/layout" / f"{self.name}.gds"


#: Every block with a `pex-*` target, and the subcircuit each extracts
#: under -- which is the `BLOCK` the Makefile passes to the script, so
#: a block added there has to be added here or it stays uncommitted.
BLOCKS = {
    block.name: block
    for block in (
        Block(
            "cap_array",
            "capacitor array",
            "build/array/pex",
            "pex-array",
            subckt="cap_array_flat",
        ),
        Block("strongarm", "comparator", "build/cmp/pex", "pex-comparator"),
        Block("top_switch", "top switch", "build/topsw/pex", "pex-top-switch"),
        Block("input_switches", "input switches", "build/insw/pex", "pex-input-switch"),
        Block("phase_gen", "phase generator", "build/phasegen/pex", "pex-phase-gen"),
        # dac_switches is deliberately absent until the block routes. The
        # Makefile carries `pex-dac-switch` so the command exists, but a row
        # here asserts a committed baseline, and the block has no LVS yet --
        # so registering it early breaks `test_every_block_with_a_pex_target_
        # commits_a_table`, which is the gate that notices a block nobody
        # extracted. Add the row with the table, in one commit.
    )
}

_VALUE = re.compile(r"^([0-9.eE+-]+)\s*([a-zA-Z]*)$")

#: What a suffix multiplies the value by, in femtofarads. A bare
#: number is already fF, which is what Magic writes.
_SCALE = {"": 1.0, "f": 1.0, "p": 1000.0, "a": 0.001}


def femtofarads(text: str) -> float:
    """A SPICE capacitance in fF, whatever unit Magic wrote it in.

    **An unrecognised suffix is refused rather than ignored.** The
    first version matched `[fFpPaA]?`, so a unit outside that set
    simply did not match the group and the value was returned as
    femtofarads: `10n` read as 10 fF, wrong by a factor of a million,
    and the table would have committed it without a murmur. Magic
    writes f, p and a today, which is the only reason that never
    fired -- a parser that is correct because of what its input
    happens to contain is the shape of defect this repository keeps
    finding.
    """
    match = _VALUE.match(text.strip())
    if match is None:
        raise ValueError(f"not a capacitance: {text!r}")
    unit = match.group(2).lower()
    if unit not in _SCALE:
        raise ValueError(
            f"unknown capacitance unit {match.group(2)!r} in {text!r}: this "
            f"reader knows {sorted(k for k in _SCALE if k)}, and guessing "
            "would be wrong by orders of magnitude"
        )
    return float(match.group(1)) * _SCALE[unit]


def body(path: pathlib.Path, subckt: str) -> list[str]:
    """The named subcircuit's lines, without its header or its `.ends`."""
    lines, inside = [], False
    for line in path.read_text().splitlines():
        field = line.split()
        # `startswith` here matched a prefix, so `.subckt phase_gen_helper`
        # opened the phase generator's own body and that cell's capacitors
        # were summed into its table. The name is compared as a token now.
        if field[:1] == [".subckt"] and field[1:2] == [subckt]:
            inside = True
            continue
        if line.startswith(".ends"):
            inside = False
        if inside:
            lines.append(line.rstrip())
    if not lines:
        raise SystemExit(f"{path} has no {subckt} subcircuit to read")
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


def control(per_pair) -> tuple[tuple[str, str], float] | None:
    """The largest pair the figures exclude, whichever one that is.

    Computed and not named. `vdd <-> vss` is the largest in the phase
    generator and writing that in would have been a guess about every
    other block -- and a control that is not the large number proves
    nothing, because the whole point is to show the instrument can see
    large couplings.
    """
    excluded = [(key, value) for key, value in per_pair.items() if any(n in RAILS for n in key)]
    if not excluded:
        return None
    return max(excluded, key=lambda row: row[1])


def fresh(netlist: pathlib.Path, gds: pathlib.Path, target: str) -> None:
    """Refuse an extraction older than the layout it claims to describe.

    Written because this tool committed a stale table on its first run.
    A worktree held an extraction copied in before a repack; `make
    pex-tables` read it, wrote a confident table, and replaced the
    correct committed numbers with the previous layout's -- which is
    exactly the defect this repository keeps finding, a measurement
    that cannot report failure. Nothing about the output looked wrong,
    because a stale extraction parses perfectly.
    """
    if not gds.exists():
        return
    if netlist.stat().st_mtime < gds.stat().st_mtime:
        raise SystemExit(
            f"{netlist} is older than {gds}: this extraction describes a "
            f"previous layout, so the table would be committed against "
            f"geometry that no longer exists. Re-run `make {target}`."
        )


def table(block: Block) -> str:
    fresh(block.netlist, block.gds, block.target)
    lines = body(block.netlist, block.cell)
    per_net, per_pair = capacitances(lines)
    nets, pairs = signals(per_net), signals(per_pair)
    if not nets or not pairs:
        # Reached by a block whose every capacitor touches a rail.
        # Both figures of merit are then undefined, and the honest
        # answer is to say so: indexing an empty list here would
        # crash with an IndexError that names neither the block nor
        # the reason.
        raise SystemExit(
            f"{block.name} has no signal-to-signal capacitance at all, so "
            "neither worst_net nor worst_pair exists. Either the extraction "
            "kept only the rails, or every net in it is named as one: "
            f"{sorted(RAILS)}"
        )
    total = sum(per_pair.values())
    excluded = control(per_pair)

    text = [
        f"{block.title} -- extracted capacitance, by net and by pair",
        "",
        f"capacitors            {sum(1 for line in lines if line.startswith('C')):>12}",
        f"total              {total:>12.3f} fF",
        f"worst_net          {nets[0][1]:>12.3f} fF   {nets[0][0]}",
        f"worst_pair         {pairs[0][1]:>12.3f} fF   {pairs[0][0][0]} <-> {pairs[0][0][1]}",
        "",
        "control -- the rails, excluded from both figures above. A table",
        "that leaves something out has to show what it left out, or an",
        "exclusion cannot be told from an instrument blind to large numbers.",
    ]
    if excluded is None:
        text.append("none -- this block has no rail in any capacitor")
    else:
        (one, two), value = excluded
        # 19 is the label column every other row in the table uses.
        text.append(f"{f'{one} <-> {two}':<19}{value:>12.3f} fF")
    text += ["", "the ten largest signal nets (fF)"]
    text += [f"  {name:<22}{value:>10.3f}" for name, value in nets[:10]]
    text += ["", "the ten largest signal pairs (fF)"]
    text += [f"  {one:<16}{two:<16}{value:>10.3f}" for (one, two), value in pairs[:10]]
    return "\n".join(text) + "\n"


def main(argv: list[str] | None = None) -> int:
    import sys

    names = list(argv if argv is not None else sys.argv[1:]) or sorted(BLOCKS)
    refusals: list[str] = []
    for name in names:
        if name not in BLOCKS:
            raise SystemExit(f"{name} is not a block with a pex target: {sorted(BLOCKS)}")
        block = BLOCKS[name]
        if not block.netlist.exists():
            print(f"  {block.name}: no extraction at {block.netlist} -- run `make {block.target}`")
            continue
        try:
            written = table(block)
        except SystemExit as refused:
            # Reported and carried past, not raised here: one stale or
            # broken extraction should not stop the other four from
            # being written, and a run that stops early looks like a
            # run that finished.
            refusals.append(f"  {block.name}: {refused}")
            continue
        block.baseline.write_text(written)
        print(f"  wrote {block.baseline}")
        print("\n".join(f"  {line}" for line in written.splitlines()[3:6]))
    for line in refusals:
        print(line)
    return 1 if refusals else 0


if __name__ == "__main__":
    raise SystemExit(main())
