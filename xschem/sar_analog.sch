v {xschem version=3.4.8RC file_version=1.3}
G {}
K {}
V {}
S {}
F {}
E {}
T {sar_analog -- the analog tile, as the digital half sees it.} -600 -340 0 0 0.4 0.4 {}
T {Drawn: the comparator, the capacitor array, the phase generator and the
top switch. Not yet drawn: the input switches and the conversion switches
with their per-branch drivers. Their netlists are in sim/analog.py and they
arrive on the sheet as each one is laid out.
The ports below are the frozen interface (reference/interface.py) and are
declared whether or not anything is wired to them yet.} -600 -300 0 0 0.25 0.25 {}
T {bottom plates, waiting for their switches} -480 170 0 0 0.25 0.25 {}
N -30 -30 50 -30 {lab=vref}
N -30 -10 50 -10 {lab=cmp_clk}
N -30 10 50 10 {lab=vcm}
N -180 30 50 30 {lab=top}
N 350 -30 430 -30 {lab=vdd}
N 350 -10 430 -10 {lab=vss}
N 350 10 600 10 {lab=cmp_out}
N 350 30 600 30 {lab=cmp_out_n}
C {ipin.sym} -600 -220 0 0 {name=p1 lab=dac_b[9:0]}
C {ipin.sym} -600 -180 0 0 {name=p2 lab=sample}
C {ipin.sym} -600 -140 0 0 {name=p3 lab=cmp_clk}
C {ipin.sym} -600 -100 0 0 {name=p4 lab=force_en}
C {ipin.sym} -600 -60 0 0 {name=p5 lab=force_hi}
C {ipin.sym} -600 -20 0 0 {name=p6 lab=vin}
C {ipin.sym} -600 20 0 0 {name=p7 lab=vref}
C {ipin.sym} -600 60 0 0 {name=p12 lab=vcm}
C {iopin.sym} -600 100 0 0 {name=p10 lab=vdd}
C {iopin.sym} -600 140 0 0 {name=p11 lab=vss}
C {opin.sym} 600 10 0 0 {name=p8 lab=cmp_out}
C {opin.sym} 600 30 0 0 {name=p9 lab=cmp_out_n}
C {strongarm.sym} 200 0 0 0 {name=Xcmp}
C {lab_pin.sym} -30 -30 0 0 {name=l0 lab=vref}
C {lab_pin.sym} -30 -10 0 0 {name=l1 lab=cmp_clk}
C {lab_pin.sym} -30 10 0 0 {name=l2 lab=vcm}
C {lab_pin.sym} -180 30 0 0 {name=l3 lab=top}
C {lab_pin.sym} 430 -30 2 0 {name=l4 lab=vdd}
C {lab_pin.sym} 430 -10 2 0 {name=l5 lab=vss}
C {phase_gen.sym} -330 -150 0 0 {name=Xphases}
C {lab_pin.sym} -480 -180 0 0 {name=lg0 lab=vdd}
C {lab_pin.sym} -480 -160 0 0 {name=lg1 lab=vss}
C {lab_pin.sym} -480 -140 0 0 {name=lg2 lab=sample}
C {lab_pin.sym} -480 -120 0 0 {name=lg7 lab=force_en}
C {lab_pin.sym} -180 -180 0 0 {name=lg3 lab=phi_top}
C {lab_pin.sym} -180 -160 0 0 {name=lg4 lab=phi_bot}
C {lab_pin.sym} -180 -140 0 0 {name=lg5 lab=phi_bot_n}
C {lab_pin.sym} -180 -120 0 0 {name=lg6 lab=phi_conv}
T {phi_top goes to the top switch below; the other three are still
waiting for the switches they drive} -180 -100 0 0 0.25 0.25 {}
C {cap_array.sym} -330 30 0 0 {name=Xarray}
C {lab_pin.sym} -330 170 0 0 {name=la_vss lab=vss}
C {lab_pin.sym} -480 -70 0 0 {name=la0 lab=b0}
C {lab_pin.sym} -480 -50 0 0 {name=la1 lab=b1}
C {lab_pin.sym} -480 -30 0 0 {name=la2 lab=b2}
C {lab_pin.sym} -480 -10 0 0 {name=la3 lab=b3}
C {lab_pin.sym} -480 10 0 0 {name=la4 lab=b4}
C {lab_pin.sym} -480 30 0 0 {name=la5 lab=b5}
C {lab_pin.sym} -480 50 0 0 {name=la6 lab=b6}
C {lab_pin.sym} -480 70 0 0 {name=la7 lab=b7}
C {lab_pin.sym} -480 90 0 0 {name=la8 lab=b8}
C {lab_pin.sym} -480 110 0 0 {name=la9 lab=b9}
C {lab_pin.sym} -480 130 0 0 {name=la10 lab=bd}
C {top_switch.sym} -30 150 0 0 {name=Xtopsw}
C {lab_pin.sym} 120 150 0 0 {name=lt0 lab=top}
C {lab_pin.sym} -180 150 0 0 {name=lt1 lab=phi_top}
C {lab_pin.sym} -60 190 0 0 {name=lt2 lab=vcm}
C {lab_pin.sym} 0 190 0 0 {name=lt3 lab=vss}
T {the top switch: returns the plate to vcm while sampling, and DD-11's
first phase to let go} -180 230 0 0 0.25 0.25 {}
C {input_switches.sym} -30 420 0 0 {name=Xinsw}
C {lab_pin.sym} -180 400 0 0 {name=li0 lab=vin}
C {lab_pin.sym} -180 420 0 0 {name=li1 lab=phi_bot}
C {lab_pin.sym} -180 440 0 0 {name=li2 lab=phi_bot_n}
C {lab_pin.sym} -60 560 0 0 {name=li3 lab=vdd}
C {lab_pin.sym} 0 560 0 0 {name=li4 lab=vss}
C {lab_pin.sym} 120 320 0 0 {name=li5 lab=b0}
C {lab_pin.sym} 120 340 0 0 {name=li6 lab=b1}
C {lab_pin.sym} 120 360 0 0 {name=li7 lab=b2}
C {lab_pin.sym} 120 380 0 0 {name=li8 lab=b3}
C {lab_pin.sym} 120 400 0 0 {name=li9 lab=b4}
C {lab_pin.sym} 120 420 0 0 {name=li10 lab=b5}
C {lab_pin.sym} 120 440 0 0 {name=li11 lab=b6}
C {lab_pin.sym} 120 460 0 0 {name=li12 lab=b7}
C {lab_pin.sym} 120 480 0 0 {name=li13 lab=b8}
C {lab_pin.sym} 120 500 0 0 {name=li14 lab=b9}
C {lab_pin.sym} 120 520 0 0 {name=li15 lab=bd}
T {the input switches: eleven transmission gates holding the array's bottom plates
at the sampled input. DD-11's second phase to let go -- after the top switch, so
their Vin-dependent charge lands on plates about to be driven anyway. Nothing
sits between them and the `vin` pin: forced-input mode goes through the DAC
switches.} -180 620 0 0 0.25 0.25 {}
C {dac_switches.sym} -30 900 0 0 {name=Xdacsw}
C {lab_pin.sym} -90 1040 0 0 {name=ld0 lab=vref}
C {lab_pin.sym} -180 800 0 0 {name=ld1 lab=phi_dac}
C {lab_pin.sym} -30 1040 0 0 {name=ld2 lab=vdd}
C {lab_pin.sym} 30 1040 0 0 {name=ld3 lab=vss}
C {lab_pin.sym} -180 820 0 0 {name=ld4 lab=bit_dac[0]}
C {lab_pin.sym} -180 840 0 0 {name=ld5 lab=bit_dac[1]}
C {lab_pin.sym} -180 860 0 0 {name=ld6 lab=bit_dac[2]}
C {lab_pin.sym} -180 880 0 0 {name=ld7 lab=bit_dac[3]}
C {lab_pin.sym} -180 900 0 0 {name=ld8 lab=bit_dac[4]}
C {lab_pin.sym} -180 920 0 0 {name=ld9 lab=bit_dac[5]}
C {lab_pin.sym} -180 940 0 0 {name=ld10 lab=bit_dac[6]}
C {lab_pin.sym} -180 960 0 0 {name=ld11 lab=bit_dac[7]}
C {lab_pin.sym} -180 980 0 0 {name=ld12 lab=bit_dac[8]}
C {lab_pin.sym} -180 1000 0 0 {name=ld13 lab=bit_dac[9]}
C {lab_pin.sym} 120 800 0 0 {name=ld14 lab=b0}
C {lab_pin.sym} 120 820 0 0 {name=ld15 lab=b1}
C {lab_pin.sym} 120 840 0 0 {name=ld16 lab=b2}
C {lab_pin.sym} 120 860 0 0 {name=ld17 lab=b3}
C {lab_pin.sym} 120 880 0 0 {name=ld18 lab=b4}
C {lab_pin.sym} 120 900 0 0 {name=ld19 lab=b5}
C {lab_pin.sym} 120 920 0 0 {name=ld20 lab=b6}
C {lab_pin.sym} 120 940 0 0 {name=ld21 lab=b7}
C {lab_pin.sym} 120 960 0 0 {name=ld22 lab=b8}
C {lab_pin.sym} 120 980 0 0 {name=ld23 lab=b9}
C {lab_pin.sym} 120 1000 0 0 {name=ld24 lab=bd}
T {the DAC switches and their drivers: each branch's bottom plate held at the
reference or at ground during a conversion, by a driver as deep as that branch's
own load (DD-18). The 512-to-1 spread across dac_b lives inside this block, so the
bus carries one load per bit. `cnv_n` is internal to it. phi_dac and bit_dac come
from the forced-input gates below, which are drawn now.}
-180 1100 0 0 0.25 0.25 {}
C {glue.sym} -30 1420 0 0 {name=Xglue}
C {lab_pin.sym} -180 1280 0 0 {name=lg0 lab=force_en}
C {lab_pin.sym} -180 1300 0 0 {name=lg1 lab=force_hi}
C {lab_pin.sym} -180 1320 0 0 {name=lg2 lab=phi_conv}
C {lab_pin.sym} -180 1340 0 0 {name=lg3 lab=vdd}
C {lab_pin.sym} -180 1360 0 0 {name=lg4 lab=vss}
C {lab_pin.sym} -180 1380 0 0 {name=lg5 lab=dac_b[0]}
C {lab_pin.sym} -180 1400 0 0 {name=lg6 lab=dac_b[1]}
C {lab_pin.sym} -180 1420 0 0 {name=lg7 lab=dac_b[2]}
C {lab_pin.sym} -180 1440 0 0 {name=lg8 lab=dac_b[3]}
C {lab_pin.sym} -180 1460 0 0 {name=lg9 lab=dac_b[4]}
C {lab_pin.sym} -180 1480 0 0 {name=lg10 lab=dac_b[5]}
C {lab_pin.sym} -180 1500 0 0 {name=lg11 lab=dac_b[6]}
C {lab_pin.sym} -180 1520 0 0 {name=lg12 lab=dac_b[7]}
C {lab_pin.sym} -180 1540 0 0 {name=lg13 lab=dac_b[8]}
C {lab_pin.sym} -180 1560 0 0 {name=lg14 lab=dac_b[9]}
C {lab_pin.sym} 120 1320 0 0 {name=lg15 lab=phi_dac}
C {lab_pin.sym} 120 1340 0 0 {name=lg16 lab=bit_dac[0]}
C {lab_pin.sym} 120 1360 0 0 {name=lg17 lab=bit_dac[1]}
C {lab_pin.sym} 120 1380 0 0 {name=lg18 lab=bit_dac[2]}
C {lab_pin.sym} 120 1400 0 0 {name=lg19 lab=bit_dac[3]}
C {lab_pin.sym} 120 1420 0 0 {name=lg20 lab=bit_dac[4]}
C {lab_pin.sym} 120 1440 0 0 {name=lg21 lab=bit_dac[5]}
C {lab_pin.sym} 120 1460 0 0 {name=lg22 lab=bit_dac[6]}
C {lab_pin.sym} 120 1480 0 0 {name=lg23 lab=bit_dac[7]}
C {lab_pin.sym} 120 1500 0 0 {name=lg24 lab=bit_dac[8]}
C {lab_pin.sym} 120 1520 0 0 {name=lg25 lab=bit_dac[9]}
T {the forced-input glue (DFT mode 4): phi_dac is the conversion line or force_en,
and bit_dac[k] is dac_b[k] unless the select is up, and then force_hi. So the array
samples a rail through the switches that already exist and nothing is added in
series with vin. Every terminal carries the net it is named after, which is why
this block needs no table of nets: sel_hi is made from sel and lags it, so a bit
high in both does not dip as conversion starts.} -180 1580 0 0 0.25 0.25 {}
