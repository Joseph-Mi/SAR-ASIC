"""The two joins that made `vdd` and `vss` one net each.

Both defects were **opens**, which is the one class of defect no DRC deck
reports: an absence is not an error, so five clean decks said nothing while
`vdd` extracted in three pieces and `vss` in two. The extraction's net count
is the only instrument that can see them, and it is slow, so what is held
here is the reasoning each join rests on rather than the join itself --
which net may be tied to which, and that a spine clears the rings it is not
allowed to touch.

No PDK and no Magic: the rings are a box, a spine is an x, and the question
is which pairs the code is willing to join.
"""

from __future__ import annotations

import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / part) for part in ("tech", "reference", "model", "layout")]

import dac_switch_route as route  # noqa: E402
import rings  # noqa: E402
import sky130  # noqa: E402

#: Four rows alternating by flavour, which is the arrangement the block has:
#: the ladder's nfet rows at the bottom, then its pfet rows, with the logic's
#: above. All four rings start at the same x, as the block's do, because the
#: rows are packed from one origin.
RUNG = {
    "n0": {"centre": ((-1.0, 0.0), (100.0, 3.0))},
    "p0": {"centre": ((-1.0, 9.0), (100.0, 13.0))},
    "nl0": {"centre": ((-1.0, 20.0), (100.0, 26.0))},
    "pl0": {"centre": ((-1.0, 33.0), (100.0, 40.0))},
}

#: What `tie_ladder_sources` returns for those rows: the nfet rows source to
#: `vss`, which is also their body tie, and the pfet rows to `vref`, which is
#: not. `rows` is `{row: (spine_x, reach, rail_y)}`.
SPINES = {
    "vss": {"spine_x": -3.0, "rows": {"n0": (-3.0, 90.0, 1.5)}},
    "vref": {"spine_x": -2.5, "rows": {"p0": (-2.5, 90.0, 11.0)}},
}


def recorder() -> tuple[list, callable]:
    drawn: list = []

    def rectangle(_cell, lower, upper, spec):
        drawn.append((spec, *lower, *upper))

    return drawn, rectangle


def test_the_frame_bars_are_the_ring_that_was_drawn(monkeypatch):
    """`_frame_bars` has to be `rings.frame`, or every check below is blind.

    It is a second copy of four rectangles, kept because a polygon in a GDS
    carries no net and the checks need to know which ring each bar belongs
    to. So it is held to the original by running the original.
    """
    drawn, rectangle = recorder()
    monkeypatch.setattr(rings, "rectangle", rectangle)
    centre = ((-1.0, 0.0), (100.0, 3.0))
    half = route.RING_STRAP / 2
    rings.frame(None, centre, half, sky130.METAL1_GDS)
    assert [tuple(row[1:]) for row in drawn] == route._frame_bars(centre, half)


def test_a_source_spine_is_vied_onto_its_ring_only_where_the_nets_are_equal():
    drawn, rectangle = recorder()
    vias = route.tie_sources_to_rings(None, RUNG, SPINES, rectangle)
    # `vss` is the nfet row's source *and* its body tie, so it is joined.
    # `vref` is the pfet row's source and `vdd` is its ring: joining those two
    # is the short that puts every code on the wrong rail, and it is the one
    # pair in this block whose separation only an extraction can confirm.
    assert sorted(vias) == [("vss", "n0")]
    assert vias[("vss", "n0")] == (-1.0, 1.5)
    assert {row[0] for row in drawn} == {sky130.VIA1_GDS}
    assert len(drawn) == 1


def test_a_block_where_no_spine_shares_its_ring_s_net_is_refused():
    """Drawing nothing is what a wrong `BULK_NETS` would look like."""
    _drawn, rectangle = recorder()
    only_pfet = {"vref": SPINES["vref"]}
    with pytest.raises(ValueError, match="no source spine shares a net"):
        route.tie_sources_to_rings(None, RUNG, only_pfet, rectangle)


def test_a_rail_outside_its_own_ring_is_refused_rather_than_vied_into_space():
    _drawn, rectangle = recorder()
    adrift = {"vss": {"spine_x": -3.0, "rows": {"n0": (-3.0, 90.0, 7.0)}}}
    with pytest.raises(ValueError, match="never crosses the left frame"):
        route.tie_sources_to_rings(None, RUNG, adrift, rectangle)


def test_the_spine_clears_every_ring_s_own_metal1():
    spine_x = route.ring_spine_x(RUNG)
    nearest = min(v["centre"][0][0] for v in RUNG.values())
    gap = (nearest - route.RING_STRAP / 2) - (spine_x + route.RING_STRAP / 2)
    assert gap >= sky130.METAL1_SPACING - 1e-9
    # And it is left of the rings rather than merely clear of them, since a
    # spine inside the rows would have the devices to clear as well.
    assert spine_x < nearest


def test_every_ring_of_the_net_is_joined_and_no_ring_of_the_other():
    drawn, rectangle = recorder()
    joined = route.tie_rings_to_spine(None, RUNG, "vdd", route.ring_spine_x(RUNG), rectangle)
    assert sorted(joined) == ["p0", "pl0"]
    assert {row[0] for row in drawn} == {sky130.METAL1_GDS}
    # One bar a ring and one spine down the side of them.
    assert len(drawn) == len(joined) + 1
    bars = [row for row in drawn if row[3] - row[1] > row[4] - row[2]]
    assert len(bars) == len(joined)
    # Each bar reaches its own ring's left frame rather than stopping short,
    # because the merge with that frame is the join: there is no via.
    for bar in bars:
        assert bar[3] == pytest.approx(-1.0 + route.RING_STRAP / 2)


def test_a_net_on_one_ring_is_a_stub_and_is_refused():
    _drawn, rectangle = recorder()
    one = {"p0": RUNG["p0"], "n0": RUNG["n0"]}
    with pytest.raises(ValueError, match="is a stub rather than a join"):
        route.tie_rings_to_spine(None, one, "vdd", route.ring_spine_x(one), rectangle)


def test_a_spine_that_would_merge_with_a_foreign_ring_is_refused():
    """The guard, mutated: the spine pushed into the rings it passes.

    `vdd`'s bars have to reach into the rows' x range to merge with their own
    frames, so they pass the x where a `vss` ring's left frame stands, and
    only the y they do it at keeps them apart. That is a property of the row
    order and not of the function, which is why it is checked and not argued.
    """
    _drawn, rectangle = recorder()
    with pytest.raises(SystemExit, match="under METAL1_SPACING"):
        route.tie_rings_to_spine(None, RUNG, "vdd", -1.0, rectangle)


def test_the_two_flavours_rings_are_one_width_so_the_strap_figure_holds():
    """`RING_STRAP` is a `min` over the flavours; this is why it may be."""
    assert rings.PSUB.strap_width == rings.NWELL.strap_width == route.RING_STRAP
