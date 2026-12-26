# Getting the analog half to fit, routed and verified

A working checklist, not a design document. Every figure here is measured;
where a number is a model's rather than a drawing's, it says so. Tick items
off in place and keep the measurement beside each one -- a tick with no
figure behind it is the failure mode this repository catalogues.

## Where it stands

Measured, 2026-12-26:

| | |
|---|---|
| analog strip, `DIGITAL_HEIGHT` 70 | 334.880 x 155.760 um |
| blocks drawn | 6 of 6 (`build/layout/*.gds`) |
| area utilisation | **98.5%** -- clears the 70 um split by 2.392 um |
| legal placement | **no** -- `tile-draft.py`: 1 block outside the strip, blocks overlap |
| inter-block routing | **none drawn** |

The DAC switch block alone, drawn and gated:

| | |
|---|---|
| drawn bbox | 319.070 x 59.835 um |
| DRC | 0 on all five decks |
| LVS | matching uniquely, no property errors |
| PEX | extracted (`studies/dac_switches_pex_baseline.txt`) |
| **band it must fit** | **39.230 tall x 309.110 wide** |
| over by | **20.605 um in height, 9.960 um in width** |

The band's height is `155.760 - 93.640 (array) - 22.890 (phase gen)`. Its
width is `334.880 - 25.770`, because the comparator sits at x 0..25.770 in
the same band -- so the width shortfall is a *placement* and not a property
of the block.

## What is already closed, so nobody re-opens it

- **Under-array silicon.** Dead. met1/met2/met3 repeat every 4.08 um, the
  widest met1 channel is 2.75 um against a 5.39 um row, and met3's legal
  centreline area in the field is **0.0%**. 2,314 um2 of device cells fit
  geometrically; **0 um2** fits as a routed block.
- **Narrower rows.** Measured on the real packer at widths 320/240/199/160/
  135: height never comes below the 320 um figure, because total device
  width is fixed so narrowing multiplies rows (1:1 goes 8 rows to 20). Ring
  allowance is 44-48% of height at every width, and device height alone
  still grows 28.6 -> 62.6 um. Area is not even monotonic.
- **`GATE_GAP` / six logic rows.** The open finding's lever does not exist:
  the logic row count saturates at four and never reaches two, at any gap
  down to the 0.800 um floor. 2.600 also makes the block 349.94 wide, past
  the strip, and is independently refused by riser demand (the DAC wants
  3.053 columns per gap against three available).
- **Shared guard rings, pairs.** Implemented and drawn. Worth 2.700 um per
  nfet pair and 3.950 per pfet pair; the block shares one pair, because the
  gap a ring returns is also a metal4 routing channel and sharing both takes
  the ladder's channels to 2, 6, 2 tracks where 13 nets want one.

## The checklist

### 1. A sizing that both fits and routes

- [x] Size knob exists (`MosSwitches.dac_divisor_n/_p`), refuses to write the
      committed baseline
- [x] 1:1 regenerates byte-identical (19 layers, 0 differing) so the packing
      change retires no baseline
- [x] Lane packing in `ladder_lanes` -- unblocks the two-row ladder, 5 tests
- [ ] **A divisor whose block routes end to end.** Packed extents so far:
      2:1 gives 316.95 x 52.00, 2:2 gives 319.76 x 46.58 but fails on the
      *logic* channels (wants 9 of 8 tracks in two of them, over by 2 after
      its own 1000 annealing moves). 4:2, 8:2, 8:8, 4:4 in flight.
- [ ] DRC 0 on all five decks for that block
- [ ] LVS matching uniquely for that block
- [ ] PEX, and a baseline regenerated beside it

### 2. The linearity that sizing costs

The switches are **not** sized from any clock -- `w_dac_n`/`w_dac_p` are
dataclass defaults and no derivation exists in the tree. But the NMOS is 4x
to 70x stronger than the PMOS per unit at every corner, which is what makes
shrinking plausible rather than reckless.

