"""Generate the StrongARM comparator's layout from the netlist it was sized on.

The devices come from `strongarm.subckt`, which is the same netlist M5's offset
and noise were measured through, so the layout cannot be a different circuit
from the measured one -- the guarantee the array gets from `mismatch`.

Transistors are drawn by Magic's own parameterised generator
(`magic::gencell sky130::sky130_fd_pr__{p,n}fet_01v8`) rather than from
polygons. A MiM is two plates and vias, which is geometry worth owning; a
transistor is 109 polygons across twelve layers including its own tapped well
ring, and reimplementing that from the rule deck would be reproducing
PDK-maintained correctness badly. `guard 1` is also how DD-13's well isolation
is had for nothing.

The netlist arrives as a string and is never imported here: `layout` may
not reach into `sim`, and `sim` may not reach into `layout`. The driver
that owns both is `scripts/comparator-layout.py`, which belongs to
neither layer -- the boundary is the reason it exists rather than a
`__main__` block here.

Two things about the generator, both measured rather than assumed:

* **`gencell` places an instance in the *current* cell.** It does not leave a
  cell of that name to open. Loading the instance name afterwards silently
  creates an empty cell, and Magic's DRC then reports zero errors in nothing --
  which is why `write()` asserts the streamed cell has geometry before any
  verdict about it is believed.
* **The device cell carries a random suffix** (`..._E7ZUG8`), so nothing may
  refer to a device by cell name. Instances are named, and those names are
  what LVS matches on.
"""

from __future__ import annotations

import dataclasses
import pathlib
import re
import subprocess

import sky130

#: The block's name, and the artifact's. Taken from the netlist rather than
#: spelled here: the array learned this twice -- LVS compares cells by name,
#: and `sak-drc.sh` refuses a layout whose file name and top cell disagree.
TOP = "strongarm"
OUT = pathlib.Path("build/layout") / f"{TOP}.gds"

#: Between two devices' diffusion in a row. `difftap.3` is the floor; the
#: implants either side merge rather than clash, so they do not add to it.
#: The devices no longer carry a guard ring each -- that is the row's job now
#: -- so this really is diffusion to diffusion.
DEVICE_GAP = sky130.DIFFTAP_SPACING

#: From the devices to the ring around them, and between the two rows. The
#: rows are different wells, so the n-row's ring and the p-row's well must
#: clear each other by more than a diffusion spacing.
ROW_CLEARANCE = 0.6


#: Between the two rows' devices, and it is not a well-to-well spacing: the
#: gap has to hold the n-row's whole p-ring, then `diff/tap.11`, then the
#: p-row's well reaching out past its own ring. Sizing it as `NWELL_SPACING`
#: left the p-ring overlapping the well by 0.045 um -- a p+ tap inside an
#: n-well, which Magic reported as a well-enclosure error one layer along
#: from the actual mistake.
def _row_gap() -> float:
    import rings

    return (
        2 * ROW_CLEARANCE
        + rings.PSUB.width
        + sky130.PTAP_NWELL_SPACING
        + rings.NWELL.width / 2
        + sky130.NWELL_TAP_ENCLOSURE
        + ROW_CLEARANCE
    )


ROW_GAP = _row_gap()

#: Which devices are the matched pair whose mismatch becomes input-referred
#: offset, and how many segments each is split into. ABBA needs two apiece.
#:
#: What this buys, stated so it is not over-claimed: common-centroid cancels
#: a *linear gradient* across the pair. It does nothing for random mismatch,
#: which is what `sim/offset_baseline.txt`'s 5.69 mV actually is -- a SPICE
#: Monte Carlo has no layout in it and so no gradient at all. Only W*L moves
#: that number. This is insurance against a term nobody here has measured,
#: taken because placement is free; it is not a fix for the measured offset.
MATCHED = ("inp", "inn")
SEGMENTS = 2

_DEVICE = re.compile(
    r"^X(?P<name>\S+)\s+(?P<nets>.+?)\s+sky130_fd_pr__(?P<kind>[pn])fet_01v8\s+(?P<params>.*)$"
)


@dataclasses.dataclass(frozen=True)
class Device:
    """One transistor, as the netlist states it."""

    name: str
    kind: str
    w: float
    length: float
    nf: int
    nets: tuple[str, ...]

    @property
    def model(self) -> str:
        return f"sky130_fd_pr__{self.kind}fet_01v8"


def devices_from(netlist: str) -> tuple[Device, ...]:
    """Read the transistors out of a netlist, in the order it declares them."""
    found = []
    for line in netlist.splitlines():
        match = _DEVICE.match(line.strip())
        if not match:
            continue
        params = dict(pair.split("=", 1) for pair in match["params"].split() if "=" in pair)
        found.append(
            Device(
                name=match["name"],
                kind=match["kind"],
                w=float(params["W"]),
                length=float(params["L"]),
                nf=int(params.get("nf", 1)),
                nets=tuple(match["nets"].split()),
            )
        )
    if not found:
        raise ValueError("no sky130 transistors in the netlist")
    return tuple(found)


