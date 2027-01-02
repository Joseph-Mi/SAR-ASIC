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
import antenna_diode  # noqa: E402
import comparator_layout  # noqa: E402
import crossing_nets  # noqa: E402
import devices  # noqa: E402
import glue_cells  # noqa: E402

TOP = "glue"
OUT = pathlib.Path("build/layout") / f"{TOP}.gds"

#: Cell rows. Two, three and four give the same area within 3%, and four is the
#: squarest. Five did not route.
ROWS = int(os.environ.get("GLUE_ROWS", 4))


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


def diode_nets() -> list:
    """Which nets get an antenna island, derived from who drives them.

    A net the DIGITAL half drives reaches its only junction -- the macro's
    output driver -- by climbing to met4, so while met3 is etched its gates
    here have no discharge path. The tile measured six of them over the
    limit; all twelve have the same exposure and only wire length decides
    which show it, so all twelve are protected rather than today's six.

    Nets the analog side drives are excluded and need nothing: their junction
    is the driving transistor's own drain, a few hundred nanometres away.
    """
    nets = crossing_nets.crossing_nets()
    return sorted(
        name
        for name, net in nets.items()
        if "glue" in net.blocks and crossing_nets.DIGITAL in net.elsewhere
    )


def main() -> int:
    # Delete first, so a crash cannot leave a stale file for a deck to pass.
    OUT.unlink(missing_ok=True)
    found = comparator_layout.devices_from(netlist())
    built = glue_cells.build(found, analog.force_glue_terminals(), faces(), ROWS, top=TOP)
    # Islands BEFORE the write, or the file is the block without them while
    # every figure printed below describes the block with them -- which is how
    # a DRC and an LVS run came back clean on geometry that was not there.
    nets = diode_nets()
    grew = antenna_diode.protect(built, nets)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    built.drawing.library.write_gds(str(OUT))
    print(f"  {len(found)} devices in {ROWS} rows, {built.shared_ends} cell ends shared")
    print(
        f"  {len(nets)} antenna island(s) of {antenna_diode.SIDE:.3f} um square, "
        f"reaching {grew:.3f} um above the bus ports"
    )
    # Measured off the drawing, not built.height plus what `protect` says it
    # added: the first version of that arithmetic was relative to the ports
    # rather than to the block's own top edge and printed 21.785 for a block
    # that measures 21.625. The ledger compares against the GDS, so the number
    # printed here may as well come from the same place.
    (bx0, by0), (bx1, by1) = built.drawing.cell.get_bounding_box()
    width, height = bx1 - bx0, by1 - by0
    print(f"  wrote {OUT}: bbox {width:.3f} x {height:.3f} um = {width * height:.1f} um2")
    # The islands are diodes only where no n-well sits over them; in a well an
    # n+ region is an ohmic contact, which protects nothing while still being
    # diffusion the checker may credit.
    band_from = max(built.ports[n][2] for n in nets)
    if not antenna_diode.no_nwell_over(OUT, band_from):
        raise SystemExit(f"n-well reaches the island band above y={band_from:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
