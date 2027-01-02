"""What the sky130 process is: the device names, the sizes it draws, and the
matching it gives.

Contract: every fact about the process that more than one layer needs is
declared here, once, and nothing here depends on anything else in the
repository. The model's statistics, the simulation's netlists and the
sandbox's experiments all take their process numbers from this module.
"""

from __future__ import annotations

import math
import os
import pathlib
import re
from dataclasses import dataclass

import numpy as np

MOSFET = r"sky130_fd_pr__[np]fet_01v8"
NFET = "sky130_fd_pr__nfet_01v8"
PFET = "sky130_fd_pr__pfet_01v8"
MIM = "sky130_fd_pr__cap_mim_m3_1"

#: Which variables say where the process is, and what to fall back on. Two of
#: them rather than one because the image sets `PDK` to a different process
#: and derives four more paths from it before anything of ours is sourced, so
#: a reader that spelled the name itself would read a different process's tree
#: and find most of what it was looking for. The fallback is a path that
#: cannot exist, so what a test guards on is the tree rather than the
#: variable: an empty variable and a machine without the process are the same
#: situation and should skip for the same reason.
PDK_ROOT, PDK_NAME = "PDK_ROOT", "PDK"
PDK_DEFAULT, PDK_NOWHERE = "sky130A", "/nonexistent"


def pdk() -> pathlib.Path:
    """The process's own tree, wherever this machine keeps it."""
    # `or` rather than a default, for both: the image exports these before
    # anything of ours is sourced, so the failure to expect is an empty value
    # and not an absent one -- and an empty one would make this a relative
    # path, which is a directory that exists wherever it is run from.
    root = os.environ.get(PDK_ROOT) or PDK_NOWHERE
    return pathlib.Path(root) / (os.environ.get(PDK_NAME) or PDK_DEFAULT)


def drc_magic() -> pathlib.Path:
    """The rule deck Magic checks a layout against."""
    return pdk() / "libs.tech/magic" / f"{pdk().name}.tech"


def drc_klayout() -> pathlib.Path:
    """The rule deck KLayout checks a layout against.

    The `_mr` one, which is what `sak-drc.sh` runs for both the front end and
    the back end. Named because the tree carries another KLayout deck beside
    it, `klayout/drc/{pdk}.lydrc`, that nothing in the flow runs -- see the
    capacitor rules below for why reading it instead is expensive.
    """
    return pdk() / "libs.tech/klayout/drc" / f"{pdk().name}_mr.drc"


#: The technology LEF, which is where the process states what a wire can
#: carry. Three corners ship; this is the pessimistic one, because every
#: other platform bound in this project is read as a bound -- a stripe that
#: holds at `__max` holds on every die.
_TECH_LEF_CORNER = "max"


#: The three corners the technology LEF ships, which are also the three
#: `resist` blocks of the Magic technology file, in this order.
TECH_LEF_CORNERS = ("nom", "max", "min")


def tech_lef(corner: str = _TECH_LEF_CORNER) -> pathlib.Path:
    """The technology LEF: metal sheet resistance and current limits.

    Not a rule deck. The DRC decks state no current rule at all -- checked,
    `grep` for current or electromigration in the Magic tech file returns
    nothing -- so a layout that melts is DRC clean, and this file is the only
    thing in the tree that says otherwise.
    """
    if corner not in TECH_LEF_CORNERS:
        raise KeyError(f"{corner} is not a LEF corner: {list(TECH_LEF_CORNERS)}")
    return pdk() / "libs.ref/sky130_fd_sc_hd/techlef" / f"sky130_fd_sc_hd__{corner}.tlef"


#: A layer's block in the LEF, and the three electrical numbers in it. The
#: file states resistance per square in ohms and both current limits in
#: milliamps per micrometre of width, each with the junction temperature it
#: holds at in a trailing comment.
_LEF_LAYER = re.compile(r"^LAYER\s+(\S+)\s*$(.*?)^END\s+\1\s*$", re.M | re.S)
_LEF_RPERSQ = re.compile(r"RESISTANCE\s+RPERSQ\s+([\d.]+)\s*;")
_LEF_DC = re.compile(r"DCCURRENTDENSITY\s+AVERAGE\s+([\d.]+)\s*;")
_LEF_RMS = re.compile(r"ACCURRENTDENSITY\s+RMS\s+([\d.]+)\s*;")
#: A cut states its resistance outright, where a metal states it per square.
#: The digits immediately after the keyword are what tell the two apart, so
#: this cannot match `RESISTANCE RPERSQ 0.056 ;` and a test says so.
_LEF_VIA_R = re.compile(r"RESISTANCE\s+([\d.]+)\s*;")


@dataclass(frozen=True)
class Conductor:
    """What a layer carries, as the technology LEF states it.

    `dc` and `rms` are milliamps per micrometre of drawn width for a metal
    layer, and milliamps outright for a via -- the file distinguishes the two
    only in a comment, so which one a name means is the caller's to know and
    `via_current_limit` is the accessor that says so.
    """

    layer: str
    ohm_per_square: float | None
    dc: float | None
    rms: float | None
    #: Ohms through ONE cut, for a via. A metal layer leaves it None and
    #: states `ohm_per_square` instead; the two never both appear, because
    #: the keyword is the same and only the digits after it differ.
    via_ohm: float | None = None


