"""Interleaved capacitor coordinates within the tile's analog strip.

Contract: slots retain electrical branch order; sorting their coordinates by
row then column recovers physical order, including the terminating unit.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import sky130
import template
from array_geometry import FIRST_LANE, ROW_LANES, contact_reach, output_margin, pitch_x, pitch_y
from interface import N_BITS
from mismatch import block_interleaved
from sar import branch_slices

DUMMY_RING = 1


@dataclass(frozen=True)
class Unit:
    """A plate's lower-left corner in micrometres and its electrical owner.

    A missing slot denotes perimeter or filler, not the terminating capacitor.
    The terminating capacitor's branch equals the converter resolution.
    """

    x: float
    y: float
    column: int
    row: int
    slot: int | None
    branch: int | None


@dataclass(frozen=True)
class Placement:
    """A rectangular field, with every unused site filled by a dummy."""

    n_bits: int
    side: float
    columns: int
    rows: int
    pitch_x: float
    pitch_y: float
    units: tuple[Unit, ...]
    #: Metal1 lanes reserved in each row's pitch. Carried here rather than
    #: recomputed by the router, so the pitch the plates were placed on and
    #: the lanes the router draws into cannot disagree.
    lanes: int = ROW_LANES


def placement(
    n_bits: int = N_BITS,
    *,
    side: float | None = None,
    width: float | None = None,
    height: float | None = None,
) -> Placement:
    """Place the electrical permutation with room for bottom contacts and tracks.

    Separate polygons cannot claim shared-plate spacing even when their owners
    match. Branch interconnect is outside this placement contract.
    """
    if not isinstance(n_bits, int) or n_bits < 1:
        raise ValueError("resolution must be a positive integer")
    strip_width, strip_height = template.analog_strip()
    width = strip_width if width is None else width
    # The array's own budget, not the whole strip: the loop below maximises
    # rows, so an unbounded array grows to fill whatever the digital split
    # leaves it. See `template.ARRAY_HEIGHT_BUDGET`.
    height = min(strip_height, template.ARRAY_HEIGHT_BUDGET) if height is None else height
    side = sky130.mim_side() if side is None else side
    if not all(math.isfinite(v) and v > 0.0 for v in (width, height, side)):
        raise ValueError("strip dimensions and unit side must be finite and positive")
    count = 2**n_bits
    horizontal = pitch_x(side)
    vertical = pitch_y(ROW_LANES, side)
    rows = math.floor((height - 2 * sky130.MIM_METAL_SPACING - side) / vertical) + 1
    interior = rows - 2 * DUMMY_RING
    if interior < 1:
        raise ValueError("the array and dummy ring do not fit the analog strip")
    per_row = -(-count // interior)
    columns = per_row + 2 * DUMMY_RING
    reach = (columns - 1) * horizontal + side + contact_reach()
    reach += 2 * sky130.MIM_METAL_SPACING + output_margin(n_bits)
    if reach > width:
        raise ValueError("the contacted array and branch outputs do not fit the analog strip")
    owners = [n_bits] * count
    for branch, slots in enumerate(branch_slices(n_bits)):
        owners[slots] = [branch] * (slots.stop - slots.start)
    order = block_interleaved(n_bits)
    physical_slots = [0] * count
    for slot, physical in enumerate(order):
        physical_slots[int(physical)] = slot
    units = []
    for row in range(rows):
        for column in range(columns):
            physical = (row - DUMMY_RING) * per_row + column - DUMMY_RING
            interior = (
                DUMMY_RING <= row < rows - DUMMY_RING
                and DUMMY_RING <= column < columns - DUMMY_RING
            )
            slot = physical_slots[physical] if interior and physical < count else None
            units.append(
                Unit(
                    x=sky130.MIM_METAL_SPACING + contact_reach() + column * horizontal,
                    y=sky130.MIM_METAL_SPACING + row * vertical,
                    column=column,
                    row=row,
                    slot=slot,
                    branch=None if slot is None else owners[slot],
                )
            )
    return Placement(n_bits, side, columns, rows, horizontal, vertical, tuple(units), ROW_LANES)


def _row_branches(drawn: Placement) -> dict[int, set[int]]:
    """The distinct electrical branches each row holds."""
    rows: dict[int, set[int]] = {}
    for unit in drawn.units:
        if unit.slot is not None:
            rows.setdefault(unit.row, set()).add(unit.branch)
    return rows


def _rows_needing_a_tie(drawn: Placement) -> set[int]:
    """Rows where `route_dummy_tie` draws a lane of its own.

    Only interior rows with interior fillers get one. This is load-bearing and
    was got wrong once: counting a tie lane in *every* row makes the busiest
    row's demand one too many, and the busiest row is precisely the one packed
    with electrical units and therefore holding no filler at all. The
    pessimism is not safe -- it rejects a lane count that draws correctly.
    """
    return {
        unit.row
        for unit in drawn.units
        if unit.slot is None
        and 0 < unit.row < drawn.rows - 1
        and 0 < unit.column < drawn.columns - 1
    }


def lane_demand(drawn: Placement) -> int:
    """The most metal1 lanes any one row needs, counting ties where drawn."""
    ties = _rows_needing_a_tie(drawn)
    return max(
        len(branches) + (1 if row in ties else 0)
        for row, branches in _row_branches(drawn).items()
        if branches
    )


def lane_ranks(drawn: Placement) -> dict[tuple[int, int], int]:
    """Which metal1 lane each row's branches take, indexed `(row, branch)`.

    A row reserves `drawn.lanes` tracks and uses one per branch it actually
    holds, so the lanes follow the branch's **rank within its own row** --
    not the branch number. Equating the two reserves a track in every row for
    branches that have no unit in it. The block of ranks starts at
    `FIRST_LANE`, which keeps it under the bottom plates where it can.

    Raises when a row needs more lanes than its pitch reserves. That is the
    whole point of the function: the lane count and the row pitch are a fixed
    point -- a smaller pitch gives more rows, which gives fewer columns, which
    changes how many branches share a row -- so a change to `ROW_LANES` that
    does not converge has to fail here rather than draw a short. A lane index
    equal to `lanes` lands on the next row's lane zero: same layer, same y, no
    gap, and every dummy joined to a branch.
    """
    ties = _rows_needing_a_tie(drawn)
    ranks = {}
    for row, branches in _row_branches(drawn).items():
        need = len(branches) + (1 if row in ties else 0)
        if need > drawn.lanes:
            raise ValueError(
                f"row {row} holds {len(branches)} branches and needs {need} "
                f"lanes{' with its dummy tie' if row in ties else ''}, but the "
                f"row pitch reserves {drawn.lanes}; raise ROW_LANES"
            )
        first = min(FIRST_LANE, drawn.lanes - len(branches))
        for rank, branch in enumerate(sorted(branches)):
            ranks[(row, branch)] = first + rank
    return ranks
