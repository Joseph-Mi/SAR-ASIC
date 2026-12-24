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
import itertools
import pathlib
import re
import subprocess

import sky130

#: The block's name, and the artifact's. Taken from the netlist rather than
#: spelled here: the array learned this twice -- LVS compares cells by name,
#: and `sak-drc.sh` refuses a layout whose file name and top cell disagree.
TOP = "strongarm"
OUT = pathlib.Path("build/layout") / f"{TOP}.gds"

#: Where pass 1 leaves the generated device cells for pass 2 to place.
CELLS = pathlib.Path("build/cmp/cells")

#: What one unit of the `box` command means, which is not fixed: it is set
#: by the snap mode, and the two differ by exactly two. Measured, by placing
#: a cell at `box 200` under each -- `snap internal` puts it at 1.0 um and
#: `snap lambda` at 2.0, and Magic's banner says two internal units make one
#: lambda. `cif scale output` reports the internal figure and `box values`
#: prints in it, but neither tells you what the *input* will be read as.
#:
#: Getting this wrong is quiet: every device lands at half its intended
#: offset, the row still looks like a row, and what it produces is a quarter
#: of a micrometre of overlap on every neighbour. `box position <x>um` is
#: not valid syntax, so there is no way to state the unit at the call.
MAGIC_INTERNAL_UM = 0.005
MAGIC_LAMBDA_UM = 2 * MAGIC_INTERNAL_UM

#: The snap mode the generator sets, and therefore the unit it must convert
#: with. Named together so the pair cannot drift apart.
SNAP_MODE = "internal"
BOX_UNIT_UM = MAGIC_INTERNAL_UM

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
def _row_gap_electrical() -> float:
    import rings

    return (
        2 * ROW_CLEARANCE
        + rings.PSUB.width
        + sky130.PTAP_NWELL_SPACING
        + rings.NWELL.width / 2
        + sky130.NWELL_TAP_ENCLOSURE
        + ROW_CLEARANCE
    )


def crossing_nets(devices, nets) -> list:
    """Nets with a terminal in both rows, which is what the channel holds."""
    rows = {}
    for device in devices:
        for port, net in nets[device.name].items():
            if port == "B" or net in ("vdd", "vss"):
                continue
            rows.setdefault(net, set()).add(device.kind)
    return sorted(net for net, kind in rows.items() if kind == {"n", "p"})


def row_gap(devices=None, nets=None, trunk_pitch: float = 0.0) -> float:
    """How far apart the two rows sit.

    Two terms, and the larger wins. The **electrical** one is what the
    process demands: the n-row's ring, `diff/tap.11`, and the p-row's well
    reaching past its own ring.

    The **routing** one is what makes a whole class of short impossible.
    Every net with a terminal in both rows gets its trunk *between* them,
    so an n-row stub travels up to it and a p-row stub travels down to it:
    the two spans meet at the trunk line and nowhere else, and two stubs
    from opposite rows can never share a height. That is a guarantee by
    construction rather than a conflict check that happens to pass -- the
    same reason DD-11 reads the line a switch's gate hangs on instead of
    timing it. It costs the channel one trunk pitch per crossing net, and
    per crossing net only: a net confined to one row is given its trunk
    *outside* that row by `trunk_plan`, on purpose, so that its stubs
    travel away from the channel and cannot share a height with a crossing
    stub. Sizing this for every signal net instead was a misreading of a
    mutation that reported bridging a trunk at y -0.39, below a channel
    beginning at 3.08: that trunk is where it is meant to be, and widening
    the channel to swallow it cost 2.68 um of height for nothing.
    """
    electrical = _row_gap_electrical()
    if not devices or not nets or trunk_pitch <= 0.0:
        return electrical
    crossing = crossing_nets(devices, nets)
    return max(electrical, len(crossing) * trunk_pitch + trunk_pitch)


