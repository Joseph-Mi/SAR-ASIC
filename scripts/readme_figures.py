#!/usr/bin/env python3
"""The figures the README shows, and a record of what each was drawn from.

A committed image is the one artifact in this repository that nothing can
check. The baselines have tests, the sheets are netlisted back, the rules are
read out of the decks -- but a PNG is bytes, and bytes agree with whatever
drew them whenever that was. So the figure in the README can disagree with
the data it claims to show and no run will say so.

Comparing the pixels does not fix it. matplotlib, freetype and fontconfig all
move, and antialiasing moves with them, so a byte comparison fails on an
image that is perfectly current -- and a check that cries wolf is a check
somebody turns off, which is worse than not having one.

What *can* be compared is provenance. A committed figure can only be wrong
for two reasons: the data it was drawn from changed, or the code that drew it
changed. Both are files under git. So each image records the digest of every
input it has, `--check` recomputes them, and a mismatch says which figure is
stale and names the command that redraws it. The image is still manual; what
is automatic is finding out that it is out of date.

This is the rule the record already states for a measurement -- a committed
artifact states the setting it was taken at, not the name of the rule that
chose it. An image's setting is its inputs.

    python3 scripts/readme_figures.py            # redraw, rewrite the manifest
    python3 scripts/readme_figures.py --check    # is anything stale?

`--check` is pure standard library on purpose: it imports no plotting stack,
so the digital CI job -- which has neither matplotlib nor the PDK -- can run
it as well as the analog one.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

#: Where the README's images live. Not `build/`, which is ignored: these are
#: committed, because a README cannot point at a file nobody has.
IMG_DIR = ROOT / "docs" / "img"

#: The record of what each image was drawn from.
MANIFEST = IMG_DIR / "MANIFEST.txt"

#: How much of each digest to write down. Enough that a collision is not the
#: thing to worry about, short enough that the manifest stays readable.
DIGEST_CHARS = 16

#: The drawing layer every figure here shares. A change to the house style
#: restyles all of them, so it is an input to all of them.
HOUSE = ["figures/house.py"]

#: The model layer the computed figures evaluate. Hashed as a directory: a
#: law that moves moves the picture of it.
MODEL = ["model", "tech/sky130.py", "reference/interface.py"]

#: How a source that is a set of *answers* rather than a file is spelled.
#: Everything after the colon is a module with a `text()`, imported with the
#: repository's own layers on the path and hashed on what it returns. The one
#: use is the floorplan diagram, and `studies/floorplan_facts.py` says why.
FACTS = "facts:"

#: Where a facts module may be imported from. Only layers that are standard
#: library on their own, because `--check` runs in every CI job and most of
#: them have neither a plotting stack nor the PDK.
FACTS_PATH = ["tech", "reference", "studies"]


class Figure:
    """One committed image, what draws it, and everything it is drawn from."""

    def __init__(self, name: str, module: str, func: str, built: str, sources: list[str]):
        self.name = name
        self.module = module
        self.func = func
        #: Where the drawing module puts it, relative to the build directory.
        self.built = built
        self.sources = sources

    @property
    def path(self) -> pathlib.Path:
        return IMG_DIR / self.name


#: The figures the documents show, and why each is here rather than one of
#: the others `make figures` draws. Each answers a different question: what
#: does it do, how good is it, why is the array laid out that way, why stop
#: at this resolution, and where does the die's area go.
FIGURES = [
    Figure(
        "conversion.png",
        "studies.diagrams",
        "conversion",
        "build/figures/conversion.png",
        ["studies/diagrams.py", *HOUSE, *MODEL],
    ),
    Figure(
        "linearity.png",
        "studies.diagrams",
        "linearity",
        "build/figures/linearity.png",
        ["studies/diagrams.py", *HOUSE, *MODEL],
    ),
    Figure(
        "placement.png",
        "studies.plots",
        "plot_placement",
        "build/studies/placement.png",
        ["studies/plots.py", *HOUSE, "studies/output/placement_baseline.txt"],
    ),
    Figure(
        "trunk-model.png",
        "studies.trunk_plots",
        "trunk_model",
        "build/studies/trunk-model.png",
        ["studies/trunk_plots.py", *HOUSE, "studies/output/trunk_baseline.txt", "tech/sky130.py"],
    ),
    Figure(
        "trunk-linearity.png",
        "studies.trunk_plots",
        "trunk_linearity",
        "build/studies/trunk-linearity.png",
        ["studies/trunk_plots.py", *HOUSE, "studies/output/trunk_baseline.txt", "tech/sky130.py"],
    ),
    Figure(
        "block-sweep.png",
        "studies.trunk_plots",
        "block_sweep",
        "build/studies/block-sweep.png",
        ["studies/trunk_plots.py", *HOUSE, "studies/output/block_baseline.txt"],
    ),
    Figure(
        "limits.png",
        "studies.diagrams",
        "limits",
        "build/figures/limits.png",
        ["studies/diagrams.py", *HOUSE, *MODEL],
    ),
    # Every quantity this one draws is read at draw time from whatever
    # measured it, so its inputs are those measurements rather than the
    # drawing alone -- and they are *answers* rather than files, which is why
    # this is the one figure whose geometry is a `facts:` source. The ledger,
    # the vendored DEF and the split reach it through
    # `studies/floorplan_facts.py`, which records what the figure reads
    # instead of the three files it reads them from; that module says what
    # hashing those files whole cost, and `tests/test_readme_figures.py`
    # holds the facts to what the drawing actually reaches for.
    #
    # `MODEL` is deliberately absent, where it was once listed: this module
    # imports `floorplan`, `house` and `template` and nothing else, and
    # neither of the first and third imports the model layer either. A source
    # that is not an input is the same defect as an input that is not a
    # source, and the same test refuses both.
    Figure(
        "floorplan.png",
        "studies.floorplan_diagram",
        "floorplan_figure",
        "build/figures/floorplan.png",
        [
            "studies/floorplan_diagram.py",
            *HOUSE,
            f"{FACTS}studies.floorplan_facts",
            "hdl/openlane/area_baseline.txt",
        ],
    ),
]


def answers(spec: str) -> str:
    """What a `facts:` source currently answers, as text.

    Imported here rather than at module scope so that a figure which has no
    facts module costs nothing, and so that an import error names the figure
    being checked instead of killing the script before it starts.
    """
    name = spec[len(FACTS) :].split(".")[-1]
    for layer in FACTS_PATH:
        path = str(ROOT / layer)
        if path not in sys.path:
            sys.path.insert(0, path)
    module = importlib.import_module(name)
    return module.text()


def _files(spec: str) -> list[pathlib.Path]:
    """Every file a source specification names, in a stable order.

    A directory is all the Python in it, recursively, so that a law added to
    `model/` counts as an input without anyone remembering to list it.
    """
    target = ROOT / spec
    if target.is_dir():
        return sorted(p for p in target.rglob("*.py") if "tests" not in p.parts)
    return [target]


def digest(spec: str) -> str:
    """One digest over everything a source specification names.

    The path goes into the hash as well as the bytes, so that renaming a file
    registers as a change rather than as nothing.
    """
    if spec.startswith(FACTS):
        return hashlib.sha256(answers(spec).encode()).hexdigest()[:DIGEST_CHARS]
    h = hashlib.sha256()
    for path in _files(spec):
        h.update(path.relative_to(ROOT).as_posix().encode())
        h.update(b"\0")
        h.update(path.read_bytes() if path.exists() else b"<missing>")
    return h.hexdigest()[:DIGEST_CHARS]


def recorded() -> dict[tuple[str, str], str]:
    """The manifest as it stands, keyed by image and source."""
    if not MANIFEST.exists():
        return {}
    out = {}
    for line in MANIFEST.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        image, spec, value = line.split()
        out[(image, spec)] = value
    return out


def current() -> dict[tuple[str, str], str]:
    """What the manifest would say if it were written now."""
    return {(f.name, spec): digest(spec) for f in FIGURES for spec in f.sources}


def write_manifest() -> None:
    lines = [
        "# What each committed figure was drawn from, and the digest of each",
        "# input at the time it was drawn. Checked by",
        "# `python3 scripts/readme_figures.py --check`, which every CI job runs.",
        "#",
        "# A mismatch does not mean the figure is wrong. It means nothing can",
        "# say that it is right, which is the same thing for a committed",
        "# artifact. Redraw with `make readme-figures`.",
        "#",
        f"# image  source  sha256[:{DIGEST_CHARS}]",
        "",
    ]
    for f in FIGURES:
        for spec in f.sources:
            lines.append(f"{f.name}  {spec}  {digest(spec)}")
        lines.append("")
    MANIFEST.write_text("\n".join(lines).rstrip() + "\n")


def check() -> int:
    """Name every figure whose inputs have moved since it was drawn."""
    was, now = recorded(), current()
    missing = [f.name for f in FIGURES if not f.path.exists()]
    stale: dict[str, list[str]] = {}
    for key, value in now.items():
        image, spec = key
        if was.get(key) != value:
            stale.setdefault(image, []).append(spec)
    for key in was:
        if key not in now:
            stale.setdefault(key[0], []).append(f"{key[1]} (no longer an input)")

    if not missing and not stale:
        print(f"{len(FIGURES)} figures, every input unchanged since each was drawn")
        return 0
    for name in missing:
        print(f"MISSING  {name}: committed nowhere, and the README points at it")
    for name, specs in sorted(stale.items()):
        for spec in sorted(specs):
            print(f"STALE    {name}: {spec} has changed since it was drawn")
    print("\nredraw them with:  make readme-figures")
    return 1


def draw() -> int:
    """Redraw each figure where its own module puts it, then copy it here."""
    import importlib
    import shutil

    IMG_DIR.mkdir(parents=True, exist_ok=True)
    for f in FIGURES:
        module = importlib.import_module(f.module.split(".")[-1])
        produced = pathlib.Path(getattr(module, f.func)())
        shutil.copyfile(produced, f.path)
        print(f"{f.path.relative_to(ROOT)}  <-  {f.module}.{f.func}")
    write_manifest()
    print(f"{MANIFEST.relative_to(ROOT)} rewritten")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check",
        action="store_true",
        help="do not draw; report any figure whose inputs have moved",
    )
    args = parser.parse_args(argv)
    return check() if args.check else draw()


if __name__ == "__main__":
    sys.exit(main())
