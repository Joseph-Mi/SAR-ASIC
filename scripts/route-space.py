"""How much metal is free above each block, which is what decides routing.

The blocks abut at 0.2 to 0.4 um, so there are no channels between them: an
inter-block route either goes *over* a block or it does not exist. Whether
that is possible is a per-layer, per-block measurement and not a judgement,
and it is the unticked item in `docs/tile-fit.md` section 4 -- "which layers
are free for it, measured per region rather than assumed".

Reported as occupancy, and separately as the widest free horizontal and
vertical corridor, because those are different questions: a layer 10%
occupied by a grid of small shapes carries no route at all, while one 30%
occupied by a block at one end carries plenty. Area is not a corridor, which
this project has now recorded five times in other coordinates.
"""

import pathlib
import sys

import klayout.db as db

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "layout")]

import sky130  # noqa: E402

BLOCKS = (
    "cap_array",
    "input_switches",
    "phase_gen",
    "strongarm",
    "top_switch",
    "dac_switches",
)
LAYERS = (
    ("met1", sky130.METAL1_GDS),
    ("met2", sky130.METAL2_GDS),
    ("met3", sky130.METAL3_GDS),
    ("met4", sky130.METAL4_GDS),
)
MIN_WIRE = 1.0  # a route worth having, wider than any minimum width here


def widest_free(region, box, dbu, vertical):
    """Widest corridor of clear metal crossing the block, micrometres."""
    span = (box.left, box.right) if vertical else (box.bottom, box.top)
    other = (box.bottom, box.top) if vertical else (box.left, box.right)
    best, run, pos = 0.0, 0.0, span[0]
    step = 0.25
    while pos + step <= span[1]:
        if vertical:
            probe = db.Box(
                int(pos / dbu), int(other[0] / dbu), int((pos + step) / dbu), int(other[1] / dbu)
            )
        else:
            probe = db.Box(
                int(other[0] / dbu), int(pos / dbu), int(other[1] / dbu), int((pos + step) / dbu)
            )
        if (region & db.Region(probe)).is_empty():
            run += step
        else:
            best = max(best, run)
            run = 0.0
        pos += step
    return max(best, run)


def main():
    print(f"{'block':16s} {'layer':6s} {'occupancy':>10s} {'widest V':>9s} {'widest H':>9s}")
    for name in BLOCKS:
        path = ROOT / "build/layout" / f"{name}.gds"
        if not path.exists():
            print(f"{name:16s} not built")
            continue
        layout = db.Layout()
        layout.read(str(path))
        dbu = layout.dbu
        top = layout.top_cell()
        box = top.dbbox()
        for label, spec in LAYERS:
            region = db.Region(top.begin_shapes_rec(layout.layer(*spec)))
            if region.is_empty():
                print(f"{name:16s} {label:6s} {'EMPTY':>10s} {'all':>9s} {'all':>9s}")
                continue
            occ = 100 * region.area() * dbu * dbu / (box.width() * box.height())
            v = widest_free(region, box, dbu, True)
            h = widest_free(region, box, dbu, False)
            flag = "" if max(v, h) >= MIN_WIRE else "  <- no corridor either way"
            print(f"{name:16s} {label:6s} {occ:9.1f}% {v:8.2f}u {h:8.2f}u{flag}")
        print()


if __name__ == "__main__":
    main()
