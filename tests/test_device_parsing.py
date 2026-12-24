"""What a netlist line says a transistor is, against what the layout draws.

The quantity under test is the one that has already cost this project a
wrong answer once: a device too wide for the PDK's model bins comes back
from the netlister as several copies, and the copies live in SPICE's `m`
rather than in `W`. M3 Step 6 found that as a 512-unit reference switch
netlisting as a single unit; this is the same arithmetic at the other end
of the flow, where a reader that takes `W` alone draws a fraction of the
device and draws it cleanly -- DRC has no opinion about how wide a
transistor ought to be, and LVS compares the layout against a netlist read
by the same halved reader, so both gates agree with each other and with
nothing else.

The comparator never exercised it: every one of its devices is `m=1`. The
top switch is the first device here whose width the netlister had to split,
which is why the test arrives with the block that needs it.
"""

import dataclasses
import os
import pathlib
import shutil

import pytest

import analog
import comparator_layout as layout
import devices as device_library


@pytest.fixture(scope="module")
def sky130_switch():
    scheme = analog.NonOverlap(devices=device_library.Sky130("tt"))
    return layout.devices_from("\n".join(analog.top_switch_devices(scheme)))


def test_the_top_switch_carries_its_whole_width(sky130_switch):
    """8 um of channel, however many copies the netlister needed to say it.

    `MosSwitches.w_top` is the circuit's figure and the acceptance is
    measured at it; `SKY130_W_FINGER_MAX` is why the netlist cannot state it
    in one device. The product is the invariant, and it is asserted against
    the circuit's own constant rather than against 8.0 written again here.
    """
    (switch,) = sky130_switch
    assert switch.total_width == pytest.approx(analog.MosSwitches().w_top)


def test_a_split_device_is_not_read_as_one_copy(sky130_switch):
    """The control: this device really is split, so the test above can fail.

    Without this, `total_width` agreeing with `w_top` would also pass for a
    netlister that never split anything -- the assertion would be `w == w`
    and the multiplier would be untested. The project's rule is that a
    measurement has to be able to fail; here that means showing the two
    readings differ.
    """
    (switch,) = sky130_switch
    assert switch.m > 1, "the netlister no longer splits the top switch"
    assert switch.w < switch.total_width


def test_the_multiplier_is_read_from_the_line():
    """Parsing, against a line stating a multiplier and fingers at once.

    The literal and its expected parse are one fact on one line, which is
    the convention this repository's parser tests already keep.
    """
    line = "Xwide d g s b sky130_fd_pr__nfet_01v8 L=0.15 W=4 nf=3 ad=1.16 as=1.16 mult=2 m=2"
    (device,) = layout.devices_from(line)
    assert (device.w, device.nf, device.m) == (4.0, 3, 2)
    # 8 um, not 24: `W` is the total and `nf` subdivides it, so only `m`
    # multiplies. The first version of this test asserted 24 -- the drawing
    # convention applied to a netlist -- and passed, which is how a wrong
    # statement in a committed test comes to be believed.
    assert device.total_width == pytest.approx(8.0)
    # The geometry carries that same channel the other way round: six fingers
    # of 1.333 um is 8 um, because Magic's `w` is per finger.
    assert device.drawn_fingers == 6
    assert device.finger_width * device.drawn_fingers == pytest.approx(device.total_width)


def test_the_two_width_conventions_are_opposite():
    """SPICE's W against Magic's w, which are not the same quantity.

    Measured rather than recalled. In ngspice at a fixed W=12 the drain
    current moves 0.8% between nf=1 and nf=3 (1.47339 to 1.46102 mA), so W is
    the whole channel; in Magic a cell of w=4 by nf=2 measures 8 um of
    channel, so w is one finger's. Handing Magic the netlist's W draws `nf`
    times too much channel, and draws it DRC-clean.

    The control is that the two differ at all: a device with nf=1 cannot tell
    them apart, which is every device the netlister emits today and is why
    this needs a constructed case.
    """
    spice_w, fingers = 12.0, 3
    device = layout.Device(
        name="probe",
        kind="n",
        w=spice_w,
        length=0.15,
        nf=fingers,
        nets=("d", "g", "s", "b"),
        m=1,
    )
    assert device.total_width == pytest.approx(spice_w)
    assert device.finger_width == pytest.approx(spice_w / fingers)
    assert device.finger_width != pytest.approx(device.w), (
        "this device cannot distinguish the conventions, so the test is vacuous"
    )


def test_the_comparator_is_unaffected():
    """Every device in the latch is one copy, so nothing there moves.

    The reason this defect survived to be found by the switches, stated as
    a test so that a future sizing change which splits a latch device says
    so here rather than silently redrawing the measured block.
    """
    import strongarm

    netlist = strongarm.subckt(strongarm.DESIGNED, device_library.Sky130("tt"))
    for device in layout.devices_from(netlist):
        assert device.m == 1, f"{device.name} is split; the comparator layout assumes it is not"
        assert device.total_width == pytest.approx(device.w)


