"""Draw the trunk model and what it does to linearity.

Reads `studies/output/trunk_baseline.txt`, so it needs neither the PDK nor Magic.
The linearity panels are not sketches: every code's DAC level is computed
from the measured weights by the charge-balance law the array obeys.
"""

from __future__ import annotations

import pathlib

import matplotlib.patches as mp
import numpy as np

import house
import sky130
import study_points

N_BITS = 10
BASELINE = study_points.OUTPUT / "trunk_baseline.txt"
#: Codes either side of mid-scale to draw the transfer curve over. The defect
#: is at the MSB transition and is invisible at full scale.
WINDOW = 6


def table(path: pathlib.Path = BASELINE) -> dict[str, dict[str, tuple[int, float]]]:
    out: dict[str, dict[str, tuple[int, float]]] = {}
    for line in path.read_text().splitlines():
        f = line.split()
        if len(f) != 5 or line.startswith("#") or f[0] == "placement":
            continue
        out.setdefault(f[0], {})[f[1]] = (int(f[2]), float(f[3]) * 1e-15)
    return out


def weights(rows: dict[str, tuple[int, float]], unit: float) -> tuple[np.ndarray, float, float]:
    """Each branch's capacitance, the terminating unit, and the array total.

    C_k = units_k * unit + p_k -- the units are the design and p_k is the
    trunk running past the top plate.
    """
    c = np.array([rows[f"b{k}"][0] * unit + rows[f"b{k}"][1] for k in range(N_BITS)])
    term = rows["bd"][0] * unit + rows["bd"][1]
    return c, term, c.sum() + term


def levels(c: np.ndarray, total: float) -> np.ndarray:
    """The DAC level each code produces, in LSB of the ideal array.

    A code drives the selected branches to the reference, so the top plate
    moves by the selected fraction of the array. Expressed in LSB so the
    ideal answer is the identity line.
    """
    codes = np.arange(2**N_BITS)
    bits = ((codes[:, None] >> np.arange(N_BITS)) & 1).astype(float)
    return bits @ c / (total / 2**N_BITS)


def model_panel(ax) -> None:
    """The physical picture the arithmetic rests on.

    Drawn rather than sketched in text, and laid out so the annotations have
    their own column: the first version put them over the devices.
    """
    ax.set_axis_off()
    ax.set_xlim(0, 10.6)
    ax.set_ylim(0, 7)

    top_y, cap_y, trunk_y, sw_y = 6.3, 5.0, 3.6, 2.3
    ax.plot([0.5, 7.1], [top_y, top_y], color=house.SERIES[0], lw=house.LINE + 1.0)
    ax.text(
        0.5,
        top_y + 0.22,
        "top plate — one isolated node",
        color=house.SERIES[0],
        fontsize=house.FONT_SMALL,
        weight="semibold",
    )

    xs = np.linspace(1.0, 6.6, 8)
    for x in xs:
        ax.plot([x, x], [cap_y + 0.34, top_y], color=house.INK_SOFT, lw=house.THIN)
        for dy in (0.0, 0.34):
            ax.plot([x - 0.3, x + 0.3], [cap_y + dy, cap_y + dy], color=house.INK, lw=house.LINE)
        ax.plot([x, x], [trunk_y, cap_y], color=house.INK_SOFT, lw=house.THIN)

    for lo, hi, name, col in (
        (0, 3, "branch 9 trunk", house.SERIES[1]),
        (4, 7, "branch 8 trunk", house.SERIES[2]),
    ):
        ax.plot([xs[lo] - 0.15, xs[hi] + 0.15], [trunk_y, trunk_y], color=col, lw=house.LINE + 1.4)
        mid = (xs[lo] + xs[hi]) / 2
        ax.plot([mid, mid], [sw_y + 0.35, trunk_y], color=col, lw=house.LINE)
        ax.add_patch(
            mp.Rectangle(
                (mid - 0.55, sw_y - 0.3),
                1.1,
                0.65,
                facecolor=house.PANEL,
                edgecolor=col,
                lw=house.LINE,
            )
        )
        ax.text(
            mid,
            sw_y + 0.02,
            "switch",
            color=col,
            ha="center",
            va="center",
            fontsize=house.FONT_SMALL,
        )
        ax.text(mid, trunk_y - 0.42, name, color=col, ha="center", fontsize=house.FONT_SMALL)

    # the one thing the picture exists to show: the trunk's length
    ax.annotate(
        "",
        xy=(xs[0] - 0.15, trunk_y + 0.55),
        xytext=(xs[3] + 0.15, trunk_y + 0.55),
        arrowprops=dict(arrowstyle="<->", color=house.SERIES[1], lw=house.THIN),
    )
    ax.text(
        (xs[0] + xs[3]) / 2,
        trunk_y + 0.72,
        "runs past the top plate for its whole length",
        color=house.SERIES[1],
        ha="center",
        va="bottom",
        fontsize=house.FONT_SMALL - 1,
    )

    # the annotation column, clear of every device
    ax.annotate(
        f"1024 identical units\n$u$ = {sky130.mim_unit() * 1e15:.3f} fF each",
        xy=(xs[-1] + 0.35, cap_y + 0.17),
        xytext=(7.7, cap_y + 0.6),
        color=house.INK,
        fontsize=house.FONT_SMALL,
        va="center",
        arrowprops=dict(arrowstyle="->", color=house.INK_SOFT, lw=house.THIN),
    )
    ax.text(
        7.7,
        trunk_y + 0.1,
        "a branch is the units\nsharing one lower node;\nthe trunk is the wire\nthat collects them",
        color=house.INK_SOFT,
        fontsize=house.FONT_SMALL,
        va="center",
    )

    ax.text(
        5.3,
        1.1,
        r"$C_k \;=\; 2^k u \;+\; p_k$",
        color=house.INK,
        ha="center",
        fontsize=house.FONT_TITLE + 2,
    )
    ax.text(
        5.3,
        0.45,
        "the design is $2^k u$;  $p_k$ is the trunk, "
        r"and it is not proportional to $2^k$",
        color=house.INK_SOFT,
        ha="center",
        fontsize=house.FONT_SMALL,
    )
    ax.set_title("The weight of a branch is its units plus its wire")


