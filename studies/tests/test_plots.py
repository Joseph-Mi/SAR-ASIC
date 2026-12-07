"""The committed sweeps' figures, held to drawing at all.

The same guard the explanatory diagrams have, for the same reason: a figure
script is the one kind of code nobody runs between writing it and wanting it,
so between those two moments the model underneath it moves and nothing says
so. These render both figures from the committed artifacts into a temporary
directory.

What they do not check is whether a picture is any good. That is what looking
at it is for.
"""

from __future__ import annotations

import pytest

import plots
import sky130

#: A figure that rendered to nothing is a blank canvas with a title on it.
#: Any real plot is far larger than this, in bytes.
MIN_BYTES = 10_000


@pytest.fixture(autouse=True)
def drawing():
    pytest.importorskip("matplotlib")


@pytest.mark.parametrize("figure", plots.FIGURES, ids=lambda f: f.__name__)
def test_every_figure_draws(figure, tmp_path):
    drawn = figure(out_dir=tmp_path)
    assert drawn.is_file()
    assert drawn.stat().st_size > MIN_BYTES, f"{drawn.name} came out suspiciously small"


def test_drawing_them_all_draws_each_one_once(tmp_path):
    drawn = plots.draw_all(tmp_path)
    assert len(drawn) == len(plots.FIGURES)
    assert len({path.name for path in drawn}) == len(drawn)
    assert all(path.is_file() for path in drawn)


def test_each_figure_reads_the_artifact_under_review(tmp_path):
    """Not a fresh run of the study. A plot of numbers nobody committed is a
    picture of something that was never reviewed, and the two diverge silently
    once a seed or a sweep point moves."""
    for figure in plots.FIGURES:
        assert "path" in figure.__code__.co_varnames[: figure.__code__.co_argcount]


def test_no_figure_is_defined_and_then_never_drawn():
    """A figure left out of the set is one nothing renders and nothing checks,
    which is the state this module exists to stay out of."""
    public = {
        name
        for name, value in vars(plots).items()
        if callable(value)
        and not name.startswith("_")
        and getattr(value, "__module__", None) == plots.__name__
        # Readers, not figures. Each study whose table a shared reader cannot
        # parse brings its own -- the placement sweep's first column is a name
        # rather than a measurement, which `read_table` has no reason to allow.
        # And `buildable_area` is a process rule the panels draw a line from,
        # pulled out of the figure precisely so the test below can disagree
        # with it -- which is the opposite of a figure nothing renders.
        and name not in ("draw_all", "main", "read_table", "read_placement", "buildable_area")
    }
    assert public == {figure.__name__ for figure in plots.FIGURES}


def test_the_buildable_line_is_the_processs_floor_and_not_the_projects_unit():
    """The figure draws a boundary and calls everything past it unmakeable.

    It drew that boundary at `CAP_MIN_AREA_MIM`, which is the unit DD-16 chose
    and not a floor at all -- four times the smallest plate the rules allow, so
    the figure declared a band of matching unbuildable that a 1.0 um MiM
    reaches comfortably. Nothing tested the line, which is why a committed
    figure carried the claim.

    Each flavour contributes its own kind of rule, so the test states both and
    the gap between the floor and the choice, rather than the number.
    """
    floor = plots.buildable_area()
    assert floor == pytest.approx(min(sky130.mim_min_area(), sky130.CAP_MIN_AREA_VPP))
    # The MiM is the smaller of the two, and strictly below the chosen unit.
    assert floor == pytest.approx(sky130.mim_min_area())
    assert floor < sky130.CAP_MIN_AREA_MIM
    # And the boundary is drawn in matching, which goes as the root of area:
    # mistaking the unit for the floor moves it by the root of their ratio.
    moved = (sky130.CAP_MIN_AREA_VPP / floor) ** 0.5
    assert moved == pytest.approx(1.8, abs=0.01)
