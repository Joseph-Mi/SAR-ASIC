"""Placement and stream-out held to the electrical unit ordering.

Contract: expectations come from the permutation, branch ownership and process
geometry, rather than a second placement table.
"""

from __future__ import annotations

import numpy as np
import pytest

import sky130
import template
from array_gds import TOP, read_units, write_gds
from array_geometry import contact_reach, output_margin
from array_place import DUMMY_RING, placement
from interface import N_BITS
from mismatch import PLACEMENT_BLOCK, block_interleaved, interleaved
from sar import branch_slices

RESOLUTIONS = (1, 4, N_BITS)
GDS_TOLERANCE = 1e-3


def permutation(units):
    ordered = sorted((u for u in units if u.slot is not None), key=lambda u: (u.y, u.x))
    result = np.empty(len(ordered), dtype=int)
    for physical, unit in enumerate(ordered):
        result[unit.slot] = physical
    return result


@pytest.mark.parametrize("n_bits", RESOLUTIONS)
def test_positions_implement_the_golden_permutation(n_bits):
    drawn = placement(n_bits)
    np.testing.assert_array_equal(permutation(drawn.units), block_interleaved(n_bits))
    for branch, slots in enumerate(branch_slices(n_bits)):
        assert {u.slot for u in drawn.units if u.branch == branch} == set(
            range(slots.start, slots.stop)
        )
    terminator = [u for u in drawn.units if u.slot == 2**n_bits - 1]
    assert len(terminator) == 1
    assert terminator[0].branch == n_bits


def test_the_ring_and_unused_sites_are_filled_with_dummies():
    drawn = placement()
    sites = {(u.column, u.row): u for u in drawn.units}
    assert len(sites) == drawn.columns * drawn.rows
    for (column, row), unit in sites.items():
        perimeter = (
            column < DUMMY_RING
            or column >= drawn.columns - DUMMY_RING
            or row < DUMMY_RING
            or row >= drawn.rows - DUMMY_RING
        )
        if perimeter:
            assert unit.slot is None
            assert unit.branch is None
    assert sum(u.slot is not None for u in sites.values()) == 2**N_BITS


def test_drawn_geometry_and_keepaway_fit_the_strip():
    """Keep-away against the strip, packing against the array's own budget.

    Those are two different heights since the digital half came down to 70 um:
    the array is budgeted `template.ARRAY_HEIGHT_BUDGET` and the strip is
    taller than that, so "one more row would not fit" is a statement about the
    budget. Checking it against the strip asserted that the array fills
    whatever the split leaves it, which is the behaviour that budget exists to
    stop.
    """
    drawn = placement()
    width, strip_height = template.analog_strip()
    height = min(strip_height, template.ARRAY_HEIGHT_BUDGET)
    assert drawn.pitch_x >= sky130.mim_pitch(drawn.side)
    assert drawn.pitch_y >= sky130.mim_pitch(drawn.side)
    for unit in drawn.units:
        assert unit.x - contact_reach() >= sky130.MIM_METAL_SPACING
        assert unit.y >= sky130.MIM_METAL_SPACING
        assert unit.x + drawn.side + sky130.MIM_METAL_SPACING + output_margin(N_BITS) <= width
        assert unit.y + drawn.side + sky130.MIM_METAL_SPACING <= strip_height
    assert (
        max(u.y for u in drawn.units) + drawn.side + sky130.MIM_METAL_SPACING + drawn.pitch_y
        > height
    )


@pytest.mark.parametrize("n_bits", RESOLUTIONS)
def test_streamed_positions_and_ownership_match_the_golden_model(tmp_path, n_bits):
    pytest.importorskip("gdspy")
    drawn = placement(n_bits)
    path = tmp_path / "cap_array.gds"
    write_gds(drawn, path)
    units = read_units(path)
    np.testing.assert_array_equal(permutation(units), block_interleaved(n_bits))
    assert sorted((u.slot, u.branch) for u in units if u.slot is not None) == sorted(
        (u.slot, u.branch) for u in drawn.units if u.slot is not None
    )
    assert len(units) == len(drawn.units)


