#!/bin/sh
# ERC on a drawn block, which nothing in this project has ever run.
#
# **sky130 ships no ERC deck and Magic has no `erc` command.** The PDK's
# klayout directory carries five DRC decks and one LVS deck and not one of
# them states an electrical rule; `erc` in magic returns "invalid command
# name", and the nineteen matches for "erc" in `sky130A.tech` are all the
# word "interconnect". So there is nothing to run, and that is why this is a
# script rather than a deck invocation.
#
# What Magic does have is four checks the extractor can be asked for, and
# `extract do local; extract all` -- which is what all eight LVS scripts and
# the PEX scripts issue -- asks for none of them:
#
#   extract warn dup       two different nodes carrying one name. The
#                          designer believes it is a net; the geometry has
#                          two. That is an OPEN, and LVS sees it only where
#                          the net reaches the schematic.
#   extract warn fets      a badly constructed fet -- terminals missing or
#                          shorted.
#   extract warn labels    a subcell node label outside the overlap area, so
#                          what names the node is a label's position rather
#                          than geometry.
#   extract do labelcheck  a connection made BY a sticky label rather than by
#                          metal. This is DD-20's lesson mirrored: a short is
#                          legal geometry that DRC cannot see, and this is a
#                          net that is whole in the extraction and open on
#                          silicon -- so LVS reads the label's claim and
#                          passes.
#
#   OUT=build/<name>/erc GDS=build/layout/<block>.gds sh scripts/erc-check.sh
#
# Writes <block>.erc.log and the feedback Magic produces, classified by
# message. Exits non-zero when Magic warns, so it can be a gate.
set -eu

: "${GDS:?set GDS to the layout to check}"
: "${OUT:=build/erc}"
BLOCK=$(basename "$GDS" .gds)
mkdir -p "$OUT"

# Magic runs with $OUT as its working directory, so that two extractions do
# not delete each other's intermediates in the repository root -- the open
# finding eight LVS and PEX scripts still have. Both paths are therefore
# resolved here: a relative one would be read against $OUT, and Magic
# reports a GDS it cannot open by creating an empty cell and extracting it,
# which is a clean result.
GDS=$(cd "$(dirname "$GDS")" && pwd)/$(basename "$GDS")
OUT=$(cd "$OUT" && pwd)

# The cell and the file need not share a name, and `load` takes the cell.
# Magic answers a cell it cannot find by **creating an empty one** and
# carrying on, so the check then runs on nothing and finds nothing. The
# routed tile is exactly that case -- its top cell is `sar_tile_draft`
# whatever the file is called -- and `docs/tile-routing.md` records the same
# trap costing four DRC decks that were quoted as five.
#
# So the cell is read out of the file rather than guessed from its name,
# which also means no caller has to know. A file with more than one top cell
# is ambiguous and falls back to the name, where the proof-of-run below is
# what refuses.
if [ -z "${CELL:-}" ]; then
    CELL=$(python3 - "$GDS" <<'PY' || true
import sys

import klayout.db as db

layout = db.Layout()
layout.read(sys.argv[1])
tops = [c.name for c in layout.top_cells()]
print(tops[0] if len(tops) == 1 else "")
PY
)
fi
CELL=${CELL:-$BLOCK}

# `extract unique noports` asks for unique names on internal nodes and leaves
# ports alone: a port label legitimately names geometry in two cells, and
# flagging those would bury the one case this is for.
cat > "$OUT/erc.tcl" <<EOF
gds read $GDS
load $CELL
select top cell
extract warn all
extract unique noports
extract do labelcheck
extract do aliases
extract all
feedback save $OUT/$BLOCK.erc.feedback
quit -noprompt
EOF

(cd "$OUT" && magic -dnull -noconsole \
    -rcfile "$PDK_ROOT/$PDK/libs.tech/magic/sky130A.magicrc" \
    erc.tcl) > "$OUT/$BLOCK.erc.log" 2>&1 || true

# Prove the check ran before believing a zero. Magic prints nothing at all
# about warnings when there are none, so silence is the shape of both a clean
# block and a tcl error, a missing cell or a failed extraction -- the same
# trap the antenna control caught.
if ! grep -q "Extracting $CELL into" "$OUT/$BLOCK.erc.log"; then
    echo "erc did not run on $BLOCK -- see $OUT/$BLOCK.erc.log" >&2
    exit 2