needs_magic = pytest.mark.skipif(
    # `PDK_ROOT` has to *exist*, not merely be set. The repository's own
    # way of checking a guard is to run with `PDK_ROOT=/nonexistent`,
    # which is a truthy string -- so a guard that only asks whether the
    # variable is present cannot be checked by the one probe that is
    # meant to check it, and these tests failed that probe rather than
    # skipping.
    not (
        os.environ.get("PDK_ROOT")
        and pathlib.Path(os.environ["PDK_ROOT"]).exists()
        and shutil.which("magic")
    ),
    reason="Magic and the sky130 tech file are needed to generate a device",
)


@needs_magic
def test_a_split_device_selects_the_whole_width_cell(sky130_switch):
    """Magic's own geometry, measured, against what the netlist asked for.

    What this checks is *which cell* is selected, and that is all it checks.
    A fingered cell does not deliver its width until its alternating
    diffusions are strapped -- `nf=2` extracts as two transistors sharing a
    source, with one drain on an unported internal node -- so selecting the
    right cell is necessary and is not sufficient. The strapping is pinned
    by `test_a_fingered_cell_needs_its_diffusions_strapped` below, and the
    earlier name for this test ("is_drawn_at_its_whole_width") claimed the
    pair of them.

    This is the half of the defect DRC cannot see. Before `m` was folded into
    the drawn finger count the top switch came out 0.980 x 4.920 um -- one
    4 um finger, half the channel the acceptance is measured at -- and Magic
    reported no DRC error at all, because how wide a transistor ought to be
    is not a design rule. So the check has to be dimensional.

    `halved` is the control: it is what the old reader drew, and it has to
    come out a *different* size, or this test is comparing the drawn device
    with itself and would pass against a reader blind to `m`.

    One `extents` call, not three: gdspy's cell registry is process-global
    and the flattening scratch it makes is named per index, so a second call
    in one process collides on it.
    """
    # Magic runs with the repository as its working directory and writes its
    # probe where it is told, so the scratch has to be inside it -- pytest's
    # tmp_path is not, and the probe lands where gdspy cannot read it.
    scratch = pathlib.Path("build/devwidth")
    scratch.mkdir(parents=True, exist_ok=True)
    (switch,) = sky130_switch
    assert switch.m > 1, "the netlister no longer splits the top switch"

    asked = dataclasses.replace(switch, name="asked")
    whole = dataclasses.replace(
        switch, name="whole", w=switch.total_width, nf=switch.drawn_fingers, m=1
    )
    halved = dataclasses.replace(switch, name="halved", nf=1, m=1)
    sizes = layout.extents([asked, whole, halved], scratch)

    assert sizes["whole"][2] != sizes["halved"][2], (
        "a whole device and one copy of it draw the same cell, so this "
        "measurement cannot tell them apart"
    )
    assert sizes["asked"][2] == sizes["whole"][2], (
        f"the netlist states {switch.total_width} um of channel and the "
        f"layout drew the cell for {halved.w * halved.nf} um"
    )


@needs_magic
def test_a_fingered_cell_needs_its_diffusions_strapped():
    """A multi-finger gencell is several transistors, not one wide one.

    Measured by extracting it. At `nf=2` the cell comes back as

        .subckt ..._96H6GF D0 G0 S1 G1 VSUBS
        X0 a_63_n400# G1 S1 ...
        X1 S1         G0 D0 ...

    -- two devices sharing a source, the gates on separate ports, and one
    drain on `a_63_n400#`, an internal node with no port at all. So the
    width is there in geometry and not yet in circuit: whatever places such
    a cell owes it a strap across the alternating diffusions and the gates,
    and `conn_gates 1` buys only the gates.

    This is pinned rather than remembered because every wide device in the
    design is fingered -- the MSB's reference switch is 512 um -- while all
    seventeen of the comparator's are nf=1 with bare D/G/S ports, which is
    why the router has never had to do it and why nothing failed when the
    top switch became the first fingered device in the tree.
    """
    scratch = pathlib.Path("build/devstrap")
    scratch.mkdir(parents=True, exist_ok=True)
    one = layout.Device("one", "n", 4.0, 0.15, 1, ("d", "g", "s", "b"), 1)
    two = layout.Device("two", "n", 4.0, 0.15, 2, ("d", "g", "s", "b"), 1)
    sizes = layout.extents([one, two], scratch)
    import gdspy

    library = gdspy.GdsLibrary(infile=str(scratch / "probe.gds"))
    ports = {
        name: sorted(
            label.text
            for label in library.cells[sizes[name][2]].labels
            if label.text not in ("VSUBS",)
        )
        for name in ("one", "two")
    }
    assert ports["one"] == ["D", "G", "S"], ports["one"]
    assert ports["two"] != ports["one"], (
        "a fingered cell presents the same ports as a single one, so this "
        "measurement cannot see the strapping requirement"
    )
    assert len([p for p in ports["two"] if p.startswith("G")]) > 1, (
        f"expected a gate port per finger, got {ports['two']}"
    )
