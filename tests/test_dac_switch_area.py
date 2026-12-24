"""How big the DAC switch block is, and against which density that is judged.

`.claude/CLAUDE.md` closed the floorplan question for this block on two
figures -- "4,095 switch fingers" and "4,498 um2 of bare drawn device" -- and
on one density factor, the comparator's 6.726x. None of the three was held by
anything. The figures appeared in that file and nowhere else in the tree, and
the factor came from a matched analog block with its own rings and routing
channel, which is not what a binary switch row is.

So this file states the block's size from the netlist the benches build, and
states the density from the one switch row the project has actually drawn.
Both are the quantities the floorplan decision turns on, and until now neither
could disagree with a sentence.

What it deliberately does *not* do is pick the metric. Three are computed and
they do not agree -- the spread is the result, because a single factor taken
from one block is what the withdrawn arithmetic was built on.
"""

from __future__ import annotations

import sys

import pytest

sys.path[:0] = ["tech", "reference", "model", "sim", "layout"]

import analog  # noqa: E402
import comparator_layout  # noqa: E402
import devices  # noqa: E402
import template  # noqa: E402

#: The input switch block as its generator drew it, micrometres
#: (`scripts/input-switch-layout.py`, which prints this as its `drawn:` line).
#: The only block in this project that is a *binary switch row* and exists:
#: same flavours, same unit widths, same fold into fingers as the DAC
#: switches, five DRC decks clean and netgen matching uniquely.
DRAWN_INPUT_SWITCHES = (111.94, 80.32)

#: The comparator, for contrast. Its footprint is the written GDS's bounding
#: box; its channel area is computed from `strongarm.subckt` on the same basis
#: as every other block here.
#:
#: **`COMPARATOR_DEVICE_UM2 = 128.7` used to sit here and reproduces from
#: nothing.** It was read out of the DAC finding, which pairs it with the
#: comparator's footprint for a density of 6.726x. The comparator's bare
#: channel area is **10.500 um2** -- 17 single-finger devices, 32.000 um of
#: channel width -- so on the basis the docstring below states, the block is
#: **82.44x**, not 6.73x. 128.7 is not the channel area, not the channel width,
#: and not the drawn cell total.
DRAWN_COMPARATOR_UM2 = 25.770 * 33.595
COMPARATOR_CHANNEL_UM2 = 10.500

#: The rectangle the array and the comparator leave, from the DAC finding.
#: Two rectangles were summed into one there once; this is the larger of the
#: two, which is the only one a block could sit in.
FREE_RECTANGLE_UM2 = 3728.6


def block(name: str, lines, ports) -> tuple:
    return comparator_layout.devices_from(
        f".subckt {name} {' '.join(ports)}\n" + "\n".join(lines) + "\n.ends\n"
    )


@pytest.fixture(scope="module")
def scheme():
    return analog.NonOverlap(devices=devices.Sky130("tt"))


@pytest.fixture(scope="module")
def dac(scheme):
    return block(
        "dac_switches", analog.dac_switch_devices(scheme=scheme), analog.dac_switch_terminals()
    )


@pytest.fixture(scope="module")
def insw(scheme):
    return block(
        "input_switches",
        analog.input_switch_devices(scheme=scheme),
        analog.input_switch_terminals(),
    )


def fingers(ds) -> int:
    return sum(d.drawn_fingers for d in ds)


def channel_width(ds) -> float:
    return sum(d.total_width for d in ds)


def channel_area(ds) -> float:
    return sum(d.total_width * d.length for d in ds)


def test_the_dac_blocks_size_is_the_netlists_and_not_a_remembered_figure(dac):
    """The three numbers the floorplan arithmetic needs, from the circuit.

    The record carried 4,095 fingers and 4,498 um2. Neither reproduces: the
    netlist has 2,437 fingers and 428.4 um2 of channel, and the device count
    the record gives beside them -- 205 lines -- is exactly right, so the two
    figures were computed over the right block and are still not its size.
    """
    assert len(dac) == 205, f"{len(dac)} device lines where DD-18's block has 205"
    assert fingers(dac) == 2437, f"{fingers(dac)} fingers"
    assert channel_width(dac) == pytest.approx(2856.0, abs=0.5)
    assert channel_area(dac) == pytest.approx(428.4, abs=0.5)


def test_the_widest_device_is_the_one_dd18_names(dac):
    """The control: that this is DD-18's block and not some other netlist.

    DD-18 says the taper runs out to "512 um on the MSB's PMOS". If the
    netlist above were being read wrongly -- a multiplier dropped, a branch
    missed -- that number is the one that would move, because it is the
    largest and the most structural. It is also why the figures above can be
    trusted against a sentence that disagrees with them.
    """
    widest = max(d.total_width for d in dac)
    assert widest == pytest.approx(512.0), f"the widest device is {widest} um, not DD-18's 512"


