"""What the capacitor array's nets are called, for both halves of the project.

The array is the one block this repository builds twice: `sim/analog.py`
netlists it for the benches and for the schematic, and `layout/` streams it as
geometry. Those live in different layers and neither may import the other, so
before this module each named its nets itself -- and they disagreed. The
schematic called the shared upper plate `top` and the layout labelled it
`TOP_PLATE`, which is a port mismatch and exactly what LVS is for; it survived
because no check in the repository compared the two names, only each against
itself. The bottom plates agreed, by both being written correctly rather than
by anything holding them together.

So the names live here, in the layer the chip's contract lives in, and the two
builders read them. That is the same rule `interface.PORTS` and
`analog.COMPARATOR_NETS` follow, learned the same way: the failure is never a
wrong name, it is two places to fix one.

The order is frozen, and it is `array_terminals`' order for its reason: a
symbol's port records are its port order and a SPICE instance wires by
position, so the upper plate first and then the bottoms by weight, LSB first,
the dummy last.
"""

from __future__ import annotations

from interface import N_BITS

#: The shared upper plate: the floating node the comparator reads, held at Vcm
#: while sampling. One net for the whole array, which is what makes it a
#: charge-redistribution DAC rather than ten capacitors.
TOP_PLATE = "top"

#: What a bottom plate's name starts with. The weighted branches then carry the
#: index of the bit that drives them, and the dummy a letter, because no bit
#: drives it.
BRANCH_PREFIX = "b"

#: The terminating unit's tag. A letter rather than an index so that it cannot
#: be read as branch `n_bits`, which does not exist.
DUMMY_TAG = "d"


def branch_tags(n_bits: int = N_BITS) -> list[str]:
    """What each branch is called, weighted ones first, the dummy last."""
    return [str(k) for k in range(n_bits)] + [DUMMY_TAG]


def branch_label(branch: int, n_bits: int = N_BITS) -> str:
    """The net name of one bottom plate, by branch index.

    `branch == n_bits` is the terminating unit, which is how the layout counts
    it -- one past the weighted branches rather than a tag of its own.
    """
    tag = DUMMY_TAG if branch == n_bits else str(branch)
    return f"{BRANCH_PREFIX}{tag}"


def terminals(n_bits: int = N_BITS) -> list[str]:
    """The array block's boundary: the upper plate, then every bottom plate."""
    return [TOP_PLATE] + [f"{BRANCH_PREFIX}{tag}" for tag in branch_tags(n_bits)]
