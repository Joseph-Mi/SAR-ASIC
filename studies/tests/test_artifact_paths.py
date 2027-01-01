"""Where a committed study artifact is read from.

The artifacts are worth more than the code that writes them -- a block sweep
is an hour of extraction and a table is half a second to check -- so the one
failure this directory cannot survive is a reader pointed somewhere the
writer does not write. That is not a stale number, which a diff shows and a
reviewer reads; it is a missing file, which takes the test, the plot and the
figure digest down together and says only `FileNotFoundError`.

It has happened. The artifacts moved into `studies/output/`, the grep that
confirmed the move rewrote every path with `studies` in it, and four readers
spelled theirs `pathlib.Path(__file__).with_name(...)`, which has no
`studies` in it to match. Nine model tests failed, five more errored and
`make figures` died, in two jobs, on nothing but a path.

So these tests are about spelling, and they say so. The first asks the
modules where they read, which is the quantity. The second is the control on
it. The third is the sweep that grep was, written down so that it runs --
and written over the directory's own contents rather than over a list of
names, so that a study added tomorrow is swept too.
"""

from __future__ import annotations

import pathlib
import re
import subprocess

import block_study
import noise_study
import placement_study
import study_points
import trunk_physics
import trunk_study
import unit_study
import yield_study

ROOT = pathlib.Path(__file__).resolve().parents[2]

#: Trees with no design source in them: a generated artifact or a scratch run
#: may name what it likes, and neither is committed.
SKIP = {"build", "runs", ".git"}

#: Any committed table, wherever it lives. `sim/` keeps its own beside the
#: module that writes them and `hdl/openlane/` beside the run that produced
#: them, which is why the sweep is over `studies/output/`'s contents and not
#: over this pattern on its own.
ARTIFACT = re.compile(r"[A-Za-z0-9_]*baseline\.txt")

#: How a path to this directory reads once the quotes, spaces and `pathlib`
#: joins have been squeezed out of it. Two spellings of one directory; what
#: the sweep refuses is a third.
DIRECTORY = ("study_points.OUTPUT/", "studies/output/")

#: The one artifact a study names that is not its own: the hardened macro's
#: area, which `hdl/openlane/` writes and the floorplan diagram reads. Named
#: here so that the rule below is "the directory is stated" rather than "the
#: directory is ours", which would make this an exception with nowhere to go.
FOREIGN = "hdl/openlane/"

#: The modules that declare one, and the attribute each declares it as.
DECLARED = {
    "yield_study.BASELINE": yield_study.BASELINE,
    "noise_study.BASELINE": noise_study.BASELINE,
    "placement_study.BASELINE": placement_study.BASELINE,
    "unit_study.BASELINE": unit_study.BASELINE,
    "block_study.OUT": block_study.OUT,
    "trunk_study.OUT": trunk_study.OUT,
    "trunk_physics.OUT": trunk_physics.OUT,
}


def sources() -> list[pathlib.Path]:
    return [p for p in ROOT.rglob("*.py") if not SKIP.intersection(p.relative_to(ROOT).parts)]


def mentions(line: str, name: str) -> bool:
    """Is `name` in `line` as a filename, rather than as the tail of one?

    One committed table's basename can be a suffix of another's -- the tile
    scope of a per-block measurement is named by prefixing it -- and then a
    plain `in` finds the SHORT name inside the long path, goes looking for
    the short name joined to this directory, does not find that, and reports
    a correctly written line as wrong.

    The names are described rather than quoted here on purpose: the sweep
    below forbids a bare basename in any Python source, so spelling them out
    made this docstring fail the test it documents. That is the second time
    a test in this repository has broken the test beside it by naming its
    subject.
    """
    return re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}", line) is not None


def squeezed(line: str) -> str:
    """A path expression with everything but its segments taken out.

    `ROOT / "studies" / "output" / "block_baseline.txt"` and
    `"studies/output/block_baseline.txt"` are one directory written two ways,
    and this is what makes them the same string.
    """
    return re.sub(r"""["'\s]""", "", line)


def test_every_study_artifact_is_read_from_where_it_is_written():
    """The quantity, asked of the modules rather than of their source: which
    path each one resolves, and whether a file is there."""
    for name, path in DECLARED.items():
        assert path.parent == study_points.OUTPUT, f"{name} reads outside the output directory"
        assert path.is_file(), f"{name} names {path}, which is not there"