def test_no_blocks_density_transfers_to_another_blocks_density(insw):
    """Why a borrowed density factor is the wrong instrument, in either direction.

    **This test asserted the opposite and was wrong, and how it passed is the
    point.** It read the comparator's device area as 128.7 um2 out of the DAC
    finding, divided the footprint by it to get 6.726x, and then asserted the
    quotient was 6.73 -- arithmetic on its own input, which cannot fail. The
    comparator's bare channel area is 10.500 um2, so on the stated basis the
    block is 82.44x and is *looser* than the switch row's 39.0x, not 5.8 times
    denser. Every conclusion that rested on the direction was back to front.

    What survives is the thing the error was reaching for: these two blocks
    differ by more than a factor of two on a quantity they were being treated
    as sharing, so **no single density carries from one block to another** and
    an estimate built by borrowing one says more about the lender than the
    borrower. A floor computed from the process rules is what settles the DAC
    block's size; it needs no transfer at all.
    """
    row = (DRAWN_INPUT_SWITCHES[0] * DRAWN_INPUT_SWITCHES[1]) / channel_area(insw)
    comparator = DRAWN_COMPARATOR_UM2 / COMPARATOR_CHANNEL_UM2

    assert row == pytest.approx(39.0, abs=0.5), f"the drawn switch row measures {row:.3f}x"
    assert comparator == pytest.approx(82.4, abs=0.5), (
        f"the comparator measures {comparator:.2f}x on the basis this file states"
    )
    assert comparator > 2 * row, (
        f"the comparator ({comparator:.1f}x) and the switch row ({row:.1f}x) no longer "
        "differ by more than a factor of two, so a shared density factor might be "
        "defensible after all -- which would make this test's whole argument stale"
    )

    # The control, and the part that would have caught the original: the
    # withdrawn constant must not reproduce from any basis in the block, or it
    # was a real quantity and this correction is the mistake.
    bogus = DRAWN_COMPARATOR_UM2 / 128.7
    assert bogus == pytest.approx(6.73, abs=0.01), "128.7 is where 6.726x came from"
    assert COMPARATOR_CHANNEL_UM2 != pytest.approx(128.7, rel=0.1), (
        "128.7 is within a tenth of the measured channel area after all, so it was "
        "not unreproducible and the paragraph above owes the record a retraction"
    )


def test_the_lumped_block_misses_the_free_rectangle_on_every_switch_row_metric(dac, insw):
    """The conclusion that survives the correction, and the margin that does not.

    Two independent ways to carry a density across from the drawn row: per
    finger, and per micrometre of channel width. Only two, and not the three
    it looks like -- every device in both blocks is drawn at the same gate
    length, so area per square micrometre of channel is the per-width metric
    with a constant folded in and gives the same answer to the digit. A third
    reading would have to come from a different block, which is what the
    withdrawn arithmetic did when it borrowed the comparator's.

    Both say the lumped block misses: 10,699 um2 per finger and 16,718 um2 per
    micrometre of width, against 3,728.6 um2 free. So the finding's conclusion
    holds and the distributed form DD-13 asks for is still undrawn.

    What does not hold is the margin. At the figures the record used it was
    roughly 8x; measured it is 2.9x to 4.5x, which is inside the range a 20 um
    change in the digital split would cover. That is Joseph's call and this
    test does not make it -- it fails if the gap ever closes, which is when
    the question becomes live.
    """
    drawn = DRAWN_INPUT_SWITCHES[0] * DRAWN_INPUT_SWITCHES[1]
    estimates = {
        "per finger": drawn / fingers(insw) * fingers(dac),
        "per um of channel width": drawn / channel_width(insw) * channel_width(dac),
    }
    for metric, area in estimates.items():
        assert area > FREE_RECTANGLE_UM2, (
            f"by {metric} the lumped DAC block is {area:.0f} um2 against "
            f"{FREE_RECTANGLE_UM2} um2 free -- it now fits, and the finding that "
            "sends it to the array edge needs re-reading"
        )

    worst = max(estimates.values()) / FREE_RECTANGLE_UM2
    best = min(estimates.values()) / FREE_RECTANGLE_UM2
    assert 2.5 < best < 5.0 and worst < 6.0, (
        f"the shortfall is {best:.1f}x to {worst:.1f}x, outside the band this was "
        "measured in -- either the block or the drawn row changed size"
    )


#: What the record says the free region becomes if the digital half gives up
#: 20 um of the ~50 um its one successful harden left in reserve (it closed at
#: 80 um against a declared 130). Quoted there as not closing the gap, which
#: was true of the withdrawn 30,000 um2 estimate.
FREE_AT_110_UM2 = 12152.0


def test_twenty_micrometres_of_the_digital_reserve_is_now_the_marginal_quantity(dac, insw):
    """Why the split is a live question again rather than a settled one.

    Not a recommendation: the two metrics disagree about whether 110 um would
    be enough, which is precisely why this is Joseph's decision and not an
    arithmetic result. What the test holds is that they disagree -- if they
    ever agree, the question has an answer and this test says so by failing.
    """
    assert template.DIGITAL_HEIGHT == 130.0, (
        "the split moved; every figure in this file is against the 130 um one"
    )

    drawn = DRAWN_INPUT_SWITCHES[0] * DRAWN_INPUT_SWITCHES[1]
    per_finger = drawn / fingers(insw) * fingers(dac)
    per_width = drawn / channel_width(insw) * channel_width(dac)

    assert per_finger < FREE_AT_110_UM2 < per_width, (
        f"the two metrics now agree about a 110 um digital half "
        f"({per_finger:.0f} and {per_width:.0f} um2 against {FREE_AT_110_UM2} free), "
        "so whether that split is enough has become a measurement rather than a call"
    )