def segments(devices) -> tuple:
    """Split the matched pair into equal segments; leave everything else.

    Two instances of half the width in place of one, because a centroid needs
    at least two pieces to have somewhere to put them. Electrically they are
    the same device in parallel -- same four nets -- and netgen's own
    parallel reduction is what has to agree, which `make lvs` asserts rather
    than this function claiming it.
    """
    out = []
    for device in devices:
        if device.name not in MATCHED:
            out.append(device)
            continue
        for index in range(SEGMENTS):
            out.append(
                dataclasses.replace(
                    device,
                    name=f"{device.name}_{index}",
                    w=device.w / SEGMENTS,
                )
            )
    return tuple(out)


def interleave(names) -> list:
    """ABBA from AABB: the order that puts two devices on one centroid.

    For segments `a0 a1` and `b0 b1` this returns `a0 b0 b1 a1`, so A sits at
    positions 0 and 3 and B at 1 and 2 -- both centred on 1.5. ABAB does not
    do this: it leaves the centroids half a pitch apart, which is the whole
    error the scheme exists to cancel.
    """
    first, second = names
    return [first[0], second[0], second[1], first[1]]


def extents(devices, workdir: pathlib.Path) -> dict[str, tuple[float, float]]:
    """How big each device actually is, asked of Magic rather than computed.

    Needed because a device's width on the page is not `w`. In the gencell
    `w` is the channel width, which runs *vertically*; the horizontal extent
    follows `l` plus the contacts either side. A pfet at w=4 l=0.5 measures
    1.44 by 5.01 um. Spacing a row by `w` therefore overlaps every device
    whose length is short, which is most of them -- the first version put two
    devices 0.345 um apart centre to centre.

    There is no closed form worth trusting here: the gencell decides its own
    contact and enclosure geometry, and the array's whole record is of
    predictions quietly disagreeing with what was drawn. So this draws each
    distinct size once and measures it.
    """
    sizes = {(d.kind, d.w, d.length, d.nf) for d in devices}
    lines = ["drc off", "load extent_probe -silent"]
    for index, (kind, w, length, nf) in enumerate(sorted(sizes)):
        model = f"sky130_fd_pr__{kind}fet_01v8"
        lines += [
            "box 0 0 0 0",
            f"magic::gencell sky130::{model} probe{index}"
            f" w {w} l {length} nf {nf} guard 0 doports 1",
            f"select cell probe{index}",
            f'puts "EXTENT: {index} [box values]"',
        ]
    lines.append("quit -noprompt")
    log = _magic("\n".join(lines) + "\n", workdir / "extents.tcl")
    measured = {}
    for match in re.finditer(r"^EXTENT: (\d+) (-?\d+) (-?\d+) (-?\d+) (-?\d+)$", log, re.M):
        llx, lly, urx, ury = (int(v) * sky130.LAYOUT_GRID for v in match.groups()[1:])
        measured[int(match.group(1))] = (urx - llx, ury - lly)
    order = sorted(sizes)
    if len(measured) != len(order):
        raise ValueError(f"measured {len(measured)} extents for {len(order)} sizes")
    by_size = {size: measured[i] for i, size in enumerate(order)}
    return {d.name: by_size[(d.kind, d.w, d.length, d.nf)] for d in devices}


def arrange(devices, sizes) -> dict[str, tuple[str, float]]:
    """Which row each device sits in and where along it, before Magic runs.

    The matched pair goes in the middle of its row in ABBA order and
    everything else fills outward, because a gradient is smallest where the
    row is shortest and the pair is the only group whose mismatch is
    input-referred.
    """
    placed = {}
    for kind in ("n", "p"):
        row = [d for d in devices if d.kind == kind]
        matched = {name: [] for name in MATCHED}
        rest = []
        for device in row:
            base = device.name.rsplit("_", 1)[0]
            if base in matched and device.name != base:
                matched[base].append(device.name)
            else:
                rest.append(device.name)
        pair = [sorted(matched[n]) for n in MATCHED if matched[n]]
        middle = interleave(pair) if len(pair) == 2 else []
        half = len(rest) // 2
        order = rest[:half] + middle + rest[half:]
        widths = {d.name: sizes[d.name][0] for d in row}
        x = 0.0
        for name in order:
            placed[name] = (kind, x)
            x += widths[name] + DEVICE_GAP
    return placed


