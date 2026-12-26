"""The fold and the packing, held to what they claim.

Most of this runs without Magic and without the PDK: the packing is
arithmetic on measured sizes, so the sizes are fabricated from the finger
counts and the geometry is what gets checked. The one test that needs the
process measures the real cells and asserts the block fits the strip.
"""

from __future__ import annotations

import pytest

import comparator_layout
import input_switch_place as place
import sky130
import template
from interface import N_BITS

#: Roughly what a gencell finger costs in width, micrometres. Only the
#: packing is under test here, so an approximate pitch is honest -- the
#: real sizes come from Magic in `sim/tests/test_input_switches_layout.py`,
#: which is also where the real netlist is allowed to be read: `layout/`
#: may import tech, reference and model, and not `sim`.
FINGER_PITCH = 0.48
HEIGHT = {"n": 1.42, "p": 2.01}

#: The unit widths the two flavours are drawn at, from `switch_study`.
UNIT = {"n": 0.5, "p": 1.0}
LENGTH = 0.15


def block():
    """The block's shape, built here rather than read from `sim`.

    One transmission gate a branch, branch `k` being `2**k` units, plus the
    terminating dummy -- which is the array's own structure and is asserted
    against the real netlist by
    `sim/tests/test_input_switches_layout.py::test_the_synthetic_block_is_the_real_one`,
    so this fixture cannot drift away from the circuit it stands for.
    """
    found = []
    for branch in [str(k) for k in range(N_BITS)] + ["d"]:
        count = 2 ** int(branch) if branch.isdigit() else 1
        found.append(
            comparator_layout.Device(
                name=f"in{branch}",
                kind="n",
                w=UNIT["n"],
                length=LENGTH,
                nf=1,
                nets=(f"b{branch}", "phi_bot", "vs", "vss"),
                m=count,
            )
        )
        found.append(
            comparator_layout.Device(
                name=f"inp{branch}",
                kind="p",
                w=UNIT["p"],
                length=LENGTH,
                nf=1,
                nets=(f"b{branch}", "phi_bot_n", "vs", "vdd"),
                m=count,
            )
        )
    return tuple(found)


def fake_sizes(found) -> dict:
    return {
        d.name: (d.drawn_fingers * FINGER_PITCH, HEIGHT[d.kind], f"cell_{d.name}") for d in found
    }


def test_the_fold_does_not_move_a_finger_width():
    """The axis `switch_study` decided the drawing on.

    A segment keeps `w` and `nf` and changes only how many copies sit in
    one cell, so on-resistance is identical. If this ever fails, the
    segments are no longer the device every measurement in the repository
    was taken on, and the corner acceptance has been re-based in silence.
    """
    found = block()
    folded = place.fold(found)
    assert {d.finger_width for d in folded} == {d.finger_width for d in found}
    for d in folded:
        assert d.nf == 1, f"{d.name} has nf={d.nf}; the fold changed the cell's shape"


def test_every_segment_of_a_branch_is_the_same_width():
    """A remainder segment would be a different device from its siblings."""
    found = place.fold(block())
    by_branch: dict[str, set[float]] = {}
    for d in found:
        by_branch.setdefault(d.name.partition("_")[0], set()).add(d.total_width)
    uneven = {k: v for k, v in by_branch.items() if len(v) > 1}
    assert not uneven, f"branches folded into unequal segments: {uneven}"


def test_the_fold_only_costs_end_diffusions():
    """What folding is not free on, measured rather than waved at.

    Each segment gains its own pair of end diffusions. The bound is loose
    on purpose -- the claim is that the cost is a few percent and not a
    factor, because a factor would put it against the 1.97x that folding
    into fingers buys in the first place.
    """
    found = block()
    before, after = place.segment_junction(found, place.fold(found))
    assert after > before, (
        "folding added no junction at all, which cannot be right: every new "
        "segment has two end diffusions the unsplit device did not"
    )
    assert after / before < 1.1, f"the fold costs {after / before:.3f}x in junction"


def test_the_benches_carry_about_twice_the_junction_the_block_is_drawn_with():
    """The open finding's figure, for the one block that is now drawn.

    `devices.Sky130` splits a branch into `m` separate single-finger devices,
    so every unit of channel brings its own source and drain. The drawing
    folds those copies into fingers of one device, where neighbours share a
    diffusion -- so the benches carry roughly twice the junction the layout
    has, and the direction is that the benches are the pessimistic one.

    The docstring above already quoted "the 1.97x that folding into fingers
    buys" and nothing asserted it. That is the shape `.claude/CLAUDE.md`
    records twice over -- a figure living in prose beside a block built some
    other way -- so the quantity is measured here instead, from the PDK's own
    expression for the junction.
    """
    found = block()
    folded = place.fold(found)

    def junction(w: float, nf: int) -> float:
        g = sky130.mosfet(w=w, length=LENGTH, nf=nf)
        return g["ad"] + g["as"]

    bench = sum(junction(d.finger_width, 1) * d.drawn_fingers for d in found)
    drawn = sum(junction(d.total_width, d.drawn_fingers) for d in folded)

    assert drawn < bench, (
        f"the drawing carries no less junction than the netlist ({drawn:.2f} "
        f"against {bench:.2f} um2), so the fold shares no diffusion at all"
    )
    ratio = bench / drawn
    assert 1.9 < ratio < 2.0, (
        f"the benches carry {ratio:.4f}x the drawn junction, outside the band "
        "this block has been measured in -- either the drawing or the "
        "netlister changed construction and every transistor figure taken "
        "through `devices.Sky130` moves with it"
    )


