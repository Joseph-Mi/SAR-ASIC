"""The workflow's own timeouts, against the rule they are chosen by.

A step's timeout exists so that one level wedging trips *that step* and
names itself, leaving the job's own limit to bound the bill when several
wedge at once. That only works while the job's limit is above the sum of its
steps', and in the analog job it was not: the caps summed to 190 minutes
against a 180 minute job, so a wedged level would have taken the whole job
and named nothing. The claim was written in a comment beside the number,
which is why it could be false for months -- the same reason the MiM's area
rule and the corner sections came to be believed here.
"""

from __future__ import annotations

import pathlib
import re

import pytest

yaml = pytest.importorskip("yaml")

#: The repository root, found the way the prose test finds it.
REPO = pathlib.Path(__file__).resolve().parents[1]

WORKFLOWS = REPO / ".github" / "workflows"

#: GitHub cancels a job on a hosted runner at six hours whatever the file
#: says, so a limit above this is not a limit.
HOSTED_CAP_MINUTES = 360


def workflows() -> list[pathlib.Path]:
    return sorted(WORKFLOWS.glob("*.yml"))


def test_there_are_workflows_to_check():
    """So that a move or a rename reads as a failure and not as a clean run."""
    assert workflows(), f"no workflows under {WORKFLOWS}"


@pytest.mark.parametrize("path", workflows(), ids=lambda p: p.name)
def test_a_job_outlives_the_sum_of_its_steps(path):
    """Each job's own limit is above the sum of its steps'.

    Otherwise the job's limit is what trips and the run says only that the
    job was too slow, not which level was. Jobs whose steps carry no limits
    of their own are not in question: there is nothing to outlive.
    """
    spec = yaml.safe_load(path.read_text())
    for name, job in (spec.get("jobs") or {}).items():
        steps = sum(s.get("timeout-minutes", 0) for s in job.get("steps") or [])
        if not steps:
            continue
        limit = job.get("timeout-minutes")
        assert limit is not None, (
            f"{path.name}: job {name} bounds its steps but not itself, so several "
            f"wedging at once is unbounded"
        )
        assert limit > steps, (
            f"{path.name}: job {name} allows {limit} min while its steps allow "
            f"{steps}, so a wedged step cannot trip before the job does and the "
            f"run names the job instead of the level"
        )


@pytest.mark.parametrize("path", workflows(), ids=lambda p: p.name)
def test_no_limit_is_above_the_one_the_platform_enforces(path):
    """A number above the hosted cap reads as a limit and is not one."""
    spec = yaml.safe_load(path.read_text())
    for name, job in (spec.get("jobs") or {}).items():
        limit = job.get("timeout-minutes")
        if limit is not None:
            assert limit <= HOSTED_CAP_MINUTES, (
                f"{path.name}: job {name} allows {limit} min, above the "
                f"{HOSTED_CAP_MINUTES} the runner enforces"
            )


def test_every_shell_script_the_makefile_runs_goes_through_sh():
    """A script run bare needs an exec bit, and this repo cannot see one.

    `core.fileMode` is false in this checkout, so git stores a mode and
    ignores the working tree's. A script created 755 on disk is committed
    644, runs for whoever created it, and fails for everyone else -- which
    is what `lvs-glue` did: it was the one line of twelve that ran its
    script bare, it passed every local run, and it failed in CI with
    `Permission denied` on a fresh checkout.

    `git status` cannot catch this here and neither can running the target.
    So the convention the other eleven already follow is asserted instead:
    a `scripts/*.sh` in a recipe is invoked through `sh`.
    """
    makefile = (REPO / "Makefile").read_text()
    bare = []
    for number, line in enumerate(makefile.splitlines(), start=1):
        if not line.startswith("\t"):
            continue
        for match in re.finditer(r"(?<!\w)(\S*scripts/[\w.-]+\.sh)", line):
            call = match.group(1)
            before = line[: match.start()].rstrip()
            if not before.endswith(("sh", "bash")):
                bare.append(f"{number}: {call}")
    assert not bare, (
        "a recipe runs a shell script without `sh`, so it needs an exec bit "
        "that this checkout's core.fileMode=false cannot keep: " + "; ".join(bare)
    )


def test_every_drawn_block_has_a_target_that_draws_it():
    """`DRAWN_BLOCKS` and `LAYOUT_TARGET_*` are two halves of one fact.

    A block named in the first with no entry in the second expands to nothing
    in `layouts`, and `$(foreach)` over a missing variable is **silent** --
    which is the failure this repository keeps paying for, a gate that
    reports on whatever it found rather than on what it was asked about.

    The gates that loop over `DRAWN_BLOCKS` print "not drawn" and carry on,
    so in CI, where only three of the seven were built, `antenna`, `density`
    and `erc` each graded three blocks. One of the four they skipped is the
    only block in the tree with real antenna violations.
    """
    makefile = (REPO / "Makefile").read_text()
    declared = re.search(r"^DRAWN_BLOCKS = (.*)$", makefile, re.M)
    assert declared, "DRAWN_BLOCKS is not declared"
    blocks = declared.group(1).split()
    targets = dict(re.findall(r"^LAYOUT_TARGET_(\w+)\s*=\s*(\S+)$", makefile, re.M))

    assert set(blocks) == set(targets), (
        f"blocks with no target: {sorted(set(blocks) - set(targets))}; "
        f"targets for no block: {sorted(set(targets) - set(blocks))}"
    )
    for block, target in sorted(targets.items()):
        assert re.search(rf"^{re.escape(target)}:", makefile, re.M), (
            f"{block} names {target}, which is not a rule in the Makefile"
        )
