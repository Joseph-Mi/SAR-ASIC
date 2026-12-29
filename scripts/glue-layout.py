"""Draw the forced-input glue: fifty-one gates in front of the DAC switches.

The digital macro drives `dac_b[9:0]` and the generator drives `phi_conv`; the
DAC switches read `bit_dac[9:0]` and `phi_dac`. This block performs that rename
under the forced-input mode.

Its circuit is `analog.force_glue_devices`, which is verified in simulation
and is what the benches build. Nothing here states the netlist a second time:
the devices, their widths and the port order are read from that function. The
geometry is `layout/glue_cells.py`.

`make drc-glue` runs the decks and `make lvs-glue` compares the extraction
with the netlist. Neither is evidence without the other: a short is one legal
polygon to every deck.
"""

import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("tech", "reference", "model", "sim", "layout")]

import analog  # noqa: E402
import comparator_layout  # noqa: E402
import devices  # noqa: E402
import glue_cells  # noqa: E402

TOP = "glue"
OUT = pathlib.Path("build/layout") / f"{TOP}.gds"

#: Cell rows. Two, three and four give the same area within 3%, and four is the
#: squarest. Five did not route.
ROWS = int(os.environ.get("GLUE_ROWS", 4))

#: Empty grid columns outside the cells, each side, and empty grid rows
#: between the cells and the top face. Both buy the same thing -- the ordered
#: top face below, which is what lets the tile router reach the macro's pins
#: without crossing -- and they buy it at different prices, so the pair is
#: one decision and is measured as one. 200 iterations a trial, three seeds:
#:
#:     margin  4, channel  0   FAIL on 1, 2, 3 (57 conflicting nodes)
#:     margin  8, channel  0   FAIL on 1 (18)
#:     margin 12, channel  0   ok 1, 3   FAIL 2   22.020 x 20.240  445.7 um2
#:     margin 14, channel  0   ok 1, 2, 3         22.980 x 20.240  465.1
#:     margin 20, channel  0   ok 1, 2, 3         25.860 x 20.240  523.4
#:     margin  4, channel  6   ok 3     FAIL 1, 2 18.180 x 21.680  394.1
#:     margin  4, channel 12   ok 1, 2, 3         18.180 x 23.120  420.3
#:
#: So the channel is the cheaper lever by 45.1 um2 and by half the run time
#: (78-98 s against 175-217 s), and it is the one the measurement pointed at:
#: the conflict census at 40 iterations names the shared fan-out nets first
#: -- `sel` 13, `sel_hi` 9, `bit_dac[4]` 7, `force_en` 7, 19 nets in all --
#: which is metal1 transport over the cells and not width at the face. Widening
#: the frame pays for that transport in both dimensions; the channel pays for
#: it in the one it happens in. The block grows in height only, 20.240 to
#: 23.120, and its width is unchanged.
#:
#: Each number is three seeds because a setting that routes on the shipped
#: seed and not its neighbours is the seed's result as much as the design's,
#: which is what rules out margin 12 and channel 6 -- both route, neither
#: routes twice.
#:
#: Two cheaper ideas were measured and are dead. Packing the twelve bands
#: into three steps each, centred, so the ports need no more face than they
#: use, fails at margin 4 on all three seeds (35, 24 and 76 conflicting
#: nodes) -- the width is not the face, it is the metal1 the nets reach it
#: by, which is the same finding the channel confirms from the other side.
#: And dropping the snake that reverses every other cell row, which is what
#: puts `dac_b[9]` at the left of row 3, fails at margin 4 with 74 -- and
#: unsnaked with no order asked for at all the face still crosses 32 times
#: against the snaked 36, so the snake was never the thing scrambling it.
#: Both were plausible and both were wrong, which is why they were run.
MARGIN = int(os.environ.get("GLUE_MARGIN", 4))

#: Empty grid rows above the cells, for the fan-out the table above measures.
CHANNEL = int(os.environ.get("GLUE_CHANNEL", 12))


def scheme():
    return analog.NonOverlap(devices=devices.Sky130("tt"))


def lines() -> list:
    """The device lines alone, which is what the placer reads."""
    return [line for line in analog.force_glue_devices(scheme=scheme()) if line.strip()]


def netlist() -> str:
    """The block as the benches build it, not a second statement of it."""
    body = "\n".join(lines())
    ports = " ".join(analog.force_glue_terminals())
    return f".subckt {TOP} {ports}\n{body}\n.ends\n"


def faces() -> dict:
    """The face each signal leaves by: the side its other end is on.

    The bus and the two force pins come from the digital macro above, the
    gated bus and line go to the DAC switches below, and `phi_conv` comes from
    the phase generator to the left.
    """
    out = {}
    for name in analog.force_glue_terminals():
        if name in ("vdd", "vss"):
            continue
        if name.startswith(("dac_b", "force_")):
            out[name] = "top"
        elif name.startswith("bit_dac") or name == "phi_dac":
            out[name] = "bottom"
        else:
            out[name] = "left"
    return out


def top_order() -> list[str]:
    """The left-to-right order the top face must present its ports in.

    Read from the macro those ports face, never written down here. Both ends
    of a net then agree on which is leftmost, and the crossings between them
    are the inversions of one order against the other -- which is a count,
    so it can be zero. Before this the face predicate accepted *any* column
    of the top row, so each port left wherever its own route happened to
    surface and the two faces presented twelve nets in two unrelated orders:
    36 crossings of a possible 66, every one of them a via pair the tile
    router had to find room for.

    `template.macro_pins` is the committed pin template the macro was
    hardened from, and `crossing_nets.macro_port` is the rename across the
    boundary (`dac_b[3]` is `dac_b_o[3]` there). Neither is a table, so
    there is nothing here to disagree with the macro.
    """
    import crossing_nets
    import template

    asked = {pin.declaration: pin.x for pin in template.macro_pins(ROOT)}
    tops = [net for net, face in faces().items() if face == "top"]
    return sorted(tops, key=lambda net: asked[crossing_nets.macro_port(net)])


def main() -> int:
    # Delete first, so a crash cannot leave a stale file for a deck to pass.
    OUT.unlink(missing_ok=True)
    found = comparator_layout.devices_from(netlist())
    built = glue_cells.build(
        found,
        analog.force_glue_terminals(),
        faces(),
        ROWS,
        top=TOP,
        margin=MARGIN,
        channel=CHANNEL,
        port_order={"top": top_order()},
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    built.drawing.library.write_gds(str(OUT))
    print(f"  {len(found)} devices in {ROWS} rows, {built.shared_ends} cell ends shared")
    print(
        f"  wrote {OUT}: bbox {built.width:.3f} x {built.height:.3f} um "
        f"= {built.width * built.height:.1f} um2"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
