# Timing constraints for the hardened digital macro.
#
# This file exists because there was no project SDC. Every LibreLane run on
# record used the flow's generic fallback (`librelane/scripts/base.sdc`), which
# logs "Using generic fallback SDC" and applies
#
#     set_load [expr $::env(OUTPUT_CAP_LOAD) / 1000.0] [all_outputs]
#
# -- one blanket value on every output port of every design. On sky130A that is
# 33.442 fF, and the open finding in `.claude/CLAUDE.md` that compared it
# against the measured `dac_b_o` gate load was comparing a measurement with a
# placeholder, not with a declaration. Nothing below is a default: every number
# states where it came from, so a reader can disagree with the source rather
# than with the file.
#
# What this replaces and what it keeps. The fallback's clock, derating,
# uncertainty and propagated-clock handling are sound and are reproduced here
# with the same values. What it gets wrong for this design is the output side:
# the three pin groups and the analog boundary face completely different loads
# and the fallback cannot tell them apart.

# ---------------------------------------------------------------------------
# Clock
# ---------------------------------------------------------------------------
# 50 ns is carried from the committed floorplan config, and it is NOT the
# conversion rate: `sar_tick` divides it, so the board clock the datasheet
# advertises is a separate and still-open decision (see the open finding). What
# 50 ns has to satisfy is only that the macro closes at it, which it does with
# about 26 ns of slack -- so this is a loose constraint deliberately, and
# tightening it would buy nothing the analog half can use.
create_clock -name clk -period 50.0 [get_ports clk]

# One clock domain by design (DD-13's digital side). Stated rather than
# assumed, so a second clock appearing is an error rather than a surprise.
set_clock_uncertainty 0.25 [get_clocks clk]
set_clock_transition 0.15 [get_clocks clk]
set_propagated_clock [all_clocks]

# ---------------------------------------------------------------------------
# Derating
# ---------------------------------------------------------------------------
set_timing_derate -early 0.95
set_timing_derate -late 1.05

# ---------------------------------------------------------------------------
# Design rule limits
# ---------------------------------------------------------------------------
set_max_fanout 10 [current_design]
set_max_transition 0.75 [current_design]

# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
# Every asynchronous pin goes through two flops before anything reads it
# (`sync2`, and the three configuration pins inside the SPI slave), so the
# input delay below is not protecting a synchroniser -- it is the board's share
# of the period. 20% of the clock is the flow's own IO_DELAY_CONSTRAINT
# default and there is no measurement that would justify a different figure
# until a board exists.
# OpenSTA has no `remove_from_collection` -- that is a PrimeTime command, and
# using it is why the first version of this file failed STA at two corners
# before it ever reached signoff. The flow's own fallback does it this way.
set clk_input [get_port clk]
set clk_indx [lsearch [all_inputs] $clk_input]
set non_clock_inputs [lreplace [all_inputs] $clk_indx $clk_indx ""]
set_input_delay 10.0 -clock clk $non_clock_inputs

# The platform drives the digital pins through its own mux and the tile's
# bond wires. `sky130_fd_sc_hd__inv_2` is the flow's default driver model and
# is kept for want of a measurement of what the mux actually presents.
set_driving_cell -lib_cell sky130_fd_sc_hd__inv_2 -pin Y $non_clock_inputs
set_driving_cell -lib_cell sky130_fd_sc_hd__inv_8 -pin Y [get_ports clk]

# `cmp_out_i` and `cmp_out_n_i` come from the analog block's own latch, not
# from a standard cell, so the driving-cell model above is wrong for them.
# A StrongARM's regenerated output is a hard rail; what it is not is fast at
# the start of regeneration, and the FSM reads it on a strobe edge it
# generated itself. Half the period of arrival margin is the figure here, and
# it is deliberately generous because the real constraint on that path is the
# comparator's own metastability window, which `cmp_out`/`cmp_out_n` being
# equal reports (DD-04) and which no static timing analysis can see.
set_input_delay 25.0 -clock clk [get_ports {cmp_out_i cmp_out_n_i}]

# ---------------------------------------------------------------------------
# Outputs -- the part the fallback got wrong
# ---------------------------------------------------------------------------
set_output_delay 10.0 -clock clk [all_outputs]

# `dac_b_o`: the analog block's own gate load, measured, plus a route that is
# not drawn yet.
#
#   gate      4.15 fF   DD-18's 4.00 um of gate on every bit -- one NOR input
#                       and the bit's own inverter -- measured across process,
#                       supply and temperature through the same netlister the
#                       benches use (`build/dacdrv/busload.py`); 3.07 fF at tt,
#                       4.15 fF worst at ff and 125 C. The same on bit 0 as on
#                       bit 9: the 512-to-1 spread is behind the per-branch
#                       drivers, which is what makes one number right for the
#                       whole bus.
#   route    16.1 fF   ~150 um of micrometre-wide met1 from the macro's bottom
#                       edge to the array edge, at the PDK's own met1 figures:
#                       150 um2 x 25.78 aF/um2 = 3.87 fF of area plus 302 um x
#                       40.57 aF/um = 12.25 fF of perimeter. An ESTIMATE, and
#                       the dominant term -- the route does not exist, so this
#                       is the number to replace once M9 draws it.
#
# Declaring the total larger than the truth is the safe direction for setup, so
# the estimate is kept rather than trimmed. What matters more than the value is
# the SHAPE: one uniform load per bit. The fallback happened to be uniform too,
# which is why nothing failed -- but it was uniform by accident over all
# outputs, not because this bus is uniform by construction.
set_load 0.0203 [get_ports {dac_b_o[*]}]

# The other four boundary outputs drive single gates inside the analog block,
# not a per-branch bus. Charged the same route allowance, since they cross the
# same distance.
set_load 0.0180 [get_ports {sample_o cmp_clk_o force_en_o force_hi_o}]

# The platform-facing pins drive Tiny Tapeout's mux and the tile's wiring,
# which this project has never measured. sky130A's own 33.442 fF default is
# kept for exactly that reason, and kept DELIBERATELY rather than by falling
# through: it is a plausible pad-and-mux load and it is the conservative
# direction. The difference from the lines above is that here the default is
# the best available figure, and there it was standing in for a measurement
# that existed.
set_load 0.0334 [get_ports {uo_out[*] uio_out[*] uio_oe[*]}]