def conductors(corner: str = _TECH_LEF_CORNER) -> dict[str, Conductor]:
    """Every layer the technology LEF gives electrical properties for."""
    text = tech_lef(corner)
    if not text.exists():
        raise FileNotFoundError(f"the technology LEF is missing from {text}")
    found = {}
    for layer, body in _LEF_LAYER.findall(text.read_text()):
        ohm = _LEF_RPERSQ.search(body)
        dc = _LEF_DC.search(body)
        rms = _LEF_RMS.search(body)
        cut = None if ohm else _LEF_VIA_R.search(body)
        if not (ohm or dc or rms or cut):
            continue
        found[layer] = Conductor(
            layer=layer,
            ohm_per_square=float(ohm.group(1)) if ohm else None,
            dc=float(dc.group(1)) if dc else None,
            rms=float(rms.group(1)) if rms else None,
            via_ohm=float(cut.group(1)) if cut else None,
        )
    if not found:
        raise ValueError(
            f"{text} gave no layer any electrical property: the LEF's shape has "
            "changed and every current and resistance read from it is now a "
            "silent zero"
        )
    return found


def conductor(layer: str, corner: str = _TECH_LEF_CORNER) -> Conductor:
    """One layer's electrical properties, refused if the process has none."""
    found = conductors(corner)
    if layer not in found:
        raise KeyError(f"{layer} is not a conductor in {tech_lef(corner)}: {sorted(found)}")
    return found[layer]


def sheet_resistance(layer: str, corner: str = _TECH_LEF_CORNER) -> float:
    """Ohms per square of a metal layer."""
    value = conductor(layer, corner).ohm_per_square
    if value is None:
        raise ValueError(f"{layer} states no resistance per square")
    return value


def current_limit(layer: str) -> float:
    """Milliamps per micrometre of width a metal layer may average.

    The DC average rather than the RMS: a supply stripe carries a steady
    current, and the RMS figure is a little over twice this one, so taking it
    would double every width below.
    """
    value = conductor(layer).dc
    if value is None:
        raise ValueError(f"{layer} states no DC current density")
    return value


def via_current_limit(via: str) -> float:
    """Milliamps one cut of a via array may average.

    Same field as `current_limit`, different unit -- for a via the process
    states current outright rather than per micrometre, because a via's size
    is fixed and only the count varies.
    """
    value = conductor(via).dc
    if value is None:
        raise ValueError(f"{via} states no DC current density")
    return value


def via_resistance(via: str) -> float:
    """Ohms through one cut of a via, as the technology LEF states it.

    The companion to `via_current_limit`: that one says how much current a
    cut may carry before electromigration ends it, this one how much voltage
    it costs. A single cut under a wide stripe fails both at once and the
    second is the one with no margin at all -- 8 ohms at 20 mA is 160 mV,
    which is over this project's whole `V_PDN_DROP` budget in one cut.

    Corroborated rather than trusted: Magic's technology file states the same
    quantity in milliohms per contact, and `tech/tests/test_pdn_rules.py`
    holds the two together, the way met4's sheet resistance is held.
    """
    value = conductor(via).via_ohm
    if value is None:
        raise ValueError(f"{via} states no per-cut resistance")
    return value


def fet_model(device: str) -> pathlib.Path:
    """The model file the simulation resolves a core FET from.

    The `continuous` tree, because that is the one `sky130.lib.spice`'s own
    sections include -- the micro-binned `libs.ref` tree beside it is
    superseded, and its FET has 1980 model cards against this one's 48. A
    width bound read from the wrong tree is a different number.
    """
    return pdk() / "libs.tech/combined/continuous/models_fet" / f"{device}.spice"


def device_symbol(device: str) -> pathlib.Path:
    """The PDK's own schematic template for a device.

    It is an authority and not a convenience: its `template` carries the
    junction geometry a FET is netlisted with, as expressions, so both the
    arithmetic and the extension in it can be read back rather than recalled.
    """
    return pdk() / "libs.tech/xschem/sky130_fd_pr" / f"{device.removeprefix('sky130_fd_pr__')}.sym"


def vpp_models() -> list[pathlib.Path]:
    """Every vertical-parallel-plate capacitor the process ships.

    Unlike the MiM, which is parametric and bounded by a minimum *width*, the
    VPP comes as a fixed menu of drawn sizes whose dimensions are in their own
    names -- `cap_vpp_01p8x01p8` is 1.8 um square. So "the smallest VPP" is a
    real quantity for this device and a category error for the other one.
    """
    spice = pdk() / "libs.ref/sky130_fd_pr/spice"
    return sorted(spice.glob("sky130_fd_pr__cap_vpp_*.model.spice")) if spice.is_dir() else []


#: A VPP's drawn size, as its own name states it: `02p4x04p6` is 2.4 by 4.6
#: micrometres, the `p` standing in for the decimal point a filename cannot
#: carry.
VPP_SIZE = re.compile(r"cap_vpp_(\d+)p(\d+)x(\d+)p(\d+)_")


def vpp_areas() -> dict[str, float]:
    """Each shipped VPP's drawn area in square micrometres, by cell name."""
    areas = {}
    for path in vpp_models():
        found = VPP_SIZE.search(path.name)
        if found:
            w = float(f"{found[1]}.{found[2]}")
            h = float(f"{found[3]}.{found[4]}")
            areas[path.name.removesuffix(".model.spice")] = w * h
    return areas


#: The narrowest core device the PDK draws and has a model for, in
#: micrometres. Below it the simulator finds no model at all.
W_MIN = 0.42