ROW_GAP = _row_gap_electrical()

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
    """One transistor, as the netlist states it.

    `m` is here because leaving it out is the same defect that once made a
    512-unit reference switch netlist as one unit (M3 Step 6). The PDK's
    wrappers take `mult` only to scale their mismatch term; SPICE's own `m`
    makes the copies, so a device too wide for the models comes back as
    `W=4 ... mult=2 m=2` and *is* 8 um. A reader that takes `W` alone draws
    half of it, and draws it DRC-clean and LVS-clean against a netlist it
    has silently halved on both sides.

    It cost nothing in the comparator, where every device is `m=1`, which is
    exactly why it survived there to be found here: the top switch is the
    first device in this project whose width the netlister had to split.
    """

    name: str
    kind: str
    w: float
    length: float
    nf: int
    nets: tuple[str, ...]
    m: int = 1
    #: How many fingers to draw, when the layout has decided. `None` means
    #: take the netlist's own structure. This is a *policy* field and not a
    #: reading of the netlist: how a device is split for the model's width
    #: bins and how it is best drawn are different questions, and the
    #: netlister answers only the first. The top switch is the case -- it
    #: netlists as two 4 um copies because `W_FINGER_MAX` is 5.0, and the
    #: model's L=0.15 cards actually bin width at 0.42/1/3/5/7/1010 um, so
    #: one 8 um device is legal to simulate and measures 173 ohm against the
    #: split 181 at tt. Drawing it whole also leaves bare D/G/S ports, where
    #: any fingered cell needs its alternating diffusions strapped.
    fingers: int | None = None

    @property
    def model(self) -> str:
        return f"sky130_fd_pr__{self.kind}fet_01v8"

    @property
    def total_width(self) -> float:
        """Every micrometre of channel this element carries.

        `W` is the *total* width and `nf` subdivides it -- measured, not
        assumed: at a fixed W=12 the drain current moves 0.8% between nf=1
        and nf=3 (1.47339 to 1.46102 mA), where a per-finger reading would
        predict three times. `m` is the one that multiplies, so this is
        `w * m` and `nf` does not appear.

        Worth stating because the drawing convention is the opposite one.
        """
        return self.w * self.m

    @property
    def drawn_fingers(self) -> int:
        """Fingers to draw: the netlist's copies folded into its fingers.

        Magic's gencell is the other convention -- there `w` is per finger
        and a cell of `w` by `nf` is `w * nf` of channel, measured by
        generating w=4/nf=2 and w=2/nf=4 and finding both 8 um wide. So the
        netlist's `m` copies become fingers of one device rather than `m`
        placed cells, which is what stopped a real halving: before the fold,
        the top switch came out 0.980 x 4.920 um, one 4 um finger and half
        the channel (`tests/test_device_parsing.py`).

        **Two separate savings, and this docstring used to run them
        together.** Folding saves *footprint* -- 7.38 um2 against 8.74 for
        the same 8 um -- and it separately shares a *diffusion*, 3.80 um2 of
        junction against 4.64. The first pair are bounding boxes out of
        `extents()`, which is what the commit that introduced them computed
        (0.980 x 8.920 and 1.500 x 4.920); they were quoted here as though
        they were junction areas, and the "8.74" device is one *unfolded*
        8 um finger, which has no neighbouring finger to share anything
        with. So the number was attached to a mechanism the device it
        compares against does not have. The numbers are right, the fold is
        right, and the sentence joining them was not.

        The drawn device is therefore deliberately not a copy of the
        netlist's geometry. It is the same channel with the junctions a real
        one has, and netgen's parallel reduction holds the two together.

        **This is a default, and the one device in the tree with `m > 1`
        overrides it.** The top switch is drawn `nf=1` -- see the `fingers`
        field above and `docs/switch-layout.md` -- because on-resistance,
        the model's own width bins and the strapping a fingered cell needs
        all say so. A reader taking this property as the policy would draw
        that block the way three measurements say not to.
        """
        return self.m * self.nf if self.fingers is None else self.fingers

    @property
    def finger_width(self) -> float:
        """What Magic must be given as `w`, which is not what SPICE calls W.

        The two conventions are opposite and spelled with the same letter,
        so the conversion lives here rather than at each call site. Handing
        Magic the netlist's `W` directly draws `nf` times too much channel,
        and draws it DRC-clean.
        """
        return self.total_width / self.drawn_fingers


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
                m=int(params.get("m", 1)),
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


