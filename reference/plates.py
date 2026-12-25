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
the dummy last, and the dummies' tie after all of them.

That tie is last because it arrived last, and appending rather than inserting
is the whole of what keeps an existing instance correctly wired: everything
before it keeps its index.
"""

from __future__ import annotations

from interface import N_BITS

#: The shared upper plate: the floating node the comparator reads, held at Vcm
#: while sampling. One net for the whole array, which is what makes it a
#: charge-redistribution DAC rather than ten capacitors.
TOP_PLATE = "top"

#: What the block is called, in the netlist and in the layout's top cell. Here
#: for the reason the net names are: the schematic called it `cap_array` and
#: the streamed cell was `sar_array`, so LVS had to be handed a renamed copy,
#: and a flow with a rename step in it is a flow that can be run on the wrong
#: cell. The artifact is named from this too: `sak-drc.sh` refuses a layout
#: whose file name and top cell disagree, so the churn across CI, the Makefile
#: and the documents was owed after all rather than avoidable.
BLOCK = "cap_array"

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


#: Where the edge and filler dummies' plates are tied. Both plates of a dummy
#: are shorted to each other and the pair brought here, which is three claims
#: and each was measured rather than assumed.
#:
#: *Tied at all*, because a dummy is a complete MiM -- the cell carries the
#: same seven polygons as a live unit -- so Magic extracts 149 real devices
#: and LVS has no notion of a decorative one.
#:
#: *Shorted*, because the hazard is asymmetry and not floating. Wang et al.,
#: "Plasma-Charging Damage of Floating MIM Capacitors", IEEE TED 51(6) 2004,
#: measures >400 structures and finds the governing parameter is the ratio of
#: the two plates' antenna areas, not antenna-to-dielectric: bare plates on
#: both sides are safe by its small-antenna exception, shorting makes the
#: ratio exactly one, and grounding one plate while the other floats is the
#: one configuration its rule 2 prohibits. So a tie that routed only the
#: bottom plates would be worse than leaving them alone. Shorting also turns
#: 1.692 pF of floating met4 -- 17.9% of the array, 1.385 um from the upper
#: plate's spine -- from a floater into a grounded shield, which is DD-13's
#: argument rather than LVS's.
#:
#: *To ground*, because a dummy must sit on a quiet low-impedance node: it
#: carries no signal and anything on it couples into the matched array.
DUMMY_TIE = "vss"

#: How many edge and filler dummies the placement draws. A geometry fact that
#: the schematic needs -- LVS counts devices, so the sheet has to say how many
#: are tied -- and `layout/` sits above this module, so it cannot be computed
#: here. It is therefore declared and then checked against the placement by
#: `test_the_schematic_counts_the_dummies_the_layout_draws`, which is the same
#: arrangement the net names themselves are held by: a number stated twice is
#: a number that drifts, so the second statement is a test rather than prose.
#:
#: Distinct from `DUMMY_TAG`, which is the *terminating* unit -- one live
#: capacitor, in a branch, carrying charge. These carry none.
#:
#: It moves when the field's shape moves, and the shape is set by how many
#: metal1 lanes each row reserves (`ROW_LANES`). At eleven lanes the field was
#: 17 x 71 = 1,207 sites and 183 of them were dummies; at eight it is
#: 23 x 51 = 1,173 and 149 are. Fewer sites wasted on an unused permutation
#: remainder is incidental -- the point of the change was the row pitch -- but
#: it lands here, which is the arrangement working: the only reason this
#: number is right is that a test refused the old one.
TIED_DUMMY_UNITS = 149


def terminals(n_bits: int = N_BITS) -> list[str]:
    """The array block's boundary: the upper plate, the bottom plates, the tie.

    The tie is a rail and not a plate, which is why it is named for the net it
    carries rather than by `branch_label`, and why it is last.
    """
    return [TOP_PLATE] + [f"{BRANCH_PREFIX}{tag}" for tag in branch_tags(n_bits)] + [DUMMY_TIE]