#: The widest single finger a device is split into before it is netlisted.
#:
#: This is a *choice*, and the comment here used to say it was a limit: that
#: the models' bins cover a bounded range and anything wider is unmodelled.
#: They are bounded, at rather over a thousand micrometres -- this value is a
#: band edge, which is why it read like a bound. Measured: an nfet at the MSB
#: switch's 512 um resolves a model and solves unsplit, and only past the
#: widest band does it fail. `test_provenance` asserts the gap, so the claim
#: cannot be re-made.
#:
#: Splitting is kept because a wide switch really is drawn as fingers, and the
#: netlister's job is the device the layout will have. But it is not free and
#: it is not yet decided at this width: each finger carries its own source and
#: drain diffusions at the models' default geometry, where a drawn switch
#: shares them between neighbours, and that is where the leakage study's
#: superlinear exponent comes from. Settling it needs the drawn switch, so it
#: is an open question and not a constant with a reason.
W_FINGER_MAX = 5.0

#: Capacitor matching coefficient, percent-micrometres.
CAP_A_C = 0.47

#: Corners the capacitance models carry, lowest first.
CAP_CORNERS = ("low", "typical", "high")

#: What a MiM plate gives per unit of area, farads per square micrometre, and
#: how far the plate runs past the edge that was drawn, micrometres.
#:
#: The bias is positive and far from small -- more than a tenth of a
#: micrometre at every corner -- so at the smallest unit the process draws it
#: is worth a sixth of the value. A unit computed from its drawn area alone is
#: wrong by that much, and wrong by a different amount at each corner, because
#: the bias moves further between corners than the density does.
CAP_MIM_AREA = {"low": 1.78e-15, "typical": 2.00e-15, "high": 2.23e-15}
CAP_MIM_BIAS = {"low": 0.055, "typical": 0.150, "high": 0.245}

#: The unit capacitor's drawn area, square micrometres, per flavour. Matching
#: improves with area, so the smaller of these is the worst matching an array
#: is built to have.
#:
#: This is the project's choice and not the process's floor, which is lower:
#: the only size rule either running deck states for the MiM is a minimum
#: width, no deck states a minimum area, and the device's own model defaults
#: to a micrometre each way -- so a square a quarter of this is legal to draw
#: and matches half as well. The decision to draw it at this one is DD-16, and
#: the reasons are there rather than here because they are a balance across
#: several quantities and not a property of the process. In short: almost
#: nothing discriminates. The array fits interleaved at every candidate size,
#: matching is worth 0.0185 ENOB across the whole range and kT/C less, the
#: gradient is size-independent, and the two axes that could argue for more
#: area -- coupling onto the top plate and its parasitic -- cannot be
#: evaluated until a layout is extracted. Of what can be measured, the top
#: switch's charge and its off-state leakage both favour a *smaller* unit. So
#: this value is held rather than chosen: it is the size every measured result
#: in the repository was taken at. It stays
#: written as an area so that the test below holds it to the rule it has to
#: obey -- a minimum width -- rather than to a rule it invented.
CAP_MIN_AREA_MIM = 4.00
CAP_MIN_AREA_VPP = 3.24

#: What the process lets a MiM plate be drawn as, micrometres. The array is
#: a thousand of these and the pitch decides whether it fits the tile, so
#: these are the numbers the floorplan rests on.
#:
#: Read from the two decks the project's own DRC script runs -- Magic's
#: `{pdk}.tech` and KLayout's `{pdk}_mr.drc` -- because a layout has to be
#: clean to both, and where they state the same constraint differently the
#: stricter one is what is declared. The tree carries a third deck,
#: `klayout/drc/{pdk}.lydrc`, that the script never runs, and reading it
#: instead is the expensive mistake here: its capacitor rules name `m2` and
#: `via2` throughout where the device's plate is on `m3` and its contact is
#: `via3`, so every one of them is checking the metal below the right one. It
#: looks like the authority -- it is the deck named after the process, and its
#: numbers are mostly the same numbers.
#:
#: `MIM_METAL_SPACING` is the one worth distrusting, because the tree states
#: it three times and three ways: 0.14 in the unused deck's code, 0.5 in that
#: deck's own message and in the running deck's `capm.11`, and 1.34 in Magic.
#: What settles it is that the running deck also states the constraint a
#: second way, as 1.2 from the bottom plate (`capm.2b_a`), and the bottom
#: plate runs 0.14 past the plate -- so two independent expressions give 1.34
#: and only one gives 0.5. The strictest is also the corroborated one.
#:
#: `MIM_SIDE_MAX` is the exception to all of that, and is declared anyway: it
#: is `capm.6`, a real rule of the process, and the only deck that codes it is
#: the one nothing runs. So a plate drawn too large passes our own DRC, which
#: is the kind of gap worth a guard in arithmetic rather than a discovery at
#: submission. The array is nowhere near it; a bias network or a decoupling
#: capacitor drawn as one shape could be.
MIM_WIDTH_MIN = 1.0
MIM_SPACING = 0.84
MIM_PLATE_ENCLOSURE = 0.14
MIM_PLATE_SPACING = 1.2
MIM_METAL_SPACING = 1.34
MIM_SIDE_MAX = 20.0

#: Stream layer/datatype pairs for the MiM stack, and its contact rules.
MIM_GDS_BOTTOM = (70, 20)
MIM_GDS_PLATE = (89, 44)
MIM_GDS_CONTACT = (70, 44)
MIM_GDS_UPPER = (71, 20)
MIM_GDS_UPPER_LABEL = (71, 5)
#: Pin purpose on the upper metal. A *label* names a net; a *pin* declares it
#: a terminal of the cell, and Magic emits a `.subckt` only for a cell that has
#: them -- so a layout with labels alone extracts as a flat circuit with no
#: ports and LVS cannot run on it at all. Found by running LVS: the array was
#: fully and correctly labelled and netgen refused it.
MIM_GDS_UPPER_PIN = (71, 16)
MIM_CONTACT_SIDE = 0.2

