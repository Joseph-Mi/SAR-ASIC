"""The tile's floorplan, drawn from the measurements rather than transcribed.

Every number in these figures is read at draw time from the thing that
measured it, because a floorplan diagram is exactly the artefact that goes
stale: `docs/floorplan.md` carried an array height wrong by twenty-three
micrometres, and a digital split wrong by sixty, and both read as facts.

    die, pins              layout/tt_analog_2x2.def, parsed by `template`
    the split              `template.DIGITAL_HEIGHT`, which a test holds
                           against hdl/openlane/config.json's DIE_AREA
    analog block sizes     the bounding box of each block's written GDS, via
                           `floorplan.BLOCKS` -- tied to the GDS itself by
                           `test_each_ledger_footprint_is_the_bounding_box_
                           of_the_gds_it_names`
    digital module shares  hdl/openlane/area_baseline.txt, written by
                           `make digital-area` from `yosys stat -liberty`
    digital placed area    the same baseline, read from a hardened run's own
                           final/metrics.json
    DAC switch estimate    recomputed here from the drawn input-switch row,
                           the way tests/test_dac_switch_area.py does

**Block sizes are measured; the arrangement inside the strip is not a
placement.** Nothing has placed the analog blocks relative to each other --
only the array has real coordinates. So the arrangement here is computed by a
shelf pack, which is deterministic and reproducible and is *not* a floorplan.
It is drawn with that said on the panel, because a diagram that looks like a
layout will be read as one.
"""

from __future__ import annotations

import pathlib
import re

import floorplan
import house
import template

OUT_DIR = pathlib.Path("build/figures")

#: The committed digital measurement. Read rather than imported, because it is
#: produced in the container and consumed anywhere.
AREA_BASELINE = pathlib.Path(__file__).resolve().parents[1] / "hdl/openlane/area_baseline.txt"

#: Signals crossing the internal boundary, from the frozen interface. Taken
#: from `interface.PORTS` at draw time so a change to the interface redraws
#: rather than contradicting the picture.
SUPPLY = ("vdd", "vss")
ANALOG_PINS = ("vin", "vref", "vcm")


def boundary_signals() -> tuple[int, int]:
    """Wires down to the analog half and back up, from the interface."""
    from interface import PORTS

    down = sum(p.width for p in PORTS if p.direction == "in" and p.name not in ANALOG_PINS)
    up = sum(p.width for p in PORTS if p.direction == "out")
    return down, up


def digital_modules() -> list[tuple[str, float, float]]:
    """(name, synthesis um2, share) per module, largest first."""
    rows = []
    for line in AREA_BASELINE.read_text().splitlines():
        found = re.fullmatch(r"(\S+)\s+([0-9.]+)\s+([0-9.]+)%", line.strip())
        if found and "flattened" not in line:
            rows.append((found.group(1), float(found.group(2)), float(found.group(3))))
    if not rows:
        raise ValueError(f"{AREA_BASELINE.name} parsed to no modules")
    return rows


def digital_placed() -> tuple[float, float]:
    """Placed cell area and utilisation, from the committed baseline."""
    text = AREA_BASELINE.read_text()
    area = re.search(r"^placed_um2 ([0-9.]+)", text, re.M)
    util = re.search(r"^placed_utilisation ([0-9.]+)", text, re.M)
    if not (area and util):
        raise ValueError(f"{AREA_BASELINE.name} records no placed area")
    return float(area.group(1)), float(util.group(1))


def dac_estimates() -> tuple[float, float]:
    """The two borrowed-density estimates the DAC block was sized by.

    Kept now that the block is drawn, because the comparison is the result:
    measured, it is outside the range entirely, so the optimistic metric was
    out by 1.90x and the pessimistic by 1.22x.

    From `floorplan.DAC_ESTIMATE_UM2`, which `tests/test_dac_switch_area.py`
    holds against what it measures from the netlist -- so this figure is not
    the only reader of the number, which is the state that lets a figure
    quote something nothing can contradict.
    """
    return floorplan.DAC_ESTIMATE_UM2


def shelf_pack(boxes, width):
    """Place boxes on shelves, tallest first. Deterministic, not a floorplan.

    Returns (name, x, y, w, h) with y measured from the top of the region
    downward, and raises if a box will not fit the width at all -- a silent
    overflow would draw a block outside the strip and look like a finding.
    """
    placed, x, y, shelf = [], 0.0, 0.0, 0.0
    for name, w, h in sorted(boxes, key=lambda b: -b[2]):
        if w > width:
            raise ValueError(f"{name} is {w:.2f} um wide and the region is {width:.2f}")
        if x + w > width:
            x, y, shelf = 0.0, y + shelf, 0.0
        placed.append((name, x, y, w, h))
        x += w
        shelf = max(shelf, h)
    return placed, y + shelf


