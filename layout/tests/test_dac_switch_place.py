"""The DAC switch placer: the seam between a ladder and its logic.

No PDK and no Magic here -- the sizes are fabricated, as
`test_input_switch_place.py` fabricates its own, so the arithmetic is under
test rather than the process. `tests/test_dac_switch_block.py` is where the
fabricated block is held against the real netlist.

Every test below carries a control where one is possible, because the two
defects this module has already had were both measurements that could not
fail: a sweep that varied a parameter the callee had already bound, and a
gate lookup that stripped one character too many and lost a gate silently.
"""

from __future__ import annotations

import dataclasses

import pytest

import comparator_layout
import dac_switch_place as place
from interface import N_BITS

FINGER_PITCH = 0.48
HEIGHT = {"n": 1.42, "p": 2.01}
LENGTH = 0.15


def block() -> tuple:
    """A stand-in with the DAC's shape: a binary ladder plus per-branch logic.

    The ladder is `dn<k>`/`dp<k>` with `m = 2**k`, which is what makes it a
    ladder; the logic is one NOR-shaped pair per branch, named the way
    `phase_gen_place.gate_of` expects -- the gate's name with one character
    for which half it is.
    """
    found = []
    for k in range(N_BITS):
        count = 2**k
        found.append(
            comparator_layout.Device(
                name=f"dn{k}",
                kind="n",
                w=0.5,
                length=LENGTH,
                nf=1,
                nets=(f"b{k}", f"gate_n{k}", "vss", "vss"),
                m=count,
            )
        )
        found.append(
            comparator_layout.Device(
                name=f"dp{k}",
                kind="p",
                w=1.0,
                length=LENGTH,
                nf=1,
                nets=(f"b{k}", f"gate_p{k}", "vref", "vdd"),
                m=count,
            )
        )
        for half, kind in (("n", "n"), ("p", "p")):
            found.append(
                comparator_layout.Device(
                    name=f"gn{k}{half}",
                    kind=kind,
                    w=1.0,
                    length=LENGTH,
                    nf=1,
                    nets=(f"gate_n{k}", f"dac_b[{k}]", "vss", "vss"),
                    m=1,
                )
            )
    found.append(
        comparator_layout.Device(
            name="dnd",
            kind="n",
            w=0.5,
            length=LENGTH,
            nf=1,
            nets=("bd", "gate_nd", "vss", "vss"),
            m=1,
        )
    )
    found.append(
        comparator_layout.Device(
            name="tndp",
            kind="p",
            w=1.0,
            length=LENGTH,
            nf=1,
            nets=("gate_nd", "cnv_n", "vdd", "vdd"),
            m=1,
        )
    )
    return tuple(found)


def fake_sizes(found) -> dict:
    return {
        d.name: (d.drawn_fingers * FINGER_PITCH, HEIGHT[d.kind], f"cell_{d.name}")
        for d in place.for_sizing(found)
    }


def test_the_seam_puts_every_device_on_exactly_one_side() -> None:
    """A device is a switch or it is logic, and the two must partition it.

    Matched on the name because that is what the netlist states. A width
    threshold was the obvious alternative and is wrong: the MSB's taper
    stages are wider than the lighter branches' switches, so it would put
    them on the wrong side of the seam.
    """
    found = block()
    switches, logic = place.split(found)
    assert len(switches) + len(logic) == len(found)
    assert not ({d.name for d in switches} & {d.name for d in logic})
    assert all(place.is_switch(d.name) for d in switches)
    assert not any(place.is_switch(d.name) for d in logic)


def test_the_ladder_is_what_the_seam_calls_a_switch() -> None:
    """The control for the test above: it names the ladder and nothing else."""
    switches, _ = place.split(block())
    assert {d.name for d in switches} == {f"dn{k}" for k in range(N_BITS)} | {
        f"dp{k}" for k in range(N_BITS)
    } | {"dnd"}


def test_a_block_with_no_logic_is_refused() -> None:
    """This block drives its own switches; one without logic is not it."""
    switches, _ = place.split(block())
    with pytest.raises(ValueError, match="no logic"):
        place.split(switches)


def test_a_block_with_no_switches_is_refused() -> None:
    _, logic = place.split(block())
    with pytest.raises(ValueError, match="no DAC switches"):
        place.split(logic)


def test_every_row_that_holds_a_device_has_a_baseline() -> None:
    found = block()
    sizes = fake_sizes(found)
    placed, baseline = place.place(found, sizes)
    assert {key for key, _ in placed.values()} == set(baseline)
    assert len(placed) == len(place.for_sizing(found))


