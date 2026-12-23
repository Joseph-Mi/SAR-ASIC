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
C {lab_pin.sym} -480 -170 0 0 {name=lg0 lab=vdd}
C {lab_pin.sym} -480 -150 0 0 {name=lg1 lab=vss}
C {lab_pin.sym} -480 -130 0 0 {name=lg2 lab=sample}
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
C {lab_pin.sym} -180 400 0 0 {name=li0 lab=vs}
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
their Vin-dependent charge lands on plates about to be driven anyway. `vs` reaches
nothing else yet: the forced-input multiplexer is not drawn.} -180 620 0 0 0.25 0.25 {}