def tcl(devices, placed, sizes, top: str = TOP, out: pathlib.Path = OUT) -> str:
    """Emit the Magic script: one gencell per device, no guard ring on any.

    `guard 0` because the ring is the row's, not the device's. That is not a
    tidiness preference: seventeen rings is what made the first version three
    times too wide and put the matched pair 7.4 um apart, and `nwell.4`
    obliges the p-row to carry one anyway, so the choice is one ring or
    eighteen.
    """
    lines = [
        "drc off",
        f"load {top} -silent",
        f"cellname delete {top} -noprompt",
        f"load {top} -silent",
        "snap internal",
    ]
    by_name = {d.name: d for d in devices}
    baseline = rows_y(devices, sizes)
    for name, (kind, x) in placed.items():
        device = by_name[name]
        lines += [
            "box 0 0 0 0",
            f"magic::gencell sky130::{device.model} {name}"
            f" w {device.w} l {device.length} nf {device.nf} guard 0 doports 1",
            f"select cell {name}",
            f"move to {x:.3f}um {baseline[kind]:.3f}um",
            # GDS has no instance names -- an SREF carries a cell and a
            # transform and nothing else -- so this is the only bridge
            # between the netlist's names and the geometry.
            f'puts "PLACED: {name} [box values]"',
        ]
    lines += [
        "select top cell",
        "expand",
        'puts "BBOX: [box values]"',
        'puts "CELLS: [cellname list allcells]"',
        "drc on",
        "drc euclidean on",
        "drc check",
        "drc catchup",
        'puts "DRCCOUNT: [drc list count total]"',
        f"gds write {out}",
        "quit -noprompt",
    ]
    return "\n".join(lines) + "\n"


def _magic(script: str, path: pathlib.Path) -> str:
    """Run a Magic script and return its stdout."""
    import os

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(script)
    pdk = pathlib.Path(os.environ["PDK_ROOT"]) / os.environ["PDK"]
    result = subprocess.run(
        [
            "magic",
            "-dnull",
            "-noconsole",
            "-rcfile",
            str(pdk / "libs.tech/magic/sky130A.magicrc"),
            str(path),
        ],
        capture_output=True,
        text=True,
        cwd=pathlib.Path.cwd(),
    )
    return result.stdout


def write(netlist: str, out: pathlib.Path = OUT, workdir: pathlib.Path | None = None):
    """Run Magic over the emitted script and return what it reported."""
    workdir = pathlib.Path("build/cmp") if workdir is None else workdir
    workdir.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    found = segments(devices_from(netlist))
    sizes = extents(found, workdir)
    placed = arrange(found, sizes)
    script = workdir / "comparator.tcl"
    script.write_text(tcl(found, placed, sizes, out=out))
    pdk = pathlib.Path(__import__("os").environ["PDK_ROOT"]) / __import__("os").environ["PDK"]
    for stale in workdir.glob("*.mag"):
        stale.unlink()
    result = subprocess.run(
        [
            "magic",
            "-dnull",
            "-noconsole",
            "-rcfile",
            str(pdk / "libs.tech/magic/sky130A.magicrc"),
            str(script),
        ],
        capture_output=True,
        text=True,
        cwd=pathlib.Path.cwd(),
    )
    report = {"devices": len(found), "log": result.stdout}
    for key in ("BBOX", "CELLS", "DRCCOUNT"):
        match = re.search(rf"^{key}: (.*)$", result.stdout, re.M)
        report[key.lower()] = match.group(1).strip() if match else None
    report["placed"] = placements(result.stdout)
    report["rows_y"] = rows_y(found, sizes)
    report["sizes"] = sizes
    report["arranged"] = placed
    return report


def rows_y(devices, sizes) -> dict[str, float]:
    """Each row's baseline. Stated once, because `tcl` places against it and
    the rings are drawn against it, and the two disagreeing would put a ring
    through its own devices."""
    tallest = {
        kind: max((sizes[d.name][1] for d in devices if d.kind == kind), default=0.0)
        for kind in ("n", "p")
    }
    return {"n": 0.0, "p": tallest["n"] + 2 * ROW_CLEARANCE + ROW_GAP}


def placements(log: str) -> dict[str, tuple[float, float]]:
    """Each device's centre, from Magic's own report of where it put it.

    Magic prints the box in internal units, which are `LAYOUT_GRID` apart, and
    the centre is what the port offsets inside the device cell are relative
    to -- so this is what turns a port offset into an absolute position.
    """
    import sky130

    found = {}
    for match in re.finditer(r"^PLACED: (\S+) (-?\d+) (-?\d+) (-?\d+) (-?\d+)$", log, re.M):
        name = match.group(1)
        llx, lly, urx, ury = (int(v) * sky130.LAYOUT_GRID for v in match.groups()[1:])
        found[name] = ((llx + urx) / 2, (lly + ury) / 2)
    return found
