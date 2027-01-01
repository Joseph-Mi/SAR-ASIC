#!/usr/bin/env python3
"""Grade every drawn block's antenna check against the recorded baseline.

`antennacheck` sets no exit status and `antenna-check.sh` turns "any violation
at all" into a failure, which is the right gate for a block with none and the
wrong one for a block whose violations are known, recorded and not yet fixed:
it reports the same red whether the design moved or not.

So the measurement stays where it is and the *verdict* moves here. A block
passes when the violations it reports are exactly the rows the baseline holds
for it, with no ratio worse. What fails:

  * a violation the baseline does not hold                  -- a new defect
  * a ratio above the recorded one                          -- a worse defect
  * a baseline row that no longer reproduces                -- a stale file
  * a block with no log, or a log without "antennacheck finished"

The last one is the point of the exercise. The reason these two violations sat
unseen is that CI built three of seven blocks and the gate printed "not drawn"
for the rest, so a block that is absent must be an error and never a pass --
a measurement that cannot fail reports a pass, which is this project's
recurring defect and was this one's exact cause.

    antenna-baseline.py <baseline> <logdir> <block>...
"""

from __future__ import annotations

import pathlib
import re
import sys

#: The ratios are geometry, so they reproduce to the digits Magic prints. The
#: tolerance is for the float round-trip through this file, not for run-to-run
#: spread -- there is none. Two runs on one tree gave the same six figures.
TOLERANCE = 1e-4

FINISHED = "antennacheck finished"
CELL = re.compile(r"^Cell:\s+(\S+)")
VIOLATION = re.compile(r"^Antenna violation detected at plane (\S+)")
RATIO = re.compile(r"^Effective antenna ratio ([0-9.eE+-]+) > limit ([0-9.eE+-]+)")


def measured(log: pathlib.Path) -> list[tuple[str, str, float, float]]:
    """(device, plane, ratio, limit) per violation, in the order reported.

    Magic names the device on a `Cell:` line before each violation, so the
    device is whichever one it named most recently. Read that way rather than
    by position, because a block with two violations on one device would
    otherwise take the wrong name for the second.
    """
    found: list[tuple[str, str, float, float]] = []
    device, plane = "?", None
    for line in log.read_text(errors="replace").splitlines():
        if (cell := CELL.match(line)) is not None:
            device = cell.group(1)
        elif (hit := VIOLATION.match(line)) is not None:
            plane = hit.group(1)
        elif (num := RATIO.match(line)) is not None and plane is not None:
            found.append((device, plane, float(num.group(1)), float(num.group(2))))
            plane = None
    return found


def baseline(path: pathlib.Path) -> dict[tuple[str, str, str], list[tuple[float, float]]]:
    rows: dict[tuple[str, str, str], list[tuple[float, float]]] = {}
    for number, line in enumerate(path.read_text().splitlines(), 1):
        if not (body := line.split("#", 1)[0].strip()):
            continue
        field = body.split()
        if len(field) != 5:
            raise SystemExit(f"{path}:{number}: want 5 fields, got {len(field)}: {body!r}")
        block, device, plane, ratio, limit = field
        # A device may violate MORE THAN ONCE on one plane, which this used to
        # refuse as a typo. The tile's glue block does it six times on metal3 --
        # six separate gates, six ratios -- so a repeated key is data. They are
        # compared as a sorted list below, which keeps the protection a
        # duplicate-check was giving: a row listed twice expects two
        # violations, and one of them then fails to reproduce.
        rows.setdefault((block, device, plane), []).append((float(ratio), float(limit)))
    return rows


def main(argv: list[str]) -> int:
    if len(argv) < 4:
        raise SystemExit(__doc__)
    recorded = baseline(pathlib.Path(argv[1]))
    logs, blocks = pathlib.Path(argv[2]), argv[3:]

    unknown = {block for block, _, _ in recorded} - set(blocks)
    if unknown:
        print(f"the baseline names blocks that were not graded: {sorted(unknown)}")
        return 1

    bad: list[str] = []
    seen: set[tuple[str, str, str]] = set()
    for block in blocks:
        log = logs / f"{block}.antenna.log"
        if not log.exists():
            bad.append(f"{block}: no antenna log -- draw every block with `make layouts`")
            continue
        if FINISHED not in log.read_text(errors="replace"):
            bad.append(f"{block}: antennacheck did not run -- see {log}")
            continue
        hits = measured(log)
        if not hits:
            print(f"  {block:15s} clean")

        # Grouped, because one device can violate repeatedly on one plane, and
        # sorted worst-first so the order Magic happens to report in is not
        # part of the contract.
        found: dict[tuple[str, str, str], list[tuple[float, float]]] = {}
        for device, plane, ratio, limit in hits:
            found.setdefault((block, device, plane), []).append((ratio, limit))

        for key, pairs in sorted(found.items()):
            seen.add(key)
            got = sorted((r for r, _ in pairs), reverse=True)
            want = sorted((r for r, _ in recorded.get(key, [])), reverse=True)
            limit = pairs[0][1]
            if len(got) > len(want):
                bad.append(
                    f"{block}: {len(got) - len(want)} NEW antenna violation(s) on "
                    f"{key[1]} at {key[2]}, worst ratio {got[0]:g} > limit {limit:g}"
                )
                continue
            if len(got) < len(want):
                bad.append(
                    f"{block}: {len(want) - len(got)} recorded violation(s) on {key[1]} "
                    f"at {key[2]} no longer reproduce -- take the row(s) out"
                )
                continue
            # strict: the two lengths are compared just above, so a mismatch
            # here would be a bug in that comparison rather than in the data.
            for ratio, was in zip(got, want, strict=True):
                if ratio > was * (1.0 + TOLERANCE):
                    bad.append(
                        f"{block}: {key[1]} at {key[2]} got worse, "
                        f"ratio {ratio:g} against the recorded {was:g}"
                    )
                else:
                    how = (
                        "as recorded"
                        if ratio >= was * (1.0 - TOLERANCE)
                        else "BETTER than recorded"
                    )
                    print(
                        f"  {block:15s} known: {key[1]} at {key[2]}, "
                        f"ratio {ratio:g} / limit {limit:g} ({how})"
                    )

    for key in sorted(set(recorded) - seen):
        bad.append(
            f"{key[0]}: the recorded violation on {key[1]} at {key[2]} no longer "
            "reproduces -- it is fixed, so take the row out of the baseline"
        )

    if bad:
        print()
        for line in bad:
            print(f"  {line}")
        print(f"\nantenna: {len(bad)} disagreement(s) with {argv[1]}")
        return 1
    # Violations, not keys. `seen` holds one entry per (block, device, plane)
    # and the glue block puts six violations in one of them, so reporting its
    # length said "3 known" over eight graded rows.
    graded = sum(len(recorded[key]) for key in seen)
    print(f"\nantenna: {graded} known violation(s), none new, none worse")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
