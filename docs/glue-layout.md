# Forced-input glue layout

The block between the two halves of the tile: it renames `phi_conv` to
`phi_dac` and `dac_b[k]` to `bit_dac[k]`, forcing both under DFT mode 4
(`analog.force_glue_devices`, 51 gates, 148 transistors).

```
make glue-layout    # draw it
make drc-glue       # Magic and the KLayout decks
make lvs-glue       # Magic extraction against the netlist, netgen
```

A short is one legal polygon to every deck, so DRC alone is not evidence;
run both gates.

## How it is drawn

`layout/glue_cells.py` draws the transistors itself rather than placing one
gencell a device:

* one poly stripe a gate crosses the nfet below and the pfet above;
* neighbours share source/drain diffusion where their nets agree;
* rows alternate upright and flipped, sharing a tap strip and an n-well;
* supplies reach the tap strip on li; signals go up in place
  (licon, mcon, via1) and are routed on metal1 and metal2 over the devices by
  a negotiated-congestion maze router;
* ports leave by the face their consumer is on: bus and force pins at the
  top, gated bus and line at the bottom, `phi_conv` at the left.

No metal3 or metal4 is used, so both are free above the block.

## Size

18.18 x 20.24 um in four rows (`GLUE_ROWS`). Two and three rows come within
3% of the same area; five did not route. The previous gencell-per-device
layout was 114.355 x 80.160 um, its width mostly routing gaps and its height
mostly rings and lane channels.

## What is not done

* No parasitic study of the gated bus.
* No sheet or symbol: the block is reached through
  `crossing_nets.UNSHEETED`.
* Port pitch is the block's own 0.48 um grid. The tile router's metal3 and
  metal4 via stacks need more than that between neighbours, so it may want
  the ports spread.
* `layout/glue_route.py` and the gencell packer in `layout/glue_place.py`
  (`pack`, `widths_of`, `best_order`) are no longer used by the driver.
