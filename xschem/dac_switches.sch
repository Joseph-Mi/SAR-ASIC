v {xschem version=3.4.8RC file_version=1.3}
G {}
K {}
V {}
S {}
F {}
E {}
T {dac_switches -- each branch's bottom plate held at the reference or at ground,
by a driver as deep as that branch's own load (DD-18).} -420 -300 0 0 0.4 0.4 {}
T {A logic sheet: every gate is a stack, and the lines between gates are carried by
name. The switches are the last cell of each row -- `m` copies of one unit device,
not one wide device, so every branch settles with the same time constant. 
What the bus sees of the 512-to-1 spread is one load: 4.00 um on every bit.
The arrangement is sim/dac_switches.py; the circuit is sim/analog.py, netlisted back
and compared element by element by sim/tests/test_dac_switches.py.} -420 -240 0 0 0.25 0.25 {}
T {the conversion line, inverted once for the whole array: 51.50 um of gate behind it} -420 -300 0 0 0.25 0.25 {}
C {lab_pin.sym} 20 0 0 0 {name=l0 lab=bcnvn_s0}
C {sky130_fd_pr/pfet_01v8.sym} 0 -100 0 0 {name=bcnvn0p W=1 L=0.15 nf=1 mult=1 m=1}
N 20 -70 20 0 {}
C {lab_pin.sym} -20 -100 0 0 {name=l1 lab=phi_conv}
C {lab_pin.sym} 20 -130 0 0 {name=l2 lab=vdd}
C {lab_pin.sym} 20 -100 0 0 {name=l3 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 100 0 0 {name=bcnvn0n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 70 20 0 {}
C {lab_pin.sym} -20 100 0 0 {name=l4 lab=phi_conv}
C {lab_pin.sym} 20 130 0 0 {name=l5 lab=vss}
C {lab_pin.sym} 20 100 0 0 {name=l6 lab=vss}
C {lab_pin.sym} 120 0 0 0 {name=l7 lab=bcnvn_s1}
C {sky130_fd_pr/pfet_01v8.sym} 100 -100 0 0 {name=bcnvn1p W=4 L=0.15 nf=1 mult=1 m=1}
N 120 -70 120 0 {}
C {lab_pin.sym} 80 -100 0 0 {name=l8 lab=bcnvn_s0}
C {lab_pin.sym} 120 -130 0 0 {name=l9 lab=vdd}
C {lab_pin.sym} 120 -100 0 0 {name=l10 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 100 100 0 0 {name=bcnvn1n W=2 L=0.15 nf=1 mult=1 m=1}
N 120 70 120 0 {}
C {lab_pin.sym} 80 100 0 0 {name=l11 lab=bcnvn_s0}
C {lab_pin.sym} 120 130 0 0 {name=l12 lab=vss}
C {lab_pin.sym} 120 100 0 0 {name=l13 lab=vss}
C {lab_pin.sym} 220 0 0 0 {name=l14 lab=cnv_n}
C {sky130_fd_pr/pfet_01v8.sym} 200 -100 0 0 {name=bcnvn2p W=4 L=0.15 nf=1 mult=4 m=4}
N 220 -70 220 0 {}
C {lab_pin.sym} 180 -100 0 0 {name=l15 lab=bcnvn_s1}
C {lab_pin.sym} 220 -130 0 0 {name=l16 lab=vdd}
C {lab_pin.sym} 220 -100 0 0 {name=l17 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 200 100 0 0 {name=bcnvn2n W=4 L=0.15 nf=1 mult=2 m=2}
N 220 70 220 0 {}
C {lab_pin.sym} 180 100 0 0 {name=l18 lab=bcnvn_s1}
C {lab_pin.sym} 220 130 0 0 {name=l19 lab=vss}
C {lab_pin.sym} 220 100 0 0 {name=l20 lab=vss}
T {bit 0, 1 unit: 0.5 um to ground behind 0 taper stages, 1 um to the reference behind 1} -420 180 0 0 0.25 0.25 {}
N 20 480 120 480 {}
C {lab_pin.sym} 20 480 0 0 {name=l21 lab=gate_n0}
C {sky130_fd_pr/pfet_01v8.sym} 0 280 0 0 {name=gn0p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 20 310 0 0 {name=l22 lab=gn0_m0}
C {lab_pin.sym} -20 280 0 0 {name=l23 lab=cnv_n}
C {lab_pin.sym} 20 250 0 0 {name=l24 lab=vdd}
C {lab_pin.sym} 20 280 0 0 {name=l25 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 0 380 0 0 {name=gn0p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 20 410 20 480 {}
C {lab_pin.sym} -20 380 0 0 {name=l26 lab=dac_b[0]}
C {lab_pin.sym} 20 350 0 0 {name=l27 lab=gn0_m0}
C {lab_pin.sym} 20 380 0 0 {name=l28 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 580 0 0 {name=gn0n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 550 20 480 {}
C {lab_pin.sym} -20 580 0 0 {name=l29 lab=cnv_n}
C {lab_pin.sym} 20 610 0 0 {name=l30 lab=vss}
C {lab_pin.sym} 20 580 0 0 {name=l31 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 100 580 0 0 {name=gn0n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 550 120 480 {}
C {lab_pin.sym} 80 580 0 0 {name=l32 lab=dac_b[0]}
C {lab_pin.sym} 120 610 0 0 {name=l33 lab=vss}
C {lab_pin.sym} 120 580 0 0 {name=l34 lab=vss}
C {lab_pin.sym} 220 480 0 0 {name=l35 lab=b0}
C {sky130_fd_pr/nfet_01v8.sym} 200 580 0 0 {name=dn0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 550 220 480 {}
C {lab_pin.sym} 180 580 0 0 {name=l36 lab=gate_n0}
C {lab_pin.sym} 220 610 0 0 {name=l37 lab=vss}
C {lab_pin.sym} 220 580 0 0 {name=l38 lab=vss}
C {lab_pin.sym} 320 480 0 0 {name=l39 lab=bit_n0}
C {sky130_fd_pr/pfet_01v8.sym} 300 380 0 0 {name=bn0p W=1 L=0.15 nf=1 mult=1 m=1}
N 320 410 320 480 {}
C {lab_pin.sym} 280 380 0 0 {name=l40 lab=dac_b[0]}
C {lab_pin.sym} 320 350 0 0 {name=l41 lab=vdd}
C {lab_pin.sym} 320 380 0 0 {name=l42 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 580 0 0 {name=bn0n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 550 320 480 {}
C {lab_pin.sym} 280 580 0 0 {name=l43 lab=dac_b[0]}
C {lab_pin.sym} 320 610 0 0 {name=l44 lab=vss}
C {lab_pin.sym} 320 580 0 0 {name=l45 lab=vss}
N 420 480 520 480 {}
C {lab_pin.sym} 420 480 0 0 {name=l46 lab=gp_pre0}
C {sky130_fd_pr/pfet_01v8.sym} 400 280 0 0 {name=gp0p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 420 310 0 0 {name=l47 lab=gp0_m0}
C {lab_pin.sym} 380 280 0 0 {name=l48 lab=cnv_n}
C {lab_pin.sym} 420 250 0 0 {name=l49 lab=vdd}
C {lab_pin.sym} 420 280 0 0 {name=l50 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 400 380 0 0 {name=gp0p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 420 410 420 480 {}
C {lab_pin.sym} 380 380 0 0 {name=l51 lab=bit_n0}
C {lab_pin.sym} 420 350 0 0 {name=l52 lab=gp0_m0}
C {lab_pin.sym} 420 380 0 0 {name=l53 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 400 580 0 0 {name=gp0n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 420 550 420 480 {}
C {lab_pin.sym} 380 580 0 0 {name=l54 lab=cnv_n}
C {lab_pin.sym} 420 610 0 0 {name=l55 lab=vss}
C {lab_pin.sym} 420 580 0 0 {name=l56 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 500 580 0 0 {name=gp0n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 550 520 480 {}
C {lab_pin.sym} 480 580 0 0 {name=l57 lab=bit_n0}
C {lab_pin.sym} 520 610 0 0 {name=l58 lab=vss}
C {lab_pin.sym} 520 580 0 0 {name=l59 lab=vss}
C {lab_pin.sym} 620 480 0 0 {name=l60 lab=gate_p0}
C {sky130_fd_pr/pfet_01v8.sym} 600 380 0 0 {name=tp00p W=1 L=0.15 nf=1 mult=1 m=1}
N 620 410 620 480 {}
C {lab_pin.sym} 580 380 0 0 {name=l61 lab=gp_pre0}
C {lab_pin.sym} 620 350 0 0 {name=l62 lab=vdd}
C {lab_pin.sym} 620 380 0 0 {name=l63 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 600 580 0 0 {name=tp00n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 620 550 620 480 {}
C {lab_pin.sym} 580 580 0 0 {name=l64 lab=gp_pre0}
C {lab_pin.sym} 620 610 0 0 {name=l65 lab=vss}
C {lab_pin.sym} 620 580 0 0 {name=l66 lab=vss}
C {lab_pin.sym} 720 480 0 0 {name=l67 lab=b0}
C {sky130_fd_pr/pfet_01v8.sym} 700 380 0 0 {name=dp0 W=1 L=0.15 nf=1 mult=1 m=1}
N 720 410 720 480 {}
C {lab_pin.sym} 680 380 0 0 {name=l68 lab=gate_p0}
C {lab_pin.sym} 720 350 0 0 {name=l69 lab=vref}
C {lab_pin.sym} 720 380 0 0 {name=l70 lab=vdd}
T {bit 1, 2 units: 1 um to ground behind 0 taper stages, 2 um to the reference behind 1} -420 660 0 0 0.25 0.25 {}
N 20 960 120 960 {}
C {lab_pin.sym} 20 960 0 0 {name=l71 lab=gate_n1}
C {sky130_fd_pr/pfet_01v8.sym} 0 760 0 0 {name=gn1p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 20 790 0 0 {name=l72 lab=gn1_m0}
C {lab_pin.sym} -20 760 0 0 {name=l73 lab=cnv_n}
C {lab_pin.sym} 20 730 0 0 {name=l74 lab=vdd}
C {lab_pin.sym} 20 760 0 0 {name=l75 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 0 860 0 0 {name=gn1p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 20 890 20 960 {}
C {lab_pin.sym} -20 860 0 0 {name=l76 lab=dac_b[1]}
C {lab_pin.sym} 20 830 0 0 {name=l77 lab=gn1_m0}
C {lab_pin.sym} 20 860 0 0 {name=l78 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 1060 0 0 {name=gn1n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 1030 20 960 {}
C {lab_pin.sym} -20 1060 0 0 {name=l79 lab=cnv_n}
C {lab_pin.sym} 20 1090 0 0 {name=l80 lab=vss}
C {lab_pin.sym} 20 1060 0 0 {name=l81 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 100 1060 0 0 {name=gn1n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 1030 120 960 {}
C {lab_pin.sym} 80 1060 0 0 {name=l82 lab=dac_b[1]}
C {lab_pin.sym} 120 1090 0 0 {name=l83 lab=vss}
C {lab_pin.sym} 120 1060 0 0 {name=l84 lab=vss}
C {lab_pin.sym} 220 960 0 0 {name=l85 lab=b1}
C {sky130_fd_pr/nfet_01v8.sym} 200 1060 0 0 {name=dn1 W=0.5 L=0.15 nf=1 mult=2 m=2}
N 220 1030 220 960 {}
C {lab_pin.sym} 180 1060 0 0 {name=l86 lab=gate_n1}
C {lab_pin.sym} 220 1090 0 0 {name=l87 lab=vss}
C {lab_pin.sym} 220 1060 0 0 {name=l88 lab=vss}
C {lab_pin.sym} 320 960 0 0 {name=l89 lab=bit_n1}
C {sky130_fd_pr/pfet_01v8.sym} 300 860 0 0 {name=bn1p W=1 L=0.15 nf=1 mult=1 m=1}
N 320 890 320 960 {}
C {lab_pin.sym} 280 860 0 0 {name=l90 lab=dac_b[1]}
C {lab_pin.sym} 320 830 0 0 {name=l91 lab=vdd}
C {lab_pin.sym} 320 860 0 0 {name=l92 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 1060 0 0 {name=bn1n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 1030 320 960 {}
C {lab_pin.sym} 280 1060 0 0 {name=l93 lab=dac_b[1]}
C {lab_pin.sym} 320 1090 0 0 {name=l94 lab=vss}
C {lab_pin.sym} 320 1060 0 0 {name=l95 lab=vss}
N 420 960 520 960 {}
C {lab_pin.sym} 420 960 0 0 {name=l96 lab=gp_pre1}
C {sky130_fd_pr/pfet_01v8.sym} 400 760 0 0 {name=gp1p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 420 790 0 0 {name=l97 lab=gp1_m0}
C {lab_pin.sym} 380 760 0 0 {name=l98 lab=cnv_n}
C {lab_pin.sym} 420 730 0 0 {name=l99 lab=vdd}
C {lab_pin.sym} 420 760 0 0 {name=l100 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 400 860 0 0 {name=gp1p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 420 890 420 960 {}
C {lab_pin.sym} 380 860 0 0 {name=l101 lab=bit_n1}
C {lab_pin.sym} 420 830 0 0 {name=l102 lab=gp1_m0}
C {lab_pin.sym} 420 860 0 0 {name=l103 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 400 1060 0 0 {name=gp1n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 420 1030 420 960 {}
C {lab_pin.sym} 380 1060 0 0 {name=l104 lab=cnv_n}
C {lab_pin.sym} 420 1090 0 0 {name=l105 lab=vss}
C {lab_pin.sym} 420 1060 0 0 {name=l106 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 500 1060 0 0 {name=gp1n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 1030 520 960 {}
C {lab_pin.sym} 480 1060 0 0 {name=l107 lab=bit_n1}
C {lab_pin.sym} 520 1090 0 0 {name=l108 lab=vss}
C {lab_pin.sym} 520 1060 0 0 {name=l109 lab=vss}
C {lab_pin.sym} 620 960 0 0 {name=l110 lab=gate_p1}
C {sky130_fd_pr/pfet_01v8.sym} 600 860 0 0 {name=tp10p W=1 L=0.15 nf=1 mult=1 m=1}
N 620 890 620 960 {}
C {lab_pin.sym} 580 860 0 0 {name=l111 lab=gp_pre1}
C {lab_pin.sym} 620 830 0 0 {name=l112 lab=vdd}
C {lab_pin.sym} 620 860 0 0 {name=l113 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 600 1060 0 0 {name=tp10n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 620 1030 620 960 {}
C {lab_pin.sym} 580 1060 0 0 {name=l114 lab=gp_pre1}
C {lab_pin.sym} 620 1090 0 0 {name=l115 lab=vss}
C {lab_pin.sym} 620 1060 0 0 {name=l116 lab=vss}
C {lab_pin.sym} 720 960 0 0 {name=l117 lab=b1}
C {sky130_fd_pr/pfet_01v8.sym} 700 860 0 0 {name=dp1 W=1 L=0.15 nf=1 mult=2 m=2}
N 720 890 720 960 {}
C {lab_pin.sym} 680 860 0 0 {name=l118 lab=gate_p1}
C {lab_pin.sym} 720 830 0 0 {name=l119 lab=vref}
C {lab_pin.sym} 720 860 0 0 {name=l120 lab=vdd}
T {bit 2, 4 units: 2 um to ground behind 0 taper stages, 4 um to the reference behind 1} -420 1140 0 0 0.25 0.25 {}
N 20 1440 120 1440 {}
C {lab_pin.sym} 20 1440 0 0 {name=l121 lab=gate_n2}
C {sky130_fd_pr/pfet_01v8.sym} 0 1240 0 0 {name=gn2p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 20 1270 0 0 {name=l122 lab=gn2_m0}
C {lab_pin.sym} -20 1240 0 0 {name=l123 lab=cnv_n}
C {lab_pin.sym} 20 1210 0 0 {name=l124 lab=vdd}
C {lab_pin.sym} 20 1240 0 0 {name=l125 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 0 1340 0 0 {name=gn2p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 20 1370 20 1440 {}
C {lab_pin.sym} -20 1340 0 0 {name=l126 lab=dac_b[2]}
C {lab_pin.sym} 20 1310 0 0 {name=l127 lab=gn2_m0}
C {lab_pin.sym} 20 1340 0 0 {name=l128 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 1540 0 0 {name=gn2n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 1510 20 1440 {}
C {lab_pin.sym} -20 1540 0 0 {name=l129 lab=cnv_n}
C {lab_pin.sym} 20 1570 0 0 {name=l130 lab=vss}
C {lab_pin.sym} 20 1540 0 0 {name=l131 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 100 1540 0 0 {name=gn2n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 1510 120 1440 {}
C {lab_pin.sym} 80 1540 0 0 {name=l132 lab=dac_b[2]}
C {lab_pin.sym} 120 1570 0 0 {name=l133 lab=vss}
C {lab_pin.sym} 120 1540 0 0 {name=l134 lab=vss}
C {lab_pin.sym} 220 1440 0 0 {name=l135 lab=b2}
C {sky130_fd_pr/nfet_01v8.sym} 200 1540 0 0 {name=dn2 W=0.5 L=0.15 nf=1 mult=4 m=4}
N 220 1510 220 1440 {}
C {lab_pin.sym} 180 1540 0 0 {name=l136 lab=gate_n2}
C {lab_pin.sym} 220 1570 0 0 {name=l137 lab=vss}
C {lab_pin.sym} 220 1540 0 0 {name=l138 lab=vss}
C {lab_pin.sym} 320 1440 0 0 {name=l139 lab=bit_n2}
C {sky130_fd_pr/pfet_01v8.sym} 300 1340 0 0 {name=bn2p W=1 L=0.15 nf=1 mult=1 m=1}
N 320 1370 320 1440 {}
C {lab_pin.sym} 280 1340 0 0 {name=l140 lab=dac_b[2]}
C {lab_pin.sym} 320 1310 0 0 {name=l141 lab=vdd}
C {lab_pin.sym} 320 1340 0 0 {name=l142 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 1540 0 0 {name=bn2n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 1510 320 1440 {}
C {lab_pin.sym} 280 1540 0 0 {name=l143 lab=dac_b[2]}
C {lab_pin.sym} 320 1570 0 0 {name=l144 lab=vss}
C {lab_pin.sym} 320 1540 0 0 {name=l145 lab=vss}
N 420 1440 520 1440 {}
C {lab_pin.sym} 420 1440 0 0 {name=l146 lab=gp_pre2}
C {sky130_fd_pr/pfet_01v8.sym} 400 1240 0 0 {name=gp2p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 420 1270 0 0 {name=l147 lab=gp2_m0}
C {lab_pin.sym} 380 1240 0 0 {name=l148 lab=cnv_n}
C {lab_pin.sym} 420 1210 0 0 {name=l149 lab=vdd}
C {lab_pin.sym} 420 1240 0 0 {name=l150 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 400 1340 0 0 {name=gp2p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 420 1370 420 1440 {}
C {lab_pin.sym} 380 1340 0 0 {name=l151 lab=bit_n2}
C {lab_pin.sym} 420 1310 0 0 {name=l152 lab=gp2_m0}
C {lab_pin.sym} 420 1340 0 0 {name=l153 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 400 1540 0 0 {name=gp2n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 420 1510 420 1440 {}
C {lab_pin.sym} 380 1540 0 0 {name=l154 lab=cnv_n}
C {lab_pin.sym} 420 1570 0 0 {name=l155 lab=vss}
C {lab_pin.sym} 420 1540 0 0 {name=l156 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 500 1540 0 0 {name=gp2n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 1510 520 1440 {}
C {lab_pin.sym} 480 1540 0 0 {name=l157 lab=bit_n2}
C {lab_pin.sym} 520 1570 0 0 {name=l158 lab=vss}
C {lab_pin.sym} 520 1540 0 0 {name=l159 lab=vss}
C {lab_pin.sym} 620 1440 0 0 {name=l160 lab=gate_p2}
C {sky130_fd_pr/pfet_01v8.sym} 600 1340 0 0 {name=tp20p W=1 L=0.15 nf=1 mult=1 m=1}
N 620 1370 620 1440 {}
C {lab_pin.sym} 580 1340 0 0 {name=l161 lab=gp_pre2}
C {lab_pin.sym} 620 1310 0 0 {name=l162 lab=vdd}
C {lab_pin.sym} 620 1340 0 0 {name=l163 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 600 1540 0 0 {name=tp20n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 620 1510 620 1440 {}
C {lab_pin.sym} 580 1540 0 0 {name=l164 lab=gp_pre2}
C {lab_pin.sym} 620 1570 0 0 {name=l165 lab=vss}
C {lab_pin.sym} 620 1540 0 0 {name=l166 lab=vss}
C {lab_pin.sym} 720 1440 0 0 {name=l167 lab=b2}
C {sky130_fd_pr/pfet_01v8.sym} 700 1340 0 0 {name=dp2 W=1 L=0.15 nf=1 mult=4 m=4}
N 720 1370 720 1440 {}
C {lab_pin.sym} 680 1340 0 0 {name=l168 lab=gate_p2}
C {lab_pin.sym} 720 1310 0 0 {name=l169 lab=vref}
C {lab_pin.sym} 720 1340 0 0 {name=l170 lab=vdd}
T {bit 3, 8 units: 4 um to ground behind 0 taper stages, 8 um to the reference behind 1} -420 1620 0 0 0.25 0.25 {}
N 20 1920 120 1920 {}
C {lab_pin.sym} 20 1920 0 0 {name=l171 lab=gate_n3}
C {sky130_fd_pr/pfet_01v8.sym} 0 1720 0 0 {name=gn3p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 20 1750 0 0 {name=l172 lab=gn3_m0}
C {lab_pin.sym} -20 1720 0 0 {name=l173 lab=cnv_n}
C {lab_pin.sym} 20 1690 0 0 {name=l174 lab=vdd}
C {lab_pin.sym} 20 1720 0 0 {name=l175 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 0 1820 0 0 {name=gn3p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 20 1850 20 1920 {}
C {lab_pin.sym} -20 1820 0 0 {name=l176 lab=dac_b[3]}
C {lab_pin.sym} 20 1790 0 0 {name=l177 lab=gn3_m0}
C {lab_pin.sym} 20 1820 0 0 {name=l178 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 2020 0 0 {name=gn3n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 1990 20 1920 {}
C {lab_pin.sym} -20 2020 0 0 {name=l179 lab=cnv_n}
C {lab_pin.sym} 20 2050 0 0 {name=l180 lab=vss}
C {lab_pin.sym} 20 2020 0 0 {name=l181 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 100 2020 0 0 {name=gn3n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 1990 120 1920 {}
C {lab_pin.sym} 80 2020 0 0 {name=l182 lab=dac_b[3]}
C {lab_pin.sym} 120 2050 0 0 {name=l183 lab=vss}
C {lab_pin.sym} 120 2020 0 0 {name=l184 lab=vss}
C {lab_pin.sym} 220 1920 0 0 {name=l185 lab=b3}
C {sky130_fd_pr/nfet_01v8.sym} 200 2020 0 0 {name=dn3 W=0.5 L=0.15 nf=1 mult=8 m=8}
N 220 1990 220 1920 {}
C {lab_pin.sym} 180 2020 0 0 {name=l186 lab=gate_n3}
C {lab_pin.sym} 220 2050 0 0 {name=l187 lab=vss}
C {lab_pin.sym} 220 2020 0 0 {name=l188 lab=vss}
C {lab_pin.sym} 320 1920 0 0 {name=l189 lab=bit_n3}
C {sky130_fd_pr/pfet_01v8.sym} 300 1820 0 0 {name=bn3p W=1 L=0.15 nf=1 mult=1 m=1}
N 320 1850 320 1920 {}
C {lab_pin.sym} 280 1820 0 0 {name=l190 lab=dac_b[3]}
C {lab_pin.sym} 320 1790 0 0 {name=l191 lab=vdd}
C {lab_pin.sym} 320 1820 0 0 {name=l192 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 2020 0 0 {name=bn3n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 320 1990 320 1920 {}
C {lab_pin.sym} 280 2020 0 0 {name=l193 lab=dac_b[3]}
C {lab_pin.sym} 320 2050 0 0 {name=l194 lab=vss}
C {lab_pin.sym} 320 2020 0 0 {name=l195 lab=vss}
N 420 1920 520 1920 {}
C {lab_pin.sym} 420 1920 0 0 {name=l196 lab=gp_pre3}
C {sky130_fd_pr/pfet_01v8.sym} 400 1720 0 0 {name=gp3p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 420 1750 0 0 {name=l197 lab=gp3_m0}
C {lab_pin.sym} 380 1720 0 0 {name=l198 lab=cnv_n}
C {lab_pin.sym} 420 1690 0 0 {name=l199 lab=vdd}
C {lab_pin.sym} 420 1720 0 0 {name=l200 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 400 1820 0 0 {name=gp3p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 420 1850 420 1920 {}
C {lab_pin.sym} 380 1820 0 0 {name=l201 lab=bit_n3}
C {lab_pin.sym} 420 1790 0 0 {name=l202 lab=gp3_m0}
C {lab_pin.sym} 420 1820 0 0 {name=l203 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 400 2020 0 0 {name=gp3n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 420 1990 420 1920 {}
C {lab_pin.sym} 380 2020 0 0 {name=l204 lab=cnv_n}
C {lab_pin.sym} 420 2050 0 0 {name=l205 lab=vss}
C {lab_pin.sym} 420 2020 0 0 {name=l206 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 500 2020 0 0 {name=gp3n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 1990 520 1920 {}
C {lab_pin.sym} 480 2020 0 0 {name=l207 lab=bit_n3}
C {lab_pin.sym} 520 2050 0 0 {name=l208 lab=vss}
C {lab_pin.sym} 520 2020 0 0 {name=l209 lab=vss}
C {lab_pin.sym} 620 1920 0 0 {name=l210 lab=gate_p3}
C {sky130_fd_pr/pfet_01v8.sym} 600 1820 0 0 {name=tp30p W=4 L=0.15 nf=1 mult=1 m=1}
N 620 1850 620 1920 {}
C {lab_pin.sym} 580 1820 0 0 {name=l211 lab=gp_pre3}
C {lab_pin.sym} 620 1790 0 0 {name=l212 lab=vdd}
C {lab_pin.sym} 620 1820 0 0 {name=l213 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 600 2020 0 0 {name=tp30n W=2 L=0.15 nf=1 mult=1 m=1}
N 620 1990 620 1920 {}
C {lab_pin.sym} 580 2020 0 0 {name=l214 lab=gp_pre3}
C {lab_pin.sym} 620 2050 0 0 {name=l215 lab=vss}
C {lab_pin.sym} 620 2020 0 0 {name=l216 lab=vss}
C {lab_pin.sym} 720 1920 0 0 {name=l217 lab=b3}
C {sky130_fd_pr/pfet_01v8.sym} 700 1820 0 0 {name=dp3 W=1 L=0.15 nf=1 mult=8 m=8}
N 720 1850 720 1920 {}
C {lab_pin.sym} 680 1820 0 0 {name=l218 lab=gate_p3}
C {lab_pin.sym} 720 1790 0 0 {name=l219 lab=vref}
C {lab_pin.sym} 720 1820 0 0 {name=l220 lab=vdd}
T {bit 4, 16 units: 8 um to ground behind 2 taper stages, 16 um to the reference behind 1} -420 2100 0 0 0.25 0.25 {}
N 20 2400 120 2400 {}
C {lab_pin.sym} 20 2400 0 0 {name=l221 lab=gn_pre4}
C {sky130_fd_pr/pfet_01v8.sym} 0 2200 0 0 {name=gn4p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 20 2230 0 0 {name=l222 lab=gn4_m0}
C {lab_pin.sym} -20 2200 0 0 {name=l223 lab=cnv_n}
C {lab_pin.sym} 20 2170 0 0 {name=l224 lab=vdd}
C {lab_pin.sym} 20 2200 0 0 {name=l225 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 0 2300 0 0 {name=gn4p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 20 2330 20 2400 {}
C {lab_pin.sym} -20 2300 0 0 {name=l226 lab=dac_b[4]}
C {lab_pin.sym} 20 2270 0 0 {name=l227 lab=gn4_m0}
C {lab_pin.sym} 20 2300 0 0 {name=l228 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 2500 0 0 {name=gn4n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 2470 20 2400 {}
C {lab_pin.sym} -20 2500 0 0 {name=l229 lab=cnv_n}
C {lab_pin.sym} 20 2530 0 0 {name=l230 lab=vss}
C {lab_pin.sym} 20 2500 0 0 {name=l231 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 100 2500 0 0 {name=gn4n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 2470 120 2400 {}
C {lab_pin.sym} 80 2500 0 0 {name=l232 lab=dac_b[4]}
C {lab_pin.sym} 120 2530 0 0 {name=l233 lab=vss}
C {lab_pin.sym} 120 2500 0 0 {name=l234 lab=vss}
C {lab_pin.sym} 220 2400 0 0 {name=l235 lab=tn4_s0}
C {sky130_fd_pr/pfet_01v8.sym} 200 2300 0 0 {name=tn40p W=1 L=0.15 nf=1 mult=1 m=1}
N 220 2330 220 2400 {}
C {lab_pin.sym} 180 2300 0 0 {name=l236 lab=gn_pre4}
C {lab_pin.sym} 220 2270 0 0 {name=l237 lab=vdd}
C {lab_pin.sym} 220 2300 0 0 {name=l238 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 200 2500 0 0 {name=tn40n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 2470 220 2400 {}
C {lab_pin.sym} 180 2500 0 0 {name=l239 lab=gn_pre4}
C {lab_pin.sym} 220 2530 0 0 {name=l240 lab=vss}
C {lab_pin.sym} 220 2500 0 0 {name=l241 lab=vss}
C {lab_pin.sym} 320 2400 0 0 {name=l242 lab=gate_n4}
C {sky130_fd_pr/pfet_01v8.sym} 300 2300 0 0 {name=tn41p W=4 L=0.15 nf=1 mult=1 m=1}
N 320 2330 320 2400 {}
C {lab_pin.sym} 280 2300 0 0 {name=l243 lab=tn4_s0}
C {lab_pin.sym} 320 2270 0 0 {name=l244 lab=vdd}
C {lab_pin.sym} 320 2300 0 0 {name=l245 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 2500 0 0 {name=tn41n W=2 L=0.15 nf=1 mult=1 m=1}
N 320 2470 320 2400 {}
C {lab_pin.sym} 280 2500 0 0 {name=l246 lab=tn4_s0}
C {lab_pin.sym} 320 2530 0 0 {name=l247 lab=vss}
C {lab_pin.sym} 320 2500 0 0 {name=l248 lab=vss}
C {lab_pin.sym} 420 2400 0 0 {name=l249 lab=b4}
C {sky130_fd_pr/nfet_01v8.sym} 400 2500 0 0 {name=dn4 W=0.5 L=0.15 nf=1 mult=16 m=16}
N 420 2470 420 2400 {}
C {lab_pin.sym} 380 2500 0 0 {name=l250 lab=gate_n4}
C {lab_pin.sym} 420 2530 0 0 {name=l251 lab=vss}
C {lab_pin.sym} 420 2500 0 0 {name=l252 lab=vss}
C {lab_pin.sym} 520 2400 0 0 {name=l253 lab=bit_n4}
C {sky130_fd_pr/pfet_01v8.sym} 500 2300 0 0 {name=bn4p W=1 L=0.15 nf=1 mult=1 m=1}
N 520 2330 520 2400 {}
C {lab_pin.sym} 480 2300 0 0 {name=l254 lab=dac_b[4]}
C {lab_pin.sym} 520 2270 0 0 {name=l255 lab=vdd}
C {lab_pin.sym} 520 2300 0 0 {name=l256 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 2500 0 0 {name=bn4n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 2470 520 2400 {}
C {lab_pin.sym} 480 2500 0 0 {name=l257 lab=dac_b[4]}
C {lab_pin.sym} 520 2530 0 0 {name=l258 lab=vss}
C {lab_pin.sym} 520 2500 0 0 {name=l259 lab=vss}
N 620 2400 720 2400 {}
C {lab_pin.sym} 620 2400 0 0 {name=l260 lab=gp_pre4}
C {sky130_fd_pr/pfet_01v8.sym} 600 2200 0 0 {name=gp4p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 620 2230 0 0 {name=l261 lab=gp4_m0}
C {lab_pin.sym} 580 2200 0 0 {name=l262 lab=cnv_n}
C {lab_pin.sym} 620 2170 0 0 {name=l263 lab=vdd}
C {lab_pin.sym} 620 2200 0 0 {name=l264 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 600 2300 0 0 {name=gp4p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 620 2330 620 2400 {}
C {lab_pin.sym} 580 2300 0 0 {name=l265 lab=bit_n4}
C {lab_pin.sym} 620 2270 0 0 {name=l266 lab=gp4_m0}
C {lab_pin.sym} 620 2300 0 0 {name=l267 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 600 2500 0 0 {name=gp4n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 620 2470 620 2400 {}
C {lab_pin.sym} 580 2500 0 0 {name=l268 lab=cnv_n}
C {lab_pin.sym} 620 2530 0 0 {name=l269 lab=vss}
C {lab_pin.sym} 620 2500 0 0 {name=l270 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 700 2500 0 0 {name=gp4n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 720 2470 720 2400 {}
C {lab_pin.sym} 680 2500 0 0 {name=l271 lab=bit_n4}
C {lab_pin.sym} 720 2530 0 0 {name=l272 lab=vss}
C {lab_pin.sym} 720 2500 0 0 {name=l273 lab=vss}
C {lab_pin.sym} 820 2400 0 0 {name=l274 lab=gate_p4}
C {sky130_fd_pr/pfet_01v8.sym} 800 2300 0 0 {name=tp40p W=4 L=0.15 nf=1 mult=1 m=1}
N 820 2330 820 2400 {}
C {lab_pin.sym} 780 2300 0 0 {name=l275 lab=gp_pre4}
C {lab_pin.sym} 820 2270 0 0 {name=l276 lab=vdd}
C {lab_pin.sym} 820 2300 0 0 {name=l277 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 800 2500 0 0 {name=tp40n W=2 L=0.15 nf=1 mult=1 m=1}
N 820 2470 820 2400 {}
C {lab_pin.sym} 780 2500 0 0 {name=l278 lab=gp_pre4}
C {lab_pin.sym} 820 2530 0 0 {name=l279 lab=vss}
C {lab_pin.sym} 820 2500 0 0 {name=l280 lab=vss}
C {lab_pin.sym} 920 2400 0 0 {name=l281 lab=b4}
C {sky130_fd_pr/pfet_01v8.sym} 900 2300 0 0 {name=dp4 W=1 L=0.15 nf=1 mult=16 m=16}
N 920 2330 920 2400 {}
C {lab_pin.sym} 880 2300 0 0 {name=l282 lab=gate_p4}
C {lab_pin.sym} 920 2270 0 0 {name=l283 lab=vref}
C {lab_pin.sym} 920 2300 0 0 {name=l284 lab=vdd}
T {bit 5, 32 units: 16 um to ground behind 2 taper stages, 32 um to the reference behind 3} -420 2580 0 0 0.25 0.25 {}
N 20 2880 120 2880 {}
C {lab_pin.sym} 20 2880 0 0 {name=l285 lab=gn_pre5}
C {sky130_fd_pr/pfet_01v8.sym} 0 2680 0 0 {name=gn5p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 20 2710 0 0 {name=l286 lab=gn5_m0}
C {lab_pin.sym} -20 2680 0 0 {name=l287 lab=cnv_n}
C {lab_pin.sym} 20 2650 0 0 {name=l288 lab=vdd}
C {lab_pin.sym} 20 2680 0 0 {name=l289 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 0 2780 0 0 {name=gn5p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 20 2810 20 2880 {}
C {lab_pin.sym} -20 2780 0 0 {name=l290 lab=dac_b[5]}
C {lab_pin.sym} 20 2750 0 0 {name=l291 lab=gn5_m0}
C {lab_pin.sym} 20 2780 0 0 {name=l292 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 2980 0 0 {name=gn5n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 2950 20 2880 {}
C {lab_pin.sym} -20 2980 0 0 {name=l293 lab=cnv_n}
C {lab_pin.sym} 20 3010 0 0 {name=l294 lab=vss}
C {lab_pin.sym} 20 2980 0 0 {name=l295 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 100 2980 0 0 {name=gn5n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 2950 120 2880 {}
C {lab_pin.sym} 80 2980 0 0 {name=l296 lab=dac_b[5]}
C {lab_pin.sym} 120 3010 0 0 {name=l297 lab=vss}
C {lab_pin.sym} 120 2980 0 0 {name=l298 lab=vss}
C {lab_pin.sym} 220 2880 0 0 {name=l299 lab=tn5_s0}
C {sky130_fd_pr/pfet_01v8.sym} 200 2780 0 0 {name=tn50p W=1 L=0.15 nf=1 mult=1 m=1}
N 220 2810 220 2880 {}
C {lab_pin.sym} 180 2780 0 0 {name=l300 lab=gn_pre5}
C {lab_pin.sym} 220 2750 0 0 {name=l301 lab=vdd}
C {lab_pin.sym} 220 2780 0 0 {name=l302 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 200 2980 0 0 {name=tn50n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 2950 220 2880 {}
C {lab_pin.sym} 180 2980 0 0 {name=l303 lab=gn_pre5}
C {lab_pin.sym} 220 3010 0 0 {name=l304 lab=vss}
C {lab_pin.sym} 220 2980 0 0 {name=l305 lab=vss}
C {lab_pin.sym} 320 2880 0 0 {name=l306 lab=gate_n5}
C {sky130_fd_pr/pfet_01v8.sym} 300 2780 0 0 {name=tn51p W=4 L=0.15 nf=1 mult=1 m=1}
N 320 2810 320 2880 {}
C {lab_pin.sym} 280 2780 0 0 {name=l307 lab=tn5_s0}
C {lab_pin.sym} 320 2750 0 0 {name=l308 lab=vdd}
C {lab_pin.sym} 320 2780 0 0 {name=l309 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 2980 0 0 {name=tn51n W=2 L=0.15 nf=1 mult=1 m=1}
N 320 2950 320 2880 {}
C {lab_pin.sym} 280 2980 0 0 {name=l310 lab=tn5_s0}
C {lab_pin.sym} 320 3010 0 0 {name=l311 lab=vss}
C {lab_pin.sym} 320 2980 0 0 {name=l312 lab=vss}
C {lab_pin.sym} 420 2880 0 0 {name=l313 lab=b5}
C {sky130_fd_pr/nfet_01v8.sym} 400 2980 0 0 {name=dn5 W=0.5 L=0.15 nf=1 mult=32 m=32}
N 420 2950 420 2880 {}
C {lab_pin.sym} 380 2980 0 0 {name=l314 lab=gate_n5}
C {lab_pin.sym} 420 3010 0 0 {name=l315 lab=vss}
C {lab_pin.sym} 420 2980 0 0 {name=l316 lab=vss}
C {lab_pin.sym} 520 2880 0 0 {name=l317 lab=bit_n5}
C {sky130_fd_pr/pfet_01v8.sym} 500 2780 0 0 {name=bn5p W=1 L=0.15 nf=1 mult=1 m=1}
N 520 2810 520 2880 {}
C {lab_pin.sym} 480 2780 0 0 {name=l318 lab=dac_b[5]}
C {lab_pin.sym} 520 2750 0 0 {name=l319 lab=vdd}
C {lab_pin.sym} 520 2780 0 0 {name=l320 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 2980 0 0 {name=bn5n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 2950 520 2880 {}
C {lab_pin.sym} 480 2980 0 0 {name=l321 lab=dac_b[5]}
C {lab_pin.sym} 520 3010 0 0 {name=l322 lab=vss}
C {lab_pin.sym} 520 2980 0 0 {name=l323 lab=vss}
N 620 2880 720 2880 {}
C {lab_pin.sym} 620 2880 0 0 {name=l324 lab=gp_pre5}
C {sky130_fd_pr/pfet_01v8.sym} 600 2680 0 0 {name=gp5p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 620 2710 0 0 {name=l325 lab=gp5_m0}
C {lab_pin.sym} 580 2680 0 0 {name=l326 lab=cnv_n}
C {lab_pin.sym} 620 2650 0 0 {name=l327 lab=vdd}
C {lab_pin.sym} 620 2680 0 0 {name=l328 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 600 2780 0 0 {name=gp5p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 620 2810 620 2880 {}
C {lab_pin.sym} 580 2780 0 0 {name=l329 lab=bit_n5}
C {lab_pin.sym} 620 2750 0 0 {name=l330 lab=gp5_m0}
C {lab_pin.sym} 620 2780 0 0 {name=l331 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 600 2980 0 0 {name=gp5n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 620 2950 620 2880 {}
C {lab_pin.sym} 580 2980 0 0 {name=l332 lab=cnv_n}
C {lab_pin.sym} 620 3010 0 0 {name=l333 lab=vss}
C {lab_pin.sym} 620 2980 0 0 {name=l334 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 700 2980 0 0 {name=gp5n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 720 2950 720 2880 {}
C {lab_pin.sym} 680 2980 0 0 {name=l335 lab=bit_n5}
C {lab_pin.sym} 720 3010 0 0 {name=l336 lab=vss}
C {lab_pin.sym} 720 2980 0 0 {name=l337 lab=vss}
C {lab_pin.sym} 820 2880 0 0 {name=l338 lab=tp5_s0}
C {sky130_fd_pr/pfet_01v8.sym} 800 2780 0 0 {name=tp50p W=1 L=0.15 nf=1 mult=1 m=1}
N 820 2810 820 2880 {}
C {lab_pin.sym} 780 2780 0 0 {name=l339 lab=gp_pre5}
C {lab_pin.sym} 820 2750 0 0 {name=l340 lab=vdd}
C {lab_pin.sym} 820 2780 0 0 {name=l341 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 800 2980 0 0 {name=tp50n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 820 2950 820 2880 {}
C {lab_pin.sym} 780 2980 0 0 {name=l342 lab=gp_pre5}
C {lab_pin.sym} 820 3010 0 0 {name=l343 lab=vss}
C {lab_pin.sym} 820 2980 0 0 {name=l344 lab=vss}
C {lab_pin.sym} 920 2880 0 0 {name=l345 lab=tp5_s1}
C {sky130_fd_pr/pfet_01v8.sym} 900 2780 0 0 {name=tp51p W=4 L=0.15 nf=1 mult=1 m=1}
N 920 2810 920 2880 {}
C {lab_pin.sym} 880 2780 0 0 {name=l346 lab=tp5_s0}
C {lab_pin.sym} 920 2750 0 0 {name=l347 lab=vdd}
C {lab_pin.sym} 920 2780 0 0 {name=l348 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 900 2980 0 0 {name=tp51n W=2 L=0.15 nf=1 mult=1 m=1}
N 920 2950 920 2880 {}
C {lab_pin.sym} 880 2980 0 0 {name=l349 lab=tp5_s0}
C {lab_pin.sym} 920 3010 0 0 {name=l350 lab=vss}
C {lab_pin.sym} 920 2980 0 0 {name=l351 lab=vss}
C {lab_pin.sym} 1020 2880 0 0 {name=l352 lab=gate_p5}
C {sky130_fd_pr/pfet_01v8.sym} 1000 2780 0 0 {name=tp52p W=4 L=0.15 nf=1 mult=4 m=4}
N 1020 2810 1020 2880 {}
C {lab_pin.sym} 980 2780 0 0 {name=l353 lab=tp5_s1}
C {lab_pin.sym} 1020 2750 0 0 {name=l354 lab=vdd}
C {lab_pin.sym} 1020 2780 0 0 {name=l355 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 1000 2980 0 0 {name=tp52n W=4 L=0.15 nf=1 mult=2 m=2}
N 1020 2950 1020 2880 {}
C {lab_pin.sym} 980 2980 0 0 {name=l356 lab=tp5_s1}
C {lab_pin.sym} 1020 3010 0 0 {name=l357 lab=vss}
C {lab_pin.sym} 1020 2980 0 0 {name=l358 lab=vss}
C {lab_pin.sym} 1120 2880 0 0 {name=l359 lab=b5}
C {sky130_fd_pr/pfet_01v8.sym} 1100 2780 0 0 {name=dp5 W=1 L=0.15 nf=1 mult=32 m=32}
N 1120 2810 1120 2880 {}
C {lab_pin.sym} 1080 2780 0 0 {name=l360 lab=gate_p5}
C {lab_pin.sym} 1120 2750 0 0 {name=l361 lab=vref}
C {lab_pin.sym} 1120 2780 0 0 {name=l362 lab=vdd}
T {bit 6, 64 units: 32 um to ground behind 2 taper stages, 64 um to the reference behind 3} -420 3060 0 0 0.25 0.25 {}
N 20 3360 120 3360 {}
C {lab_pin.sym} 20 3360 0 0 {name=l363 lab=gn_pre6}
C {sky130_fd_pr/pfet_01v8.sym} 0 3160 0 0 {name=gn6p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 20 3190 0 0 {name=l364 lab=gn6_m0}
C {lab_pin.sym} -20 3160 0 0 {name=l365 lab=cnv_n}
C {lab_pin.sym} 20 3130 0 0 {name=l366 lab=vdd}
C {lab_pin.sym} 20 3160 0 0 {name=l367 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 0 3260 0 0 {name=gn6p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 20 3290 20 3360 {}
C {lab_pin.sym} -20 3260 0 0 {name=l368 lab=dac_b[6]}
C {lab_pin.sym} 20 3230 0 0 {name=l369 lab=gn6_m0}
C {lab_pin.sym} 20 3260 0 0 {name=l370 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 3460 0 0 {name=gn6n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 3430 20 3360 {}
C {lab_pin.sym} -20 3460 0 0 {name=l371 lab=cnv_n}
C {lab_pin.sym} 20 3490 0 0 {name=l372 lab=vss}
C {lab_pin.sym} 20 3460 0 0 {name=l373 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 100 3460 0 0 {name=gn6n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 3430 120 3360 {}
C {lab_pin.sym} 80 3460 0 0 {name=l374 lab=dac_b[6]}
C {lab_pin.sym} 120 3490 0 0 {name=l375 lab=vss}
C {lab_pin.sym} 120 3460 0 0 {name=l376 lab=vss}
C {lab_pin.sym} 220 3360 0 0 {name=l377 lab=tn6_s0}
C {sky130_fd_pr/pfet_01v8.sym} 200 3260 0 0 {name=tn60p W=4 L=0.15 nf=1 mult=1 m=1}
N 220 3290 220 3360 {}
C {lab_pin.sym} 180 3260 0 0 {name=l378 lab=gn_pre6}
C {lab_pin.sym} 220 3230 0 0 {name=l379 lab=vdd}
C {lab_pin.sym} 220 3260 0 0 {name=l380 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 200 3460 0 0 {name=tn60n W=2 L=0.15 nf=1 mult=1 m=1}
N 220 3430 220 3360 {}
C {lab_pin.sym} 180 3460 0 0 {name=l381 lab=gn_pre6}
C {lab_pin.sym} 220 3490 0 0 {name=l382 lab=vss}
C {lab_pin.sym} 220 3460 0 0 {name=l383 lab=vss}
C {lab_pin.sym} 320 3360 0 0 {name=l384 lab=gate_n6}
C {sky130_fd_pr/pfet_01v8.sym} 300 3260 0 0 {name=tn61p W=4 L=0.15 nf=1 mult=4 m=4}
N 320 3290 320 3360 {}
C {lab_pin.sym} 280 3260 0 0 {name=l385 lab=tn6_s0}
C {lab_pin.sym} 320 3230 0 0 {name=l386 lab=vdd}
C {lab_pin.sym} 320 3260 0 0 {name=l387 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 3460 0 0 {name=tn61n W=4 L=0.15 nf=1 mult=2 m=2}
N 320 3430 320 3360 {}
C {lab_pin.sym} 280 3460 0 0 {name=l388 lab=tn6_s0}
C {lab_pin.sym} 320 3490 0 0 {name=l389 lab=vss}
C {lab_pin.sym} 320 3460 0 0 {name=l390 lab=vss}
C {lab_pin.sym} 420 3360 0 0 {name=l391 lab=b6}
C {sky130_fd_pr/nfet_01v8.sym} 400 3460 0 0 {name=dn6 W=0.5 L=0.15 nf=1 mult=64 m=64}
N 420 3430 420 3360 {}
C {lab_pin.sym} 380 3460 0 0 {name=l392 lab=gate_n6}
C {lab_pin.sym} 420 3490 0 0 {name=l393 lab=vss}
C {lab_pin.sym} 420 3460 0 0 {name=l394 lab=vss}
C {lab_pin.sym} 520 3360 0 0 {name=l395 lab=bit_n6}
C {sky130_fd_pr/pfet_01v8.sym} 500 3260 0 0 {name=bn6p W=1 L=0.15 nf=1 mult=1 m=1}
N 520 3290 520 3360 {}
C {lab_pin.sym} 480 3260 0 0 {name=l396 lab=dac_b[6]}
C {lab_pin.sym} 520 3230 0 0 {name=l397 lab=vdd}
C {lab_pin.sym} 520 3260 0 0 {name=l398 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 3460 0 0 {name=bn6n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 3430 520 3360 {}
C {lab_pin.sym} 480 3460 0 0 {name=l399 lab=dac_b[6]}
C {lab_pin.sym} 520 3490 0 0 {name=l400 lab=vss}
C {lab_pin.sym} 520 3460 0 0 {name=l401 lab=vss}
N 620 3360 720 3360 {}
C {lab_pin.sym} 620 3360 0 0 {name=l402 lab=gp_pre6}
C {sky130_fd_pr/pfet_01v8.sym} 600 3160 0 0 {name=gp6p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 620 3190 0 0 {name=l403 lab=gp6_m0}
C {lab_pin.sym} 580 3160 0 0 {name=l404 lab=cnv_n}
C {lab_pin.sym} 620 3130 0 0 {name=l405 lab=vdd}
C {lab_pin.sym} 620 3160 0 0 {name=l406 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 600 3260 0 0 {name=gp6p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 620 3290 620 3360 {}
C {lab_pin.sym} 580 3260 0 0 {name=l407 lab=bit_n6}
C {lab_pin.sym} 620 3230 0 0 {name=l408 lab=gp6_m0}
C {lab_pin.sym} 620 3260 0 0 {name=l409 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 600 3460 0 0 {name=gp6n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 620 3430 620 3360 {}
C {lab_pin.sym} 580 3460 0 0 {name=l410 lab=cnv_n}
C {lab_pin.sym} 620 3490 0 0 {name=l411 lab=vss}
C {lab_pin.sym} 620 3460 0 0 {name=l412 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 700 3460 0 0 {name=gp6n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 720 3430 720 3360 {}
C {lab_pin.sym} 680 3460 0 0 {name=l413 lab=bit_n6}
C {lab_pin.sym} 720 3490 0 0 {name=l414 lab=vss}
C {lab_pin.sym} 720 3460 0 0 {name=l415 lab=vss}
C {lab_pin.sym} 820 3360 0 0 {name=l416 lab=tp6_s0}
C {sky130_fd_pr/pfet_01v8.sym} 800 3260 0 0 {name=tp60p W=1 L=0.15 nf=1 mult=1 m=1}
N 820 3290 820 3360 {}
C {lab_pin.sym} 780 3260 0 0 {name=l417 lab=gp_pre6}
C {lab_pin.sym} 820 3230 0 0 {name=l418 lab=vdd}
C {lab_pin.sym} 820 3260 0 0 {name=l419 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 800 3460 0 0 {name=tp60n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 820 3430 820 3360 {}
C {lab_pin.sym} 780 3460 0 0 {name=l420 lab=gp_pre6}
C {lab_pin.sym} 820 3490 0 0 {name=l421 lab=vss}
C {lab_pin.sym} 820 3460 0 0 {name=l422 lab=vss}
C {lab_pin.sym} 920 3360 0 0 {name=l423 lab=tp6_s1}
C {sky130_fd_pr/pfet_01v8.sym} 900 3260 0 0 {name=tp61p W=4 L=0.15 nf=1 mult=1 m=1}
N 920 3290 920 3360 {}
C {lab_pin.sym} 880 3260 0 0 {name=l424 lab=tp6_s0}
C {lab_pin.sym} 920 3230 0 0 {name=l425 lab=vdd}
C {lab_pin.sym} 920 3260 0 0 {name=l426 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 900 3460 0 0 {name=tp61n W=2 L=0.15 nf=1 mult=1 m=1}
N 920 3430 920 3360 {}
C {lab_pin.sym} 880 3460 0 0 {name=l427 lab=tp6_s0}
C {lab_pin.sym} 920 3490 0 0 {name=l428 lab=vss}
C {lab_pin.sym} 920 3460 0 0 {name=l429 lab=vss}
C {lab_pin.sym} 1020 3360 0 0 {name=l430 lab=gate_p6}
C {sky130_fd_pr/pfet_01v8.sym} 1000 3260 0 0 {name=tp62p W=4 L=0.15 nf=1 mult=4 m=4}
N 1020 3290 1020 3360 {}
C {lab_pin.sym} 980 3260 0 0 {name=l431 lab=tp6_s1}
C {lab_pin.sym} 1020 3230 0 0 {name=l432 lab=vdd}
C {lab_pin.sym} 1020 3260 0 0 {name=l433 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 1000 3460 0 0 {name=tp62n W=4 L=0.15 nf=1 mult=2 m=2}
N 1020 3430 1020 3360 {}
C {lab_pin.sym} 980 3460 0 0 {name=l434 lab=tp6_s1}
C {lab_pin.sym} 1020 3490 0 0 {name=l435 lab=vss}
C {lab_pin.sym} 1020 3460 0 0 {name=l436 lab=vss}
C {lab_pin.sym} 1120 3360 0 0 {name=l437 lab=b6}
C {sky130_fd_pr/pfet_01v8.sym} 1100 3260 0 0 {name=dp6 W=1 L=0.15 nf=1 mult=64 m=64}
N 1120 3290 1120 3360 {}
C {lab_pin.sym} 1080 3260 0 0 {name=l438 lab=gate_p6}
C {lab_pin.sym} 1120 3230 0 0 {name=l439 lab=vref}
C {lab_pin.sym} 1120 3260 0 0 {name=l440 lab=vdd}
T {bit 7, 128 units: 64 um to ground behind 2 taper stages, 128 um to the reference behind 3} -420 3540 0 0 0.25 0.25 {}
N 20 3840 120 3840 {}
C {lab_pin.sym} 20 3840 0 0 {name=l441 lab=gn_pre7}
C {sky130_fd_pr/pfet_01v8.sym} 0 3640 0 0 {name=gn7p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 20 3670 0 0 {name=l442 lab=gn7_m0}
C {lab_pin.sym} -20 3640 0 0 {name=l443 lab=cnv_n}
C {lab_pin.sym} 20 3610 0 0 {name=l444 lab=vdd}
C {lab_pin.sym} 20 3640 0 0 {name=l445 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 0 3740 0 0 {name=gn7p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 20 3770 20 3840 {}
C {lab_pin.sym} -20 3740 0 0 {name=l446 lab=dac_b[7]}
C {lab_pin.sym} 20 3710 0 0 {name=l447 lab=gn7_m0}
C {lab_pin.sym} 20 3740 0 0 {name=l448 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 3940 0 0 {name=gn7n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 3910 20 3840 {}
C {lab_pin.sym} -20 3940 0 0 {name=l449 lab=cnv_n}
C {lab_pin.sym} 20 3970 0 0 {name=l450 lab=vss}
C {lab_pin.sym} 20 3940 0 0 {name=l451 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 100 3940 0 0 {name=gn7n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 3910 120 3840 {}
C {lab_pin.sym} 80 3940 0 0 {name=l452 lab=dac_b[7]}
C {lab_pin.sym} 120 3970 0 0 {name=l453 lab=vss}
C {lab_pin.sym} 120 3940 0 0 {name=l454 lab=vss}
C {lab_pin.sym} 220 3840 0 0 {name=l455 lab=tn7_s0}
C {sky130_fd_pr/pfet_01v8.sym} 200 3740 0 0 {name=tn70p W=4 L=0.15 nf=1 mult=1 m=1}
N 220 3770 220 3840 {}
C {lab_pin.sym} 180 3740 0 0 {name=l456 lab=gn_pre7}
C {lab_pin.sym} 220 3710 0 0 {name=l457 lab=vdd}
C {lab_pin.sym} 220 3740 0 0 {name=l458 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 200 3940 0 0 {name=tn70n W=2 L=0.15 nf=1 mult=1 m=1}
N 220 3910 220 3840 {}
C {lab_pin.sym} 180 3940 0 0 {name=l459 lab=gn_pre7}
C {lab_pin.sym} 220 3970 0 0 {name=l460 lab=vss}
C {lab_pin.sym} 220 3940 0 0 {name=l461 lab=vss}
C {lab_pin.sym} 320 3840 0 0 {name=l462 lab=gate_n7}
C {sky130_fd_pr/pfet_01v8.sym} 300 3740 0 0 {name=tn71p W=4 L=0.15 nf=1 mult=4 m=4}
N 320 3770 320 3840 {}
C {lab_pin.sym} 280 3740 0 0 {name=l463 lab=tn7_s0}
C {lab_pin.sym} 320 3710 0 0 {name=l464 lab=vdd}
C {lab_pin.sym} 320 3740 0 0 {name=l465 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 3940 0 0 {name=tn71n W=4 L=0.15 nf=1 mult=2 m=2}
N 320 3910 320 3840 {}
C {lab_pin.sym} 280 3940 0 0 {name=l466 lab=tn7_s0}
C {lab_pin.sym} 320 3970 0 0 {name=l467 lab=vss}
C {lab_pin.sym} 320 3940 0 0 {name=l468 lab=vss}
C {lab_pin.sym} 420 3840 0 0 {name=l469 lab=b7}
C {sky130_fd_pr/nfet_01v8.sym} 400 3940 0 0 {name=dn7 W=0.5 L=0.15 nf=1 mult=128 m=128}
N 420 3910 420 3840 {}
C {lab_pin.sym} 380 3940 0 0 {name=l470 lab=gate_n7}
C {lab_pin.sym} 420 3970 0 0 {name=l471 lab=vss}
C {lab_pin.sym} 420 3940 0 0 {name=l472 lab=vss}
C {lab_pin.sym} 520 3840 0 0 {name=l473 lab=bit_n7}
C {sky130_fd_pr/pfet_01v8.sym} 500 3740 0 0 {name=bn7p W=1 L=0.15 nf=1 mult=1 m=1}
N 520 3770 520 3840 {}
C {lab_pin.sym} 480 3740 0 0 {name=l474 lab=dac_b[7]}
C {lab_pin.sym} 520 3710 0 0 {name=l475 lab=vdd}
C {lab_pin.sym} 520 3740 0 0 {name=l476 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 3940 0 0 {name=bn7n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 520 3910 520 3840 {}
C {lab_pin.sym} 480 3940 0 0 {name=l477 lab=dac_b[7]}
C {lab_pin.sym} 520 3970 0 0 {name=l478 lab=vss}
C {lab_pin.sym} 520 3940 0 0 {name=l479 lab=vss}
N 620 3840 720 3840 {}
C {lab_pin.sym} 620 3840 0 0 {name=l480 lab=gp_pre7}
C {sky130_fd_pr/pfet_01v8.sym} 600 3640 0 0 {name=gp7p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 620 3670 0 0 {name=l481 lab=gp7_m0}
C {lab_pin.sym} 580 3640 0 0 {name=l482 lab=cnv_n}
C {lab_pin.sym} 620 3610 0 0 {name=l483 lab=vdd}
C {lab_pin.sym} 620 3640 0 0 {name=l484 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 600 3740 0 0 {name=gp7p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 620 3770 620 3840 {}
C {lab_pin.sym} 580 3740 0 0 {name=l485 lab=bit_n7}
C {lab_pin.sym} 620 3710 0 0 {name=l486 lab=gp7_m0}
C {lab_pin.sym} 620 3740 0 0 {name=l487 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 600 3940 0 0 {name=gp7n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 620 3910 620 3840 {}
C {lab_pin.sym} 580 3940 0 0 {name=l488 lab=cnv_n}
C {lab_pin.sym} 620 3970 0 0 {name=l489 lab=vss}
C {lab_pin.sym} 620 3940 0 0 {name=l490 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 700 3940 0 0 {name=gp7n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 720 3910 720 3840 {}
C {lab_pin.sym} 680 3940 0 0 {name=l491 lab=bit_n7}
C {lab_pin.sym} 720 3970 0 0 {name=l492 lab=vss}
C {lab_pin.sym} 720 3940 0 0 {name=l493 lab=vss}
C {lab_pin.sym} 820 3840 0 0 {name=l494 lab=tp7_s0}
C {sky130_fd_pr/pfet_01v8.sym} 800 3740 0 0 {name=tp70p W=4 L=0.15 nf=1 mult=1 m=1}
N 820 3770 820 3840 {}
C {lab_pin.sym} 780 3740 0 0 {name=l495 lab=gp_pre7}
C {lab_pin.sym} 820 3710 0 0 {name=l496 lab=vdd}
C {lab_pin.sym} 820 3740 0 0 {name=l497 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 800 3940 0 0 {name=tp70n W=2 L=0.15 nf=1 mult=1 m=1}
N 820 3910 820 3840 {}
C {lab_pin.sym} 780 3940 0 0 {name=l498 lab=gp_pre7}
C {lab_pin.sym} 820 3970 0 0 {name=l499 lab=vss}
C {lab_pin.sym} 820 3940 0 0 {name=l500 lab=vss}
C {lab_pin.sym} 920 3840 0 0 {name=l501 lab=tp7_s1}
C {sky130_fd_pr/pfet_01v8.sym} 900 3740 0 0 {name=tp71p W=4 L=0.15 nf=1 mult=4 m=4}
N 920 3770 920 3840 {}
C {lab_pin.sym} 880 3740 0 0 {name=l502 lab=tp7_s0}
C {lab_pin.sym} 920 3710 0 0 {name=l503 lab=vdd}
C {lab_pin.sym} 920 3740 0 0 {name=l504 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 900 3940 0 0 {name=tp71n W=4 L=0.15 nf=1 mult=2 m=2}
N 920 3910 920 3840 {}
C {lab_pin.sym} 880 3940 0 0 {name=l505 lab=tp7_s0}
C {lab_pin.sym} 920 3970 0 0 {name=l506 lab=vss}
C {lab_pin.sym} 920 3940 0 0 {name=l507 lab=vss}
C {lab_pin.sym} 1020 3840 0 0 {name=l508 lab=gate_p7}
C {sky130_fd_pr/pfet_01v8.sym} 1000 3740 0 0 {name=tp72p W=4.92308 L=0.15 nf=1 mult=13 m=13}
N 1020 3770 1020 3840 {}
C {lab_pin.sym} 980 3740 0 0 {name=l509 lab=tp7_s1}
C {lab_pin.sym} 1020 3710 0 0 {name=l510 lab=vdd}
C {lab_pin.sym} 1020 3740 0 0 {name=l511 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 1000 3940 0 0 {name=tp72n W=4.57143 L=0.15 nf=1 mult=7 m=7}
N 1020 3910 1020 3840 {}
C {lab_pin.sym} 980 3940 0 0 {name=l512 lab=tp7_s1}
C {lab_pin.sym} 1020 3970 0 0 {name=l513 lab=vss}
C {lab_pin.sym} 1020 3940 0 0 {name=l514 lab=vss}
C {lab_pin.sym} 1120 3840 0 0 {name=l515 lab=b7}
C {sky130_fd_pr/pfet_01v8.sym} 1100 3740 0 0 {name=dp7 W=1 L=0.15 nf=1 mult=128 m=128}
N 1120 3770 1120 3840 {}
C {lab_pin.sym} 1080 3740 0 0 {name=l516 lab=gate_p7}
C {lab_pin.sym} 1120 3710 0 0 {name=l517 lab=vref}
C {lab_pin.sym} 1120 3740 0 0 {name=l518 lab=vdd}
T {bit 8, 256 units: 128 um to ground behind 4 taper stages, 256 um to the reference behind 3} -420 4020 0 0 0.25 0.25 {}
N 20 4320 120 4320 {}
C {lab_pin.sym} 20 4320 0 0 {name=l519 lab=gn_pre8}
C {sky130_fd_pr/pfet_01v8.sym} 0 4120 0 0 {name=gn8p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 20 4150 0 0 {name=l520 lab=gn8_m0}
C {lab_pin.sym} -20 4120 0 0 {name=l521 lab=cnv_n}
C {lab_pin.sym} 20 4090 0 0 {name=l522 lab=vdd}
C {lab_pin.sym} 20 4120 0 0 {name=l523 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 0 4220 0 0 {name=gn8p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 20 4250 20 4320 {}
C {lab_pin.sym} -20 4220 0 0 {name=l524 lab=dac_b[8]}
C {lab_pin.sym} 20 4190 0 0 {name=l525 lab=gn8_m0}
C {lab_pin.sym} 20 4220 0 0 {name=l526 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 4420 0 0 {name=gn8n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 4390 20 4320 {}
C {lab_pin.sym} -20 4420 0 0 {name=l527 lab=cnv_n}
C {lab_pin.sym} 20 4450 0 0 {name=l528 lab=vss}
C {lab_pin.sym} 20 4420 0 0 {name=l529 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 100 4420 0 0 {name=gn8n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 4390 120 4320 {}
C {lab_pin.sym} 80 4420 0 0 {name=l530 lab=dac_b[8]}
C {lab_pin.sym} 120 4450 0 0 {name=l531 lab=vss}
C {lab_pin.sym} 120 4420 0 0 {name=l532 lab=vss}
C {lab_pin.sym} 220 4320 0 0 {name=l533 lab=tn8_s0}
C {sky130_fd_pr/pfet_01v8.sym} 200 4220 0 0 {name=tn80p W=1 L=0.15 nf=1 mult=1 m=1}
N 220 4250 220 4320 {}
C {lab_pin.sym} 180 4220 0 0 {name=l534 lab=gn_pre8}
C {lab_pin.sym} 220 4190 0 0 {name=l535 lab=vdd}
C {lab_pin.sym} 220 4220 0 0 {name=l536 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 200 4420 0 0 {name=tn80n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 4390 220 4320 {}
C {lab_pin.sym} 180 4420 0 0 {name=l537 lab=gn_pre8}
C {lab_pin.sym} 220 4450 0 0 {name=l538 lab=vss}
C {lab_pin.sym} 220 4420 0 0 {name=l539 lab=vss}
C {lab_pin.sym} 320 4320 0 0 {name=l540 lab=tn8_s1}
C {sky130_fd_pr/pfet_01v8.sym} 300 4220 0 0 {name=tn81p W=4 L=0.15 nf=1 mult=1 m=1}
N 320 4250 320 4320 {}
C {lab_pin.sym} 280 4220 0 0 {name=l541 lab=tn8_s0}
C {lab_pin.sym} 320 4190 0 0 {name=l542 lab=vdd}
C {lab_pin.sym} 320 4220 0 0 {name=l543 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 4420 0 0 {name=tn81n W=2 L=0.15 nf=1 mult=1 m=1}
N 320 4390 320 4320 {}
C {lab_pin.sym} 280 4420 0 0 {name=l544 lab=tn8_s0}
C {lab_pin.sym} 320 4450 0 0 {name=l545 lab=vss}
C {lab_pin.sym} 320 4420 0 0 {name=l546 lab=vss}
C {lab_pin.sym} 420 4320 0 0 {name=l547 lab=tn8_s2}
C {sky130_fd_pr/pfet_01v8.sym} 400 4220 0 0 {name=tn82p W=4 L=0.15 nf=1 mult=4 m=4}
N 420 4250 420 4320 {}
C {lab_pin.sym} 380 4220 0 0 {name=l548 lab=tn8_s1}
C {lab_pin.sym} 420 4190 0 0 {name=l549 lab=vdd}
C {lab_pin.sym} 420 4220 0 0 {name=l550 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 400 4420 0 0 {name=tn82n W=4 L=0.15 nf=1 mult=2 m=2}
N 420 4390 420 4320 {}
C {lab_pin.sym} 380 4420 0 0 {name=l551 lab=tn8_s1}
C {lab_pin.sym} 420 4450 0 0 {name=l552 lab=vss}
C {lab_pin.sym} 420 4420 0 0 {name=l553 lab=vss}
C {lab_pin.sym} 520 4320 0 0 {name=l554 lab=gate_n8}
C {sky130_fd_pr/pfet_01v8.sym} 500 4220 0 0 {name=tn83p W=4.92308 L=0.15 nf=1 mult=13 m=13}
N 520 4250 520 4320 {}
C {lab_pin.sym} 480 4220 0 0 {name=l555 lab=tn8_s2}
C {lab_pin.sym} 520 4190 0 0 {name=l556 lab=vdd}
C {lab_pin.sym} 520 4220 0 0 {name=l557 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 4420 0 0 {name=tn83n W=4.57143 L=0.15 nf=1 mult=7 m=7}
N 520 4390 520 4320 {}
C {lab_pin.sym} 480 4420 0 0 {name=l558 lab=tn8_s2}
C {lab_pin.sym} 520 4450 0 0 {name=l559 lab=vss}
C {lab_pin.sym} 520 4420 0 0 {name=l560 lab=vss}
C {lab_pin.sym} 620 4320 0 0 {name=l561 lab=b8}
C {sky130_fd_pr/nfet_01v8.sym} 600 4420 0 0 {name=dn8 W=0.5 L=0.15 nf=1 mult=256 m=256}
N 620 4390 620 4320 {}
C {lab_pin.sym} 580 4420 0 0 {name=l562 lab=gate_n8}
C {lab_pin.sym} 620 4450 0 0 {name=l563 lab=vss}
C {lab_pin.sym} 620 4420 0 0 {name=l564 lab=vss}
C {lab_pin.sym} 720 4320 0 0 {name=l565 lab=bit_n8}
C {sky130_fd_pr/pfet_01v8.sym} 700 4220 0 0 {name=bn8p W=1 L=0.15 nf=1 mult=1 m=1}
N 720 4250 720 4320 {}
C {lab_pin.sym} 680 4220 0 0 {name=l566 lab=dac_b[8]}
C {lab_pin.sym} 720 4190 0 0 {name=l567 lab=vdd}
C {lab_pin.sym} 720 4220 0 0 {name=l568 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 700 4420 0 0 {name=bn8n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 720 4390 720 4320 {}
C {lab_pin.sym} 680 4420 0 0 {name=l569 lab=dac_b[8]}
C {lab_pin.sym} 720 4450 0 0 {name=l570 lab=vss}
C {lab_pin.sym} 720 4420 0 0 {name=l571 lab=vss}
N 820 4320 920 4320 {}
C {lab_pin.sym} 820 4320 0 0 {name=l572 lab=gp_pre8}
C {sky130_fd_pr/pfet_01v8.sym} 800 4120 0 0 {name=gp8p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 820 4150 0 0 {name=l573 lab=gp8_m0}
C {lab_pin.sym} 780 4120 0 0 {name=l574 lab=cnv_n}
C {lab_pin.sym} 820 4090 0 0 {name=l575 lab=vdd}
C {lab_pin.sym} 820 4120 0 0 {name=l576 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 800 4220 0 0 {name=gp8p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 820 4250 820 4320 {}
C {lab_pin.sym} 780 4220 0 0 {name=l577 lab=bit_n8}
C {lab_pin.sym} 820 4190 0 0 {name=l578 lab=gp8_m0}
C {lab_pin.sym} 820 4220 0 0 {name=l579 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 800 4420 0 0 {name=gp8n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 820 4390 820 4320 {}
C {lab_pin.sym} 780 4420 0 0 {name=l580 lab=cnv_n}
C {lab_pin.sym} 820 4450 0 0 {name=l581 lab=vss}
C {lab_pin.sym} 820 4420 0 0 {name=l582 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 900 4420 0 0 {name=gp8n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 920 4390 920 4320 {}
C {lab_pin.sym} 880 4420 0 0 {name=l583 lab=bit_n8}
C {lab_pin.sym} 920 4450 0 0 {name=l584 lab=vss}
C {lab_pin.sym} 920 4420 0 0 {name=l585 lab=vss}
C {lab_pin.sym} 1020 4320 0 0 {name=l586 lab=tp8_s0}
C {sky130_fd_pr/pfet_01v8.sym} 1000 4220 0 0 {name=tp80p W=4 L=0.15 nf=1 mult=1 m=1}
N 1020 4250 1020 4320 {}
C {lab_pin.sym} 980 4220 0 0 {name=l587 lab=gp_pre8}
C {lab_pin.sym} 1020 4190 0 0 {name=l588 lab=vdd}
C {lab_pin.sym} 1020 4220 0 0 {name=l589 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 1000 4420 0 0 {name=tp80n W=2 L=0.15 nf=1 mult=1 m=1}
N 1020 4390 1020 4320 {}
C {lab_pin.sym} 980 4420 0 0 {name=l590 lab=gp_pre8}
C {lab_pin.sym} 1020 4450 0 0 {name=l591 lab=vss}
C {lab_pin.sym} 1020 4420 0 0 {name=l592 lab=vss}
C {lab_pin.sym} 1120 4320 0 0 {name=l593 lab=tp8_s1}
C {sky130_fd_pr/pfet_01v8.sym} 1100 4220 0 0 {name=tp81p W=4 L=0.15 nf=1 mult=4 m=4}
N 1120 4250 1120 4320 {}
C {lab_pin.sym} 1080 4220 0 0 {name=l594 lab=tp8_s0}
C {lab_pin.sym} 1120 4190 0 0 {name=l595 lab=vdd}
C {lab_pin.sym} 1120 4220 0 0 {name=l596 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 1100 4420 0 0 {name=tp81n W=4 L=0.15 nf=1 mult=2 m=2}
N 1120 4390 1120 4320 {}
C {lab_pin.sym} 1080 4420 0 0 {name=l597 lab=tp8_s0}
C {lab_pin.sym} 1120 4450 0 0 {name=l598 lab=vss}
C {lab_pin.sym} 1120 4420 0 0 {name=l599 lab=vss}
C {lab_pin.sym} 1220 4320 0 0 {name=l600 lab=gate_p8}
C {sky130_fd_pr/pfet_01v8.sym} 1200 4220 0 0 {name=tp82p W=4.92308 L=0.15 nf=1 mult=13 m=13}
N 1220 4250 1220 4320 {}
C {lab_pin.sym} 1180 4220 0 0 {name=l601 lab=tp8_s1}
C {lab_pin.sym} 1220 4190 0 0 {name=l602 lab=vdd}
C {lab_pin.sym} 1220 4220 0 0 {name=l603 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 1200 4420 0 0 {name=tp82n W=4.57143 L=0.15 nf=1 mult=7 m=7}
N 1220 4390 1220 4320 {}
C {lab_pin.sym} 1180 4420 0 0 {name=l604 lab=tp8_s1}
C {lab_pin.sym} 1220 4450 0 0 {name=l605 lab=vss}
C {lab_pin.sym} 1220 4420 0 0 {name=l606 lab=vss}
C {lab_pin.sym} 1320 4320 0 0 {name=l607 lab=b8}
C {sky130_fd_pr/pfet_01v8.sym} 1300 4220 0 0 {name=dp8 W=1 L=0.15 nf=1 mult=256 m=256}
N 1320 4250 1320 4320 {}
C {lab_pin.sym} 1280 4220 0 0 {name=l608 lab=gate_p8}
C {lab_pin.sym} 1320 4190 0 0 {name=l609 lab=vref}
C {lab_pin.sym} 1320 4220 0 0 {name=l610 lab=vdd}
T {bit 9, 512 units: 256 um to ground behind 4 taper stages, 512 um to the reference behind 5} -420 4500 0 0 0.25 0.25 {}
N 20 4800 120 4800 {}
C {lab_pin.sym} 20 4800 0 0 {name=l611 lab=gn_pre9}
C {sky130_fd_pr/pfet_01v8.sym} 0 4600 0 0 {name=gn9p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 20 4630 0 0 {name=l612 lab=gn9_m0}
C {lab_pin.sym} -20 4600 0 0 {name=l613 lab=cnv_n}
C {lab_pin.sym} 20 4570 0 0 {name=l614 lab=vdd}
C {lab_pin.sym} 20 4600 0 0 {name=l615 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 0 4700 0 0 {name=gn9p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 20 4730 20 4800 {}
C {lab_pin.sym} -20 4700 0 0 {name=l616 lab=dac_b[9]}
C {lab_pin.sym} 20 4670 0 0 {name=l617 lab=gn9_m0}
C {lab_pin.sym} 20 4700 0 0 {name=l618 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 4900 0 0 {name=gn9n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 4870 20 4800 {}
C {lab_pin.sym} -20 4900 0 0 {name=l619 lab=cnv_n}
C {lab_pin.sym} 20 4930 0 0 {name=l620 lab=vss}
C {lab_pin.sym} 20 4900 0 0 {name=l621 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 100 4900 0 0 {name=gn9n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 4870 120 4800 {}
C {lab_pin.sym} 80 4900 0 0 {name=l622 lab=dac_b[9]}
C {lab_pin.sym} 120 4930 0 0 {name=l623 lab=vss}
C {lab_pin.sym} 120 4900 0 0 {name=l624 lab=vss}
C {lab_pin.sym} 220 4800 0 0 {name=l625 lab=tn9_s0}
C {sky130_fd_pr/pfet_01v8.sym} 200 4700 0 0 {name=tn90p W=1 L=0.15 nf=1 mult=1 m=1}
N 220 4730 220 4800 {}
C {lab_pin.sym} 180 4700 0 0 {name=l626 lab=gn_pre9}
C {lab_pin.sym} 220 4670 0 0 {name=l627 lab=vdd}
C {lab_pin.sym} 220 4700 0 0 {name=l628 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 200 4900 0 0 {name=tn90n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 220 4870 220 4800 {}
C {lab_pin.sym} 180 4900 0 0 {name=l629 lab=gn_pre9}
C {lab_pin.sym} 220 4930 0 0 {name=l630 lab=vss}
C {lab_pin.sym} 220 4900 0 0 {name=l631 lab=vss}
C {lab_pin.sym} 320 4800 0 0 {name=l632 lab=tn9_s1}
C {sky130_fd_pr/pfet_01v8.sym} 300 4700 0 0 {name=tn91p W=4 L=0.15 nf=1 mult=1 m=1}
N 320 4730 320 4800 {}
C {lab_pin.sym} 280 4700 0 0 {name=l633 lab=tn9_s0}
C {lab_pin.sym} 320 4670 0 0 {name=l634 lab=vdd}
C {lab_pin.sym} 320 4700 0 0 {name=l635 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 300 4900 0 0 {name=tn91n W=2 L=0.15 nf=1 mult=1 m=1}
N 320 4870 320 4800 {}
C {lab_pin.sym} 280 4900 0 0 {name=l636 lab=tn9_s0}
C {lab_pin.sym} 320 4930 0 0 {name=l637 lab=vss}
C {lab_pin.sym} 320 4900 0 0 {name=l638 lab=vss}
C {lab_pin.sym} 420 4800 0 0 {name=l639 lab=tn9_s2}
C {sky130_fd_pr/pfet_01v8.sym} 400 4700 0 0 {name=tn92p W=4 L=0.15 nf=1 mult=4 m=4}
N 420 4730 420 4800 {}
C {lab_pin.sym} 380 4700 0 0 {name=l640 lab=tn9_s1}
C {lab_pin.sym} 420 4670 0 0 {name=l641 lab=vdd}
C {lab_pin.sym} 420 4700 0 0 {name=l642 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 400 4900 0 0 {name=tn92n W=4 L=0.15 nf=1 mult=2 m=2}
N 420 4870 420 4800 {}
C {lab_pin.sym} 380 4900 0 0 {name=l643 lab=tn9_s1}
C {lab_pin.sym} 420 4930 0 0 {name=l644 lab=vss}
C {lab_pin.sym} 420 4900 0 0 {name=l645 lab=vss}
C {lab_pin.sym} 520 4800 0 0 {name=l646 lab=gate_n9}
C {sky130_fd_pr/pfet_01v8.sym} 500 4700 0 0 {name=tn93p W=4.92308 L=0.15 nf=1 mult=13 m=13}
N 520 4730 520 4800 {}
C {lab_pin.sym} 480 4700 0 0 {name=l647 lab=tn9_s2}
C {lab_pin.sym} 520 4670 0 0 {name=l648 lab=vdd}
C {lab_pin.sym} 520 4700 0 0 {name=l649 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 500 4900 0 0 {name=tn93n W=4.57143 L=0.15 nf=1 mult=7 m=7}
N 520 4870 520 4800 {}
C {lab_pin.sym} 480 4900 0 0 {name=l650 lab=tn9_s2}
C {lab_pin.sym} 520 4930 0 0 {name=l651 lab=vss}
C {lab_pin.sym} 520 4900 0 0 {name=l652 lab=vss}
C {lab_pin.sym} 620 4800 0 0 {name=l653 lab=b9}
C {sky130_fd_pr/nfet_01v8.sym} 600 4900 0 0 {name=dn9 W=0.5 L=0.15 nf=1 mult=512 m=512}
N 620 4870 620 4800 {}
C {lab_pin.sym} 580 4900 0 0 {name=l654 lab=gate_n9}
C {lab_pin.sym} 620 4930 0 0 {name=l655 lab=vss}
C {lab_pin.sym} 620 4900 0 0 {name=l656 lab=vss}
C {lab_pin.sym} 720 4800 0 0 {name=l657 lab=bit_n9}
C {sky130_fd_pr/pfet_01v8.sym} 700 4700 0 0 {name=bn9p W=1 L=0.15 nf=1 mult=1 m=1}
N 720 4730 720 4800 {}
C {lab_pin.sym} 680 4700 0 0 {name=l658 lab=dac_b[9]}
C {lab_pin.sym} 720 4670 0 0 {name=l659 lab=vdd}
C {lab_pin.sym} 720 4700 0 0 {name=l660 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 700 4900 0 0 {name=bn9n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 720 4870 720 4800 {}
C {lab_pin.sym} 680 4900 0 0 {name=l661 lab=dac_b[9]}
C {lab_pin.sym} 720 4930 0 0 {name=l662 lab=vss}
C {lab_pin.sym} 720 4900 0 0 {name=l663 lab=vss}
N 820 4800 920 4800 {}
C {lab_pin.sym} 820 4800 0 0 {name=l664 lab=gp_pre9}
C {sky130_fd_pr/pfet_01v8.sym} 800 4600 0 0 {name=gp9p0 W=2 L=0.15 nf=1 mult=1 m=1}
C {lab_pin.sym} 820 4630 0 0 {name=l665 lab=gp9_m0}
C {lab_pin.sym} 780 4600 0 0 {name=l666 lab=cnv_n}
C {lab_pin.sym} 820 4570 0 0 {name=l667 lab=vdd}
C {lab_pin.sym} 820 4600 0 0 {name=l668 lab=vdd}
C {sky130_fd_pr/pfet_01v8.sym} 800 4700 0 0 {name=gp9p1 W=2 L=0.15 nf=1 mult=1 m=1}
N 820 4730 820 4800 {}
C {lab_pin.sym} 780 4700 0 0 {name=l669 lab=bit_n9}
C {lab_pin.sym} 820 4670 0 0 {name=l670 lab=gp9_m0}
C {lab_pin.sym} 820 4700 0 0 {name=l671 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 800 4900 0 0 {name=gp9n0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 820 4870 820 4800 {}
C {lab_pin.sym} 780 4900 0 0 {name=l672 lab=cnv_n}
C {lab_pin.sym} 820 4930 0 0 {name=l673 lab=vss}
C {lab_pin.sym} 820 4900 0 0 {name=l674 lab=vss}
C {sky130_fd_pr/nfet_01v8.sym} 900 4900 0 0 {name=gp9n1 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 920 4870 920 4800 {}
C {lab_pin.sym} 880 4900 0 0 {name=l675 lab=bit_n9}
C {lab_pin.sym} 920 4930 0 0 {name=l676 lab=vss}
C {lab_pin.sym} 920 4900 0 0 {name=l677 lab=vss}
C {lab_pin.sym} 1020 4800 0 0 {name=l678 lab=tp9_s0}
C {sky130_fd_pr/pfet_01v8.sym} 1000 4700 0 0 {name=tp90p W=1 L=0.15 nf=1 mult=1 m=1}
N 1020 4730 1020 4800 {}
C {lab_pin.sym} 980 4700 0 0 {name=l679 lab=gp_pre9}
C {lab_pin.sym} 1020 4670 0 0 {name=l680 lab=vdd}
C {lab_pin.sym} 1020 4700 0 0 {name=l681 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 1000 4900 0 0 {name=tp90n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 1020 4870 1020 4800 {}
C {lab_pin.sym} 980 4900 0 0 {name=l682 lab=gp_pre9}
C {lab_pin.sym} 1020 4930 0 0 {name=l683 lab=vss}
C {lab_pin.sym} 1020 4900 0 0 {name=l684 lab=vss}
C {lab_pin.sym} 1120 4800 0 0 {name=l685 lab=tp9_s1}
C {sky130_fd_pr/pfet_01v8.sym} 1100 4700 0 0 {name=tp91p W=4 L=0.15 nf=1 mult=1 m=1}
N 1120 4730 1120 4800 {}
C {lab_pin.sym} 1080 4700 0 0 {name=l686 lab=tp9_s0}
C {lab_pin.sym} 1120 4670 0 0 {name=l687 lab=vdd}
C {lab_pin.sym} 1120 4700 0 0 {name=l688 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 1100 4900 0 0 {name=tp91n W=2 L=0.15 nf=1 mult=1 m=1}
N 1120 4870 1120 4800 {}
C {lab_pin.sym} 1080 4900 0 0 {name=l689 lab=tp9_s0}
C {lab_pin.sym} 1120 4930 0 0 {name=l690 lab=vss}
C {lab_pin.sym} 1120 4900 0 0 {name=l691 lab=vss}
C {lab_pin.sym} 1220 4800 0 0 {name=l692 lab=tp9_s2}
C {sky130_fd_pr/pfet_01v8.sym} 1200 4700 0 0 {name=tp92p W=4 L=0.15 nf=1 mult=4 m=4}
N 1220 4730 1220 4800 {}
C {lab_pin.sym} 1180 4700 0 0 {name=l693 lab=tp9_s1}
C {lab_pin.sym} 1220 4670 0 0 {name=l694 lab=vdd}
C {lab_pin.sym} 1220 4700 0 0 {name=l695 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 1200 4900 0 0 {name=tp92n W=4 L=0.15 nf=1 mult=2 m=2}
N 1220 4870 1220 4800 {}
C {lab_pin.sym} 1180 4900 0 0 {name=l696 lab=tp9_s1}
C {lab_pin.sym} 1220 4930 0 0 {name=l697 lab=vss}
C {lab_pin.sym} 1220 4900 0 0 {name=l698 lab=vss}
C {lab_pin.sym} 1320 4800 0 0 {name=l699 lab=tp9_s3}
C {sky130_fd_pr/pfet_01v8.sym} 1300 4700 0 0 {name=tp93p W=4.92308 L=0.15 nf=1 mult=13 m=13}
N 1320 4730 1320 4800 {}
C {lab_pin.sym} 1280 4700 0 0 {name=l700 lab=tp9_s2}
C {lab_pin.sym} 1320 4670 0 0 {name=l701 lab=vdd}
C {lab_pin.sym} 1320 4700 0 0 {name=l702 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 1300 4900 0 0 {name=tp93n W=4.57143 L=0.15 nf=1 mult=7 m=7}
N 1320 4870 1320 4800 {}
C {lab_pin.sym} 1280 4900 0 0 {name=l703 lab=tp9_s2}
C {lab_pin.sym} 1320 4930 0 0 {name=l704 lab=vss}
C {lab_pin.sym} 1320 4900 0 0 {name=l705 lab=vss}
C {lab_pin.sym} 1420 4800 0 0 {name=l706 lab=gate_p9}
C {sky130_fd_pr/pfet_01v8.sym} 1400 4700 0 0 {name=tp94p W=4.92308 L=0.15 nf=1 mult=52 m=52}
N 1420 4730 1420 4800 {}
C {lab_pin.sym} 1380 4700 0 0 {name=l707 lab=tp9_s3}
C {lab_pin.sym} 1420 4670 0 0 {name=l708 lab=vdd}
C {lab_pin.sym} 1420 4700 0 0 {name=l709 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 1400 4900 0 0 {name=tp94n W=4.92308 L=0.15 nf=1 mult=26 m=26}
N 1420 4870 1420 4800 {}
C {lab_pin.sym} 1380 4900 0 0 {name=l710 lab=tp9_s3}
C {lab_pin.sym} 1420 4930 0 0 {name=l711 lab=vss}
C {lab_pin.sym} 1420 4900 0 0 {name=l712 lab=vss}
C {lab_pin.sym} 1520 4800 0 0 {name=l713 lab=b9}
C {sky130_fd_pr/pfet_01v8.sym} 1500 4700 0 0 {name=dp9 W=1 L=0.15 nf=1 mult=512 m=512}
N 1520 4730 1520 4800 {}
C {lab_pin.sym} 1480 4700 0 0 {name=l714 lab=gate_p9}
C {lab_pin.sym} 1520 4670 0 0 {name=l715 lab=vref}
C {lab_pin.sym} 1520 4700 0 0 {name=l716 lab=vdd}
T {the terminating unit: one unit, no bit of its own, so it follows the conversion line alone and is held at ground throughout} -420 4980 0 0 0.25 0.25 {}
C {lab_pin.sym} 20 5280 0 0 {name=l717 lab=gate_nd}
C {sky130_fd_pr/pfet_01v8.sym} 0 5180 0 0 {name=tnd0p W=1 L=0.15 nf=1 mult=1 m=1}
N 20 5210 20 5280 {}
C {lab_pin.sym} -20 5180 0 0 {name=l718 lab=cnv_n}
C {lab_pin.sym} 20 5150 0 0 {name=l719 lab=vdd}
C {lab_pin.sym} 20 5180 0 0 {name=l720 lab=vdd}
C {sky130_fd_pr/nfet_01v8.sym} 0 5380 0 0 {name=tnd0n W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 5350 20 5280 {}
C {lab_pin.sym} -20 5380 0 0 {name=l721 lab=cnv_n}
C {lab_pin.sym} 20 5410 0 0 {name=l722 lab=vss}
C {lab_pin.sym} 20 5380 0 0 {name=l723 lab=vss}
C {lab_pin.sym} 120 5280 0 0 {name=l724 lab=bd}
C {sky130_fd_pr/nfet_01v8.sym} 100 5380 0 0 {name=dnd W=0.5 L=0.15 nf=1 mult=1 m=1}
N 120 5350 120 5280 {}
C {lab_pin.sym} 80 5380 0 0 {name=l725 lab=gate_nd}
C {lab_pin.sym} 120 5410 0 0 {name=l726 lab=vss}
C {lab_pin.sym} 120 5380 0 0 {name=l727 lab=vss}
C {iopin.sym} -420 -300 0 0 {name=p0 lab=vref}
C {ipin.sym} -420 -240 0 0 {name=p1 lab=phi_conv}
C {iopin.sym} -420 -180 0 0 {name=p2 lab=vdd}
C {iopin.sym} -420 -120 0 0 {name=p3 lab=vss}
C {ipin.sym} -320 480 0 0 {name=p4 lab=dac_b[0]}
C {ipin.sym} -320 960 0 0 {name=p5 lab=dac_b[1]}
C {ipin.sym} -320 1440 0 0 {name=p6 lab=dac_b[2]}
C {ipin.sym} -320 1920 0 0 {name=p7 lab=dac_b[3]}
C {ipin.sym} -320 2400 0 0 {name=p8 lab=dac_b[4]}
C {ipin.sym} -320 2880 0 0 {name=p9 lab=dac_b[5]}
C {ipin.sym} -320 3360 0 0 {name=p10 lab=dac_b[6]}
C {ipin.sym} -320 3840 0 0 {name=p11 lab=dac_b[7]}
C {ipin.sym} -320 4320 0 0 {name=p12 lab=dac_b[8]}
C {ipin.sym} -320 4800 0 0 {name=p13 lab=dac_b[9]}
C {iopin.sym} 1920 480 0 0 {name=p14 lab=b0}
C {iopin.sym} 1920 960 0 0 {name=p15 lab=b1}
C {iopin.sym} 1920 1440 0 0 {name=p16 lab=b2}
C {iopin.sym} 1920 1920 0 0 {name=p17 lab=b3}
C {iopin.sym} 1920 2400 0 0 {name=p18 lab=b4}
C {iopin.sym} 1920 2880 0 0 {name=p19 lab=b5}
C {iopin.sym} 1920 3360 0 0 {name=p20 lab=b6}
C {iopin.sym} 1920 3840 0 0 {name=p21 lab=b7}
C {iopin.sym} 1920 4320 0 0 {name=p22 lab=b8}
C {iopin.sym} 1920 4800 0 0 {name=p23 lab=b9}
C {iopin.sym} 1920 5280 0 0 {name=p24 lab=bd}