#: via3, which is the same layer as `MIM_GDS_CONTACT` and deliberately so:
#: the running klayout deck resolves `via3_wildcard` to 70/44, and the MiM's
#: top-plate contact is an ordinary via3 that happens to land on `capm`
#: instead of on met3. So what makes a 70/44 square a capacitor terminal
#: rather than a metal3-to-metal4 via is only what is underneath it. Named
#: separately because a router asking for a via should not have to reach for
#: a constant called a capacitor contact, and because the two uses must not
#: be allowed to overlap.
VIA3_GDS = (70, 44)
METAL4_MIN_AREA = 0.240
LAYOUT_GRID = 0.005

#: Lower-metal routing and the via enclosures used on every side of a landing.
METAL1_GDS = (68, 20)

#: Metal1's pin and label purposes, mirroring metal2's. A label on the
#: *drawing* purpose is an annotation and nothing else -- the extraction
#: reports no port for it -- so naming a net takes a shape on the pin layer
#: and the text on the label layer, which is what the array already does.
#: Read from the PDK's own layer properties, where they are spelled
#: `met1.pin` and `met1.label`.
#: `m1.5`, metal1's enclosure of an mcon on two adjacent edges. Not li's
#: enclosure of a licon, which is 0.08 and a different rule for a different
#: layer -- using that one made a tie strip 0.33 um wide where the channel
#: it had to fit allowed 0.30.
METAL1_MCON_ENCLOSURE = 0.06

#: `m1.6`, the smallest metal1 shape the process will draw. The gencell's
#: own gate pads are 0.29 by 0.23 um -- 0.0667 um2 -- so a device placed
#: with its gate unconnected violates this twice over, once at each end of
#: the poly. It is a rule about the drawn shape and not about the net, so
#: the far pad has to be grown even though nothing will ever connect to it.
METAL1_MIN_AREA = 0.083

METAL3_PIN_GDS = (70, 16)
METAL3_LABEL_GDS = (70, 5)
METAL1_PIN_GDS = (68, 16)
METAL1_LABEL_GDS = (68, 5)
VIA1_GDS = (68, 44)
METAL2_GDS = (69, 20)
METAL2_LABEL_GDS = (69, 5)
METAL2_PIN_GDS = (69, 16)
VIA2_GDS = (69, 44)
VIA1_SIDE = 0.15
VIA2_SIDE = 0.2
VIA_LANDING_ENCLOSURE = 0.085
VIA2_METAL3_ENCLOSURE = 0.065
#: `m1.1`. The guard ring's strap is drawn at the li width rather than this,
#: which is wider and so encloses an mcon without needing `m1.4`'s enclosure
#: as a number -- that rule is a containment ("mcon periphery must be enclosed
#: by m1") and the deck states its only figure, `m1.4a`, for "specific cells".
METAL1_WIDTH_MIN = 0.14
METAL1_SPACING = 0.14

#: `m2.1`. Declared when the comparator's router needed a vertical run on
#: metal2; the array only ever used that layer at a trunk width it derived
#: from a via's enclosure, which is wider and so never asked what the floor is.
METAL2_WIDTH_MIN = 0.14
METAL2_SPACING = 0.14
MIM_VIA2_SPACING = 0.14

#: The upper metals the capacitor itself is built between, and the via that
#: stitches them. The array needed none of these while every dummy was left
#: floating: the tie is the first structure drawn on met3 or met4 that is not
#: part of a unit, so it is the first to owe them a spacing. Met3 carries the
#: device's own bottom plate and met4 its upper, which is why these are read
#: out of the deck rather than carried over from the lower-metal block above --
#: the numbers are not the same (0.3 against 0.14) and the plate rules in
#: `MIM_*` constrain the plate, not metal drawn beside it.
#:
#: `VIA3_SIDE` is one number for what the deck states as two, a minimum width
#: and a maximum length that are both 0.2: a via3 is square by rule, not by
#: choice, so a single constant is the honest spelling and the pair is checked.
#: Metal3 under its own name. `MIM_GDS_BOTTOM` is the same layer: met3 is the
#: MiM's bottom plate *and* an ordinary routing layer, and the array only ever
#: met it in the first role. One definition, two names, so a reader routing on
#: it does not have to know about capacitors.
METAL3_GDS = MIM_GDS_BOTTOM

#: Metal4 under its own name, for the same reason: `MIM_GDS_UPPER` is the
#: MiM's upper plate and the layer a block routes its buses on, and a
#: router has no capacitors in it.
METAL4_GDS = MIM_GDS_UPPER
METAL4_LABEL_GDS = MIM_GDS_UPPER_LABEL
METAL4_PIN_GDS = MIM_GDS_UPPER_PIN

METAL3_WIDTH_MIN = 0.3
METAL3_SPACING = 0.3
METAL4_WIDTH_MIN = 0.3
METAL4_SPACING = 0.3
VIA3_SIDE = 0.2
VIA3_SPACING = 0.2
VIA3_METAL3_ENCLOSURE = 0.06
VIA3_METAL3_ENCLOSURE_CORNER = 0.09
VIA3_METAL4_ENCLOSURE = 0.065
METAL3_MIN_AREA = 0.240