def test_every_row_names_a_flavour_in_its_first_character() -> None:
    """`input_switch_guard.flavour_of` reads `row[0]` to choose the implant.

    A row ringed in the wrong implant is a short, and a short is not
    something any DRC deck reports -- M7 measured three of them passing all
    five decks. So this is asserted here rather than discovered there.
    """
    found = block()
    placed, _ = place.place(found, fake_sizes(found))
    assert {key[0] for key, _ in placed.values()} <= {"n", "p"}


def test_rows_do_not_overlap() -> None:
    """Consecutive baselines clear the row below, ring allowances included."""
    found = block()
    sizes = fake_sizes(found)
    placed, baseline = place.place(found, sizes)
    tops: dict[str, float] = {}
    for name, (key, _) in placed.items():
        tops[key] = max(tops.get(key, 0.0), baseline[key] + sizes[name][1])
    order = sorted(baseline, key=lambda k: baseline[k])
    for lower, upper in zip(order, order[1:], strict=False):
        assert baseline[upper] >= tops[lower] - 1e-9, (
            f"row {upper} at {baseline[upper]:.3f} sits inside row {lower}, "
            f"which reaches {tops[lower]:.3f}"
        )


def test_the_group_gap_is_what_the_rings_need_and_not_a_round_number() -> None:
    """It was a guessed 2.0 um and the written block reported 6,526 errors.

    Led by `nwell.2a`, `nwell.1` and `diff/tap.11` -- two guard rings standing
    on each other. The figure has to be the ring allowances plus the larger
    row gap, which is what both existing placers space their own rows by.
    """
    import input_switch_guard as guard

    expected = (
        guard.ring_allowance("n")
        + guard.ring_allowance("p")
        + max(guard.row_gap("n"), guard.row_gap("p"))
    )
    assert place.group_gap() == pytest.approx(expected)
    assert place.group_gap() > 2.0, (
        f"{place.group_gap():.3f} um is not more than the 2.0 that drew 6,526 errors"
    )


def test_a_wider_logic_row_uses_fewer_rows() -> None:
    """The control that `row_width` reaches the placer at all.

    The first sweep of this parameter reported four identical results,
    because `input_switch_place.pack` binds `row_width` as a default at
    definition time and the sweep was assigning the module attribute. A
    parameter that does not move the answer is not under test.
    """
    found = block()
    sizes = fake_sizes(found)
    # 3 um and not 40: this fixture's eleven logic gates are about a
    # micrometre each, so they fit one row pair at 40 um and at 400 alike and
    # the control passed vacuously -- which is the failure it exists to
    # catch, caught on itself. The width has to bracket the logic's own
    # total for the comparison to be of anything.
    _, narrow = place.place(found, sizes, row_width=3.0)
    _, wide = place.place(found, sizes, row_width=400.0)
    assert len(narrow) > len(wide), (
        f"{len(narrow)} rows at 3 um against {len(wide)} at 400: the width is not reaching"
    )


def test_a_wider_ladder_row_uses_fewer_rows() -> None:
    """The same control for the ladder's width, which is the one that was dead."""
    found = block()
    sizes = fake_sizes(found)
    _, narrow = place.place(found, sizes, ladder_width=20.0)
    _, wide = place.place(found, sizes, ladder_width=600.0)
    assert len(narrow) > len(wide), (
        f"{len(narrow)} rows at 20 um against {len(wide)} at 600: "
        "the ladder width is not reaching the packer"
    )


def test_the_rebuilt_line_carries_the_multiplier() -> None:
    """`_line_of` must not drop `m`.

    A multiplier lost on the way to the logic placer is the defect that once
    netlisted a 512-unit switch as one device, and it is invisible: the line
    parses, the gate is found, and the width is wrong by a power of two.
    """
    device = dataclasses.replace(block()[0], name="gx0n", m=8)
    line = place._line_of(device)
    assert " m=8" in line and "mult=8" in line
    back = comparator_layout.devices_from(f".subckt t a\n{line}\n.ends\n")[0]
    assert back.m == device.m
    assert back.total_width == pytest.approx(device.total_width)


def test_the_rebuilt_line_round_trips_every_field_the_parser_reads() -> None:
    for device in place.for_sizing(block()):
        back = comparator_layout.devices_from(f".subckt t a\n{place._line_of(device)}\n.ends\n")[0]
        assert (back.name, back.kind, back.w, back.length, back.nf, back.nets, back.m) == (
            device.name,
            device.kind,
            device.w,
            device.length,
            device.nf,
            device.nets,
            device.m,
        )


