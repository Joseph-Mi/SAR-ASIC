"""Layouts built to fail, as the controls for the antenna and density checks.

A clean result from an instrument that has never been seen to fail is the
defect this project has catalogued fifteen times. So before any block's "0
violations" is believed, the same command has to report a violation on a
layout built to have one.

Both controls lived in gitignored `build/` until now, which made the antenna
gate's control a phantom: `scripts/antenna-check.sh` exits 2 when Magic
cannot read its input, and `make antenna` reads any non-zero exit from the
control as "violates, as it must". So on a clean checkout -- CI's, or anyone
else's -- the control step passed because its layout was **missing**, which
is the exact failure the control exists to rule out, one level up.

    python3 scripts/check-controls.py antenna <out.gds>
    python3 scripts/check-controls.py density <out.gds>
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "layout")]

import gdspy  # noqa: E402

import sky130  # noqa: E402
from array_bottom import rectangle  # noqa: E402
from glue_cells import POLY_GDS  # noqa: E402

#: um of metal1 hung on one minimum gate. sky130's rule is `antenna m1,m2,m3
#: sidewall 400 2200 400` -- conductor area against gate area, limit in the
#: hundreds -- so a slab this size is over by orders of magnitude and nothing
#: subtle has to be right for it to fire.
ANTENNA_SLAB = 60.0

#: The density control's metal1 square and the reach of the speck that sets
#: the boundary around it. 100 um2 of metal1 inside a 144 um2 boundary is
#: 69.4%, over the deck's 60% and under 100%, so the control also shows the
#: measurement is a ratio rather than a flag.
DENSITY_SIDE = 10.0
DENSITY_REACH = 12.0


def antenna(top) -> None:
    """One minimum nfet with a large slab of metal1 on its gate and no via up.

    The poly layer is a literal here, and the control's own DRC run is what
    checks it: a wrong layer would draw no transistor, and the probe would
    then report clean -- which is what this file exists to rule out.
    """
    rectangle(top, (0.0, 0.0), (1.5, 0.42), sky130.DIFF_GDS)
    rectangle(top, (0.6, -0.2), (0.75, 0.62), POLY_GDS)
    rectangle(top, (-0.3, -0.3), (1.8, 0.72), sky130.NSDM_GDS)
    # the poly runs out to a licon, and from there a slab with nowhere to
    # send the charge it collects during the etch but through the gate
    rectangle(top, (0.6, 0.62), (0.75, 1.4), POLY_GDS)
    rectangle(top, (0.635, 1.1), (0.805, 1.27), sky130.LICON_GDS)
    rectangle(top, (0.5, 1.0), (1.0, 1.5), sky130.LI_GDS)
    rectangle(top, (0.635, 1.1), (0.805, 1.27), sky130.MCON_GDS)
    rectangle(top, (0.5, 1.0), (0.5 + ANTENNA_SLAB, 1.0 + ANTENNA_SLAB), sky130.METAL1_GDS)


def density(top) -> None:
    """Metal1 over 69% of the boundary `density-check.sh` will stamp.

    The speck of li1 in the far corner is what sets that boundary wider than
    the metal, so the figure is a ratio the deck has to compute rather than
    the 100% a lone rectangle would give -- and li1's own density stays far
    under its rule, so exactly one of the six rules fires and the control
    says which quantity it is measuring.
    """
    rectangle(top, (0.0, 0.0), (DENSITY_SIDE, DENSITY_SIDE), sky130.METAL1_GDS)
    rectangle(
        top,
        (DENSITY_REACH - 0.2, DENSITY_REACH - 0.2),
        (DENSITY_REACH, DENSITY_REACH),
        sky130.LI_GDS,
    )


def floating(top) -> None:
    """A metal1 island, and a metal2 island, that no via or contact touches.

    `sky130A_mr.drc`'s `m1.x` .. `m5.x` fire on metal that interacts with no
    via, and they sit behind `-rd floating_met=true`, which defaults to false
    (lines 69-71 and 106-110) -- so `sak-drc.sh` has never asked this
    question of anything in this project. The island is drawn at twice the
    minimum width so no width or spacing rule fires with it and the control
    reports the rule it is for.
    """
    rectangle(top, (0.0, 0.0), (2.0, 2.0), sky130.METAL1_GDS)
    rectangle(top, (4.0, 0.0), (6.0, 2.0), sky130.METAL2_GDS)


#: Comfortably over met1's spacing, so the gap is a gap and not a DRC
#: question: what is under test is how many nodes Magic counts.
DUP_GAP = 2.0
DUP_SIDE = 2.0

#: How far the second `vss` square sits from the first. Three quarters of a
#: side rather than a half, so the two overlap by half a micrometre and each
#: square's centre -- where the label goes -- lies strictly inside that
#: square and outside the other. At a half the two centres land on each
#: other's edge, which leaves "which square does this name sit on" to a
#: boundary convention.
DUP_OFFSET = DUP_SIDE * 0.75


def _labelled(top, lower, name: str) -> None:
    x, y = lower
    rectangle(top, (x, y), (x + DUP_SIDE, y + DUP_SIDE), sky130.METAL1_GDS)
    top.add(
        gdspy.Label(
            name,
            (x + DUP_SIDE / 2, y + DUP_SIDE / 2),
            layer=sky130.METAL1_LABEL_GDS[0],
            texttype=sky130.METAL1_LABEL_GDS[1],
        )
    )


def duplicate(top) -> None:
    """Two metal1 squares apart carrying one name, and two joined carrying another.

    The control for `scripts/extract-check.sh`. One name on two conductors
    is an OPEN that the layout calls a net, and no other gate here can see
    it: DRC grades shapes, and LVS sees it only where the net reaches the
    schematic, so an internal one passes. `extract warn dup` prints nothing
    even then -- Magic reports it by RENAMING, as `vdd` and `vdd_uq0` in the
    `.ext` -- which is why the check greps for the suffix.

    The joined `vss` pair is the control's own control: a check that counts
    shapes with a label warns here too, and must not.
    """
    _labelled(top, (0.0, 0.0), "vdd")
    _labelled(top, (DUP_SIDE + DUP_GAP, 0.0), "vdd")
    _labelled(top, (0.0, DUP_SIDE + DUP_GAP), "vss")
    _labelled(top, (DUP_OFFSET, DUP_SIDE + DUP_GAP), "vss")


CONTROLS = {
    "antenna": antenna,
    "density": density,
    "floating": floating,
    "duplicate": duplicate,
}


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] not in CONTROLS:
        raise SystemExit(f"usage: {argv[0]} {{{'|'.join(CONTROLS)}}} <out.gds>")
    kind, out = argv[1], pathlib.Path(argv[2])
    gdspy.current_library = gdspy.GdsLibrary(unit=1e-6, precision=1e-9)
    top = gdspy.current_library.new_cell(out.stem)
    CONTROLS[kind](top)
    out.parent.mkdir(parents=True, exist_ok=True)
    gdspy.current_library.write_gds(str(out))
    box = top.get_bounding_box()
    print(
        f"   {kind} control {out}: cell {out.stem}, "
        f"{box[1][0] - box[0][0]:.2f} x {box[1][1] - box[0][1]:.2f} um"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
