"""Which of the generator's nets need a lane, and which are just stubs.

The input switches route every terminal up a metal3 riser of its own to
a metal4 lane belonging to its net. **That does not fit here**, and the
measurement is the reason this module exists rather than a copy of that
one: the block is 63.05 um wide, which is 92 columns at the riser
pitch, and it has **112** non-rail terminals. One riser per terminal
overflows the block by 22%.

Two observations make it fit, both counted rather than hoped for:

* **A net inside one gate needs no riser at all.** A gate's two halves
  are driven by the same wire and sit in one column, so the net between
  them is a vertical stub. One riser per (net, gate) rather than per
  terminal takes 112 to **64**, inside 92.
* **Most nets do not go anywhere.** Over the annealed order, 15 of the
  28 nets span one gate column or none -- 54% of them -- so they reach
  their neighbour without climbing at all. Only three nets span more
  than four columns, and those are the block's real distribution.

So nets are classified rather than routed uniformly: a **local** net is
joined in place, and a **global** net gets a lane. 28 lanes would cost
17.64 um of height; 13 cost 8.19.

The threshold is a parameter and not a constant because it is a trade,
not a fact: a wider local reach means fewer lanes and longer stubs, and
where it should sit depends on geometry this module cannot see. One
column is where it starts because that is where the measurement above
was taken.
"""

from __future__ import annotations

import phase_gen_place

#: How far a net may reach and still be joined in place, in gate
#: columns. See the module docstring: a trade, not a fact.
LOCAL_REACH = 1


def seats(order) -> dict:
    """Which column each gate sits in."""
    return {gate: index for index, gate in enumerate(order)}


def spread(devices, order) -> dict:
    """How many columns each non-rail net spans."""
    where = seats(order)
    out = {}
    for net, owners in phase_gen_place.nets(devices).items():
        columns = sorted(where[gate] for gate in owners if gate in where)
        out[net] = (columns[-1] - columns[0]) if len(columns) > 1 else 0
    return out


def classify(devices, order, ports=(), reach: int = LOCAL_REACH) -> dict:
    """Split the nets into those joined in place and those given a lane.

    Terminals of the block itself are always global whatever they span,
    because they have to reach a port and a port is not a neighbour.
    A local net that is also a terminal would be joined in place and
    then have nowhere to be labelled -- a block that extracts correctly
    and cannot be instantiated.

    `ports` is handed in rather than read from `analog`, because that
    is `sim` and `tests/test_layers.py` allows this layer only `tech`,
    `reference` and `model`. The layering is not a formality here: a
    layout module that imported the benches could drift into depending
    on a bench's settings, and the netlist it draws would stop being
    the netlist they measure.

    At today's reach that rule changes nothing: the closest port spans
    two columns and the reach is one, so every port is already global
    on distance alone. It is kept because it is free and because the
    failure it prevents is silent, and its test exercises it at a wider
    reach rather than asserting an effect it does not currently have.
    """
    ports = set(ports) - phase_gen_place.RAILS
    reaches = spread(devices, order)
    local, wide = [], []
    for net, columns in sorted(reaches.items()):
        (wide if columns > reach or net in ports else local).append(net)
    return {"local": local, "global": wide}


def riser_demand(devices) -> dict:
    """How many metal3 columns each scheme would need.

    Kept as three numbers rather than one, because the number that
    matters is which schemes fit and that is only visible against the
    others. `per_terminal` is the input switches' scheme and is the one
    that does not fit; it stays here as the control.
    """
    touching = phase_gen_place.nets(devices)
    per_terminal = 0
    for line in devices:
        if not line.strip():
            continue
        per_terminal += sum(
            1 for net in phase_gen_place.terminals_of(line) if net not in phase_gen_place.RAILS
        )
    return {
        "per_terminal": per_terminal,
        "per_net_and_gate": sum(len(owners) for owners in touching.values()),
        "per_net": len(touching),
    }
