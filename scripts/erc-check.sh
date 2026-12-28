#!/bin/sh
# The electrical-rule checks this toolchain actually has, which is not what
# "ERC" usually names. Established by looking rather than by recall:
#
#   * Magic 8.3 has **no** `erc` command (`invalid command name "erc"`), and
#     netgen has no ERC mode. CVC is installed at /foss/tools/cvc_rv and
#     ships no sky130 model, power or cvcrc file, so it cannot be pointed at
#     this process without writing all three.
#
#   * What does exist, and already runs: Magic's `drc(full)` style -- which
#     `sak-drc.sh` selects (line 351) -- carries `nwell.4`, every nwell must
#     hold a metal-connected N+ tap (sky130A.tech:4198-4200), and LU.2 /
#     LU.2.1 / LU.3, diffusion within 15 um of a tap
#     (sky130A.tech:4316-4325). Those are latch-up and well-bias rules, which
#     is the substance of a block-level ERC, and `make drc-glue` has been
#     asking them all along.
#
#   * What exists and has **never** run: the floating-metal rules `m1.x`
#     through `m5.x` in `sky130A_mr.drc`, metal that interacts with no via.
#     They sit behind `-rd floating_met=true`, which the deck defaults to
#     false (lines 69-71, 106-110) and `sak-drc.sh` never sets. They are
#     inside the BEOL block, so both flags are needed.
#
# So this script is the third bullet. It is not a second DRC run: it asks one
# question the five decks are configured not to ask.
#
#   OUT=build/<name>/erc GDS=build/layout/<block>.gds sh scripts/erc-check.sh
set -eu

: "${GDS:?set GDS to the layout to check}"
: "${OUT:=build/erc}"
BLOCK=$(basename "$GDS" .gds)
mkdir -p "$OUT"
ABS=$(cd "$OUT" && pwd)
IN=$(cd "$(dirname "$GDS")" && pwd)/$(basename "$GDS")
rm -f "$ABS/$BLOCK.erc.xml" "$ABS/$BLOCK.erc.log"

klayout -b \
    -rd "input=$IN" \
    -rd feol=false -rd beol=true -rd offgrid=false \
    -rd floating_met=true \
    -rd "report=$ABS/$BLOCK.erc.xml" \
    -r "$PDK_ROOT/$PDK/libs.tech/klayout/drc/${PDK}_mr.drc" \
    > "$ABS/$BLOCK.erc.log" 2>&1 || true

test -f "$ABS/$BLOCK.erc.xml" || {
    echo "the deck wrote no report for $BLOCK -- see $ABS/$BLOCK.erc.log" >&2; exit 2; }

# Prove the flag reached the deck and the rules it unlocks exist. A PDK bump
# that renamed or dropped them would otherwise read as clean.
grep -q "floating_met: true" "$ABS/$BLOCK.erc.log" || {
    echo "the deck did not report floating_met: true on $BLOCK" >&2; exit 2; }
RULES=$(grep -cE "<name>m[1-5]\.x</name>" "$ABS/$BLOCK.erc.xml" || true)
if [ "$RULES" -lt 5 ]; then
    echo "the report declares $RULES of the 5 floating-metal rules on $BLOCK" >&2
    exit 2
fi

COUNT=$(grep -c "<item>" "$ABS/$BLOCK.erc.xml" || true)
echo "floating-metal violations in $BLOCK: $COUNT"
if [ "$COUNT" -gt 0 ]; then
    grep -oE "<category>[^<]*</category>" "$ABS/$BLOCK.erc.xml" | sort | uniq -c | sort -rn | head -5
    echo "report: $ABS/$BLOCK.erc.xml"
fi
[ "$COUNT" -eq 0 ]
