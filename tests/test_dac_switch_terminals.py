"""The block's own twenty-five terminals, against the three kinds of place.

In `tests/` and not in `layout/tests/` because it reads the interface --
`analog.dac_switch_terminals` -- and `tests/test_layers.py` has the layout
layer importing nothing from `sim`. The rest of `port_places`' arithmetic is
held beside the module it lives in, on lanes that are numbers.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("tech", "reference", "model", "sim", "layout")]

import analog  # noqa: E402
import dac_switch_route as route  # noqa: E402
import sky130  # noqa: E402

#: `tie_ladder_sources`' two spines. Only `vref` has no lane of its own.
SPINES = {
    "vref": {"spine_x": -2.5, "rows": {"p1": (-2.5, 90.0, 18.0), "p0": (-2.5, 90.0, 11.0)}},
    "vss": {"spine_x": -3.0, "rows": {"n0": (-3.0, 90.0, 1.5)}},
}


def test_the_block_s_own_terminals_are_all_placed_by_the_rules_above():
    """The real twenty-five, against the three kinds of place there are.

    The order is not restated here -- `analog.dac_switch_terminals` owns it,
    and a copy in a test could be written to agree with a mistake, which is
    the defect `add_ports` exists to refuse. What is held is the partition:
    eleven branches and two rails from the ladder's routers, eleven signals
    from the logic's lanes, and `vref` alone on a spine. A terminal that
    fell out of all three would be the missing pin LVS exits on.
    """
    terminals = analog.dac_switch_terminals()
    assert len(terminals) == 25
    lanes = {}
    runs = {net: [10.0, 40.0] for net in terminals if net.startswith("b")}
    bulk = {"vdd": [60.0, 80.0], "vss": [58.0, 72.0]}
    joined = {
        (net, 3): (12.0, 2, 200.0, 260.0)
        for net in terminals
        if net.startswith("dac_b") or net == "phi_conv"
    }
    lanes.update({net: 1.0 for net in list(runs) + list(bulk)})
    got = route.port_places(terminals, lanes, (runs, bulk), joined, SPINES)
    assert sorted(got) == sorted(terminals)
    on_metal2 = [net for net, place in got.items() if place[2] == sky130.METAL2_PIN_GDS]
    assert on_metal2 == ["vref"]
