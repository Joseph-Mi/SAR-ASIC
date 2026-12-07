"""Constants read back from the PDK's own models and device templates.

`test_drc` holds the drawing rules to the decks that enforce them. These hold
the other authority: the compact models' own width bounds, and the schematic
template the PDK ships for a device, which carries the junction geometry a FET
is netlisted with -- as expressions, so the arithmetic can be checked and not
only the number in it.

Each of these was a literal with nothing behind it until it was read. One of
them, `W_MIN`, guards every transistor the design builds: `devices.Sky130`
refuses a width below it, and the figure it refuses at was recalled from a
container session where the simulator said "could not find a valid modelname".
It turns out to be exactly right, which is the only reason everything measured
with it stands.
"""

from __future__ import annotations

import re

import pytest

import sky130

needs_pdk = pytest.mark.skipif(not sky130.pdk().is_dir(), reason="no process tree")

#: The core devices the design is built from.
CORE = (sky130.NFET, sky130.PFET)

#: A model card's width band, in metres as the models state it.
BAND = re.compile(r"\bwmin\s*=\s*([\d.eE+-]+).*?\bwmax\s*=\s*([\d.eE+-]+)", re.S)

#: Metres per micrometre: the models keep widths in the larger unit and this
#: project in the smaller.
PER_MICRON = 1e-6

#: One junction parameter as the PDK's symbol template states it: the name,
#: then the expression it is computed by.
TEMPLATE = re.compile(r"(?P<name>ad|as|pd|ps|nrd|nrs)=\\+\"expr\('(?P<expr>[^']+)'\)\\+\"")

#: Widths and finger counts to compare the expressions at. The finger counts
#: matter more than the widths: `ad` and `as` differ only in how the integer
#: division of the count rounds, so a single-finger device cannot tell the two
#: expressions apart and would pass a swap.
GEOMETRIES = ((1.0, 1), (0.42, 1), (2.0, 2), (5.0, 3), (0.5, 4))


def bands(device: str) -> list[tuple[float, float]]:
    """Every width band the device's model file declares, in micrometres."""
    text = sky130.fet_model(device).read_text()
    return [
        (float(lo) / PER_MICRON, float(hi) / PER_MICRON)
        for lo, hi in (m.groups() for m in BAND.finditer(text))
    ]


def expressions(device: str) -> dict[str, str]:
    """The junction expressions out of the PDK's own symbol for a device."""
    text = sky130.device_symbol(device).read_text()
    return {m["name"]: m["expr"] for m in TEMPLATE.finditer(text)}


@needs_pdk
def test_the_model_files_the_simulation_resolves_are_there():
    """Named so a moved tree is this, and not every bound disagreeing at once."""
    for device in CORE:
        assert sky130.fet_model(device).is_file(), f"{sky130.fet_model(device)} is not a file"
        assert sky130.device_symbol(device).is_file(), f"{sky130.device_symbol(device)}"


@needs_pdk
@pytest.mark.parametrize("device", CORE)
def test_the_narrowest_width_declared_is_the_one_the_netlister_refuses_below(device):
    """`W_MIN` against the models' own lowest band.

    Below this there is no card to select, so the simulator does not fall back
    -- it reports no model at all, which is how the figure was found in the
    first place. Read rather than recalled now, because a bound that is a
    literal is one a PDK bump moves silently.
    """
    found = bands(device)
    assert found, f"{sky130.fet_model(device).name} declares no width bands"
    assert min(lo for lo, _ in found) == pytest.approx(sky130.W_MIN)


@needs_pdk
@pytest.mark.parametrize("device", CORE)
def test_the_widest_width_declared_is_far_above_the_width_the_netlister_splits_at(device):
    """And so the finger split is a layout choice, not a modelling limit.

    `W_FINGER_MAX` is a band *edge*, which is why it looked like a bound. It is
    not one: the widest band reaches past a thousand micrometres, and a device
    at the MSB switch's 512 um resolves a model unsplit. Asserted here because
    the comment beside that constant said the opposite, and a wrong statement
    in the tree is how something comes to be believed -- this project has
    withdrawn two conclusions that began that way.

    What the split still buys is fidelity to a drawn device, since a wide
    switch really is laid out as fingers. That is a decision with a measured
    consequence -- each finger carries its own source and drain diffusions,
    which is where the leakage study's superlinear exponent comes from -- and
    it is not settled by this test. What is settled is that the models do not
    force it.
    """
    widest = max(hi for _, hi in bands(device))
    assert widest > 100 * sky130.W_FINGER_MAX
    assert sky130.W_FINGER_MAX < widest, "the models no longer reach past the split"


@needs_pdk
@pytest.mark.parametrize("device", CORE)
def test_the_junction_geometry_is_the_pdks_own_arithmetic(device):
    """Every term of `mosfet()` against the expression the PDK symbol states.

    This is the one check that holds `DIFF_EXT` to anything. The diffusion law
    beside it is measured in a simulator, but it is measured on the device
    *this* arithmetic netlists -- so both sides of that comparison carry the
    same extension, and it would agree just as well with a wrong one. Here the
    arithmetic is compared against the process's own, where a wrong extension
    has nowhere to hide.
    """
    stated = expressions(device)
    assert set(stated) == {"ad", "as", "pd", "ps", "nrd", "nrs"}, stated
    for w, nf in GEOMETRIES:
        ours = sky130.mosfet(w, 0.15, 1, nf=nf)
        for name, expr in stated.items():
            want = eval(  # noqa: S307 - the PDK's own expression, over numbers
                expr.replace("@W", repr(w)).replace("@nf", repr(nf)),
                {"__builtins__": {}, "int": int},
                {},
            )
            assert ours[name] == pytest.approx(want), f"{name} at W={w} nf={nf}"


@needs_pdk
@pytest.mark.parametrize("device", CORE)
def test_the_diffusion_extension_is_the_number_the_pdk_computes_with(device):
    """And that it is the only length in those expressions, so reading one
    number out of them is reading all of them."""
    lengths = {
        float(n) for expr in expressions(device).values() for n in re.findall(r"\d+\.\d+", expr)
    }
    assert lengths == {sky130.DIFF_EXT}


@needs_pdk
def test_the_smallest_vpp_is_the_smallest_the_process_ships():
    """`CAP_MIN_AREA_VPP` against the menu, which for this device is the rule.

    The VPP is not parametric: it comes as fixed drawn sizes whose dimensions
    are in their own names, so the smallest one shipped *is* the smallest that
    can be drawn. That makes a minimum area a real quantity here and a
    category error for the MiM beside it, which is parametric and bounded by a
    minimum width -- the distinction DD-16 had to make the hard way.
    """
    areas = sky130.vpp_areas()
    assert len(areas) > 10, f"only {len(areas)} VPP cells parsed; the naming may have changed"
    smallest = min(areas, key=lambda name: areas[name])
    assert areas[smallest] == pytest.approx(sky130.CAP_MIN_AREA_VPP)
    assert "01p8x01p8" in smallest, f"the smallest shipped VPP is now {smallest}"
