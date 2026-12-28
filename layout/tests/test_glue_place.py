"""The forced-input glue's placer: its column rule and its gate order.

No PDK and no Magic here -- the widths are fabricated, the way
`test_dac_switch_place.py` fabricates its own, so the arithmetic is under test
rather than the process. `tests/test_glue_block.py` is where the rule is held
against the real netlist and the drawn ports.

Every test carries a control where one is possible. The defect this module
exists to prevent -- a NOR split into two half-empty columns -- cost the DAC
switches 37.5 um of width while drawing a perfectly legal block, so a test
that merely counted columns would have passed throughout.
"""

from __future__ import annotations

import pytest

import glue_place as place
import phase_gen_place as logic
import phase_gen_route as route
import rings


def nor(gate: str, inputs, out: str, *, flavour_nets=("vdd", "vss")) -> list[str]:
    """Four lines named the way `analog.force_glue_devices` names a NOR."""
    high, low = flavour_nets
    lines = []
    for leg, net in enumerate(inputs):
        mid = high if leg == 0 else f"{gate}_m0"
        lines.append(f"X{gate}p{leg} {out} {net} {mid} {high} gen_p W=2u L=0.15u m=1")
        lines.append(f"X{gate}n{leg} {out} {net} {low} {low} gen_n W=0.5u L=0.15u m=1")
    return lines


def inverter(gate: str, net_in: str, out: str) -> list[str]:
    return [
        f"X{gate}p {out} {net_in} vdd vdd gen_p W=1u L=0.15u m=1",
        f"X{gate}n {out} {net_in} vss vss gen_n W=0.5u L=0.15u m=1",
    ]


def slices(bits: int = 3) -> list[str]:
    """A miniature of the block: a shared pair and one slice per bit."""
    body = inverter("for_en", "force_en", "force_en_n")
    body += nor("for_sel", ["force_en_n", "phi_conv"], "sel")
    for k in range(bits):
        body += inverter(f"for_b{k}", f"dac_b[{k}]", f"for_bn{k}")
        body += nor(f"for_a{k}", ["sel", f"for_bn{k}"], f"for_a{k}")
        body += nor(f"for_o{k}", [f"for_a{k}", "sel_hi"], f"for_y{k}")
        body += inverter(f"for_q{k}", f"for_y{k}", f"bit_dac[{k}]")
    return body


def test_the_column_rule_merges_a_nor_that_gate_of_splits_in_two():
    """The control is `gate_of` itself, which is what this replaces.

    One NOR is four devices, two to a row. `phase_gen_place.gate_of` drops one
    character from each end and so reads `for_a0p` and `for_a0n` as two gates,
    each with one row empty; `column_of` reads one.
    """
    body = nor("for_a0", ["sel", "for_bn0"], "for_a0")
    assert len(place.columns(body)) == 1
    assert len(logic.gates(body)) == 2


def test_every_column_holds_both_flavours():
    """A column with one row empty is the defect this rule exists to prevent."""
    body = slices()
    for gate, held in place.columns(body).items():
        found = {logic.flavour_of(line) for line in held}
        assert found == {"p", "n"}, f"{gate} holds only {sorted(found)}"


def test_a_column_rule_that_kept_the_leg_index_would_fail_that_check():
    """The control for the test above: it has to be able to report a failure."""
    body = slices()
    held: dict[str, set[str]] = {}
    for line in body:
        held.setdefault(logic.gate_of(line.split()[0]), set()).add(logic.flavour_of(line))
    assert any(found != {"p", "n"} for found in held.values())


def test_the_slice_order_puts_the_shared_gates_between_the_slices():
    order = place.slice_order(sorted(place.columns(slices(4))))
    seats = {gate: index for index, gate in enumerate(order)}
    assert seats["for_b0"] < seats["for_sel"] < seats["for_b3"]
    assert seats["for_b1"] < seats["for_a1"] < seats["for_o1"] < seats["for_q1"]


def test_a_gate_in_no_slice_and_not_shared_is_refused():
    """Refused rather than appended: a gate silently placed at one end is wire
    nobody measured, and measuring the wire is the whole of this module."""
    with pytest.raises(ValueError, match="belong to no slice"):
        place.slice_order([*sorted(place.columns(slices())), "mystery"])


def test_the_order_is_chosen_from_a_table_and_the_controls_disagree():
    """A number out of a search means nothing without a row that reads large.

    The alphabetical sort is the control that must lose: it interleaves the
    ten slices' gates by letter, so every slice's internal nets cross the
    block.
    """
    body = slices(4)
    widths = dict.fromkeys(place.columns(body), 2.0)
    table = place.scored(body, widths)
    assert set(table) == {"annealed", "slice", "alphabetical", "netlist"}
    chosen, costs = place.best_order(body, widths)
    assert costs[min(costs, key=costs.get)] == min(costs.values())
    assert costs["alphabetical"] > min(costs.values())
    assert chosen == table[min(costs, key=costs.get)][0]


def test_the_net_map_is_built_by_the_same_rule_as_the_placement():
    """A net map built with `gate_of` would order a different block from the
    one it draws, which is how a span becomes a measurement of nothing."""
    body = slices()
    mine = place.nets(body)
    assert mine["sel"] == {"for_sel", "for_a0", "for_a1", "for_a2"}
    assert set(logic.nets(body)["sel"]) != mine["sel"]


def test_the_row_cut_keeps_the_order_and_narrows_the_block():
    """Contiguous, complete, and narrower than one run: the control is one pair."""
    order = [f"g{k}" for k in range(9)]
    widths = dict.fromkeys(order, 2.0) | {"g0": 6.0}
    runs = place.split_order(order, widths, 3, gap=1.0)
    assert [gate for run in runs for gate in run] == order
    assert len(runs) == 3

    def widest(cut):
        return max(sum(widths[g] for g in run) + len(run) - 1 for run in cut)

    assert widest(runs) < widest(place.split_order(order, widths, 1, gap=1.0))
    # 9 for g0 and g1, then the other seven go four and three: 11.
    assert widest(runs) == 11.0


def test_more_row_pairs_than_columns_is_refused():
    with pytest.raises(ValueError, match="cannot make"):
        place.split_order(["g"], {"g": 1.0}, 2, gap=1.0)


def test_two_rings_on_one_rail_are_open_until_they_are_strapped():
    """The failure folding introduces: no deck reports two rings on one supply
    that nothing joins, so the unstrapped half is the control."""
    gdspy = pytest.importorskip("gdspy")
    cell = gdspy.Cell("rings", exclude_from_current=True)
    drawn, anchors = {}, []
    for row, bottom in (("n0", 0.0), ("n1", 10.0)):
        centre = ((0.0, bottom), (8.0, bottom + 4.0))
        rings.draw(cell, centre, rings.PSUB)
        drawn[row] = {"centre": centre}
        anchors.append(("vss", "METAL1_GDS", (3.9, 4.1, bottom - 0.1, bottom + 0.1)))

    assert route.opens(cell, [], anchors) == {"vss": 2}
    route.strap_rings(cell, drawn, {"n0": "vss", "n1": "vss"})
    assert route.opens(cell, [], anchors) == {}