def test_the_array_is_block_interleaved_and_not_fully_interleaved():
    """The full interleave is what extraction showed loses two codes.

    Pinned three ways, because the constant alone would not catch a revert of
    the generator: the drawn order is the block permutation, it is *not* the
    full interleave, and the mechanism holds -- a branch with no more units
    than a chunk comes out contiguous, which is what shortens the trunks whose
    wire per unit is worst.
    """
    drawn = permutation(placement(N_BITS).units)
    np.testing.assert_array_equal(drawn, block_interleaved(N_BITS))
    assert not np.array_equal(drawn, interleaved(N_BITS))

    for branch, slots in enumerate(branch_slices(N_BITS)):
        physical = sorted(drawn[slots.start : slots.stop])
        chunks = len({slot // PLACEMENT_BLOCK for slot in range(slots.start, slots.stop)})
        contiguous = physical == list(range(physical[0], physical[0] + len(physical)))
        # A branch is contiguous when its slots fall inside ONE chunk -- which
        # is not the same as having no more units than a chunk, because branch
        # k starts at slot 2**k - 1 and so straddles. Branch 4 has exactly
        # PLACEMENT_BLOCK units and spans two chunks; asserting on size alone
        # claims a mechanism the permutation does not have.
        assert contiguous == (chunks == 1), (
            f"branch {branch}: {slots.stop - slots.start} units over {chunks} "
            f"chunk(s), contiguous={contiguous}"
        )
        # and every branch is drawn tighter than the full interleave drew it
        span = physical[-1] - physical[0]
        was = interleaved(N_BITS)[slots.start : slots.stop]
        assert span <= int(was.max() - was.min())


def test_readback_detects_a_swapped_placement(tmp_path):
    gdspy = pytest.importorskip("gdspy")
    path = tmp_path / "cap_array.gds"
    write_gds(placement(), path)
    library = gdspy.GdsLibrary(infile=str(path))
    refs = [r for r in library.cells[TOP].references if r.ref_cell.name != "dummy"]
    refs[0].origin, refs[1].origin = refs[1].origin, refs[0].origin
    library.write_gds(str(path))
    assert not np.array_equal(permutation(read_units(path)), block_interleaved(N_BITS))


@pytest.mark.parametrize("kwargs", [{"n_bits": 0}, {"height": 1.0}, {"width": 1.0}])
def test_an_unplaceable_array_is_refused(kwargs):
    with pytest.raises(ValueError):
        placement(**kwargs)


def test_streamed_capacitors_have_the_specified_plates_and_contacts(tmp_path):
    gdspy = pytest.importorskip("gdspy")
    path = tmp_path / "cap_array.gds"
    drawn = placement()
    write_gds(drawn, path)
    library = gdspy.GdsLibrary(infile=str(path))
    refs = library.cells[TOP].references
    assert len(refs) == len(drawn.units)
    for ref in refs:
        polygons = ref.get_polygons(by_spec=True)
        (plate,) = polygons[sky130.MIM_GDS_PLATE]
        bottom = polygons[sky130.MIM_GDS_BOTTOM]
        # The capacitor's own contact and pad are the ones over the plate. A
        # dummy carries a second via3 and a metal4 strap beside the plate,
        # which short its two terminals together; they are not this unit's
        # upper contact and the geometry here is not about them.
        (contact,) = [c for c in polygons[sky130.MIM_GDS_CONTACT] if all(gdspy.inside(c, [plate]))]
        (upper,) = [u for u in polygons[sky130.MIM_GDS_UPPER] if all(gdspy.inside(u, [plate]))]
        np.testing.assert_allclose(
            plate.max(axis=0) - plate.min(axis=0), drawn.side, atol=GDS_TOLERANCE, rtol=0
        )
        expanded = [
            (
                plate.min(axis=0)[0] - sky130.MIM_PLATE_ENCLOSURE,
                plate.min(axis=0)[1] - sky130.MIM_PLATE_ENCLOSURE,
            ),
            (
                plate.max(axis=0)[0] + sky130.MIM_PLATE_ENCLOSURE,
                plate.max(axis=0)[1] + sky130.MIM_PLATE_ENCLOSURE,
            ),
        ]
        assert all(gdspy.inside(expanded, bottom))
        assert np.all(contact.min(axis=0) > plate.min(axis=0))
        assert np.all(contact.max(axis=0) < plate.max(axis=0))
        assert np.prod(upper.max(axis=0) - upper.min(axis=0)) >= sky130.METAL4_MIN_AREA
    actual = {(u.column, u.row): u for u in read_units(path)}
    for unit in drawn.units:
        found = actual[(unit.column, unit.row)]
        assert found.x == pytest.approx(unit.x, abs=GDS_TOLERANCE)
        assert found.y == pytest.approx(unit.y, abs=GDS_TOLERANCE)


def test_readback_uses_plate_geometry_rather_than_reference_origins(tmp_path):
    gdspy = pytest.importorskip("gdspy")
    path = tmp_path / "cap_array.gds"
    drawn = placement()
    write_gds(drawn, path)
    library = gdspy.GdsLibrary(infile=str(path))
    branch = library.cells["branch_0"]
    displacement = sky130.mim_pitch(drawn.side)
    for polygon in branch.polygons:
        polygon.translate(displacement, 0)
    library.write_gds(str(path))
    recovered = next(u for u in read_units(path) if u.branch == 0)
    expected = next(u for u in drawn.units if u.branch == 0)
    assert recovered.x == pytest.approx(expected.x + displacement)