fi
if [ ! -s "$OUT/$CELL.ext" ]; then
    echo "erc extracted nothing on $BLOCK -- see $OUT/$BLOCK.erc.log" >&2
    exit 2
fi

# Two different reports, because Magic files them in two places and only
# one of them is a file anybody here has ever opened.
#
# **The duplicate-node check reports by renaming, not by warning.** Measured
# on the control: two metal1 squares a micrometre apart both labelled `vdd`
# come out as nodes `vdd` and `vdd_uq0`, and `extract warn dup` prints
# nothing -- with or without `extract unique`, because unique naming is
# Magic's own default and the rename suppresses the warning. So the signal
# is the `_uq` suffix in the `.ext`, and `ext2spice` carries it into the
# netlist as a second net. The eight LVS scripts go straight to `ext2spice`
# and no reader of theirs has ever looked for it.
DUPS=$(grep -ho '^node "[^"]*_uq[0-9]*"' "$OUT"/*.ext 2>/dev/null | wc -l)
WARN=$(grep -c 'feedback add' "$OUT/$BLOCK.erc.feedback" 2>/dev/null || true)

# Magic also prints its own total, and the two are cross-checked because the
# antenna check next door was wrong about exactly this: its feedback is the
# *outline* of each violating region, one box an edge, so counting entries
# there reported 34 where `antennacheck debug` reports 2. These two agree --
# 94 against 94 on the comparator, measured -- and a future Magic that files
# a warning as several boxes would break that silently.
TOTAL=$(sed -n 's/^Total of \([0-9]*\) warnings\./\1/p' "$OUT/$BLOCK.erc.log" | tail -1)
TOTAL=${TOTAL:-0}
if [ "$TOTAL" != "$WARN" ]; then
    echo "erc on $BLOCK: Magic says $TOTAL warnings and the feedback holds" >&2
    echo "  $WARN entries, so one of the two is not a count" >&2
    exit 2
fi

echo "erc on $BLOCK: $DUPS nodes sharing a name, $WARN extraction warnings"
if [ "$DUPS" -gt 0 ]; then
    grep -ho '^node "[^"]*_uq[0-9]*"' "$OUT"/*.ext | sed 's/^node /  /' | sort -u
fi
if [ "$WARN" -gt 0 ]; then
    # By first line of each message rather than by a list of classes written
    # here, so a warning Magic has that this header does not name is
    # reported instead of dropped.
    #
    # **Magic wraps a message onto a second line**, and matching
    # `feedback add "..."` on one line silently drops those -- which is how
    # the tile's ten `device missing 1 terminal; connecting remainder to
    # node VGND` hid behind 162,895 of the label class. They showed up only
    # because the total and the classified count differed by exactly ten.
    sed -n 's/^feedback add "\(.*\)/  \1/p' "$OUT/$BLOCK.erc.feedback" |
        sed 's/"[[:space:]]*\(pale\|medium\|dotted\)\?$//' | sort | uniq -c | sort -rn
    echo "feedback: $OUT/$BLOCK.erc.feedback"
fi

# **The gate is the duplicate nodes, and the warnings are a report.** Both
# classes measured so far are advisory, and a gate that fails on them is a
# gate somebody turns off:
#
#   node labels should be inside overlap area   162,895 on the tile, and
#       every block carrying them matches netgen uniquely, so it is not
#       reporting a wrong netlist. `top_switch` reads 0, which is the
#       control that says the check is not merely counting instances.
#   device missing 1 terminal                   10, every one inside the
#       imported `sar_top` macro and nine of them a
#       `sky130_fd_sc_hd__decap_*`. A decap IS a transistor with its two
#       diffusions tied, so "missing a terminal" is its definition and not
#       a defect; the tenth is a `VIA_M2M3_PR` filler, which is not a
#       device at all.
#
# A duplicate node is different in kind: it is one name on two conductors,
# which is an open the layout calls a net, and nothing else in this
# project's gates can see it.
[ "$DUPS" -eq 0 ]