def trunk_model(out_dir: pathlib.Path = pathlib.Path("build/studies")) -> pathlib.Path:
    """The physical model, and the measured per-unit parasitic that breaks it."""
    out_dir.mkdir(parents=True, exist_ok=True)
    data = table()
    fig, (model, per_unit) = house.canvas(1, 2, size=(12.0, 4.6))
    model_panel(model)
    floor = None
    for i, (name, rows) in enumerate(data.items()):
        ks = np.arange(N_BITS)
        y = np.array([rows[f"b{k}"][1] / rows[f"b{k}"][0] * 1e15 for k in ks])
        per_unit.plot(ks, y, "o-", color=house.SERIES[i + 1], label=name)
        floor = y.min() if floor is None else min(floor, y.min())
    per_unit.axhline(
        floor, color=house.BOUND, lw=house.BOUND_WIDTH, ls="--", label="flat = binary-weighted"
    )
    per_unit.set_xlabel("branch  $k$")
    per_unit.set_ylabel("trunk parasitic per unit  $p_k/2^k$  [fF]")
    per_unit.set_title("Flat is what keeps the array binary")
    per_unit.legend(fontsize=house.FONT_SMALL)
    return house.save(fig, out_dir / "trunk-model.png")


def trunk_linearity(out_dir: pathlib.Path = pathlib.Path("build/studies")) -> pathlib.Path:
    """DNL over every code, and the mid-scale transition close up.

    Not a sketch: each code's DAC level is the measured weights through the
    charge-balance law, so the folding is arithmetic on the extraction.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    data, unit = table(), sky130.mim_unit()
    fig, (dnl, zoom) = house.canvas(1, 2, size=(12.0, 4.6))
    mid = 2 ** (N_BITS - 1)
    for i, (name, rows) in enumerate(data.items()):
        c, _term, total = weights(rows, unit)
        lv = levels(c, total)
        d = np.diff(lv) - 1.0
        lost = int((d < -1.0).sum())
        dnl.plot(
            np.arange(1, 2**N_BITS),
            d,
            lw=house.THIN,
            color=house.SERIES[i + 1],
            label=f"{name}:  worst {d.min():+.3f} LSB,  {lost} code(s) folded",
        )
        lo, hi = mid - WINDOW, mid + WINDOW
        zoom.step(
            np.arange(lo, hi),
            lv[lo:hi] - lv[mid],
            where="post",
            color=house.SERIES[i + 1],
            lw=house.LINE,
            label=name,
        )
    dnl.axhline(-1.0, color=house.BAD, lw=house.BOUND_WIDTH, ls="--")
    dnl.text(
        10,
        -1.07,
        "DNL = -1 LSB: below this the curve folds and a code is unreachable",
        color=house.BAD,
        fontsize=house.FONT_SMALL,
        va="top",
    )
    dnl.set_xlabel("code")
    dnl.set_ylabel("DNL  [LSB]")
    dnl.set_title("Every code, from the measured weights")
    dnl.legend(fontsize=house.FONT_SMALL, loc="lower left")

    zoom.plot(
        np.arange(mid - WINDOW, mid + WINDOW),
        np.arange(mid - WINDOW, mid + WINDOW) - mid,
        color=house.MODEL,
        lw=house.BOUND_WIDTH,
        ls=":",
        label="ideal",
    )
    zoom.axvline(mid, color=house.RULE, lw=house.THIN)
    zoom.set_xlabel("code")
    zoom.set_ylabel("DAC level, relative to mid-scale  [LSB]")
    zoom.set_title("The mid-scale transition: one curve steps backwards")
    zoom.legend(fontsize=house.FONT_SMALL)
    return house.save(fig, out_dir / "trunk-linearity.png")


BLOCK_BASELINE = study_points.OUTPUT / "block_baseline.txt"


def block_table(path: pathlib.Path = BLOCK_BASELINE) -> dict[str, np.ndarray]:
    rows = []
    for line in path.read_text().splitlines():
        f = line.split()
        if len(f) != 8 or line.startswith("#") or f[0] == "block":
            continue
        rows.append([float(x) for x in f])
    a = np.array(rows)
    return {
        "block": a[:, 0],
        "dnl": a[:, 1],
        "folded": a[:, 2],
        "inl": a[:, 3],
        "grad": a[:, 4],
        "s1": a[:, 5],
        "s05": a[:, 6],
        "load": a[:, 7],
    }


def block_sweep(out_dir: pathlib.Path = pathlib.Path("build/studies")) -> pathlib.Path:
    """The two failures against each other, over block-interleave granularity.

    Routing DNL is measured from an extraction of each placement; the
    gradient coefficient is exact arithmetic. They pull opposite ways, so the
    figure of merit is the gradient the array survives with both charged
    against one budget.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    d = block_table()
    fig, (both, merit) = house.canvas(1, 2, size=(12.0, 4.6))

    both.plot(
        d["block"],
        -d["dnl"],
        "o-",
        color=house.SERIES[1],
        label="routing DNL, measured (magnitude)",
    )
    both.axhline(1.0, color=house.BAD, lw=house.BOUND_WIDTH, ls="--")
    both.text(1.1, 1.06, "a code is lost above this", color=house.BAD, fontsize=house.FONT_SMALL)
    both.set_xscale("log", base=2)
    both.set_yscale("log")
    both.set_xlabel("block size  $B$   (1 = fully interleaved,  1024 = grouped)")
    both.set_ylabel("routing DNL  [LSB]", color=house.SERIES[1])
    twin = both.twinx()
    twin.plot(
        d["block"], d["grad"], "s--", color=house.SERIES[2], label="gradient DNL per unit $s$"
    )
    twin.set_yscale("log")
    twin.grid(False)
    twin.set_ylabel("gradient DNL per unit of $s$  [LSB]", color=house.SERIES[2])
    both.set_title("The two failures pull opposite ways")
    h1, l1 = both.get_legend_handles_labels()
    h2, l2 = twin.get_legend_handles_labels()
    both.legend(h1 + h2, l1 + l2, fontsize=house.FONT_SMALL, loc="lower left")

    for key, budget, col in (
        ("s1", "1.0 LSB: a code is lost", house.SERIES[1]),
        ("s05", "0.5 LSB: the design budget", house.SERIES[2]),
    ):
        ok = d[key] > 0
        merit.plot(d["block"][ok], d[key][ok] * 100, "o-", color=col, label=budget)
        best = int(np.argmax(np.where(ok, d[key], -np.inf)))
        merit.plot(d["block"][best], d[key][best] * 100, "o", color=col, ms=11, mfc="none", mew=1.6)
        merit.annotate(
            f"best:  B = {int(d['block'][best])},  {d[key][best] * 100:.2f}%",
            xy=(d["block"][best], d[key][best] * 100),
            xytext=(22, -14),
            textcoords="offset points",
            color=col,
            fontsize=house.FONT_SMALL,
            arrowprops=dict(arrowstyle="->", color=col, lw=house.THIN),
        )
    merit.set_xscale("log", base=2)
    merit.set_yscale("log")
    merit.set_xlabel("block size  $B$")
    merit.set_ylabel(r"widest end-to-end gradient survived,  $s^*$  [%]")
    merit.set_title("Both charged against one budget: there is an optimum")
    merit.legend(fontsize=house.FONT_SMALL)
    return house.save(fig, out_dir / "block-sweep.png")


def main(out_dir: pathlib.Path = pathlib.Path("build/studies")) -> list[pathlib.Path]:
    return [trunk_model(out_dir), trunk_linearity(out_dir), block_sweep(out_dir)]


if __name__ == "__main__":
    for q in main():
        print(f"wrote {q}")