def test_the_output_directory_is_where_it_is_claimed_to_be():
    """The control on the test above, which would pass unchanged if `OUTPUT`
    itself moved: every path derived from it would still agree with it, and
    none of them would exist."""
    assert study_points.OUTPUT == ROOT / "studies" / "output"
    assert study_points.OUTPUT.is_dir()
    assert [p.name for p in study_points.OUTPUT.iterdir() if p.suffix != ".txt"] == []


def test_no_source_names_a_committed_artifact_outside_its_own_directory():
    """The sweep, over the directory's own contents rather than over a list.

    Every committed artifact's basename, everywhere it is written in Python,
    must be joined to the directory it lives in. This is the check the four
    moved readers failed.
    """
    names = sorted(p.name for p in study_points.OUTPUT.iterdir())
    assert names, "the output directory is empty, so this test proves nothing"
    wrong = [
        f"{source.relative_to(ROOT)}:{number}: {line.strip()}"
        for source in sources()
        for number, line in enumerate(source.read_text().splitlines(), 1)
        for name in names
        if mentions(line, name) and not any(d + name in squeezed(line) for d in DIRECTORY)
    ]
    assert not wrong, "an artifact named outside studies/output:\n" + "\n".join(wrong)


def test_nothing_in_this_package_names_an_artifact_without_saying_where_it_is():
    """The stricter half, and the one that catches a name the sweep has never
    seen: inside `studies/`, a `*_baseline.txt` is written with its directory
    beside it or not at all -- so a new study cannot arrive pointed at a
    directory nothing writes to."""
    wrong = [
        f"{source.name}:{number}: {line.strip()}"
        for source in sorted((ROOT / "studies").glob("*.py"))
        for number, line in enumerate(source.read_text().splitlines(), 1)
        if ARTIFACT.search(line)
        and FOREIGN not in line
        and not any(d in squeezed(line) for d in DIRECTORY)
    ]
    assert not wrong, "an artifact named with no directory:\n" + "\n".join(wrong)


def tracked() -> list[str]:
    """Every file git tracks, Python included -- `sources()` walks the disk."""
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return [f for f in listed.stdout.split("\0") if f]


def directory_before(line: str, name: str) -> list[str]:
    """The directory each mention of `name` in `line` is reached through.

    A bare basename is prose -- `docs/` and this repository's own notes
    name a table mid-sentence and mean the one table -- so it yields
    nothing. What this reports is a mention that states a path, because
    that is the one that can be WRONG.
    """
    return [
        match.group(1)
        for match in re.finditer(rf"([\w./-]*/)?{re.escape(name)}", squeezed(line))
        if match.group(1)
    ]


def test_no_tracked_file_of_any_kind_points_an_artifact_at_another_directory():
    """The half the sweep above cannot see, because it reads `*.py` alone.

    The Makefile builds these, the workflows schedule them, the shell
    scripts pass them to Magic and the documents quote them -- and a path
    in any of those is exactly as able to name a directory nothing writes
    to. When the artifacts moved into `studies/output/` it was a `sed`
    over every file that caught the Makefile, so the check that ran
    afterwards was weaker than the fix that preceded it.

    A bare basename passes, because prose names a table mid-sentence and
    means the one table. A path does not get that latitude. Both of
    `DIRECTORY`'s spellings are accepted, which is the whole reason that
    constant is shared rather than restated here -- the first version of
    this test spelled the directory itself and called the nine studies
    that reach it through `OUTPUT` wrong.
    """
    names = sorted(p.name for p in study_points.OUTPUT.iterdir())
    assert names, "the output directory is empty, so this test proves nothing"
    wrong = []
    for path in tracked():
        if path.startswith("studies/output/"):
            continue
        try:
            lines = (ROOT / path).read_text().splitlines()
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        for number, line in enumerate(lines, 1):
            for name in names:
                if name not in line:
                    continue
                for where in directory_before(line, name):
                    if not any(where.endswith(d) for d in DIRECTORY):
                        wrong.append(f"{path}:{number}: {name} reached through {where!r}")
    assert not wrong, "an artifact pointed at another directory:\n" + "\n".join(wrong)