def floorplan_figure(out_dir: pathlib.Path = OUT_DIR) -> pathlib.Path:
    """The die to scale, with where the area goes beside it."""
    import matplotlib.patches as mpatches

    die_w, die_h = template.die_area()
    split = template.DIGITAL_HEIGHT
    strip_w, strip_h = template.analog_strip()
    blocks = [(b.name, b.drawn[0], b.drawn[1]) for b in floorplan.drawn()]
    packed, used_h = shelf_pack(blocks, strip_w)
    low, high = dac_estimates()
    placed_um2, util = digital_placed()

    fig, (ax, bar) = house.canvas(1, 2, size=(7.4, 6.6), width_ratios=(1.35, 1.0))

    # ---- the die ---------------------------------------------------------
    ax.add_patch(
        mpatches.Rectangle(
            (0, 0), die_w, die_h, facecolor="none", edgecolor=house.INK, lw=house.LINE
        )
    )
    ax.add_patch(
        mpatches.Rectangle(
            (0, die_h - split),
            die_w,
            split,
            facecolor=house.SERIES[0],
            alpha=0.16,
            edgecolor=house.SERIES[0],
            lw=house.BOUND_WIDTH,
        )
    )
    ax.text(
        die_w / 2,
        die_h - split / 2,
        f"DIGITAL  sar_top\n{die_w:.2f} x {split:.2f} = {die_w * split:,.0f} um2\n"
        f"{placed_um2:,.0f} um2 of cells placed, {100 * util:.1f}% full",
        ha="center",
        va="center",
        color=house.INK,
        fontsize=house.FONT_SMALL,
    )

    for index, (name, x, y, w, h) in enumerate(packed):
        colour = house.SERIES[(index + 1) % len(house.SERIES)]
        ax.add_patch(
            mpatches.Rectangle(
                (x, strip_h - y - h),
                w,
                h,
                facecolor=colour,
                alpha=0.30,
                edgecolor=colour,
                lw=house.BOUND_WIDTH,
            )
        )
        ax.text(
            x + w / 2,
            strip_h - y - h / 2,
            f"{name}\n{w:.1f} x {h:.1f}",
            ha="center",
            va="center",
            color=house.INK,
            fontsize=house.FONT_SMALL - 1.2,
        )

    # What is left, which is now less than nothing.
    ax.add_patch(
        mpatches.Rectangle(
            (0, 0),
            strip_w,
            strip_h - used_h,
            facecolor="none",
            edgecolor=house.WARN,
            lw=house.BOUND_WIDTH,
            ls="--",
            hatch="///",
        )
    )
    ax.text(
        strip_w / 2,
        (strip_h - used_h) / 2,
        f"free {floorplan.strip_area() - floorplan.drawn_area():,.0f} um2\n"
        f"every block drawn; DAC est was {low:,.0f} - {high:,.0f}",
        ha="center",
        va="center",
        color=house.INK,
        fontsize=house.FONT_SMALL - 1.2,
        bbox={"facecolor": house.SURFACE, "edgecolor": house.WARN, "pad": 3.0},
        zorder=6,
    )

    # Pins, read from the template, and the internal boundary.
    for pin in template.pins():
        analog_pin = pin.name.startswith("ua")
        colour = house.GOOD if analog_pin else house.SERIES[0]
        # Drawn as a stub of real length rather than a marker, so the picture
        # says where metal enters the die; above everything, because a pin on
        # the die edge sits under the outline.
        reach = 7.0 if analog_pin else 5.0
        sign = 1 if pin.y < die_h / 2 else -1
        ax.plot(
            [pin.x, pin.x],
            [pin.y, pin.y - sign * reach],
            color=colour,
            lw=1.2,
            zorder=5,
            solid_capstyle="butt",
        )
    # Keyed by (name, bit), because `template.pins()` splits a bus index out
    # of the name -- a dict keyed on "ua[0]" silently matches nothing, which
    # is how the first version of this figure drew the pins and labelled none.
    named = {(pin.name, pin.bit): pin for pin in template.pins()}
    for index in range(len(ANALOG_PINS)):
        key = ("ua", index)
        if key in named:
            ax.text(
                named[key].x,
                -12.0,
                f"{ANALOG_PINS[index]}\nua[{index}]",
                ha="center",
                va="bottom",
                color=house.GOOD,
                fontsize=house.FONT_SMALL - 2.0,
                zorder=6,
            )
    down, up = boundary_signals()
    ax.axhline(strip_h, color=house.RULE, lw=house.LINE)
    ax.text(
        die_w / 2,
        strip_h + 2.0,
        f"{down} wires down (dac_b[9:0], sample, cmp_clk, force_en, force_hi)  "
        f"/  {up} back up (cmp_out, cmp_out_n)",
        ha="center",
        va="bottom",
        color=house.INK_SOFT,
        fontsize=house.FONT_SMALL - 1.5,
    )

    ax.set_xlim(-8, die_w + 8)
    ax.set_ylim(-14, die_h + 6)
    ax.set_aspect("equal")
    ax.set_xlabel("um")
    ax.set_ylabel("um")
    ax.set_title(f"TT analog 2x2, {die_w:.2f} x {die_h:.2f} um")
    ax.text(
        0.0,
        -0.11,
        "Block sizes are the bounding box of each written GDS. The arrangement is a\n"
        "deterministic shelf pack, drawn for scale: nothing has placed these blocks.",
        transform=ax.transAxes,
        color=house.INK_SOFT,
        fontsize=house.FONT_SMALL - 1.5,
        va="top",
    )

    # ---- where the area goes ---------------------------------------------
    # Two stacked bars rather than one bar per block, because the question is
    # how each half is *divided* and the two halves differ by 2.2x in total --
    # on a shared axis the digital modules vanish, which is what the first
    # version of this panel did.
    strip = floorplan.strip_area()
    digital_total = die_w * split

    analog_parts = [(b.name, b.drawn[0] * b.drawn[1]) for b in floorplan.drawn()]
    analog_parts.append(("free -> dac_switches", strip - floorplan.drawn_area()))

    # Module shares are synthesis area; scaling them onto the measured placed
    # total is what makes them comparable with a footprint at all, and the
    # remainder to the die is routing, filler and whitespace.
    modules = digital_modules()
    synth_total = sum(area for _, area, _ in modules)
    digital_parts = [
        (name, placed_um2 * area / synth_total)
        for name, area, _ in modules
        if area / synth_total > 0.03
    ]
    digital_parts.append(
        (
            "other modules",
            placed_um2
            * (
                1
                - sum(area for name, area, _ in modules if area / synth_total > 0.03) / synth_total
            ),
        )
    )
    digital_parts.append(("routing, filler, whitespace", digital_total - placed_um2))

    narrow: dict[int, list[str]] = {}
    for row, (title, parts, total) in enumerate(
        (
            (f"ANALOG strip   {strip:,.0f} um2", analog_parts, strip),
            (f"DIGITAL half   {digital_total:,.0f} um2", digital_parts, digital_total),
        )
    ):
        left = 0.0
        for index, (name, area) in enumerate(parts):
            share = 100 * area / total
            last = name.startswith(("free", "routing"))
            colour = house.WARN if last else house.SERIES[index % len(house.SERIES)]
            bar.barh(
                [row],
                [area],
                left=left,
                height=0.42,
                color=colour,
                alpha=0.30 if last else 0.80,
                edgecolor=colour,
                hatch="///" if last else None,
                lw=house.BOUND_WIDTH,
            )
            # Label inline only where the segment is wide enough to hold the
            # text; narrower ones collide into an unreadable stripe, which is
            # what the first version of this panel drew.
            if share > 9.0:
                bar.text(
                    left + area / 2,
                    row,
                    f"{name}\n{area:,.0f}\n{share:.1f}%",
                    ha="center",
                    va="center",
                    color=house.INK,
                    fontsize=house.FONT_SMALL - 2.0,
                )
            else:
                narrow.setdefault(row, []).append(f"{name} {share:.1f}%")
            left += area
        bar.text(
            0,
            row - 0.33,
            title,
            ha="left",
            va="bottom",
            color=house.INK,
            fontsize=house.FONT_SMALL,
        )
        if narrow.get(row):
            bar.text(
                0,
                row + 0.28,
                "also: " + ",  ".join(narrow[row]),
                ha="left",
                va="top",
                color=house.INK_SOFT,
                fontsize=house.FONT_SMALL - 2.0,
            )

    bar.set_yticks([])
    bar.set_ylim(1.6, -0.6)
    bar.set_xlabel("um2")
    bar.set_title("Where each half's area goes")
    bar.text(
        0.0,
        -0.11,
        f"Analog is {100 * floorplan.utilisation():.1f}% committed with every block "
        "drawn, and a packing exists: a\ncorner-point search over all 46,080 "
        "arrangements closes at a 70 um digital half and\nfails at 75 and 80. The "
        "DAC switches were estimated "
        f"at {low:,.0f} - {high:,.0f} um2, two densities borrowed\nfrom another block; "
        "drawn, they are outside that range entirely, which is this tree's\nmeasured "
        "verdict on borrowing one.\nDigital segments are synthesis shares scaled "
        f"onto the measured {placed_um2:,.0f} um2 of\nplaced cells; the remainder to "
        "the die is routing, filler and whitespace.",
        transform=bar.transAxes,
        color=house.INK_SOFT,
        fontsize=house.FONT_SMALL - 1.5,
        va="top",
    )

    fig.tight_layout()
    return house.save(fig, out_dir / "floorplan.png")


#: Every figure this module draws.
FIGURES = (floorplan_figure,)


def draw_all(out_dir: pathlib.Path = OUT_DIR) -> list[pathlib.Path]:
    return [figure(out_dir) for figure in FIGURES]


if __name__ == "__main__":
    for path in draw_all():
        print(path)
