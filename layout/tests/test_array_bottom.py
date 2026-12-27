"""Bottom-plate ownership checked by extracting the streamed metal stack.

Contract: each labelled branch reaches exactly its golden-model slots through
metal and vias, without borrowing connectivity from instance names.
"""

from __future__ import annotations

import pytest

import plates
import sky130
from array_bottom import branch_label
from array_check import extract
from array_gds import TOP, write_gds
from array_geometry import port_side
from array_place import placement
from interface import N_BITS
from sar import branch_slices

RESOLUTIONS = (1, 4, N_BITS)


@pytest.mark.parametrize("n_bits", RESOLUTIONS)
def test_extracted_branches_match_the_golden_unit_sets(tmp_path, n_bits):
    gdspy = pytest.importorskip("gdspy")
    pytest.importorskip("klayout.db")
    drawn = placement(n_bits)
    path = tmp_path / "cap_array.gds"
    write_gds(drawn, path)
    library = gdspy.GdsLibrary(infile=str(path))
    extractor, probe = extract(path)
    labels = {label.text: label for label in library.cells[TOP].labels}
    nets = {}
    for branch in range(n_bits + 1):
        label = labels[branch_label(branch, n_bits)]
        nets[branch] = probe("m3", *label.position)
    assert len(set(nets.values())) == n_bits + 1, "bottom branches are shorted"
    members = {branch: set() for branch in nets}
    for unit in drawn.units:
        net = probe("m3", unit.x + drawn.side / 2, unit.y + drawn.side / 2)
        for branch, wanted in nets.items():
            if net == wanted:
                assert unit.slot is not None, "a bottom branch reaches a perimeter dummy"
                members[branch].add(unit.slot)
    for branch, slots in enumerate(branch_slices(n_bits)):
        assert members[branch] == set(range(slots.start, slots.stop))
    assert members[n_bits] == {2**n_bits - 1}
    assert extractor.netlist() is not None


def test_a_removed_bottom_via_is_detected(tmp_path):
    gdspy = pytest.importorskip("gdspy")
    pytest.importorskip("klayout.db")
    drawn = placement()
    path = tmp_path / "cap_array.gds"
    write_gds(drawn, path)
    library = gdspy.GdsLibrary(infile=str(path))
    cell = library.cells["branch_0"]
    cell.polygons = [p for p in cell.polygons if (p.layers[0], p.datatypes[0]) != sky130.VIA2_GDS]
    library.write_gds(str(path))
    extractor, probe = extract(path)
    label = next(
        label for label in library.cells[TOP].labels if label.text == branch_label(0, N_BITS)
    )
    unit = next(u for u in drawn.units if u.slot == 0)
    assert probe("m3", unit.x + drawn.side / 2, unit.y + drawn.side / 2) != probe(
        "m3", *label.position
    )
    assert extractor.netlist() is not None


def test_a_short_between_bottom_branches_is_detected(tmp_path):
    gdspy = pytest.importorskip("gdspy")
    pytest.importorskip("klayout.db")
    drawn = placement()
    path = tmp_path / "cap_array.gds"
    write_gds(drawn, path)
    library = gdspy.GdsLibrary(infile=str(path))
    top = library.cells[TOP]
    labels = {label.text: label for label in top.labels}
    first, second = (labels[branch_label(branch, N_BITS)].position for branch in range(2))
    top.add(
        gdspy.FlexPath(
            [first, (first[0], second[1]), second],
            sky130.METAL3_WIDTH_MIN,
            layer=sky130.METAL3_GDS[0],
            datatype=sky130.METAL3_GDS[1],
        )
    )
    library.write_gds(str(path))
    extractor, probe = extract(path)
    assert probe("m3", *first) == probe("m3", *second)
    assert extractor.netlist() is not None


def test_every_port_leaves_the_right_face_clear_of_its_neighbours(tmp_path):
    """A router leaves each port on metal3, so the heights are what must be apart."""
    gdspy = pytest.importorskip("gdspy")
    path = tmp_path / "cap_array.gds"
    write_gds(placement(), path)
    top = gdspy.GdsLibrary(infile=str(path)).cells[TOP]
    ports = [
        label for label in top.labels if (label.layer, label.texttype) == sky130.METAL3_LABEL_GDS
    ]
    names = {branch_label(k, N_BITS) for k in range(N_BITS + 1)} | {plates.DUMMY_TIE}
    assert sorted(label.text for label in ports) == sorted(names)
    heights = sorted(float(label.position[1]) for label in ports)
    apart = min(high - low for low, high in zip(heights, heights[1:], strict=False))
    assert apart >= sky130.METAL3_WIDTH_MIN + sky130.METAL3_SPACING
    edge = top.get_bounding_box()[1][0]
    assert all(edge - label.position[0] <= port_side() for label in ports)


def test_the_routed_gds_stays_inside_the_analog_strip(tmp_path):
    gdspy = pytest.importorskip("gdspy")
    import template

    path = tmp_path / "cap_array.gds"
    write_gds(placement(), path)
    library = gdspy.GdsLibrary(infile=str(path))
    lower, upper = library.cells[TOP].get_bounding_box()
    width, height = template.analog_strip()
    assert lower[0] >= 0 and lower[1] >= 0
    assert upper[0] <= width and upper[1] <= height
