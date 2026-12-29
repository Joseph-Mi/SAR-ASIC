v {xschem version=3.4.8RC file_version=1.3}
G {}
K {}
V {}
S {}
F {}
E {}
T {glue -- forced-input mode in gates (DFT mode 4): the array samples
a rail through the switches that already exist, so nothing is added in series with vin.} -420 -240 0 0 0.4 0.4 {}
T {A logic sheet: every gate is a stack, and the lines between gates are carried by
name. What matters here is that sel_hi is made from sel and so lags it, which is
what keeps a bit high in both from dipping. The arrangement is sim/glue.py; the
circuit is sim/analog.py, netlisted back and compared element by element by
sim/tests/test_glue_sheet.py.} -420 -180 0 0 0.25 0.25 {}
T {the conversion line out: phi_conv OR force_en, so the switches close while a rail is being sampled} -420 -300 0 0 0.25 0.25 {}
N 20 0 120 0 {}
C {lab_pin.sym} 20 0 0 0 {name=l0 lab=phi_dac_n}
C {sky130_fd_pr/pfet_01v8.sym} 0 -200 0 0 {name=for_orp0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 20 -170 0 0 {name=l1 lab=for_or_m0}
C {lab_pin.sym} -20 -200 0 0 {name=l2 lab=phi_conv}
C {lab_pin.sym} 20 -230 0 0 {name=l3 lab=vdd}
C {lab_pin.sym} 20 -200 0 0 {name=l4 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 0 -100 0 0 {name=for_orp1 W=2 L=0.15 nf=1 mult=1 m=1}
N 20 -70 20 0 {}
C {lab_pin.sym} -20 -100 0 0 {name=l5 lab=force_en}
C {lab_pin.sym} 20 -130 0 0 {name=l6 lab=for_or_m0}
C {lab_pin.sym} 20 -100 0 0 {name=l7 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 100 0 0 {name=for_orn0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 70 20 0 {}
C {lab_pin.sym} -20 100 0 0 {name=l8 lab=phi_conv}
C {lab_pin.sym} 20 130 0 0 {name=l9 lab=vss}
C {lab_pin.sym} 20 100 0 0 {name=l10 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 100 100 0 0 {name=for_orn1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 70 120 0 {}
C {lab_pin.sym} 80 100 0 0 {name=l11 lab=force_en}
C {lab_pin.sym} 120 130 0 0 {name=l12 lab=vss}
C {lab_pin.sym} 120 100 0 0 {name=l13 lab=vss}
C {lab_pin.sym} 220 0 0 0 {name=l14 lab=phi_dac}
C {sky130_fd_pr/pfet_01v8.sym} 200 -100 0 0 {name=for_orip W=1 L=0.15 nf=1 mult=1 m=1}
N 220 -70 220 0 {}
C {lab_pin.sym} 180 -100 0 0 {name=l15 lab=phi_dac_n}
C {lab_pin.sym} 220 -130 0 0 {name=l16 lab=vdd}
C {lab_pin.sym} 220 -100 0 0 {name=l17 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 200 100 0 0 {name=for_orin W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 70 220 0 {}
C {lab_pin.sym} 180 100 0 0 {name=l18 lab=phi_dac_n}
C {lab_pin.sym} 220 130 0 0 {name=l19 lab=vss}
C {lab_pin.sym} 220 100 0 0 {name=l20 lab=vss}
T {the select: force_en AND NOT phi_conv, buffered for the ten bits that read it} -420 260 0 0 0.25 0.25 {}
C {lab_pin.sym} 20 560 0 0 {name=l21 lab=force_en_n}
C {sky130_fd_pr/pfet_01v8.sym} 0 460 0 0 {name=for_enp W=1 L=0.15 nf=1 mult=1 m=1}
N 20 490 20 560 {}
C {lab_pin.sym} -20 460 0 0 {name=l22 lab=force_en}
C {lab_pin.sym} 20 430 0 0 {name=l23 lab=vdd}
C {lab_pin.sym} 20 460 0 0 {name=l24 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 660 0 0 {name=for_enn W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 630 20 560 {}
C {lab_pin.sym} -20 660 0 0 {name=l25 lab=force_en}
C {lab_pin.sym} 20 690 0 0 {name=l26 lab=vss}
C {lab_pin.sym} 20 660 0 0 {name=l27 lab=vss}
N 120 560 220 560 {}
C {lab_pin.sym} 120 560 0 0 {name=l28 lab=sel_pre}
C {sky130_fd_pr/pfet_01v8.sym} 100 360 0 0 {name=for_selp0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 120 390 0 0 {name=l29 lab=for_sel_m0}
C {lab_pin.sym} 80 360 0 0 {name=l30 lab=force_en_n}
C {lab_pin.sym} 120 330 0 0 {name=l31 lab=vdd}
C {lab_pin.sym} 120 360 0 0 {name=l32 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 100 460 0 0 {name=for_selp1 W=2 L=0.15 nf=1 mult=1 m=1}
N 120 490 120 560 {}
C {lab_pin.sym} 80 460 0 0 {name=l33 lab=phi_conv}
C {lab_pin.sym} 120 430 0 0 {name=l34 lab=for_sel_m0}
C {lab_pin.sym} 120 460 0 0 {name=l35 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 100 660 0 0 {name=for_seln0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 630 120 560 {}
C {lab_pin.sym} 80 660 0 0 {name=l36 lab=force_en_n}
C {lab_pin.sym} 120 690 0 0 {name=l37 lab=vss}
C {lab_pin.sym} 120 660 0 0 {name=l38 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 200 660 0 0 {name=for_seln1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 630 220 560 {}
C {lab_pin.sym} 180 660 0 0 {name=l39 lab=phi_conv}
C {lab_pin.sym} 220 690 0 0 {name=l40 lab=vss}
C {lab_pin.sym} 220 660 0 0 {name=l41 lab=vss}
C {lab_pin.sym} 320 560 0 0 {name=l42 lab=for_selt_s0}
C {sky130_fd_pr/pfet_01v8.sym} 300 460 0 0 {name=for_selt0p W=4 L=0.15 nf=1 mult=1 m=1}
N 320 490 320 560 {}
C {lab_pin.sym} 280 460 0 0 {name=l43 lab=sel_pre}
C {lab_pin.sym} 320 430 0 0 {name=l44 lab=vdd}
C {lab_pin.sym} 320 460 0 0 {name=l45 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 660 0 0 {name=for_selt0n W=2 L=0.15 nf=1 mult=1 m=1}
N 320 630 320 560 {}
C {lab_pin.sym} 280 660 0 0 {name=l46 lab=sel_pre}
C {lab_pin.sym} 320 690 0 0 {name=l47 lab=vss}
C {lab_pin.sym} 320 660 0 0 {name=l48 lab=vss}
C {lab_pin.sym} 420 560 0 0 {name=l49 lab=sel}
C {sky130_fd_pr/pfet_01v8.sym} 400 460 0 0 {name=for_selt1p W=4 L=0.15 nf=1 mult=4 m=4}
N 420 490 420 560 {}
C {lab_pin.sym} 380 460 0 0 {name=l50 lab=for_selt_s0}
C {lab_pin.sym} 420 430 0 0 {name=l51 lab=vdd}
C {lab_pin.sym} 420 460 0 0 {name=l52 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 400 660 0 0 {name=for_selt1n W=4 L=0.15 nf=1 mult=2 m=2}
N 420 630 420 560 {}
C {lab_pin.sym} 380 660 0 0 {name=l53 lab=for_selt_s0}
C {lab_pin.sym} 420 690 0 0 {name=l54 lab=vss}
C {lab_pin.sym} 420 660 0 0 {name=l55 lab=vss}
T {the high select: made from sel, so it lags it -- which is what keeps a bit high in both from dipping} -420 820 0 0 0.25 0.25 {}
C {lab_pin.sym} 20 1120 0 0 {name=l56 lab=sel_n}
C {sky130_fd_pr/pfet_01v8.sym} 0 1020 0 0 {name=for_selip W=1 L=0.15 nf=1 mult=1 m=1}
N 20 1050 20 1120 {}
C {lab_pin.sym} -20 1020 0 0 {name=l57 lab=sel}
C {lab_pin.sym} 20 990 0 0 {name=l58 lab=vdd}
C {lab_pin.sym} 20 1020 0 0 {name=l59 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 1220 0 0 {name=for_selin W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 1190 20 1120 {}
C {lab_pin.sym} -20 1220 0 0 {name=l60 lab=sel}
C {lab_pin.sym} 20 1250 0 0 {name=l61 lab=vss}
C {lab_pin.sym} 20 1220 0 0 {name=l62 lab=vss}
C {lab_pin.sym} 120 1120 0 0 {name=l63 lab=force_hi_n}
C {sky130_fd_pr/pfet_01v8.sym} 100 1020 0 0 {name=for_hip W=1 L=0.15 nf=1 mult=1 m=1}
N 120 1050 120 1120 {}
C {lab_pin.sym} 80 1020 0 0 {name=l64 lab=force_hi}
C {lab_pin.sym} 120 990 0 0 {name=l65 lab=vdd}
C {lab_pin.sym} 120 1020 0 0 {name=l66 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 100 1220 0 0 {name=for_hin W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 1190 120 1120 {}
C {lab_pin.sym} 80 1220 0 0 {name=l67 lab=force_hi}
C {lab_pin.sym} 120 1250 0 0 {name=l68 lab=vss}
C {lab_pin.sym} 120 1220 0 0 {name=l69 lab=vss}
N 220 1120 320 1120 {}
C {lab_pin.sym} 220 1120 0 0 {name=l70 lab=sel_hi_pre}
C {sky130_fd_pr/pfet_01v8.sym} 200 920 0 0 {name=for_selhip0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 220 950 0 0 {name=l71 lab=for_selhi_m0}
C {lab_pin.sym} 180 920 0 0 {name=l72 lab=sel_n}
C {lab_pin.sym} 220 890 0 0 {name=l73 lab=vdd}
C {lab_pin.sym} 220 920 0 0 {name=l74 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 200 1020 0 0 {name=for_selhip1 W=2 L=0.15 nf=1 mult=1 m=1}
N 220 1050 220 1120 {}
C {lab_pin.sym} 180 1020 0 0 {name=l75 lab=force_hi_n}
C {lab_pin.sym} 220 990 0 0 {name=l76 lab=for_selhi_m0}
C {lab_pin.sym} 220 1020 0 0 {name=l77 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 200 1220 0 0 {name=for_selhin0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 1190 220 1120 {}
C {lab_pin.sym} 180 1220 0 0 {name=l78 lab=sel_n}
C {lab_pin.sym} 220 1250 0 0 {name=l79 lab=vss}
C {lab_pin.sym} 220 1220 0 0 {name=l80 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 300 1220 0 0 {name=for_selhin1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 1190 320 1120 {}
C {lab_pin.sym} 280 1220 0 0 {name=l81 lab=force_hi_n}
C {lab_pin.sym} 320 1250 0 0 {name=l82 lab=vss}
C {lab_pin.sym} 320 1220 0 0 {name=l83 lab=vss}
C {lab_pin.sym} 420 1120 0 0 {name=l84 lab=for_selhit_s0}
C {sky130_fd_pr/pfet_01v8.sym} 400 1020 0 0 {name=for_selhit0p W=4 L=0.15 nf=1 mult=1 m=1}
N 420 1050 420 1120 {}
C {lab_pin.sym} 380 1020 0 0 {name=l85 lab=sel_hi_pre}
C {lab_pin.sym} 420 990 0 0 {name=l86 lab=vdd}
C {lab_pin.sym} 420 1020 0 0 {name=l87 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 400 1220 0 0 {name=for_selhit0n W=2 L=0.15 nf=1 mult=1 m=1}
N 420 1190 420 1120 {}
C {lab_pin.sym} 380 1220 0 0 {name=l88 lab=sel_hi_pre}
C {lab_pin.sym} 420 1250 0 0 {name=l89 lab=vss}
C {lab_pin.sym} 420 1220 0 0 {name=l90 lab=vss}
C {lab_pin.sym} 520 1120 0 0 {name=l91 lab=sel_hi}
C {sky130_fd_pr/pfet_01v8.sym} 500 1020 0 0 {name=for_selhit1p W=4 L=0.15 nf=1 mult=4 m=4}
N 520 1050 520 1120 {}
C {lab_pin.sym} 480 1020 0 0 {name=l92 lab=for_selhit_s0}
C {lab_pin.sym} 520 990 0 0 {name=l93 lab=vdd}
C {lab_pin.sym} 520 1020 0 0 {name=l94 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 1220 0 0 {name=for_selhit1n W=4 L=0.15 nf=1 mult=2 m=2}
N 520 1190 520 1120 {}
C {lab_pin.sym} 480 1220 0 0 {name=l95 lab=for_selhit_s0}
C {lab_pin.sym} 520 1250 0 0 {name=l96 lab=vss}
C {lab_pin.sym} 520 1220 0 0 {name=l97 lab=vss}
T {bit 0: dac_b[0] unless the select is up, and then force_hi} -420 1380 0 0 0.25 0.25 {}
C {lab_pin.sym} 20 1680 0 0 {name=l98 lab=for_bn0}
C {sky130_fd_pr/pfet_01v8.sym} 0 1580 0 0 {name=for_b0p W=1 L=0.15 nf=1 mult=1 m=1}
N 20 1610 20 1680 {}
C {lab_pin.sym} -20 1580 0 0 {name=l99 lab=dac_b[0]}
C {lab_pin.sym} 20 1550 0 0 {name=l100 lab=vdd}
C {lab_pin.sym} 20 1580 0 0 {name=l101 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 1780 0 0 {name=for_b0n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 1750 20 1680 {}
C {lab_pin.sym} -20 1780 0 0 {name=l102 lab=dac_b[0]}
C {lab_pin.sym} 20 1810 0 0 {name=l103 lab=vss}
C {lab_pin.sym} 20 1780 0 0 {name=l104 lab=vss}
N 120 1680 220 1680 {}
C {lab_pin.sym} 120 1680 0 0 {name=l105 lab=for_a0}
C {sky130_fd_pr/pfet_01v8.sym} 100 1480 0 0 {name=for_a0p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 120 1510 0 0 {name=l106 lab=for_a0_m0}
C {lab_pin.sym} 80 1480 0 0 {name=l107 lab=sel}
C {lab_pin.sym} 120 1450 0 0 {name=l108 lab=vdd}
C {lab_pin.sym} 120 1480 0 0 {name=l109 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 100 1580 0 0 {name=for_a0p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 120 1610 120 1680 {}
C {lab_pin.sym} 80 1580 0 0 {name=l110 lab=for_bn0}
C {lab_pin.sym} 120 1550 0 0 {name=l111 lab=for_a0_m0}
C {lab_pin.sym} 120 1580 0 0 {name=l112 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 100 1780 0 0 {name=for_a0n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 1750 120 1680 {}
C {lab_pin.sym} 80 1780 0 0 {name=l113 lab=sel}
C {lab_pin.sym} 120 1810 0 0 {name=l114 lab=vss}
C {lab_pin.sym} 120 1780 0 0 {name=l115 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 200 1780 0 0 {name=for_a0n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 1750 220 1680 {}
C {lab_pin.sym} 180 1780 0 0 {name=l116 lab=for_bn0}
C {lab_pin.sym} 220 1810 0 0 {name=l117 lab=vss}
C {lab_pin.sym} 220 1780 0 0 {name=l118 lab=vss}
N 320 1680 420 1680 {}
C {lab_pin.sym} 320 1680 0 0 {name=l119 lab=for_y0}
C {sky130_fd_pr/pfet_01v8.sym} 300 1480 0 0 {name=for_o0p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 320 1510 0 0 {name=l120 lab=for_o0_m0}
C {lab_pin.sym} 280 1480 0 0 {name=l121 lab=for_a0}
C {lab_pin.sym} 320 1450 0 0 {name=l122 lab=vdd}
C {lab_pin.sym} 320 1480 0 0 {name=l123 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 300 1580 0 0 {name=for_o0p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 320 1610 320 1680 {}
C {lab_pin.sym} 280 1580 0 0 {name=l124 lab=sel_hi}
C {lab_pin.sym} 320 1550 0 0 {name=l125 lab=for_o0_m0}
C {lab_pin.sym} 320 1580 0 0 {name=l126 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 1780 0 0 {name=for_o0n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 1750 320 1680 {}
C {lab_pin.sym} 280 1780 0 0 {name=l127 lab=for_a0}
C {lab_pin.sym} 320 1810 0 0 {name=l128 lab=vss}
C {lab_pin.sym} 320 1780 0 0 {name=l129 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 400 1780 0 0 {name=for_o0n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 420 1750 420 1680 {}
C {lab_pin.sym} 380 1780 0 0 {name=l130 lab=sel_hi}
C {lab_pin.sym} 420 1810 0 0 {name=l131 lab=vss}
C {lab_pin.sym} 420 1780 0 0 {name=l132 lab=vss}
C {lab_pin.sym} 520 1680 0 0 {name=l133 lab=bit_dac[0]}
C {sky130_fd_pr/pfet_01v8.sym} 500 1580 0 0 {name=for_q0p W=1 L=0.15 nf=1 mult=1 m=1}
N 520 1610 520 1680 {}
C {lab_pin.sym} 480 1580 0 0 {name=l134 lab=for_y0}
C {lab_pin.sym} 520 1550 0 0 {name=l135 lab=vdd}
C {lab_pin.sym} 520 1580 0 0 {name=l136 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 1780 0 0 {name=for_q0n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 1750 520 1680 {}
C {lab_pin.sym} 480 1780 0 0 {name=l137 lab=for_y0}
C {lab_pin.sym} 520 1810 0 0 {name=l138 lab=vss}
C {lab_pin.sym} 520 1780 0 0 {name=l139 lab=vss}
T {bit 1: dac_b[1] unless the select is up, and then force_hi} -420 1940 0 0 0.25 0.25 {}
C {lab_pin.sym} 20 2240 0 0 {name=l140 lab=for_bn1}
C {sky130_fd_pr/pfet_01v8.sym} 0 2140 0 0 {name=for_b1p W=1 L=0.15 nf=1 mult=1 m=1}
N 20 2170 20 2240 {}
C {lab_pin.sym} -20 2140 0 0 {name=l141 lab=dac_b[1]}
C {lab_pin.sym} 20 2110 0 0 {name=l142 lab=vdd}
C {lab_pin.sym} 20 2140 0 0 {name=l143 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 2340 0 0 {name=for_b1n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 2310 20 2240 {}
C {lab_pin.sym} -20 2340 0 0 {name=l144 lab=dac_b[1]}
C {lab_pin.sym} 20 2370 0 0 {name=l145 lab=vss}
C {lab_pin.sym} 20 2340 0 0 {name=l146 lab=vss}
N 120 2240 220 2240 {}
C {lab_pin.sym} 120 2240 0 0 {name=l147 lab=for_a1}
C {sky130_fd_pr/pfet_01v8.sym} 100 2040 0 0 {name=for_a1p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 120 2070 0 0 {name=l148 lab=for_a1_m0}
C {lab_pin.sym} 80 2040 0 0 {name=l149 lab=sel}
C {lab_pin.sym} 120 2010 0 0 {name=l150 lab=vdd}
C {lab_pin.sym} 120 2040 0 0 {name=l151 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 100 2140 0 0 {name=for_a1p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 120 2170 120 2240 {}
C {lab_pin.sym} 80 2140 0 0 {name=l152 lab=for_bn1}
C {lab_pin.sym} 120 2110 0 0 {name=l153 lab=for_a1_m0}
C {lab_pin.sym} 120 2140 0 0 {name=l154 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 100 2340 0 0 {name=for_a1n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 2310 120 2240 {}
C {lab_pin.sym} 80 2340 0 0 {name=l155 lab=sel}
C {lab_pin.sym} 120 2370 0 0 {name=l156 lab=vss}
C {lab_pin.sym} 120 2340 0 0 {name=l157 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 200 2340 0 0 {name=for_a1n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 2310 220 2240 {}
C {lab_pin.sym} 180 2340 0 0 {name=l158 lab=for_bn1}
C {lab_pin.sym} 220 2370 0 0 {name=l159 lab=vss}
C {lab_pin.sym} 220 2340 0 0 {name=l160 lab=vss}
N 320 2240 420 2240 {}
C {lab_pin.sym} 320 2240 0 0 {name=l161 lab=for_y1}
C {sky130_fd_pr/pfet_01v8.sym} 300 2040 0 0 {name=for_o1p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 320 2070 0 0 {name=l162 lab=for_o1_m0}
C {lab_pin.sym} 280 2040 0 0 {name=l163 lab=for_a1}
C {lab_pin.sym} 320 2010 0 0 {name=l164 lab=vdd}
C {lab_pin.sym} 320 2040 0 0 {name=l165 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 300 2140 0 0 {name=for_o1p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 320 2170 320 2240 {}
C {lab_pin.sym} 280 2140 0 0 {name=l166 lab=sel_hi}
C {lab_pin.sym} 320 2110 0 0 {name=l167 lab=for_o1_m0}
C {lab_pin.sym} 320 2140 0 0 {name=l168 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 2340 0 0 {name=for_o1n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 2310 320 2240 {}
C {lab_pin.sym} 280 2340 0 0 {name=l169 lab=for_a1}
C {lab_pin.sym} 320 2370 0 0 {name=l170 lab=vss}
C {lab_pin.sym} 320 2340 0 0 {name=l171 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 400 2340 0 0 {name=for_o1n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 420 2310 420 2240 {}
C {lab_pin.sym} 380 2340 0 0 {name=l172 lab=sel_hi}
C {lab_pin.sym} 420 2370 0 0 {name=l173 lab=vss}
C {lab_pin.sym} 420 2340 0 0 {name=l174 lab=vss}
C {lab_pin.sym} 520 2240 0 0 {name=l175 lab=bit_dac[1]}
C {sky130_fd_pr/pfet_01v8.sym} 500 2140 0 0 {name=for_q1p W=1 L=0.15 nf=1 mult=1 m=1}
N 520 2170 520 2240 {}
C {lab_pin.sym} 480 2140 0 0 {name=l176 lab=for_y1}
C {lab_pin.sym} 520 2110 0 0 {name=l177 lab=vdd}
C {lab_pin.sym} 520 2140 0 0 {name=l178 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 2340 0 0 {name=for_q1n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 2310 520 2240 {}
C {lab_pin.sym} 480 2340 0 0 {name=l179 lab=for_y1}
C {lab_pin.sym} 520 2370 0 0 {name=l180 lab=vss}
C {lab_pin.sym} 520 2340 0 0 {name=l181 lab=vss}
T {bit 2: dac_b[2] unless the select is up, and then force_hi} -420 2500 0 0 0.25 0.25 {}
C {lab_pin.sym} 20 2800 0 0 {name=l182 lab=for_bn2}
C {sky130_fd_pr/pfet_01v8.sym} 0 2700 0 0 {name=for_b2p W=1 L=0.15 nf=1 mult=1 m=1}
N 20 2730 20 2800 {}
C {lab_pin.sym} -20 2700 0 0 {name=l183 lab=dac_b[2]}
C {lab_pin.sym} 20 2670 0 0 {name=l184 lab=vdd}
C {lab_pin.sym} 20 2700 0 0 {name=l185 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 2900 0 0 {name=for_b2n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 2870 20 2800 {}
C {lab_pin.sym} -20 2900 0 0 {name=l186 lab=dac_b[2]}
C {lab_pin.sym} 20 2930 0 0 {name=l187 lab=vss}
C {lab_pin.sym} 20 2900 0 0 {name=l188 lab=vss}
N 120 2800 220 2800 {}
C {lab_pin.sym} 120 2800 0 0 {name=l189 lab=for_a2}
C {sky130_fd_pr/pfet_01v8.sym} 100 2600 0 0 {name=for_a2p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 120 2630 0 0 {name=l190 lab=for_a2_m0}
C {lab_pin.sym} 80 2600 0 0 {name=l191 lab=sel}
C {lab_pin.sym} 120 2570 0 0 {name=l192 lab=vdd}
C {lab_pin.sym} 120 2600 0 0 {name=l193 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 100 2700 0 0 {name=for_a2p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 120 2730 120 2800 {}
C {lab_pin.sym} 80 2700 0 0 {name=l194 lab=for_bn2}
C {lab_pin.sym} 120 2670 0 0 {name=l195 lab=for_a2_m0}
C {lab_pin.sym} 120 2700 0 0 {name=l196 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 100 2900 0 0 {name=for_a2n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 2870 120 2800 {}
C {lab_pin.sym} 80 2900 0 0 {name=l197 lab=sel}
C {lab_pin.sym} 120 2930 0 0 {name=l198 lab=vss}
C {lab_pin.sym} 120 2900 0 0 {name=l199 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 200 2900 0 0 {name=for_a2n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 2870 220 2800 {}
C {lab_pin.sym} 180 2900 0 0 {name=l200 lab=for_bn2}
C {lab_pin.sym} 220 2930 0 0 {name=l201 lab=vss}
C {lab_pin.sym} 220 2900 0 0 {name=l202 lab=vss}
N 320 2800 420 2800 {}
C {lab_pin.sym} 320 2800 0 0 {name=l203 lab=for_y2}
C {sky130_fd_pr/pfet_01v8.sym} 300 2600 0 0 {name=for_o2p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 320 2630 0 0 {name=l204 lab=for_o2_m0}
C {lab_pin.sym} 280 2600 0 0 {name=l205 lab=for_a2}
C {lab_pin.sym} 320 2570 0 0 {name=l206 lab=vdd}
C {lab_pin.sym} 320 2600 0 0 {name=l207 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 300 2700 0 0 {name=for_o2p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 320 2730 320 2800 {}
C {lab_pin.sym} 280 2700 0 0 {name=l208 lab=sel_hi}
C {lab_pin.sym} 320 2670 0 0 {name=l209 lab=for_o2_m0}
C {lab_pin.sym} 320 2700 0 0 {name=l210 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 2900 0 0 {name=for_o2n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 2870 320 2800 {}
C {lab_pin.sym} 280 2900 0 0 {name=l211 lab=for_a2}
C {lab_pin.sym} 320 2930 0 0 {name=l212 lab=vss}
C {lab_pin.sym} 320 2900 0 0 {name=l213 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 400 2900 0 0 {name=for_o2n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 420 2870 420 2800 {}
C {lab_pin.sym} 380 2900 0 0 {name=l214 lab=sel_hi}
C {lab_pin.sym} 420 2930 0 0 {name=l215 lab=vss}
C {lab_pin.sym} 420 2900 0 0 {name=l216 lab=vss}
C {lab_pin.sym} 520 2800 0 0 {name=l217 lab=bit_dac[2]}
C {sky130_fd_pr/pfet_01v8.sym} 500 2700 0 0 {name=for_q2p W=1 L=0.15 nf=1 mult=1 m=1}
N 520 2730 520 2800 {}
C {lab_pin.sym} 480 2700 0 0 {name=l218 lab=for_y2}
C {lab_pin.sym} 520 2670 0 0 {name=l219 lab=vdd}
C {lab_pin.sym} 520 2700 0 0 {name=l220 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 2900 0 0 {name=for_q2n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 2870 520 2800 {}
C {lab_pin.sym} 480 2900 0 0 {name=l221 lab=for_y2}
C {lab_pin.sym} 520 2930 0 0 {name=l222 lab=vss}
C {lab_pin.sym} 520 2900 0 0 {name=l223 lab=vss}
T {bit 3: dac_b[3] unless the select is up, and then force_hi} -420 3060 0 0 0.25 0.25 {}
C {lab_pin.sym} 20 3360 0 0 {name=l224 lab=for_bn3}
C {sky130_fd_pr/pfet_01v8.sym} 0 3260 0 0 {name=for_b3p W=1 L=0.15 nf=1 mult=1 m=1}
N 20 3290 20 3360 {}
C {lab_pin.sym} -20 3260 0 0 {name=l225 lab=dac_b[3]}
C {lab_pin.sym} 20 3230 0 0 {name=l226 lab=vdd}
C {lab_pin.sym} 20 3260 0 0 {name=l227 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 3460 0 0 {name=for_b3n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 3430 20 3360 {}
C {lab_pin.sym} -20 3460 0 0 {name=l228 lab=dac_b[3]}
C {lab_pin.sym} 20 3490 0 0 {name=l229 lab=vss}
C {lab_pin.sym} 20 3460 0 0 {name=l230 lab=vss}
N 120 3360 220 3360 {}
C {lab_pin.sym} 120 3360 0 0 {name=l231 lab=for_a3}
C {sky130_fd_pr/pfet_01v8.sym} 100 3160 0 0 {name=for_a3p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 120 3190 0 0 {name=l232 lab=for_a3_m0}
C {lab_pin.sym} 80 3160 0 0 {name=l233 lab=sel}
C {lab_pin.sym} 120 3130 0 0 {name=l234 lab=vdd}
C {lab_pin.sym} 120 3160 0 0 {name=l235 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 100 3260 0 0 {name=for_a3p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 120 3290 120 3360 {}
C {lab_pin.sym} 80 3260 0 0 {name=l236 lab=for_bn3}
C {lab_pin.sym} 120 3230 0 0 {name=l237 lab=for_a3_m0}
C {lab_pin.sym} 120 3260 0 0 {name=l238 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 100 3460 0 0 {name=for_a3n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 3430 120 3360 {}
C {lab_pin.sym} 80 3460 0 0 {name=l239 lab=sel}
C {lab_pin.sym} 120 3490 0 0 {name=l240 lab=vss}
C {lab_pin.sym} 120 3460 0 0 {name=l241 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 200 3460 0 0 {name=for_a3n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 3430 220 3360 {}
C {lab_pin.sym} 180 3460 0 0 {name=l242 lab=for_bn3}
C {lab_pin.sym} 220 3490 0 0 {name=l243 lab=vss}
C {lab_pin.sym} 220 3460 0 0 {name=l244 lab=vss}
N 320 3360 420 3360 {}
C {lab_pin.sym} 320 3360 0 0 {name=l245 lab=for_y3}
C {sky130_fd_pr/pfet_01v8.sym} 300 3160 0 0 {name=for_o3p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 320 3190 0 0 {name=l246 lab=for_o3_m0}
C {lab_pin.sym} 280 3160 0 0 {name=l247 lab=for_a3}
C {lab_pin.sym} 320 3130 0 0 {name=l248 lab=vdd}
C {lab_pin.sym} 320 3160 0 0 {name=l249 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 300 3260 0 0 {name=for_o3p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 320 3290 320 3360 {}
C {lab_pin.sym} 280 3260 0 0 {name=l250 lab=sel_hi}
C {lab_pin.sym} 320 3230 0 0 {name=l251 lab=for_o3_m0}
C {lab_pin.sym} 320 3260 0 0 {name=l252 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 3460 0 0 {name=for_o3n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 3430 320 3360 {}
C {lab_pin.sym} 280 3460 0 0 {name=l253 lab=for_a3}
C {lab_pin.sym} 320 3490 0 0 {name=l254 lab=vss}
C {lab_pin.sym} 320 3460 0 0 {name=l255 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 400 3460 0 0 {name=for_o3n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 420 3430 420 3360 {}
C {lab_pin.sym} 380 3460 0 0 {name=l256 lab=sel_hi}
C {lab_pin.sym} 420 3490 0 0 {name=l257 lab=vss}
C {lab_pin.sym} 420 3460 0 0 {name=l258 lab=vss}
C {lab_pin.sym} 520 3360 0 0 {name=l259 lab=bit_dac[3]}
C {sky130_fd_pr/pfet_01v8.sym} 500 3260 0 0 {name=for_q3p W=1 L=0.15 nf=1 mult=1 m=1}
N 520 3290 520 3360 {}
C {lab_pin.sym} 480 3260 0 0 {name=l260 lab=for_y3}
C {lab_pin.sym} 520 3230 0 0 {name=l261 lab=vdd}
C {lab_pin.sym} 520 3260 0 0 {name=l262 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 3460 0 0 {name=for_q3n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 3430 520 3360 {}
C {lab_pin.sym} 480 3460 0 0 {name=l263 lab=for_y3}
C {lab_pin.sym} 520 3490 0 0 {name=l264 lab=vss}
C {lab_pin.sym} 520 3460 0 0 {name=l265 lab=vss}
T {bit 4: dac_b[4] unless the select is up, and then force_hi} -420 3620 0 0 0.25 0.25 {}
C {lab_pin.sym} 20 3920 0 0 {name=l266 lab=for_bn4}
C {sky130_fd_pr/pfet_01v8.sym} 0 3820 0 0 {name=for_b4p W=1 L=0.15 nf=1 mult=1 m=1}
N 20 3850 20 3920 {}
C {lab_pin.sym} -20 3820 0 0 {name=l267 lab=dac_b[4]}
C {lab_pin.sym} 20 3790 0 0 {name=l268 lab=vdd}
C {lab_pin.sym} 20 3820 0 0 {name=l269 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 4020 0 0 {name=for_b4n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 3990 20 3920 {}
C {lab_pin.sym} -20 4020 0 0 {name=l270 lab=dac_b[4]}
C {lab_pin.sym} 20 4050 0 0 {name=l271 lab=vss}
C {lab_pin.sym} 20 4020 0 0 {name=l272 lab=vss}
N 120 3920 220 3920 {}
C {lab_pin.sym} 120 3920 0 0 {name=l273 lab=for_a4}
C {sky130_fd_pr/pfet_01v8.sym} 100 3720 0 0 {name=for_a4p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 120 3750 0 0 {name=l274 lab=for_a4_m0}
C {lab_pin.sym} 80 3720 0 0 {name=l275 lab=sel}
C {lab_pin.sym} 120 3690 0 0 {name=l276 lab=vdd}
C {lab_pin.sym} 120 3720 0 0 {name=l277 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 100 3820 0 0 {name=for_a4p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 120 3850 120 3920 {}
C {lab_pin.sym} 80 3820 0 0 {name=l278 lab=for_bn4}
C {lab_pin.sym} 120 3790 0 0 {name=l279 lab=for_a4_m0}
C {lab_pin.sym} 120 3820 0 0 {name=l280 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 100 4020 0 0 {name=for_a4n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 3990 120 3920 {}
C {lab_pin.sym} 80 4020 0 0 {name=l281 lab=sel}
C {lab_pin.sym} 120 4050 0 0 {name=l282 lab=vss}
C {lab_pin.sym} 120 4020 0 0 {name=l283 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 200 4020 0 0 {name=for_a4n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 3990 220 3920 {}
C {lab_pin.sym} 180 4020 0 0 {name=l284 lab=for_bn4}
C {lab_pin.sym} 220 4050 0 0 {name=l285 lab=vss}
C {lab_pin.sym} 220 4020 0 0 {name=l286 lab=vss}
N 320 3920 420 3920 {}
C {lab_pin.sym} 320 3920 0 0 {name=l287 lab=for_y4}
C {sky130_fd_pr/pfet_01v8.sym} 300 3720 0 0 {name=for_o4p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 320 3750 0 0 {name=l288 lab=for_o4_m0}
C {lab_pin.sym} 280 3720 0 0 {name=l289 lab=for_a4}
C {lab_pin.sym} 320 3690 0 0 {name=l290 lab=vdd}
C {lab_pin.sym} 320 3720 0 0 {name=l291 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 300 3820 0 0 {name=for_o4p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 320 3850 320 3920 {}
C {lab_pin.sym} 280 3820 0 0 {name=l292 lab=sel_hi}
C {lab_pin.sym} 320 3790 0 0 {name=l293 lab=for_o4_m0}
C {lab_pin.sym} 320 3820 0 0 {name=l294 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 4020 0 0 {name=for_o4n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 3990 320 3920 {}
C {lab_pin.sym} 280 4020 0 0 {name=l295 lab=for_a4}
C {lab_pin.sym} 320 4050 0 0 {name=l296 lab=vss}
C {lab_pin.sym} 320 4020 0 0 {name=l297 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 400 4020 0 0 {name=for_o4n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 420 3990 420 3920 {}
C {lab_pin.sym} 380 4020 0 0 {name=l298 lab=sel_hi}
C {lab_pin.sym} 420 4050 0 0 {name=l299 lab=vss}
C {lab_pin.sym} 420 4020 0 0 {name=l300 lab=vss}
C {lab_pin.sym} 520 3920 0 0 {name=l301 lab=bit_dac[4]}
C {sky130_fd_pr/pfet_01v8.sym} 500 3820 0 0 {name=for_q4p W=1 L=0.15 nf=1 mult=1 m=1}
N 520 3850 520 3920 {}
C {lab_pin.sym} 480 3820 0 0 {name=l302 lab=for_y4}
C {lab_pin.sym} 520 3790 0 0 {name=l303 lab=vdd}
C {lab_pin.sym} 520 3820 0 0 {name=l304 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 4020 0 0 {name=for_q4n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 3990 520 3920 {}
C {lab_pin.sym} 480 4020 0 0 {name=l305 lab=for_y4}
C {lab_pin.sym} 520 4050 0 0 {name=l306 lab=vss}
C {lab_pin.sym} 520 4020 0 0 {name=l307 lab=vss}
T {bit 5: dac_b[5] unless the select is up, and then force_hi} -420 4180 0 0 0.25 0.25 {}
C {lab_pin.sym} 20 4480 0 0 {name=l308 lab=for_bn5}
C {sky130_fd_pr/pfet_01v8.sym} 0 4380 0 0 {name=for_b5p W=1 L=0.15 nf=1 mult=1 m=1}
N 20 4410 20 4480 {}
C {lab_pin.sym} -20 4380 0 0 {name=l309 lab=dac_b[5]}
C {lab_pin.sym} 20 4350 0 0 {name=l310 lab=vdd}
C {lab_pin.sym} 20 4380 0 0 {name=l311 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 4580 0 0 {name=for_b5n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 4550 20 4480 {}
C {lab_pin.sym} -20 4580 0 0 {name=l312 lab=dac_b[5]}
C {lab_pin.sym} 20 4610 0 0 {name=l313 lab=vss}
C {lab_pin.sym} 20 4580 0 0 {name=l314 lab=vss}
N 120 4480 220 4480 {}
C {lab_pin.sym} 120 4480 0 0 {name=l315 lab=for_a5}
C {sky130_fd_pr/pfet_01v8.sym} 100 4280 0 0 {name=for_a5p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 120 4310 0 0 {name=l316 lab=for_a5_m0}
C {lab_pin.sym} 80 4280 0 0 {name=l317 lab=sel}
C {lab_pin.sym} 120 4250 0 0 {name=l318 lab=vdd}
C {lab_pin.sym} 120 4280 0 0 {name=l319 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 100 4380 0 0 {name=for_a5p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 120 4410 120 4480 {}
C {lab_pin.sym} 80 4380 0 0 {name=l320 lab=for_bn5}
C {lab_pin.sym} 120 4350 0 0 {name=l321 lab=for_a5_m0}
C {lab_pin.sym} 120 4380 0 0 {name=l322 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 100 4580 0 0 {name=for_a5n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 4550 120 4480 {}
C {lab_pin.sym} 80 4580 0 0 {name=l323 lab=sel}
C {lab_pin.sym} 120 4610 0 0 {name=l324 lab=vss}
C {lab_pin.sym} 120 4580 0 0 {name=l325 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 200 4580 0 0 {name=for_a5n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 4550 220 4480 {}
C {lab_pin.sym} 180 4580 0 0 {name=l326 lab=for_bn5}
C {lab_pin.sym} 220 4610 0 0 {name=l327 lab=vss}
C {lab_pin.sym} 220 4580 0 0 {name=l328 lab=vss}
N 320 4480 420 4480 {}
C {lab_pin.sym} 320 4480 0 0 {name=l329 lab=for_y5}
C {sky130_fd_pr/pfet_01v8.sym} 300 4280 0 0 {name=for_o5p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 320 4310 0 0 {name=l330 lab=for_o5_m0}
C {lab_pin.sym} 280 4280 0 0 {name=l331 lab=for_a5}
C {lab_pin.sym} 320 4250 0 0 {name=l332 lab=vdd}
C {lab_pin.sym} 320 4280 0 0 {name=l333 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 300 4380 0 0 {name=for_o5p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 320 4410 320 4480 {}
C {lab_pin.sym} 280 4380 0 0 {name=l334 lab=sel_hi}
C {lab_pin.sym} 320 4350 0 0 {name=l335 lab=for_o5_m0}
C {lab_pin.sym} 320 4380 0 0 {name=l336 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 4580 0 0 {name=for_o5n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 4550 320 4480 {}
C {lab_pin.sym} 280 4580 0 0 {name=l337 lab=for_a5}
C {lab_pin.sym} 320 4610 0 0 {name=l338 lab=vss}
C {lab_pin.sym} 320 4580 0 0 {name=l339 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 400 4580 0 0 {name=for_o5n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 420 4550 420 4480 {}
C {lab_pin.sym} 380 4580 0 0 {name=l340 lab=sel_hi}
C {lab_pin.sym} 420 4610 0 0 {name=l341 lab=vss}
C {lab_pin.sym} 420 4580 0 0 {name=l342 lab=vss}
C {lab_pin.sym} 520 4480 0 0 {name=l343 lab=bit_dac[5]}
C {sky130_fd_pr/pfet_01v8.sym} 500 4380 0 0 {name=for_q5p W=1 L=0.15 nf=1 mult=1 m=1}
N 520 4410 520 4480 {}
C {lab_pin.sym} 480 4380 0 0 {name=l344 lab=for_y5}
C {lab_pin.sym} 520 4350 0 0 {name=l345 lab=vdd}
C {lab_pin.sym} 520 4380 0 0 {name=l346 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 4580 0 0 {name=for_q5n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 4550 520 4480 {}
C {lab_pin.sym} 480 4580 0 0 {name=l347 lab=for_y5}
C {lab_pin.sym} 520 4610 0 0 {name=l348 lab=vss}
C {lab_pin.sym} 520 4580 0 0 {name=l349 lab=vss}
T {bit 6: dac_b[6] unless the select is up, and then force_hi} -420 4740 0 0 0.25 0.25 {}
C {lab_pin.sym} 20 5040 0 0 {name=l350 lab=for_bn6}
C {sky130_fd_pr/pfet_01v8.sym} 0 4940 0 0 {name=for_b6p W=1 L=0.15 nf=1 mult=1 m=1}
N 20 4970 20 5040 {}
C {lab_pin.sym} -20 4940 0 0 {name=l351 lab=dac_b[6]}
C {lab_pin.sym} 20 4910 0 0 {name=l352 lab=vdd}
C {lab_pin.sym} 20 4940 0 0 {name=l353 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 5140 0 0 {name=for_b6n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 5110 20 5040 {}
C {lab_pin.sym} -20 5140 0 0 {name=l354 lab=dac_b[6]}
C {lab_pin.sym} 20 5170 0 0 {name=l355 lab=vss}
C {lab_pin.sym} 20 5140 0 0 {name=l356 lab=vss}
N 120 5040 220 5040 {}
C {lab_pin.sym} 120 5040 0 0 {name=l357 lab=for_a6}
C {sky130_fd_pr/pfet_01v8.sym} 100 4840 0 0 {name=for_a6p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 120 4870 0 0 {name=l358 lab=for_a6_m0}
C {lab_pin.sym} 80 4840 0 0 {name=l359 lab=sel}
C {lab_pin.sym} 120 4810 0 0 {name=l360 lab=vdd}
C {lab_pin.sym} 120 4840 0 0 {name=l361 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 100 4940 0 0 {name=for_a6p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 120 4970 120 5040 {}
C {lab_pin.sym} 80 4940 0 0 {name=l362 lab=for_bn6}
C {lab_pin.sym} 120 4910 0 0 {name=l363 lab=for_a6_m0}
C {lab_pin.sym} 120 4940 0 0 {name=l364 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 100 5140 0 0 {name=for_a6n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 5110 120 5040 {}
C {lab_pin.sym} 80 5140 0 0 {name=l365 lab=sel}
C {lab_pin.sym} 120 5170 0 0 {name=l366 lab=vss}
C {lab_pin.sym} 120 5140 0 0 {name=l367 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 200 5140 0 0 {name=for_a6n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 5110 220 5040 {}
C {lab_pin.sym} 180 5140 0 0 {name=l368 lab=for_bn6}
C {lab_pin.sym} 220 5170 0 0 {name=l369 lab=vss}
C {lab_pin.sym} 220 5140 0 0 {name=l370 lab=vss}
N 320 5040 420 5040 {}
C {lab_pin.sym} 320 5040 0 0 {name=l371 lab=for_y6}
C {sky130_fd_pr/pfet_01v8.sym} 300 4840 0 0 {name=for_o6p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 320 4870 0 0 {name=l372 lab=for_o6_m0}
C {lab_pin.sym} 280 4840 0 0 {name=l373 lab=for_a6}
C {lab_pin.sym} 320 4810 0 0 {name=l374 lab=vdd}
C {lab_pin.sym} 320 4840 0 0 {name=l375 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 300 4940 0 0 {name=for_o6p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 320 4970 320 5040 {}
C {lab_pin.sym} 280 4940 0 0 {name=l376 lab=sel_hi}
C {lab_pin.sym} 320 4910 0 0 {name=l377 lab=for_o6_m0}
C {lab_pin.sym} 320 4940 0 0 {name=l378 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 5140 0 0 {name=for_o6n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 5110 320 5040 {}
C {lab_pin.sym} 280 5140 0 0 {name=l379 lab=for_a6}
C {lab_pin.sym} 320 5170 0 0 {name=l380 lab=vss}
C {lab_pin.sym} 320 5140 0 0 {name=l381 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 400 5140 0 0 {name=for_o6n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 420 5110 420 5040 {}
C {lab_pin.sym} 380 5140 0 0 {name=l382 lab=sel_hi}
C {lab_pin.sym} 420 5170 0 0 {name=l383 lab=vss}
C {lab_pin.sym} 420 5140 0 0 {name=l384 lab=vss}
C {lab_pin.sym} 520 5040 0 0 {name=l385 lab=bit_dac[6]}
C {sky130_fd_pr/pfet_01v8.sym} 500 4940 0 0 {name=for_q6p W=1 L=0.15 nf=1 mult=1 m=1}
N 520 4970 520 5040 {}
C {lab_pin.sym} 480 4940 0 0 {name=l386 lab=for_y6}
C {lab_pin.sym} 520 4910 0 0 {name=l387 lab=vdd}
C {lab_pin.sym} 520 4940 0 0 {name=l388 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 5140 0 0 {name=for_q6n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 5110 520 5040 {}
C {lab_pin.sym} 480 5140 0 0 {name=l389 lab=for_y6}
C {lab_pin.sym} 520 5170 0 0 {name=l390 lab=vss}
C {lab_pin.sym} 520 5140 0 0 {name=l391 lab=vss}
T {bit 7: dac_b[7] unless the select is up, and then force_hi} -420 5300 0 0 0.25 0.25 {}
C {lab_pin.sym} 20 5600 0 0 {name=l392 lab=for_bn7}
C {sky130_fd_pr/pfet_01v8.sym} 0 5500 0 0 {name=for_b7p W=1 L=0.15 nf=1 mult=1 m=1}
N 20 5530 20 5600 {}
C {lab_pin.sym} -20 5500 0 0 {name=l393 lab=dac_b[7]}
C {lab_pin.sym} 20 5470 0 0 {name=l394 lab=vdd}
C {lab_pin.sym} 20 5500 0 0 {name=l395 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 5700 0 0 {name=for_b7n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 5670 20 5600 {}
C {lab_pin.sym} -20 5700 0 0 {name=l396 lab=dac_b[7]}
C {lab_pin.sym} 20 5730 0 0 {name=l397 lab=vss}
C {lab_pin.sym} 20 5700 0 0 {name=l398 lab=vss}
N 120 5600 220 5600 {}
C {lab_pin.sym} 120 5600 0 0 {name=l399 lab=for_a7}
C {sky130_fd_pr/pfet_01v8.sym} 100 5400 0 0 {name=for_a7p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 120 5430 0 0 {name=l400 lab=for_a7_m0}
C {lab_pin.sym} 80 5400 0 0 {name=l401 lab=sel}
C {lab_pin.sym} 120 5370 0 0 {name=l402 lab=vdd}
C {lab_pin.sym} 120 5400 0 0 {name=l403 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 100 5500 0 0 {name=for_a7p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 120 5530 120 5600 {}
C {lab_pin.sym} 80 5500 0 0 {name=l404 lab=for_bn7}
C {lab_pin.sym} 120 5470 0 0 {name=l405 lab=for_a7_m0}
C {lab_pin.sym} 120 5500 0 0 {name=l406 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 100 5700 0 0 {name=for_a7n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 5670 120 5600 {}
C {lab_pin.sym} 80 5700 0 0 {name=l407 lab=sel}
C {lab_pin.sym} 120 5730 0 0 {name=l408 lab=vss}
C {lab_pin.sym} 120 5700 0 0 {name=l409 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 200 5700 0 0 {name=for_a7n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 5670 220 5600 {}
C {lab_pin.sym} 180 5700 0 0 {name=l410 lab=for_bn7}
C {lab_pin.sym} 220 5730 0 0 {name=l411 lab=vss}
C {lab_pin.sym} 220 5700 0 0 {name=l412 lab=vss}
N 320 5600 420 5600 {}
C {lab_pin.sym} 320 5600 0 0 {name=l413 lab=for_y7}
C {sky130_fd_pr/pfet_01v8.sym} 300 5400 0 0 {name=for_o7p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 320 5430 0 0 {name=l414 lab=for_o7_m0}
C {lab_pin.sym} 280 5400 0 0 {name=l415 lab=for_a7}
C {lab_pin.sym} 320 5370 0 0 {name=l416 lab=vdd}
C {lab_pin.sym} 320 5400 0 0 {name=l417 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 300 5500 0 0 {name=for_o7p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 320 5530 320 5600 {}
C {lab_pin.sym} 280 5500 0 0 {name=l418 lab=sel_hi}
C {lab_pin.sym} 320 5470 0 0 {name=l419 lab=for_o7_m0}
C {lab_pin.sym} 320 5500 0 0 {name=l420 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 5700 0 0 {name=for_o7n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 5670 320 5600 {}
C {lab_pin.sym} 280 5700 0 0 {name=l421 lab=for_a7}
C {lab_pin.sym} 320 5730 0 0 {name=l422 lab=vss}
C {lab_pin.sym} 320 5700 0 0 {name=l423 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 400 5700 0 0 {name=for_o7n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 420 5670 420 5600 {}
C {lab_pin.sym} 380 5700 0 0 {name=l424 lab=sel_hi}
C {lab_pin.sym} 420 5730 0 0 {name=l425 lab=vss}
C {lab_pin.sym} 420 5700 0 0 {name=l426 lab=vss}
C {lab_pin.sym} 520 5600 0 0 {name=l427 lab=bit_dac[7]}
C {sky130_fd_pr/pfet_01v8.sym} 500 5500 0 0 {name=for_q7p W=1 L=0.15 nf=1 mult=1 m=1}
N 520 5530 520 5600 {}
C {lab_pin.sym} 480 5500 0 0 {name=l428 lab=for_y7}
C {lab_pin.sym} 520 5470 0 0 {name=l429 lab=vdd}
C {lab_pin.sym} 520 5500 0 0 {name=l430 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 5700 0 0 {name=for_q7n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 5670 520 5600 {}
C {lab_pin.sym} 480 5700 0 0 {name=l431 lab=for_y7}
C {lab_pin.sym} 520 5730 0 0 {name=l432 lab=vss}
C {lab_pin.sym} 520 5700 0 0 {name=l433 lab=vss}
T {bit 8: dac_b[8] unless the select is up, and then force_hi} -420 5860 0 0 0.25 0.25 {}
C {lab_pin.sym} 20 6160 0 0 {name=l434 lab=for_bn8}
C {sky130_fd_pr/pfet_01v8.sym} 0 6060 0 0 {name=for_b8p W=1 L=0.15 nf=1 mult=1 m=1}
N 20 6090 20 6160 {}
C {lab_pin.sym} -20 6060 0 0 {name=l435 lab=dac_b[8]}
C {lab_pin.sym} 20 6030 0 0 {name=l436 lab=vdd}
C {lab_pin.sym} 20 6060 0 0 {name=l437 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 6260 0 0 {name=for_b8n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 6230 20 6160 {}
C {lab_pin.sym} -20 6260 0 0 {name=l438 lab=dac_b[8]}
C {lab_pin.sym} 20 6290 0 0 {name=l439 lab=vss}
C {lab_pin.sym} 20 6260 0 0 {name=l440 lab=vss}
N 120 6160 220 6160 {}
C {lab_pin.sym} 120 6160 0 0 {name=l441 lab=for_a8}
C {sky130_fd_pr/pfet_01v8.sym} 100 5960 0 0 {name=for_a8p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 120 5990 0 0 {name=l442 lab=for_a8_m0}
C {lab_pin.sym} 80 5960 0 0 {name=l443 lab=sel}
C {lab_pin.sym} 120 5930 0 0 {name=l444 lab=vdd}
C {lab_pin.sym} 120 5960 0 0 {name=l445 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 100 6060 0 0 {name=for_a8p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 120 6090 120 6160 {}
C {lab_pin.sym} 80 6060 0 0 {name=l446 lab=for_bn8}
C {lab_pin.sym} 120 6030 0 0 {name=l447 lab=for_a8_m0}
C {lab_pin.sym} 120 6060 0 0 {name=l448 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 100 6260 0 0 {name=for_a8n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 6230 120 6160 {}
C {lab_pin.sym} 80 6260 0 0 {name=l449 lab=sel}
C {lab_pin.sym} 120 6290 0 0 {name=l450 lab=vss}
C {lab_pin.sym} 120 6260 0 0 {name=l451 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 200 6260 0 0 {name=for_a8n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 6230 220 6160 {}
C {lab_pin.sym} 180 6260 0 0 {name=l452 lab=for_bn8}
C {lab_pin.sym} 220 6290 0 0 {name=l453 lab=vss}
C {lab_pin.sym} 220 6260 0 0 {name=l454 lab=vss}
N 320 6160 420 6160 {}
C {lab_pin.sym} 320 6160 0 0 {name=l455 lab=for_y8}
C {sky130_fd_pr/pfet_01v8.sym} 300 5960 0 0 {name=for_o8p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 320 5990 0 0 {name=l456 lab=for_o8_m0}
C {lab_pin.sym} 280 5960 0 0 {name=l457 lab=for_a8}
C {lab_pin.sym} 320 5930 0 0 {name=l458 lab=vdd}
C {lab_pin.sym} 320 5960 0 0 {name=l459 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 300 6060 0 0 {name=for_o8p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 320 6090 320 6160 {}
C {lab_pin.sym} 280 6060 0 0 {name=l460 lab=sel_hi}
C {lab_pin.sym} 320 6030 0 0 {name=l461 lab=for_o8_m0}
C {lab_pin.sym} 320 6060 0 0 {name=l462 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 6260 0 0 {name=for_o8n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 6230 320 6160 {}
C {lab_pin.sym} 280 6260 0 0 {name=l463 lab=for_a8}
C {lab_pin.sym} 320 6290 0 0 {name=l464 lab=vss}
C {lab_pin.sym} 320 6260 0 0 {name=l465 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 400 6260 0 0 {name=for_o8n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 420 6230 420 6160 {}
C {lab_pin.sym} 380 6260 0 0 {name=l466 lab=sel_hi}
C {lab_pin.sym} 420 6290 0 0 {name=l467 lab=vss}
C {lab_pin.sym} 420 6260 0 0 {name=l468 lab=vss}
C {lab_pin.sym} 520 6160 0 0 {name=l469 lab=bit_dac[8]}
C {sky130_fd_pr/pfet_01v8.sym} 500 6060 0 0 {name=for_q8p W=1 L=0.15 nf=1 mult=1 m=1}
N 520 6090 520 6160 {}
C {lab_pin.sym} 480 6060 0 0 {name=l470 lab=for_y8}
C {lab_pin.sym} 520 6030 0 0 {name=l471 lab=vdd}
C {lab_pin.sym} 520 6060 0 0 {name=l472 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 6260 0 0 {name=for_q8n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 6230 520 6160 {}
C {lab_pin.sym} 480 6260 0 0 {name=l473 lab=for_y8}
C {lab_pin.sym} 520 6290 0 0 {name=l474 lab=vss}
C {lab_pin.sym} 520 6260 0 0 {name=l475 lab=vss}
T {bit 9: dac_b[9] unless the select is up, and then force_hi} -420 6420 0 0 0.25 0.25 {}
C {lab_pin.sym} 20 6720 0 0 {name=l476 lab=for_bn9}
C {sky130_fd_pr/pfet_01v8.sym} 0 6620 0 0 {name=for_b9p W=1 L=0.15 nf=1 mult=1 m=1}
N 20 6650 20 6720 {}
C {lab_pin.sym} -20 6620 0 0 {name=l477 lab=dac_b[9]}
C {lab_pin.sym} 20 6590 0 0 {name=l478 lab=vdd}
C {lab_pin.sym} 20 6620 0 0 {name=l479 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 6820 0 0 {name=for_b9n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 6790 20 6720 {}
C {lab_pin.sym} -20 6820 0 0 {name=l480 lab=dac_b[9]}
C {lab_pin.sym} 20 6850 0 0 {name=l481 lab=vss}
C {lab_pin.sym} 20 6820 0 0 {name=l482 lab=vss}
N 120 6720 220 6720 {}
C {lab_pin.sym} 120 6720 0 0 {name=l483 lab=for_a9}
C {sky130_fd_pr/pfet_01v8.sym} 100 6520 0 0 {name=for_a9p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 120 6550 0 0 {name=l484 lab=for_a9_m0}
C {lab_pin.sym} 80 6520 0 0 {name=l485 lab=sel}
C {lab_pin.sym} 120 6490 0 0 {name=l486 lab=vdd}
C {lab_pin.sym} 120 6520 0 0 {name=l487 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 100 6620 0 0 {name=for_a9p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 120 6650 120 6720 {}
C {lab_pin.sym} 80 6620 0 0 {name=l488 lab=for_bn9}
C {lab_pin.sym} 120 6590 0 0 {name=l489 lab=for_a9_m0}
C {lab_pin.sym} 120 6620 0 0 {name=l490 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 100 6820 0 0 {name=for_a9n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 6790 120 6720 {}
C {lab_pin.sym} 80 6820 0 0 {name=l491 lab=sel}
C {lab_pin.sym} 120 6850 0 0 {name=l492 lab=vss}
C {lab_pin.sym} 120 6820 0 0 {name=l493 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 200 6820 0 0 {name=for_a9n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 6790 220 6720 {}
C {lab_pin.sym} 180 6820 0 0 {name=l494 lab=for_bn9}
C {lab_pin.sym} 220 6850 0 0 {name=l495 lab=vss}
C {lab_pin.sym} 220 6820 0 0 {name=l496 lab=vss}
N 320 6720 420 6720 {}
C {lab_pin.sym} 320 6720 0 0 {name=l497 lab=for_y9}
C {sky130_fd_pr/pfet_01v8.sym} 300 6520 0 0 {name=for_o9p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 320 6550 0 0 {name=l498 lab=for_o9_m0}
C {lab_pin.sym} 280 6520 0 0 {name=l499 lab=for_a9}
C {lab_pin.sym} 320 6490 0 0 {name=l500 lab=vdd}
C {lab_pin.sym} 320 6520 0 0 {name=l501 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 300 6620 0 0 {name=for_o9p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 320 6650 320 6720 {}
C {lab_pin.sym} 280 6620 0 0 {name=l502 lab=sel_hi}
C {lab_pin.sym} 320 6590 0 0 {name=l503 lab=for_o9_m0}
C {lab_pin.sym} 320 6620 0 0 {name=l504 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 6820 0 0 {name=for_o9n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 6790 320 6720 {}
C {lab_pin.sym} 280 6820 0 0 {name=l505 lab=for_a9}
C {lab_pin.sym} 320 6850 0 0 {name=l506 lab=vss}
C {lab_pin.sym} 320 6820 0 0 {name=l507 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 400 6820 0 0 {name=for_o9n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 420 6790 420 6720 {}
C {lab_pin.sym} 380 6820 0 0 {name=l508 lab=sel_hi}
C {lab_pin.sym} 420 6850 0 0 {name=l509 lab=vss}
C {lab_pin.sym} 420 6820 0 0 {name=l510 lab=vss}
C {lab_pin.sym} 520 6720 0 0 {name=l511 lab=bit_dac[9]}
C {sky130_fd_pr/pfet_01v8.sym} 500 6620 0 0 {name=for_q9p W=1 L=0.15 nf=1 mult=1 m=1}
N 520 6650 520 6720 {}
C {lab_pin.sym} 480 6620 0 0 {name=l512 lab=for_y9}
C {lab_pin.sym} 520 6590 0 0 {name=l513 lab=vdd}
C {lab_pin.sym} 520 6620 0 0 {name=l514 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 6820 0 0 {name=for_q9n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 6790 520 6720 {}
C {lab_pin.sym} 480 6820 0 0 {name=l515 lab=for_y9}
C {lab_pin.sym} 520 6850 0 0 {name=l516 lab=vss}
C {lab_pin.sym} 520 6820 0 0 {name=l517 lab=vss}
C {ipin.sym} -420 100 0 0 {name=p0 lab=force_en}
C {ipin.sym} -420 1220 0 0 {name=p1 lab=force_hi}
C {ipin.sym} -420 0 0 0 {name=p2 lab=phi_conv}
C {iopin.sym} -420 -300 0 0 {name=p3 lab=vdd}
C {iopin.sym} -420 -200 0 0 {name=p4 lab=vss}
C {ipin.sym} -420 1680 0 0 {name=p5 lab=dac_b[0]}
C {ipin.sym} -420 2240 0 0 {name=p6 lab=dac_b[1]}
C {ipin.sym} -420 2800 0 0 {name=p7 lab=dac_b[2]}
C {ipin.sym} -420 3360 0 0 {name=p8 lab=dac_b[3]}
C {ipin.sym} -420 3920 0 0 {name=p9 lab=dac_b[4]}
C {ipin.sym} -420 4480 0 0 {name=p10 lab=dac_b[5]}
C {ipin.sym} -420 5040 0 0 {name=p11 lab=dac_b[6]}
C {ipin.sym} -420 5600 0 0 {name=p12 lab=dac_b[7]}
C {ipin.sym} -420 6160 0 0 {name=p13 lab=dac_b[8]}
C {ipin.sym} -420 6720 0 0 {name=p14 lab=dac_b[9]}
C {opin.sym} -420 200 0 0 {name=p15 lab=phi_dac}
C {opin.sym} -420 1780 0 0 {name=p16 lab=bit_dac[0]}
C {opin.sym} -420 2340 0 0 {name=p17 lab=bit_dac[1]}
C {opin.sym} -420 2900 0 0 {name=p18 lab=bit_dac[2]}
C {opin.sym} -420 3460 0 0 {name=p19 lab=bit_dac[3]}
C {opin.sym} -420 4020 0 0 {name=p20 lab=bit_dac[4]}
C {opin.sym} -420 4580 0 0 {name=p21 lab=bit_dac[5]}
C {opin.sym} -420 5140 0 0 {name=p22 lab=bit_dac[6]}
C {opin.sym} -420 5700 0 0 {name=p23 lab=bit_dac[7]}
C {opin.sym} -420 6260 0 0 {name=p24 lab=bit_dac[8]}
C {opin.sym} -420 6820 0 0 {name=p25 lab=bit_dac[9]}