def test_the_branch_is_the_first_digit_and_not_the_whole_number() -> None:
    """`tp10` is branch 1 stage 0, not branch ten.

    A greedy digit match reads it as ten and scatters exactly the taper
    stages the order exists to gather. Measured with that bug the
    slice-grouped order came out 1.28x worse than the anneal, so the bug did
    not look like a bug -- it looked like a result, and the conclusion drawn
    from it was the opposite of the true one.
    """
    assert place.branch_key("tp10")[0] == 1
    assert place.branch_key("tp00")[0] == 0
    assert place.branch_key("tp91")[0] == 9
    assert place.branch_key("bn7")[0] == 7
    assert place.branch_key("gn3p")[0] == 3


def test_the_shared_buffer_sits_at_one_end_and_not_inside_a_slice() -> None:
    """`bcnvn*` belongs to every branch, so it belongs to none of the slices."""
    assert place.branch_key("bcnvn0")[0] == 99
    assert place.branch_key("bcnvn2")[0] == 99


def test_each_branchs_gates_are_contiguous_in_the_order() -> None:
    """What "slice-grouped" means, asserted rather than described."""
    found = block()
    widths = {d.name: 1.0 for d in place.split(found)[1]}
    order = place.slice_order(widths)
    seen: dict[int, tuple[int, int]] = {}
    for index, gate in enumerate(order):
        branch = place.branch_key(gate)[0]
        lo, hi = seen.get(branch, (index, index))
        seen[branch] = (min(lo, index), max(hi, index))
    for branch, (lo, hi) in seen.items():
        width = sum(1 for g in order if place.branch_key(g)[0] == branch)
        assert hi - lo + 1 == width, (
            f"branch {branch} occupies {hi - lo + 1} positions for {width} gates, "
            "so something from another branch is interleaved into its slice"
        )


# `test_the_ladder_does_not_set_the_blocks_width` is NOT here, deliberately.
# It was written here and failed, correctly: this fixture has eleven logic
# gates against the real block's ninety-two, so the logic spans 37.28 um and
# the ladder at 280 sets the width by a factor of seven. The property is about
# the real block's proportions, which a fabricated fixture cannot represent, so
# asserting it on one would have been a test of the fixture. It is a guard in
# `scripts/dac-switch-layout.py` instead, where the real geometry is, and it
# runs on every draw.


def test_a_narrower_ladder_costs_rows_without_buying_width() -> None:
    """The control: the saving is real and is rows, not millimetres of width.

    If this ever fails the trade has changed shape -- either the ladder no
    longer wraps at 250, or the logic no longer sets the width -- and the
    constant above needs re-measuring rather than trusting.
    """
    found = block()
    sizes = fake_sizes(found)
    _, narrow = place.place(found, sizes, ladder_width=40.0)
    _, chosen = place.place(found, sizes)
    assert len(narrow) > len(chosen), (
        f"{len(narrow)} rows at 40 um against {len(chosen)} at "
        f"{place.LADDER_ROW_WIDTH}: a narrower ladder no longer costs rows"
    )


def _ladder_boundaries(escape: float, gate_net):
    """Every within-row boundary of the packed ladder, as (same net?, gap)."""
    import input_switch_place as ladder

    found = block()
    sizes = fake_sizes(found)
    switches, _ = place.split(found)
    folded = ladder.fold(switches)
    placed, _ = ladder.pack(
        folded, sizes, row_width=place.LADDER_ROW_WIDTH, escape=escape, gate_net=gate_net
    )
    rows: dict[str, list] = {}
    for name, (key, x) in placed.items():
        rows.setdefault(key, []).append((x, name))
    nets = place.gate_nets(switches, folded)
    out = []
    for key, items in rows.items():
        items.sort()
        for (xa, na), (xb, nb) in zip(items, items[1:], strict=False):
            out.append((nets[na] == nets[nb], xb - (xa + sizes[na][0]), key[0]))
    return out


def test_every_gate_net_boundary_in_the_ladder_can_hold_a_riser() -> None:
    """The ladder's 21 gate nets each need a riser, and it goes in the gap.

    `input_switch_route.tie_gates` draws one metal1 bar per row and is right
    for a block whose row carries one gate net. This block's ladder carries
    twenty-one over twenty-one devices, so every boundary between two
    branches is the only place that branch's riser can leave -- and at the
    plain device pitch there is no room for one.
    """
    floor = place.gate_escape()
    narrow = [gap for same, gap, _ in _ladder_boundaries(floor, None) if not same]
    wide = [gap for same, gap, _ in _ladder_boundaries(floor, _ladder_gate_net()) if not same]
    assert narrow, "the fixture has no boundary between two gate nets to measure"
    assert min(narrow) < floor, (
        f"control failed: without the map the narrowest net boundary is "
        f"{min(narrow):.3f}, already at or above the {floor:.3f} floor, so "
        "this test cannot tell the escape from its absence"
    )
    assert min(wide) >= floor - 1e-9, (
        f"a gate net boundary is {min(wide):.3f} wide against a {floor:.3f} "
        "floor, so that branch's riser has nowhere to go"
    )


