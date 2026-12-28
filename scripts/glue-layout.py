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


def main() -> int:
    # Delete first, so a crash cannot leave a stale file for a deck to pass.
    OUT.unlink(missing_ok=True)
    found = comparator_layout.devices_from(netlist())
    built = glue_cells.build(found, analog.force_glue_terminals(), faces(), ROWS, top=TOP)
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