#: Spacing owed by metal wider than `WIDE_METAL_WIDTH`, which both upper metals
#: demand identically at 0.4. A tie rail around the perimeter is a long shape,
#: and a long shape is not a wide one -- these bind on width, so a rail at the
#: minimum width does not owe them. Declared because drawing a rail wide
#: enough to carry the whole ring's current is the obvious next change to
#: make, and it would cross this threshold without announcing it.
#:
#: The threshold is the one number here the two running decks disagree about,
#: by a single grid step: Magic asks 0.4 of metal wider than 3.005, and the
#: KLayout deck of metal wider than 3.0 -- which it states as a shape rather
#: than a number, `m3.sized(-1.5).sized(1.5)` surviving only where the metal
#: is twice 1.5 across. So a rail at exactly 3.0 violates one running deck and
#: not the other. The lower is declared, because the lower is the one that
#: fails on our own DRC instead of at whoever checks it next.
WIDE_METAL_WIDTH = 3.0
METAL3_WIDE_SPACING = 0.4
METAL4_WIDE_SPACING = 0.4

DIFF_EXT = 0.29

#: Resistance of the NMOS that holds the top plate at the common mode, ohms,
#: by corner. Measured, like the diffusion below, and for the same reason.
#:
#: It is quoted for one width and one level because both decide it: the level
#: a switch passes is the gate drive it does not get and the body effect it
#: does, so the same switch passing the supply's midpoint instead of this
#: design's common mode is several times worse. A resistance without its bias
#: beside it is not a number.
TOP_SWITCH_WIDTH = 8.0
TOP_SWITCH_PASSES = 0.5
TOP_SWITCH_OHMS = {"typical": 181.0, "worst": 344.0}

#: What a source or drain diffusion presents when its device is off, at zero
#: bias, in farads per micrometre of width and at the minimum channel length.
#: Together with the two below it is a depletion law.
#:
#: Measured, not read: the PDK's model cards state junction parameters the
#: compact model does not use directly, and a name that looks like the right
#: one carries a value that is not. What a node sees is what the simulator
#: builds, so that is what this is fitted to -- the device as the netlister
#: writes it, fingers and all, because a width written out whole is a
#: different device and answers a different question.
DIFFUSION_ZERO_BIAS = 9.1234e-16
DIFFUSION_POTENTIAL = 0.625
DIFFUSION_GRADING = 0.2906


def diffusion_capacitance(width: float, reverse_bias: float = 0.0) -> float:
    """What an off device's source or drain presents at this reverse bias.

    The quantity that matters where a diffusion sits on a node whose charge is
    the answer: it is not a fixed capacitance, and it is largest where the
    node comes closest to the body. Takes an array of biases as readily as
    one, so a curve of it and a single number come from one expression.
    """
    if width <= 0.0:
        raise ValueError(f"{width} um is not a width")
    bias = np.asarray(reverse_bias, dtype=float)
    if np.any(bias < 0.0):
        raise ValueError("a forward-biased diffusion conducts; it does not store")
    depletion = (1.0 + bias / DIFFUSION_POTENTIAL) ** -DIFFUSION_GRADING
    return DIFFUSION_ZERO_BIAS * width * depletion


def mim_capacitance(width: float, length: float, corner: str = "typical") -> float:
    """A MiM capacitor of this drawn size, in farads.

    The device's own expression, taken on the plate the process ends up with
    rather than the shape that was drawn.
    """
    if corner not in CAP_MIM_AREA:
        raise ValueError(f"{corner} is not one of {CAP_CORNERS}")
    bias = CAP_MIM_BIAS[corner]
    if width + bias <= 0.0 or length + bias <= 0.0:
        raise ValueError(f"{width} x {length} um leaves no plate once biased")
    return CAP_MIM_AREA[corner] * (width + bias) * (length + bias)


def mim_side() -> float:
    """The unit capacitor's drawn side, micrometres.

    Square, so the area is the whole of it. Here rather than at each of the
    handful of call sites, because it is one fact and the arithmetic that
    reads it is in three layers.
    """
    return math.sqrt(CAP_MIN_AREA_MIM)


def mim_min_area() -> float:
    """The smallest MiM plate the process will draw, square micrometres.

    The MiM is parametric, and the only size rule either running deck states
    for it is a minimum *width* -- asserted in `test_drc`, because the whole
    standing of `CAP_MIN_AREA_MIM` rests on it. So the smallest drawable plate
    is that width squared, and it is a quarter of the unit this project draws.
    The two are different quantities and were conflated once: a figure that
    takes the chosen unit for the process's floor claims every size between
    them cannot be made, which is four times too strict.
    """
    return MIM_WIDTH_MIN**2


def mim_unit(corner: str = "typical") -> float:
    """The unit capacitor this project draws, in farads.

    Not the smallest the process will draw, which this said until the claim
    was checked: the floor is `mim_min_area` and this is DD-16's choice, four
    times its area. Nothing measured here is wrong for having said otherwise
    -- the value never moved -- but the sentence was how a floor nobody had
    read came to be believed, twice.

    Square, because a unit that differs from its neighbours in shape differs
    from them in value: the bias acts on both dimensions, so two shapes of
    equal drawn area do not end up with equal plates.
    """
    side = mim_side()
    return mim_capacitance(side, side, corner)


