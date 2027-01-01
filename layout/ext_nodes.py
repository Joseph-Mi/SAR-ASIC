"""Which labels Magic's extraction put on the same node.

Magic writes a `.ext` of `node` and `equiv` lines; union-find over them
says which labels are electrically one thing. That is a CONDUCTOR check
and not a circuit comparison -- it needs no schematic, which is what lets
it grade a boundary whose far side has no netlist here.

Lifted out of `scripts/tile-lvs.sh` so the boundary check can use it
rather than copy it. This repository's own rule: the failure mode is a
fix applied to one of two callers, so the defence is that there is only
one definition to fix.
"""

from __future__ import annotations

import re


class Nodes:
    """Union-find over one extraction's nodes."""

    def __init__(self, text: str, assumed: set[str] | None = None):
        self._parent: dict[str, str] = {}
        self._assumed = assumed or set()
        for line in text.splitlines():
            names = [self._plain(n) for n in re.findall(r'"([^"]*)"', line)]
            if line.startswith(("node ", "substrate ")) and names:
                self.find(names[0])
            elif line.startswith("equiv ") and len(names) > 1:
                self._parent[self.find(names[1])] = self.find(names[0])

    def _plain(self, name: str) -> str:
        """An assumed net's `top_uq1` is `top`; any other name is its own."""
        stem = re.sub(r"_uq\d+$", "", name)
        return stem if stem in self._assumed else name

    def find(self, name: str) -> str:
        self._parent.setdefault(name, name)
        while self._parent[name] != name:
            self._parent[name] = self._parent[self._parent[name]]
            name = self._parent[name]
        return name

    def __contains__(self, name: str) -> bool:
        return name in self._parent

    def __len__(self) -> int:
        return len({self.find(n) for n in self._parent})


def grade(labels, nodes: Nodes):
    """`(nets, by_node, opens, shorts)` for labels of `(label, net, where)`.

    `opens` are nets whose terminals landed on more than one node; `shorts`
    are nodes carrying more than one net. A net on a single terminal is
    neither -- there is nothing here for it to be open against, and saying
    so is the point of returning it separately.
    """
    nets: dict[str, dict[str, list[str]]] = {}
    by_node: dict[str, dict[str, list[str]]] = {}
    for label, net, where in labels:
        node = nodes.find(label)
        nets.setdefault(net, {}).setdefault(node, []).append(where)
        by_node.setdefault(node, {}).setdefault(net, []).append(where)
    shared = [n for n, m in nets.items() if sum(map(len, m.values())) > 1]
    opens = sorted(n for n in shared if len(nets[n]) > 1)
    shorts = [m for m in by_node.values() if len(m) > 1]
    return nets, by_node, opens, shorts
