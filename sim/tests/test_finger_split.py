"""What the netlister's finger split costs, as arithmetic on the PDK's own terms.

A device wider than a model bin is netlisted as that many separate
single-finger devices. The models do not require this -- their widest band
reaches past a thousand micrometres, which `tech/tests/test_provenance`
asserts -- so it is a choice, made so that a wide switch is netlisted the way
it will be drawn.

It is only half the way it will be drawn. A drawn multi-finger device shares a
diffusion between adjacent fingers, and the PDK models that: `nf` is forwarded
to the transistor, and the junction terms it computes carry `int((nf+1)/2)`
regions rather than `nf`. Separate devices share nothing, so every finger pays
for both of its own.

These need no simulator, so they run wherever the suite does. What the extra
junction is worth in current is measured, and lives with the leakage study.
"""

from __future__ import annotations

import math
import re

import pytest

import sky130
from devices import Sky130, instance

#: A gate length the switches use.
LENGTH = 0.15

#: Widths that need more than one finger, spanning the block: the top switch,
#: the middle of the DAC's taper, and the MSB's reference switch.
SPLIT_WIDTHS = (8.0, 16.0, 32.0, 64.0, 512.0)

#: What the penalty tends to as fingers are added, and how close the widest
#: device in the block gets. `nf / int((nf+1)/2)` -> 2 from below.
PENALTY_LIMIT = 2.0


def junction(line: str) -> float:
    """The source and drain junction area one instance line totals, um2."""
    terms = dict(re.findall(r"(\w+)=([\d.eE+-]+)", line))
    copies = float(terms["m"])
    return (float(terms["ad"]) + float(terms["as"])) * copies


def as_drawn(width: float) -> str:
    """The same total width as one multi-finger device, diffusions shared."""
    fingers = math.ceil(width / sky130.W_FINGER_MAX)
    return instance(sky130.NFET, "sw", "d", "g", "s", "0", width, LENGTH, 1, nf=fingers)


@pytest.mark.parametrize("width", SPLIT_WIDTHS)
def test_the_split_gives_every_finger_its_own_diffusions(width):
    """The netlister's construction against the drawn one, at the same width.

    Not a subtlety: the benches have been measuring a switch with about twice
    the junction the laid-out device will have. Which direction that is safe in
    depends on the quantity -- it overstates leakage and junction charge, and
    understates nothing -- but it is not a small correction and it is the
    reason the leakage study's exponent is not to be trusted.
    """
    netlisted = junction(Sky130().nmos("sw", "d", "g", "s", "0", width, LENGTH))
    drawn = junction(as_drawn(width))
    assert netlisted > drawn
    assert netlisted / drawn < PENALTY_LIMIT
    # The split is real at these widths, or the comparison is of a device with
    # itself -- which would pass the two assertions above by equality.
    assert math.ceil(width / sky130.W_FINGER_MAX) > 1


def test_the_penalty_grows_with_the_finger_count_towards_two():
    """And so it is worst exactly where the design's widest switches are.

    A reader who expects a fixed factor picks the wrong one: at the top switch
    it is a third, at the MSB's reference switch it is nearly double.
    """
    penalties = [
        junction(Sky130().nmos("sw", "d", "g", "s", "0", w, LENGTH)) / junction(as_drawn(w))
        for w in SPLIT_WIDTHS
    ]
    assert penalties == sorted(penalties), penalties
    assert penalties[0] == pytest.approx(4 / 3, rel=1e-3)
    assert penalties[-1] == pytest.approx(PENALTY_LIMIT, rel=0.02)
    assert penalties[-1] < PENALTY_LIMIT


def test_a_device_inside_one_bin_is_not_split_and_pays_nothing():
    """The control: the comparison has to be able to come out at one.

    Every assertion above is that a ratio exceeds one, so a test that only
    ever looked at split devices could not tell a real penalty from a bug that
    inflated every junction. Below a bin's width the two constructions are the
    same device and the ratio is exactly one.
    """
    width = sky130.W_FINGER_MAX / 2
    assert math.ceil(width / sky130.W_FINGER_MAX) == 1
    netlisted = junction(Sky130().nmos("sw", "d", "g", "s", "0", width, LENGTH))
    assert netlisted == pytest.approx(junction(as_drawn(width)))