def mim_pitch(side: float, shared: bool = False) -> float:
    """Centre to centre between two neighbouring units, micrometres.

    `shared` says whether the two sit on one bottom plate, which is what
    decides the answer and is not a property of the capacitors at all. Two
    units of the same branch are one net underneath, so the metal under them
    is one polygon and only the plates above it have to be apart (`capm.2a`,
    0.84). Two units of different branches are two nets, so the metal under
    them is two polygons that have to be apart as metal (`capm.2b`, 1.2), and
    each runs past its own plate by the enclosure the plate needs -- 1.48
    between the plates, a step three quarters again as wide.

    So a branch boundary costs area and a step inside a branch does not, which
    makes the cost a property of the placement rather than of the array.
    Row-major placement pays it a handful of times. A common-centroid scheme
    interleaves the branches on purpose and pays it at nearly every step: the
    placement that cancels a gradient is the one that spreads the array out,
    and the two are traded against each other rather than chosen separately.
    """
    if not MIM_WIDTH_MIN <= side <= MIM_SIDE_MAX:
        raise ValueError(
            f"{side} um is not a side the process draws a MiM at "
            f"({MIM_WIDTH_MIN} to {MIM_SIDE_MAX} um)"
        )
    if shared:
        return side + MIM_SPACING
    return side + max(MIM_SPACING, 2 * MIM_PLATE_ENCLOSURE + MIM_PLATE_SPACING)


def mim_row(units: int, side: float, shared: bool = False) -> float:
    """How far a row of that many units reaches, micrometres, plate to plate."""
    if units < 1:
        raise ValueError(f"{units} is not a row of units")
    return (units - 1) * mim_pitch(side, shared) + side


def mim_array_side(unit_count: int, ring: int = 1) -> int:
    """How many units lie along one side of the square block that holds them.

    Square because the unit is: the plate bias acts on both dimensions, so
    units of equal drawn area and unequal shape are of unequal value, and an
    array whose outline is square is the one whose gradient is shortest in
    both directions. Rounded up, because a part-filled row is still a row.

    The ring is dummies. A plate at the edge of an array is etched against
    open space and a plate inside one is etched against a neighbour, so the
    units that carry charge are the interior ones and the perimeter is there
    to be the neighbour. It is counted here because it is drawn, paid for in
    area, and easy to leave out of a budget precisely because it holds no
    charge.
    """
    if unit_count < 1:
        raise ValueError(f"{unit_count} units is not an array")
    if ring < 0:
        raise ValueError(f"a ring cannot be {ring} units wide")
    # Exact: ceil(sqrt(n)) in integers, where the float route rounds a perfect
    # square the wrong way and adds a row nothing goes in.
    return math.isqrt(unit_count - 1) + 1 + 2 * ring


def mim_ring_step(side: float, ring: int) -> float:
    """What the dummies around an array cost it, micrometres, both edges.

    Charged at the wider pitch whatever the branches inside do, and that is
    structural rather than a choice: a dummy carries no charge, so it is tied
    off somewhere of its own and is a different net from whichever branch it
    sits beside. Its bottom plate is therefore a separate polygon and the step
    across it is the metal one.

    Which is the whole of why a square array misses this tile. `shared` is a
    property of two neighbours and a ring has no branch to share with, so a
    figure that applied the narrow pitch to every step of a ringed array was
    describing an array nobody can place.
    """
    if ring < 0:
        raise ValueError(f"a ring cannot be {ring} units wide")
    return 2 * ring * mim_pitch(side, shared=False)