def test_a_pfet_row_spaces_its_wells_and_an_nfet_row_need_not():
    """`nwell.2a`, and the control that says the rule is the pfet's.

    Each gencell carries its own well, so two pfet segments at the plain
    device pitch are two wells 0.27 um apart where the process allows 1.27
    or none. The nfet row has no well and is the control: if both rows
    were spaced the same, this test would pass while measuring nothing.
    """
    found = place.fold(block())
    sizes = fake_sizes(found)
    placed, _ = place.pack(found, sizes)
    gaps = {"n": set(), "p": set()}
    for kind in ("n", "p"):
        rows: dict[str, list[str]] = {}
        for name, (key, _x) in placed.items():
            if key.startswith(kind):
                rows.setdefault(key, []).append(name)
        for names in rows.values():
            ordered = sorted(names, key=lambda n: placed[n][1])
            for left, right in zip(ordered, ordered[1:], strict=False):
                gaps[kind].add(round(placed[right][1] - placed[left][1] - sizes[left][0], 6))
    assert gaps["p"], "no pfet row had two segments to space"
    assert min(gaps["p"]) >= sky130.NWELL_SPACING, (
        f"pfet segments sit {min(gaps['p'])} um apart against nwell.2a's {sky130.NWELL_SPACING}"
    )
    assert min(gaps["n"]) < sky130.NWELL_SPACING, (
        "the nfet row is spaced as though it had wells, so this test no longer "
        "distinguishes the rule from the pitch"
    )


def test_every_row_holds_segments_and_every_row_has_a_baseline():
    found = place.fold(block())
    placed, baseline = place.pack(found, fake_sizes(found))
    assert {key for key, _ in placed.values()} == set(baseline)
    assert len(placed) == len(found)


def test_rows_do_not_overlap():
    """Baselines are far enough apart for the devices standing on them."""
    found = place.fold(block())
    sizes = fake_sizes(found)
    placed, baseline = place.pack(found, sizes)
    tops = {}
    for name, (key, _) in placed.items():
        tops[key] = max(tops.get(key, 0.0), baseline[key] + sizes[name][1])
    order = sorted(baseline, key=lambda k: baseline[k])
    for lower, upper in zip(order, order[1:], strict=False):
        assert baseline[upper] >= tops[lower], (
            f"row {upper} starts at {baseline[upper]} under row {lower}'s top of {tops[lower]}"
        )


def test_one_row_a_flavour_does_not_fit_the_strip():
    """Why this module exists at all, and the only fit claim that is true.

    `comparator_layout.arrange` gives one row per flavour, which is right
    for seventeen small devices and puts the eleven pfets end to end at
    498 um against a 334.88 um strip.
    """
    found = block()
    sizes = fake_sizes(found)
    row = sum(sizes[d.name][0] for d in found if d.kind == "p") + 10 * (
        comparator_layout.DEVICE_GAP
    )
    strip_w, _ = template.analog_strip()
    assert row > strip_w, (
        f"one pfet row is {row:.1f} um against a {strip_w:.1f} um strip -- if this "
        "now fits, the comparator's own placer would do and this module should go"
    )


def test_the_fold_narrows_the_block_and_bounds_the_cell():
    """What folding buys, now that it is known not to be the fit.

    Wrapping rows alone already fits: unfolded, the widest cell is 246 um
    and the strip is 334.88, so the block packs at 246 x 55.85. The first
    version of this test asserted that it did not fit, and a mutation
    making `fold` return its input passed it -- the claim was false and the
    control proved nothing.

    What the fold actually does is trade width for height, which is the
    trade worth making because width is what the array and the DAC
    switches are short of and height is what this strip has spare. So the
    two quantities asserted are the block's width and the worst cell's
    aspect ratio, both of which a no-op fold fails.
    """
    found = block()
    folded = place.fold(found)
    assert len(folded) > len(found), "fold produced no segments"

    def packed(group):
        sizes = fake_sizes(group)
        placed, baseline = place.pack(group, sizes)
        width, height = place.extent(placed, baseline, sizes)
        aspect = max(sizes[d.name][0] / sizes[d.name][1] for d in group)
        return width, height, aspect

    wide, _, loose = packed(found)
    narrow, taller, tight = packed(folded)
    assert narrow <= place.ROW_WIDTH < wide, (
        f"the fold narrowed the block from {wide:.1f} to {narrow:.1f} um against a "
        f"row cap of {place.ROW_WIDTH:.1f} -- the fold's job is to bring the block under "
        "the cap, and how far under is the cap's doing, not the fold's"
    )
    assert tight < loose / 5, (
        f"the worst cell is still {tight:.1f}:1 against {loose:.1f}:1 unfolded"
    )
    assert taller > 0
    strip_w, strip_h = template.analog_strip()
    assert narrow <= strip_w and taller <= strip_h


def test_a_device_inside_the_bound_is_not_renamed():
    """A one-segment device must not look like a fold in the netlist."""
    found = block()
    small = [d for d in found if d.drawn_fingers <= place.MAX_FINGERS]
    assert small, "no device is inside the segment bound, so this proves nothing"
    names = {d.name for d in place.fold(found)}
    for d in small:
        assert d.name in names, f"{d.name} was renamed though it needed no split"


def test_an_indivisible_device_is_refused():
    """A remainder is refused rather than drawn as an odd segment."""
    import dataclasses

    found = block()
    odd = dataclasses.replace(found[-1], name="odd", m=place.MAX_FINGERS * 3 + 1)
    with pytest.raises(ValueError, match="does not divide"):
        place.fold((odd,))