- [ ] **Paired five-corner threshold sweep**, 1:1 and the chosen divisor, in
      one session. Running now (`build/resize/`). Paired because the
      committed baseline's code-896 row does not reproduce to better than a
      few hundredths, so comparing a resized figure against the committed
      table measures the run as much as the circuit (DD-18's own lesson).
- [ ] Check code 1023 at ff/125 specifically. Its bend margin is 4.9x today
      and is the thinnest in the block; a weaker reference switch is expected
      to make it worse.
- [ ] Check the DD-18 ordering race still holds -- the conversion switches'
      gates sit behind a taper and the margin is 92.5 to 254.4 ps.
- [ ] If the cost is real, this lever dies and section 3 has to carry the
      whole 20.605 um.

### 3. A legal placement

- [ ] **Exhaustive placement search**, every block free, rotation on and off,
      with and without inter-block keep-out. In flight. An INFEASIBLE here
      must state its search space or it means nothing.
- [ ] **The comparator out of the DAC's band.** It costs 9.960 um of the
      band's width and 865.7 um2 somewhere else. This is the cheapest single
      move available and nothing has been tried.
- [ ] **Rectilinear guard rings.** CLAUDE.md flags this as "a measurement
      nobody has taken": `rings.draw` emits four rectangles per bounding box,
      and every rule the finding names (`nwell.4`, `LU.2`, `LU.3`, implant)
      is a spacing rule, which any rectilinear loop satisfies. Worth ~10 um
      if `LU.2`'s tap reach allows it. In flight.
- [ ] **Row cuts.** An earlier study said cut rows fit, treating row length
      as divisible anywhere and checking no routing -- unusable as it stands.
      Being made rigorous: where a cut severs only re-routable metal rather
      than shared diffusion. In flight.
- [ ] Place `tile-draft.py`'s `PLACE` from whatever wins, and have it report
      LEGAL rather than the aggregate refusal it prints today.

Signal flow is **not** a criterion in `PLACE` today and should become one:
the DAC drives the array's bottom plates and currently sits above the
comparator and phase generator, so its outputs cross both.

### 4. Routing between blocks

Nothing exists. Six islands.

- [ ] The net list that crosses block boundaries, counted from the sheets
      (`xschem/sar_analog.sch` is the authority, held to `sim/analog.py`)
- [ ] Which layers are free for it, measured per region rather than assumed
- [ ] Drawn, then DRC and LVS at tile scope -- **a short is not a DRC error**
      (overlapping metal merges into one polygon), so the gate is the decks
      *and* an extraction's net count, as M7 learned

### 5. Signoff gaps nobody has run

Found 2026-12-26 by checking rather than remembering:

- [ ] **Antenna. Never run on any analog block.** Magic's tech file carries
      10 antenna rules; they need a separate `antennacheck` and `sak-drc.sh`
      does not call it. Neither running KLayout deck has any. The only
      antenna reasoning in the tree is prose in `reference/plates.py` and
      `layout/array_bottom.py`. LibreLane does run it and reported 0 on the
      digital macro.
- [ ] **Metal density / fill. Never run.** Magic has 7 density rules, the
      running KLayout deck has 0. Distinct from the array's *matching*
      dummies, which exist and are for gradient and etch uniformity.
- [ ] CI gates DRC and LVS for 2 of 6 drawn blocks. `top_switch`,
      `input_switches`, `phase_gen` and `dac_switches` have none.

Not needed, and decided rather than skipped: **spare/filler logic cells** for
metal-only ECO. That economics wants mask ownership and volume; on a shuttle
there is one shot and no metal respin, so spares cost area and buy nothing.

## The honest bottom line

Area closes. Geometry does not, on two axes, and the three levers that could
close it are all in flight and none is yet measured. The sizing lever is the
largest and is the only one that also needs circuit re-verification.