def mim_rows_within(height: float, side: float, ring: int = 1, shared: bool = False) -> int:
    """How many rows of units a strip of this height holds, dummies and the
    keep-away counted.

    Which is the question the tile actually asks, and it asks it because the
    array does not have to be square. Square is what makes a gradient
    shortest in both directions at once, and it is the shape to want where
    there is room for it; the strip the analog half gets is three times as
    wide as it is tall, so there is not. What fits is decided the short way,
    and the long way then has room to spare.

    The count is every row, the dummies included, so it is the number that
    goes on a drawing rather than the number that holds charge.

    Zero is a legitimate answer and is returned rather than refused: a strip
    too shallow for one row is a floorplan to change, and a caller that got a
    row it cannot draw would find out later and further away.
    """
    # The pitch first, so that a side the process will not draw is refused
    # whatever the height is: a strip too shallow for it would otherwise
    # answer zero, which reads as a floorplan problem rather than as the
    # geometry error it is.
    pitch = mim_pitch(side, shared)
    room = height - 2 * MIM_METAL_SPACING - side - mim_ring_step(side, ring)
    if room < 0.0:
        return 0
    return int(room // pitch) + 1 + 2 * ring


def mim_fit(
    unit_count: int,
    side: float,
    height: float,
    ring: int = 1,
    shared: bool = False,
) -> tuple[int, int, float] | None:
    """The array as the strip actually makes it: rows, units per row, and how
    far it reaches along the strip. `None` if the strip holds no row to put a
    unit in.

    This is the fit, and `mim_array_extent` beside it is a bound. The
    difference is the shape: that one is the array drawn square, which is what
    a gradient wants -- shortest in both directions at once -- and this one is
    the array drawn to the room there is. The strip is three times as wide as
    it is tall, so the height decides the rows and the length then follows,
    and the two answers are far enough apart to reverse a decision. They did:
    the square bound read against the strip height says the unit capacitor has
    to shrink, and the rows say every candidate size fits (DD-16).

    The reach includes the ring and the keep-away, so it is comparable
    against the die's width the way `mim_keep_out` output is. The rows count
    the dummies, so it is the number that goes on a drawing.
    """
    rows = mim_rows_within(height, side, ring=ring, shared=shared)
    interior = rows - 2 * ring
    if interior < 1:
        return None
    per_row = -(-unit_count // interior)  # ceil, in integers
    reach = mim_keep_out(mim_row(per_row, side, shared) + mim_ring_step(side, ring))
    return rows, per_row, reach


def mim_array_extent(unit_count: int, side: float, ring: int = 1, shared: bool = False) -> float:
    """The square block of units, how far it reaches, micrometres.

    `shared` describes the units that carry charge and nothing else: the ring
    around them is a net of its own and is charged at the wider pitch either
    way. So this is a bound and not a layout -- the narrow pitch assumes every
    branch boundary inside the array has been placed away from this axis,
    which is the most compact an array of several branches could be and is not
    what a scheme cancelling a gradient would draw.
    """
    return mim_row(mim_array_side(unit_count, ring=0), side, shared) + mim_ring_step(side, ring)


def mim_keep_out(extent: float) -> float:
    """The same block plus the room unrelated metal has to leave around it.

    What a floorplan has to find, as against what the array measures. A power
    stripe over or beside the array is unrelated metal, and the rule holds it
    off every plate -- so the array's own extent is not the number that has to
    fit, and the difference is most of three micrometres.
    """
    if extent <= 0.0:
        raise ValueError(f"{extent} um is not a block")
    return extent + 2 * MIM_METAL_SPACING


def mosfet(w: float, length: float, mult: int = 1, nf: int = 1) -> dict[str, float]:
    """Core FET parameters, with junction geometry derived from the width.

    The PDK wrapper draws its mismatch terms against the geometry it is called
    with, so width and length belong on the subcircuit call.
    """
    return {
        "L": length,
        "W": w,
        "nf": nf,
        "ad": int((nf + 1) / 2) * w / nf * DIFF_EXT,
        "as": int((nf + 2) / 2) * w / nf * DIFF_EXT,
        "pd": 2 * int((nf + 1) / 2) * (w / nf + DIFF_EXT),
        "ps": 2 * int((nf + 2) / 2) * (w / nf + DIFF_EXT),
        "nrd": DIFF_EXT / w,
        "nrs": DIFF_EXT / w,
        "sa": 0,
        "sb": 0,
        "sd": 0,
        "mult": mult,
    }


#: The substrate guard ring's layers and rules (DD-13), read out of the decks
#: rather than recalled -- and read out of *two*, because the running KLayout
#: deck does not code all of them. It states tap width, difftap spacing, li,
#: mcon and psdm width/spacing; it states no licon width, no licon spacing and
#: no psdm enclosure of tap. Magic carries those, so each constant below names
#: the deck that is its authority. This is the same three-ways-shipped trap
#: `MIM_METAL_SPACING` records, met on a different layer.
#:
#: Layer numbers are Magic's `cifoutput` section, which is what actually
#: writes GDS, cross-checked against the KLayout deck's own `input()` calls
#: where it declares them (tap and licon agree).
TAP_GDS = (65, 44)
DIFF_GDS = (65, 20)
PSDM_GDS = (94, 20)
LICON_GDS = (66, 44)
LI_GDS = (67, 20)
LI_PIN_GDS = (67, 16)
MCON_GDS = (67, 44)
NWELL_GDS = (64, 20)

#: KLayout `difftap.1_b` / `difftap.1_c`, and `difftap.3`.
TAP_WIDTH_MIN = 0.15
DIFFTAP_SPACING = 0.27

#: `licon.1`, the contact's own side, which both decks state and agree on.
LICON_SIDE = 0.17

#: `licon.2`, contact to contact, which only Magic states.
LICON_SPACING = 0.17

#: `licon.7`, how far a *p-tap* must overlap its own contact, "in one
#: direction". Twice `licon.5c`'s 0.04/0.06, which is the same quantity for
#: *diffusion* and the wrong row for a guard ring -- both are in Magic and
#: picking the wrong one is what Magic's DRC caught, having been printed in
#: the same table it was picked from. Only Magic states either.
LICON_TAP_ENCLOSURE = 0.12

#: `via.5a`, metal2's enclosure of a via1 on two adjacent edges. Magic states
#: the same constraint as `met2.4`/`met2.5` and more loosely (0.03 in one
#: direction); the stricter is the corroborated one, as with `capm.11`.
VIA1_METAL2_ENCLOSURE = 0.085

#: The rest of the via1 and via2 stacks, for routing above metal1.
#:
#: Note what the "2 adjacent edges" rules mean, because reading them as
#: all-round costs a layout: `via.5a` and `m2.5` require 0.085 on one
#: horizontal *and* one vertical edge, with `via.4a`/`m2.4`'s 0.055
#: elsewhere. So the smallest legal landing pad is not 0.15 + 2*0.085 and
#: not 0.15 + 2*0.055 either -- it is 0.15 + 0.085 + 0.055 a side.
VIA1_METAL1_ENCLOSURE = 0.055
VIA1_METAL1_ENCLOSURE_ADJACENT = 0.085
VIA1_METAL2_ENCLOSURE_MIN = 0.055
VIA1_SPACING = 0.17

VIA2_SPACING = 0.20
VIA2_METAL2_ENCLOSURE = 0.04
VIA2_METAL3_ENCLOSURE_ADJACENT = 0.085

#: `via2.4a`, metal2's enclosure of a via2 on two adjacent edges. Only
#: Magic states it, and as a difference: `surround v2/m2 45 directional`
#: against `via2.4`'s 0.04. The klayout deck has no such rule, so reading
#: only that deck gives 0.04 and a landing pad 0.09 um too small -- which
#: is exactly the mistake the via1 stack invited and this one repeated.
VIA2_METAL2_ENCLOSURE_ADJACENT = 0.085

#: Metal3 is coarse next to metal2 -- more than twice the width and spacing
#: and three times the area -- which is what decides how many trunks fit
#: over the block rather than any clearance between the rows. Its width and
#: spacing are declared above, with the MiM that shares the layer, and so
#: is its minimum area as `METAL3_MIN_AREA`.
METAL2_MIN_AREA = 0.0676


def via1_landing() -> float:
    """The smallest square metal1 pad a via1 may sit in."""
    return VIA1_SIDE + VIA1_METAL1_ENCLOSURE + VIA1_METAL1_ENCLOSURE_ADJACENT


def via2_landing() -> float:
    """The smallest square metal2 pad a via2 may sit in."""
    return VIA2_SIDE + 2 * VIA2_METAL2_ENCLOSURE


#: KLayout `li.1`, `li.3`, `li.5` (two adjacent edges) and `li.6`.
LI_WIDTH_MIN = 0.17
LI_SPACING = 0.17
LI_LICON_ENCLOSURE = 0.08
LI_AREA_MIN = 0.0561

#: KLayout `ct.1_a` and `ct.2`. `ct.4` is a containment rule, not a number:
#: every mcon must be covered by li.
MCON_SIDE = 0.17
MCON_SPACING = 0.19

#: KLayout `psdm.1` / `psdm.2` in the periphery, and the enclosure of tap,
#: which only Magic states -- `bloat-or allpactivetap * 125`, in the rule that
#: generates PSDM from the tap layer. A hand-built GDS draws psdm itself, so
#: this is the number that sizes the ring: the implant, not the tap.
PSDM_WIDTH_MIN = 0.38
PSDM_SPACING = 0.38
PSDM_TAP_ENCLOSURE = 0.125

#: Magic, `cifmaxwidth tap_missing_licon 0 bend_illegal`: `licon.16`, every tap
#: must be contacted. A design constraint and not a dimension -- the ring
#: cannot be a bare tap rectangle with contacts only at its corners.
TAP_MUST_BE_CONTACTED = True

#: The n-side of the same stack, for a PMOS row's well ring. Every dimension
#: is the p-side's: `licon.1` and `licon.7` are literally the same rules --
#: Magic states each twice, once worded for a P-tap and once for an N-tap, at
#: the same figure -- and nsdm's width, spacing and enclosure of the tap match
#: psdm's to the digit, the last of them read from the same kind of
#: `bloat-or` in Magic's layer generation. So the ring is one piece of
#: geometry with the implant swapped, which is why `rings.py` takes the
#: implant as an argument rather than carrying two copies.
NSDM_GDS = (93, 44)
NSDM_WIDTH_MIN = 0.38
NSDM_SPACING = 0.38
NSDM_TAP_ENCLOSURE = 0.125

#: `nwell.1` and `nwell.2a`. The spacing rule reads "merged if less", so two
#: wells nearer than this are one well and not a violation -- which is what
#: lets a row of pfets, each carrying its own well from the gencell, come out
#: as a single well without anything being drawn to join them.
NWELL_WIDTH_MIN = 0.84
NWELL_SPACING = 1.27

#: `nwell.4`, "All nwells must contain metal-connected N+ taps". A
#: containment rule and not a dimension, like `TAP_MUST_BE_CONTACTED`: it is
#: why a PMOS row's ring is required rather than advisable, and why dropping
#: the gencell's per-device `guard` obliges us to put one back around the row.
NWELL_NEEDS_A_TAP = True

#: `diff/tap.10`, how far the well must surround the n+ tap inside it. Only
#: Magic states it, as a `surround` rather than a spacing. Distinct from
#: `NSDM_TAP_ENCLOSURE` and larger: the implant hugs the tap, the well has to
#: contain both. Using the implant's figure for the well is what the first
#: ring here did, and the rule caught it.
NWELL_TAP_ENCLOSURE = 0.18

#: `diff/tap.11`, how far a p+ substrate tap must stay from an n-well. Only
#: Magic states it. It is what decides how far apart two rows of opposite
#: flavour sit once each has a ring: the gap holds the p-ring, this spacing
#: and the well's own overhang, and sizing it as a bare well-to-well spacing
#: put a p-tap 0.045 um *inside* the n-well.
PTAP_NWELL_SPACING = 0.13


def guard_ring_width() -> float:
    """The narrowest a contacted p+ substrate ring can be drawn, in um.

    Three stacked shapes each have to be wide enough and the widest wins: the
    tap around its contact, the li around the same contact, and the implant
    around the tap. The implant is the one that binds -- psdm has a 0.38
    minimum of its own *and* must overhang the tap by `PSDM_TAP_ENCLOSURE`
    either side, and the second of those is what decides it.

    Each shape is sized by its own layer's rule, which is the part that was
    wrong first: the tap was sized with li's overhang of the contact. The
    three maxima are written out rather than collapsed so that a reader can
    see which rule sizes which shape.
    """
    tap = max(TAP_WIDTH_MIN, LICON_SIDE + 2 * LICON_TAP_ENCLOSURE)
    li = max(LI_WIDTH_MIN, LICON_SIDE + 2 * LI_LICON_ENCLOSURE)
    implant = max(PSDM_WIDTH_MIN, tap + 2 * PSDM_TAP_ENCLOSURE)
    return max(tap, li, implant)