#: Serial number for the throwaway flattened cells `extents` measures, so
#: that two calls in one process do not collide in gdspy's global registry.
_FLAT = itertools.count()


#: Extra gencell parameters a block may ask for, appended to both call
#: sites so the measured cell and the placed cell cannot differ.
#:
#: `conn_gates 1` is the one in use. The PDK's generator defaults it to 0
#: and then draws `nf` fingers whose gates are **not** joined -- extraction
#: reports one gate node per finger, 2048 of them over this block -- and
#: with it on it paints `li` and `m1` from each gate contact out to its
#: neighbours (`sky130A.tcl`, the `conn_gates == 1` branches). The
#: comparator does not pass it, so its geometry is untouched.
GENCELL_OPTIONS = ""


def extents(devices, workdir: pathlib.Path, options: str = GENCELL_OPTIONS) -> dict:
    """How big each device actually is, measured off its own geometry.

    Needed twice over. A device's width on the page is not `w` -- in the
    gencell `w` is the channel width, which runs vertically, so a pfet at
    w=4 l=0.5 is 1.44 wide and 5.01 tall. And Magic's `box` is not the
    device either: it reported 0.73 um for a device whose geometry is 0.98,
    because the well and implant overhang the box. Pitching a row on the box
    overlapped every neighbour by a quarter of a micrometre.

    So each distinct size is generated once, streamed out, and measured
    flattened -- the same question DRC will ask of it.
    """
    sizes = sorted({(d.kind, d.finger_width, d.length, d.drawn_fingers) for d in devices})
    probe = workdir / "probe.gds"
    lines = ["drc off"]
    for index, (kind, w, length, nf) in enumerate(sizes):
        lines += [
            f"load seed{index} -silent",
            "box 0 0 0 0",
            f"magic::gencell sky130::sky130_fd_pr__{kind}fet_01v8 seed{index}"
            f" w {w} l {length} nf {nf} guard 0 doports 1 {options}".rstrip(),
            f'puts "CELLNAME: {index} [cellname list children seed{index}]"',
        ]
    lines += [f"load {probe.stem} -silent"]
    for index in range(len(sizes)):
        lines += [f"box {index * 2000} 0 {index * 2000} 0", f"getcell seed{index}"]
    lines += ["select top cell", f"gds write {probe}", "quit -noprompt"]
    log = _magic("\n".join(lines) + "\n", workdir / "extents.tcl")

    named = {
        int(m.group(1)): m.group(2).strip()
        for m in re.finditer(r"^CELLNAME: (\d+) (\S+)$", log, re.M)
    }
    if len(named) != len(sizes):
        raise ValueError(f"named {len(named)} cells for {len(sizes)} sizes")

    import gdspy

    library = gdspy.GdsLibrary(infile=str(probe))
    by_size = {}
    for index, key in enumerate(sizes):
        cell = library.cells[named[index]]
        # Unique per call, not per index: gdspy keeps a process-global cell
        # registry, so a second `extents` in one process collided on
        # `flat0` -- which two tests, or two blocks generated by one script,
        # reach immediately.
        flat = cell.copy(f"flat{next(_FLAT)}", deep_copy=True).flatten()
        (lo, hi) = flat.get_bounding_box()
        by_size[key] = (hi[0] - lo[0], hi[1] - lo[1], named[index])
    return {d.name: by_size[(d.kind, d.finger_width, d.length, d.drawn_fingers)] for d in devices}