def test_segments_of_one_branch_are_not_charged_an_escape() -> None:
    """A fold is not a net boundary, and paying for one would be waste.

    Branch 9 is 512 fingers and folds into eight segments that share a gate
    net, so seven of its eight boundaries need no riser. Charging the escape
    at every boundary instead of every *net* boundary would spend it 22
    times over rather than 9.
    """
    import sky130

    pitch = {
        "n": comparator_layout.DEVICE_GAP,
        "p": max(comparator_layout.DEVICE_GAP, sky130.NWELL_SPACING),
    }
    floor = place.gate_escape()
    within = [
        (gap, flavour)
        for is_same, gap, flavour in _ladder_boundaries(floor, _ladder_gate_net())
        if is_same
    ]
    assert within, "the fixture folds nothing, so there is no within-branch boundary"
    charged = [(g, f) for g, f in within if g > pitch[f] + 1e-9]
    assert not charged, (
        f"{len(charged)} within-branch boundaries sit above their row's plain "
        f"pitch, so the fold is being charged for a riser it does not need: "
        f"{charged[:3]}"
    )
    # The control: charging EVERY boundary -- which is what a gate-net-blind
    # escape would do -- has to move these, or this test cannot tell the two
    # policies apart. An nfet row is where it shows, since a pfet row's pitch
    # is already `nwell.2a`'s 1.27 um and above the floor to begin with.
    blind = {name: f"net{index}" for index, name in enumerate(_ladder_gate_net())}
    moved = [
        (gap, flavour)
        for _, gap, flavour in _ladder_boundaries(floor, blind)
        if flavour == "n" and gap > pitch["n"] + 1e-9
    ]
    assert moved, (
        "control failed: charging every boundary moved no nfet gap, so this "
        "test cannot distinguish a per-net escape from a per-boundary one"
    )


def test_the_ladders_escapes_cost_no_width_and_no_rows() -> None:
    """The escape buys its rows and its width back, on this fixture.

    **This is the fixture's property and not the block's**, which is the
    distinction `test_the_ladder_does_not_set_the_blocks_width` was deleted
    for getting wrong: eleven logic gates against the real ninety-two make
    the ladder set the width here and the logic set it there. What is
    asserted is therefore one-sided -- the escape must not cost a row and
    must not cost width -- and on this fixture it is strictly better than
    that, because widening an nfet row wraps it earlier and the greedy
    packer spreads the rest.

    On the real block it is free outright: the widest ladder row is `p0` at
    268.93 um, a pfet row, whose pitch is already `nwell.2a`'s 1.27 um --
    wider than any escape floor -- so the pfets pay nothing, only nine nfet
    boundaries move, and the width and the row count are unchanged. That
    figure is a guard in `scripts/dac-switch-layout.py`, where the real
    geometry is, for the reason recorded above.
    """
    import input_switch_place as ladder

    found = block()
    sizes = fake_sizes(found)
    switches, _ = place.split(found)
    folded = ladder.fold(switches)
    plain, base_plain = ladder.pack(folded, sizes, row_width=place.LADDER_ROW_WIDTH)
    wide, base_wide = ladder.pack(
        folded,
        sizes,
        row_width=place.LADDER_ROW_WIDTH,
        escape=place.gate_escape(),
        gate_net=_ladder_gate_net(),
    )
    before = max(x + sizes[n][0] for n, (_, x) in plain.items())
    after = max(x + sizes[n][0] for n, (_, x) in wide.items())
    assert len(base_wide) == len(base_plain), (
        f"{len(base_wide)} ladder rows with escapes against {len(base_plain)} "
        "without: the escape has started costing a row"
    )
    assert after <= before + 1e-9, (
        f"the ladder is {after:.3f} um wide with escapes against {before:.3f} "
        "without: the escape has started costing width"
    )


def _ladder_gate_net() -> dict:
    import input_switch_place as ladder

    found = block()
    switches, _ = place.split(found)
    return place.gate_nets(switches, ladder.fold(switches))
