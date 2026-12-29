"""The committed figures, and whether anything can still say they are right.

`scripts/readme_figures.py --check` is the gate: it recomputes the digest of
every input each figure was drawn from and names any that have moved. It has
always been run by CI and by nothing else, which is how it came to fail twice
in two days on a branch whose author had run every other gate locally -- a
check that only exists in CI is a check you meet after the twenty-minute run,
not before you push. Running it from here puts it in `make lint`, which is
two seconds and is what gets run before a push.

The rest of this file is about the other half: whether the gate is worth
running. A provenance check can fail in both directions. It cries wolf when
it watches a file that cannot move the picture -- which is what happened to
`floorplan.png`, twice, over a docstring and a new function in
`tech/template.py`, both times redrawing byte-identical. And it goes quiet
when the figure reads something nobody declared. So the tests here are a
control for each direction: a number that moves must be caught, and a module
the drawing reaches for must be covered.
"""

from __future__ import annotations

import ast
import importlib.util
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO / p) for p in ("tech", "reference", "studies")]

#: Where a module of the repository's own layers may live, for resolving an
#: import back to the file it names.
LAYERS = ("tech", "reference", "model", "sim", "layout", "studies", "figures")


def _figures():
    """`scripts/readme_figures.py` is a script, not an importable module."""
    spec = importlib.util.spec_from_file_location(
        "readme_figures", REPO / "scripts" / "readme_figures.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def module_path(name: str) -> pathlib.Path | None:
    """The file a bare import names, or None if it is not ours."""
    for layer in LAYERS:
        candidate = REPO / layer / f"{name}.py"
        if candidate.exists():
            return candidate
    return None


def imports(path: pathlib.Path) -> set[pathlib.Path]:
    """Every file of this repository a module imports, directly.

    Read rather than executed, so this needs no plotting stack: the figures
    are drawn by modules that import matplotlib, and the point of the gate
    is that it runs where matplotlib does not.
    """
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names = [node.module.split(".")[0]]
        found |= {p for p in (module_path(name) for name in names) if p}
    return found


def test_every_committed_figure_is_current():
    """The gate itself, now inside the two-second one instead of only CI.

    A failure here does not mean a figure is wrong. It means nothing can say
    that it is right, which for a committed artifact is the same thing.
    `make readme-figures` redraws them and rewrites the manifest.
    """
    figures = _figures()
    assert figures.check() == 0


def test_the_check_reports_a_figure_whose_input_has_moved():
    """The control, because a gate that cannot fail grades nothing.

    Moved by monkeypatching rather than by editing a file, and that is not
    only for tidiness: an edit that keeps a file the same size inside the
    same second is invisible to Python's bytecode cache, so a module can go
    on importing as its edited self after the edit is undone. That cost an
    hour here -- a figure appeared to change by 97 um2 and had not -- and a
    test that edits files to prove a point is a test that can inherit it.
    """
    figures = _figures()
    figure = next(f for f in figures.FIGURES if f.name == "floorplan.png")
    spec = next(s for s in figure.sources if s.startswith(figures.FACTS))
    before = figures.digest(spec)
    facts = sys.modules.get("floorplan_facts") or importlib.import_module("floorplan_facts")
    kept = facts.text
    try:
        facts.text = lambda: kept().replace("split 65.000", "split 70.000")
        after = figures.digest(spec)
    finally:
        facts.text = kept
    assert after != before, "the floorplan's split can move without its digest moving"
    assert figures.digest(spec) == before, "the control did not put the figure back"


def test_what_the_floorplan_is_drawn_from_is_its_answers_and_not_its_sources():
    """Why that figure's provenance is a `facts:` source and not three files.

    It was `tech/template.py`, `tech/floorplan.py` and the vendored DEF,
    hashed whole. All three are read only for the numbers they answer with,
    and two of them are among the most-edited files in the repository, so
    the figure went stale on edits that could not reach it: a function added
    to `template` in one commit, a docstring in another, and on both
    occasions `make readme-figures` redrew the same bytes.

    Measured, each with the bytecode cache cleared first, so that the three
    rows are the source and not a stale import:

        a function appended to tech/template.py     check rc 0
        template.DIGITAL_HEIGHT 65 -> 70            STALE floorplan.png
        the ledger's glue 18.180 -> 22.980 wide     STALE floorplan.png

    So the narrower provenance still fails on everything that can move the
    picture, which is the only property worth having.
    """
    figures = _figures()
    figure = next(f for f in figures.FIGURES if f.name == "floorplan.png")
    assert any(spec.startswith(figures.FACTS) for spec in figure.sources)
    files = [spec for spec in figure.sources if not spec.startswith(figures.FACTS)]
    assert not [spec for spec in files if spec.startswith("tech/")], (
        f"{files} puts a module back where the answers belong"
    )


def test_every_module_the_floorplan_figure_imports_is_covered_by_a_source():
    """The other direction, and the hazard a narrower provenance creates.

    Hashing the answers means the files behind them are no longer watched,
    so if the drawing starts reading something those answers do not carry,
    nothing would notice it moving. This reads the drawing module, resolves
    every repository module it imports, and requires each to be covered --
    by a declared source, or by the facts module reaching it itself.

    Scoped to this figure on purpose. The same question asked of the other
    seven fails today: `placement.png` declares `studies/plots.py` and its
    baseline while that module imports `mismatch`, `sky130`, `noise_study`,
    `placement_study`, `unit_study` and `yield_study`, and the four model
    figures reach `tech/tinytapeout.py` through `studies/diagrams.py`. That
    is a real gap and it is not this change's to close -- widening those
    figures' sources would make them cry wolf the way this one did, so the
    fix for them is the same facts treatment, one figure at a time.
    """
    figures = _figures()
    figure = next(f for f in figures.FIGURES if f.name == "floorplan.png")
    covered: set[pathlib.Path] = set()
    for spec in figure.sources:
        if spec.startswith(figures.FACTS):
            facts = REPO / "studies" / f"{spec.split('.')[-1]}.py"
            covered |= {facts, *imports(facts)}
        else:
            covered |= set(figures._files(spec))
    drawing = REPO / "studies" / "floorplan_diagram.py"
    missing = sorted(str(p.relative_to(REPO)) for p in imports(drawing) - covered)
    assert not missing, f"the floorplan figure reads {missing} and records none of them"


def test_the_coverage_control_reports_a_source_that_was_dropped():
    """A set difference that is always empty is not a check.

    So the same resolver is run against a cover with the facts module taken
    out of it, which is exactly the mistake the narrowing could have made --
    recording the answers and forgetting that `template` and `floorplan` are
    now covered only through them. It has to name both.
    """
    figures = _figures()
    del figures
    drawing = REPO / "studies" / "floorplan_diagram.py"
    facts = REPO / "studies" / "floorplan_facts.py"
    whole = {facts, *imports(facts)}
    assert not imports(drawing) - ({drawing, *whole} | {REPO / "figures" / "house.py"})
    uncovered = sorted(p.name for p in imports(drawing) - {facts})
    assert "floorplan.py" in uncovered and "template.py" in uncovered, uncovered


def test_a_figure_that_is_not_committed_is_reported(tmp_path, monkeypatch):
    """A missing image reads as a pass unless the check looks for it.

    The README points at every one of these, so an image that is committed
    nowhere is the loudest failure this gate has and the easiest to not
    write: `current()` iterates sources, and a figure with no file still has
    all of its sources.
    """
    figures = _figures()
    monkeypatch.setattr(figures, "IMG_DIR", tmp_path)
    assert figures.check() == 1