def arrange(devices, sizes, column_budget: float = 0.0) -> dict:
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
        # The row has to be wide enough to hold a routing column for every
        # stub that leaves the block, not merely wide enough for its own
        # devices. Both rows' stubs compete for the same columns, because
        # nearly every one spans from its row to the channel, so the
        # budget is the whole block's and each row is stretched to it.
        #
        # Without this the assigner still succeeds -- it searches outward
        # for a free column -- but it wanders, and a stub that ends up
        # 6.7 um from its via drags a jog of that length across everything
        # between. That is how the last metal2 failure arose.
        span = max(0.0, (column_budget or 0.0) - sum(widths.values()))
        gap = max(DEVICE_GAP, span / max(1, len(order) - 1)) if span else DEVICE_GAP
        x = 0.0
        for name in order:
            placed[name] = (kind, x)
            x += widths[name] + gap
    return placed


def tcl(
    devices,
    placed,
    sizes,
    gap=None,
    top: str = TOP,
    out: pathlib.Path = OUT,
    baseline: dict | None = None,
    options: str = GENCELL_OPTIONS,
) -> str:
    """Emit the Magic script: one gencell per device, no guard ring on any.

    `guard 0` because the ring is the row's, not the device's. That is not a
    tidiness preference: seventeen rings is what made the first version three
    times too wide and put the matched pair 7.4 um apart, and `nwell.4`
    obliges the p-row to carry one anyway, so the choice is one ring or
    eighteen.
    """
    # Every distinct size is generated once, here, in a scratch cell of its
    # own -- and then placed from memory. One process throughout, because
    # `getcell` reads a .mag from disk and a cell generated in an earlier
    # Magic run was never written to one: splitting generation from
    # placement produced an empty layout and no error.
    lines = ["drc off"]
    cells = {}
    for index, key in enumerate(
        sorted({(d.kind, d.finger_width, d.length, d.drawn_fingers) for d in devices})
    ):
        kind, w, length, nf = key
        cells[key] = sizes[
            next(
                d.name
                for d in devices
                if (d.kind, d.finger_width, d.length, d.drawn_fingers) == key
            )
        ][2]
        lines += [
            f"load seed{index} -silent",
            "box 0 0 0 0",
            f"magic::gencell sky130::sky130_fd_pr__{kind}fet_01v8 seed{index}"
            f" w {w} l {length} nf {nf} guard 0 doports 1 {options}".rstrip(),
        ]
    lines += [
        f"load {top} -silent",
        f"cellname delete {top} -noprompt",
        f"load {top} -silent",
        f"snap {SNAP_MODE}",
    ]
    # `rows_y` knows exactly two rows, "n" and "p", which is what the
    # comparator has. A block whose devices do not fit one row per flavour
    # folds into several and hands its own map in; `placed` then carries
    # that row's key in place of the flavour. Default is unchanged.
    baseline = rows_y(devices, sizes, gap) if baseline is None else baseline
    unit = BOX_UNIT_UM
    for name, (kind, x) in placed.items():
        cell = sizes[name][2]
        y = baseline[kind]
        # `getcell` and not a second `gencell`: gencell is idempotent per
        # parameter set, so calling it again for an identical device is a
        # silent no-op -- seven calls produced one instance and no error at
        # all. The sizes were each generated once already, by `extents`.
        #
        # `identify` then gives the use a name. GDS has nowhere to keep one
        # -- an SREF carries a cell and a transform -- but Magic does, and
        # the extracted netlist is where it shows up, which is what lets LVS
        # compare this against the schematic device by device.
        lines += [
            f"box {round(x / unit)} {round(y / unit)} {round(x / unit)} {round(y / unit)}",
            f"getcell {cell}",
            f"identify {name}",
        ]
    for name in placed:
        # `select cell` works now, because `identify` gave the use a name.
        # Against the predecessor this is the difference between asking the
        # layout where a device is and asking the script where it asked for
        # one to go.
        lines += [
            f"select cell {name}",
            f'puts "AT: {name} [box values]"',
        ]
    lines += [
        "select top cell",
        "expand",
        # Asserted in the layout rather than counted from this script's own
        # echo. The predecessor printed a `PLACED:` line per device whatever
        # happened, reading `box values` -- which `move to` sets even when
        # nothing is selected -- so it reported nineteen devices for a
        # thirteen-device layout and DRC passed on what was there.
        'puts "USES: [cellname list allcells]"',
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


def write(
    netlist: str,
    out: pathlib.Path = OUT,
    workdir: pathlib.Path | None = None,
    top: str = TOP,
    devices=None,
):
    """Run Magic over the emitted script and return what it reported."""
    workdir = pathlib.Path("build/cmp") if workdir is None else workdir
    workdir.mkdir(parents=True, exist_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    # The caller may hand in devices it has already made a drawing decision
    # about -- a finger count, say, which the netlist cannot state because
    # how a device is binned for the models and how it is best drawn are
    # different questions. Default is to read the netlist and decide nothing.
    found = segments(devices_from(netlist) if devices is None else devices)
    sizes = extents(found, workdir)
    # One column per stub that leaves the block: three per device, less
    # the supply terminals, which reach their rail on metal1 and never
    # climb.
    import comparator_route as _route

    signal_stubs = sum(
        1
        for d in found
        for port in ("D", "G", "S")
        if dict(zip(_route.PORT_ORDER, d.nets, strict=False))[port] not in ("vdd", "vss")
    )
    placed = arrange(found, sizes, signal_stubs * _route.STUB_PITCH)
    # The channel has to hold a trunk per crossing net, so the routing's
    # pitch reaches back into the placement. Imported here and not at the
    # top because `comparator_route` reads this module's own constants.
    import comparator_route

    nets = {d.name: dict(zip(comparator_route.PORT_ORDER, d.nets, strict=False)) for d in found}
    gap = row_gap(found, nets, comparator_route.TRUNK_PITCH)
    script = workdir / "comparator.tcl"
    script.write_text(tcl(found, placed, sizes, gap, top=top, out=out))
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

    missing = set(placed) - set(report["placed"])
    if missing:
        raise ValueError(
            f"{len(missing)} devices did not reach the layout: " + ", ".join(sorted(missing))
        )
    import gdspy

    written = gdspy.GdsLibrary(infile=str(out)).cells[top]
    if len(written.references) != len(placed):
        raise ValueError(
            f"{len(placed)} devices asked for, {len(written.references)} instances in {out}"
        )
    report["rows_y"] = rows_y(found, sizes, gap)
    report["gap"] = gap
    report["sizes"] = sizes
    report["arranged"] = placed
    return report


def rows_y(devices, sizes, gap: float | None = None) -> dict[str, float]:
    """Each row's baseline. Stated once, because `tcl` places against it and
    the rings are drawn against it, and the two disagreeing would put a ring
    through its own devices."""
    tallest = {
        kind: max((sizes[d.name][1] for d in devices if d.kind == kind), default=0.0)
        for kind in ("n", "p")
    }
    return {
        "n": 0.0,
        "p": tallest["n"] + 2 * ROW_CLEARANCE + (ROW_GAP if gap is None else gap),
    }


def placements(log: str) -> dict[str, tuple[float, float]]:
    """Each device's centre, from Magic's own report of where it put it.

    Magic prints the box in internal units, which are `LAYOUT_GRID` apart, and
    the centre is what the port offsets inside the device cell are relative
    to -- so this is what turns a port offset into an absolute position.
    """
    import sky130

    found = {}
    for match in re.finditer(r"^AT: (\S+) (-?\d+) (-?\d+) (-?\d+) (-?\d+)$", log, re.M):
        name = match.group(1)
        llx, lly, urx, ury = (int(v) * sky130.LAYOUT_GRID for v in match.groups()[1:])
        found[name] = ((llx + urx) / 2, (lly + ury) / 2)
    return found
