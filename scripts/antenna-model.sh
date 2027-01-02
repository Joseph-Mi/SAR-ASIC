#!/bin/sh
# The antenna mechanism, measured on synthetic layouts rather than argued.
#
# `layout/antenna_control.py` draws eight one-gate cases; this runs each
# through the same `antennacheck` the blocks and the tile are graded by, and
# holds each to its expected verdict. Two of the eight MUST violate -- a
# control set where everything passes has stopped measuring.
#
# Seconds per case, because each layout is one transistor and one wire. That
# is the point: the tile's own run is 89 minutes, so the mechanism is
# established here and only the conclusion is checked there.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
PYTHON=${PYTHON:-python3}
OUTDIR=${OUTDIR:-build/ant}

# variant:plane-that-must-violate, empty plane meaning it must come back clean
CASES="bare:metal3 far:metal3 diode: drawn: child: siblings: nested: hop_up: hop_down:"

mkdir -p "$OUTDIR"
PYTHONPATH="tech:reference:model:sim:layout${PYTHONPATH:+:$PYTHONPATH}" \
    "$PYTHON" layout/antenna_control.py > "$OUTDIR/build.log"

FAIL=0
for case in $CASES; do
    v=${case%%:*}
    want=${case#*:}
    OUT="$OUTDIR/$v" GDS="$OUTDIR/$v.gds" sh scripts/antenna-check.sh \
        > "$OUTDIR/$v.run" 2>&1 || true
    if ! grep -q "antenna violations in" "$OUTDIR/$v.run"; then
        echo "  $v: antennacheck did not run -- see $OUTDIR/$v.run" >&2
        FAIL=$((FAIL + 1))
        continue
    fi
    got=$(grep -oE "at plane metal[0-9]" "$OUTDIR/$v.run" | head -1 | sed 's/at plane //')
    ratio=$(grep -oE "ratio [0-9.]+" "$OUTDIR/$v.run" | head -1 | sed 's/ratio //')
    if [ "$got" = "$want" ]; then
        if [ -n "$want" ]; then
            echo "  $v: violates at $got, ratio $ratio (as expected)"
        else
            echo "  $v: clean (as expected)"
        fi
    else
        echo "  $v: expected '${want:-clean}', got '${got:-clean}'" >&2
        FAIL=$((FAIL + 1))
    fi
done

# Magic writes its intermediates into the working directory; these are the
# control's own cells and nothing tracked is named like them.
rm -f ./bare.ext ./far.ext ./diode.ext ./child.ext ./siblings.ext \
      ./nested.ext ./hop_up.ext ./hop_down.ext ./drawn.ext \
      ./junction_cell.ext ./gate_cell.ext ./macro_cell.ext

if [ "$FAIL" -ne 0 ]; then
    echo "antenna model: $FAIL case(s) disagree with the documented mechanism" >&2
    exit 1
fi
echo "antenna model: 9 cases, every verdict as documented"
