v {xschem version=3.4.8RC file_version=1.3}
G {}
K {}
V {}
S {}
F {}
E {}
T {input_switches -- the switches that hold the array's bottom plates at the sampled input, and let go of them second.} -180 -380 0 0 0.4 0.4 {}
T {Each branch is a transmission gate: an NMOS alone cannot pass the top of the input range,
and the PMOS does nothing in the bottom half. Each is this many copies of one unit device,
not one wide device -- so every branch settles with the same time constant. See sim/input_switches.py.} -180 -340 0 0 0.25 0.25 {}
N -180 160 2720 160 {}
C {iopin.sym} -180 160 0 0 {name=pvs lab=vs}
C {sky130_fd_pr/nfet_01v8.sym} 0 0 0 0 {name=in0 W=0.5 L=0.15 nf=1 mult=1 m=1}
N 20 -30 20 -140 {}
N 20 30 20 160 {}
C {lab_pin.sym} -20 0 0 0 {name=lin0g lab=phi_bot}
C {lab_pin.sym} 20 0 0 0 {name=lin0b lab=vss}
C {sky130_fd_pr/pfet_01v8.sym} 100 0 2 1 {name=inp0 W=1 L=0.15 nf=1 mult=1 m=1}
N 120 -30 120 -140 {}
N 120 30 120 160 {}
C {lab_pin.sym} 80 0 0 0 {name=linp0g lab=phi_bot_n}
C {lab_pin.sym} 120 0 0 0 {name=linp0b lab=vdd}
N 20 -140 120 -140 {}
N 20 -140 20 -260 {}
C {iopin.sym} 20 -260 0 0 {name=p0 lab=b0}
T {bit 0
1 unit} -20 190 0 0 0.25 0.25 {}
C {sky130_fd_pr/nfet_01v8.sym} 260 0 0 0 {name=in1 W=0.5 L=0.15 nf=1 mult=2 m=2}
N 280 -30 280 -140 {}
N 280 30 280 160 {}
C {lab_pin.sym} 240 0 0 0 {name=lin1g lab=phi_bot}
C {lab_pin.sym} 280 0 0 0 {name=lin1b lab=vss}
C {sky130_fd_pr/pfet_01v8.sym} 360 0 2 1 {name=inp1 W=1 L=0.15 nf=1 mult=2 m=2}
N 380 -30 380 -140 {}
N 380 30 380 160 {}
C {lab_pin.sym} 340 0 0 0 {name=linp1g lab=phi_bot_n}
C {lab_pin.sym} 380 0 0 0 {name=linp1b lab=vdd}
N 280 -140 380 -140 {}
N 280 -140 280 -260 {}
C {iopin.sym} 280 -260 0 0 {name=p1 lab=b1}
T {bit 1
2 units} 240 190 0 0 0.25 0.25 {}
C {sky130_fd_pr/nfet_01v8.sym} 520 0 0 0 {name=in2 W=0.5 L=0.15 nf=1 mult=4 m=4}
N 540 -30 540 -140 {}
N 540 30 540 160 {}
C {lab_pin.sym} 500 0 0 0 {name=lin2g lab=phi_bot}
C {lab_pin.sym} 540 0 0 0 {name=lin2b lab=vss}
C {sky130_fd_pr/pfet_01v8.sym} 620 0 2 1 {name=inp2 W=1 L=0.15 nf=1 mult=4 m=4}
N 640 -30 640 -140 {}
N 640 30 640 160 {}
C {lab_pin.sym} 600 0 0 0 {name=linp2g lab=phi_bot_n}
C {lab_pin.sym} 640 0 0 0 {name=linp2b lab=vdd}
N 540 -140 640 -140 {}
N 540 -140 540 -260 {}
C {iopin.sym} 540 -260 0 0 {name=p2 lab=b2}
T {bit 2
4 units} 500 190 0 0 0.25 0.25 {}
C {sky130_fd_pr/nfet_01v8.sym} 780 0 0 0 {name=in3 W=0.5 L=0.15 nf=1 mult=8 m=8}
N 800 -30 800 -140 {}
N 800 30 800 160 {}
C {lab_pin.sym} 760 0 0 0 {name=lin3g lab=phi_bot}
C {lab_pin.sym} 800 0 0 0 {name=lin3b lab=vss}
C {sky130_fd_pr/pfet_01v8.sym} 880 0 2 1 {name=inp3 W=1 L=0.15 nf=1 mult=8 m=8}
N 900 -30 900 -140 {}
N 900 30 900 160 {}
C {lab_pin.sym} 860 0 0 0 {name=linp3g lab=phi_bot_n}
C {lab_pin.sym} 900 0 0 0 {name=linp3b lab=vdd}
N 800 -140 900 -140 {}
N 800 -140 800 -260 {}
C {iopin.sym} 800 -260 0 0 {name=p3 lab=b3}
T {bit 3
8 units} 760 190 0 0 0.25 0.25 {}
C {sky130_fd_pr/nfet_01v8.sym} 1040 0 0 0 {name=in4 W=0.5 L=0.15 nf=1 mult=16 m=16}
N 1060 -30 1060 -140 {}
N 1060 30 1060 160 {}
C {lab_pin.sym} 1020 0 0 0 {name=lin4g lab=phi_bot}
C {lab_pin.sym} 1060 0 0 0 {name=lin4b lab=vss}
C {sky130_fd_pr/pfet_01v8.sym} 1140 0 2 1 {name=inp4 W=1 L=0.15 nf=1 mult=16 m=16}
N 1160 -30 1160 -140 {}
N 1160 30 1160 160 {}
C {lab_pin.sym} 1120 0 0 0 {name=linp4g lab=phi_bot_n}
C {lab_pin.sym} 1160 0 0 0 {name=linp4b lab=vdd}
N 1060 -140 1160 -140 {}
N 1060 -140 1060 -260 {}
C {iopin.sym} 1060 -260 0 0 {name=p4 lab=b4}
T {bit 4
16 units} 1020 190 0 0 0.25 0.25 {}
C {sky130_fd_pr/nfet_01v8.sym} 1300 0 0 0 {name=in5 W=0.5 L=0.15 nf=1 mult=32 m=32}
N 1320 -30 1320 -140 {}
N 1320 30 1320 160 {}
C {lab_pin.sym} 1280 0 0 0 {name=lin5g lab=phi_bot}
C {lab_pin.sym} 1320 0 0 0 {name=lin5b lab=vss}
C {sky130_fd_pr/pfet_01v8.sym} 1400 0 2 1 {name=inp5 W=1 L=0.15 nf=1 mult=32 m=32}
N 1420 -30 1420 -140 {}
N 1420 30 1420 160 {}
C {lab_pin.sym} 1380 0 0 0 {name=linp5g lab=phi_bot_n}
C {lab_pin.sym} 1420 0 0 0 {name=linp5b lab=vdd}
N 1320 -140 1420 -140 {}
N 1320 -140 1320 -260 {}
C {iopin.sym} 1320 -260 0 0 {name=p5 lab=b5}
T {bit 5
32 units} 1280 190 0 0 0.25 0.25 {}
C {sky130_fd_pr/nfet_01v8.sym} 1560 0 0 0 {name=in6 W=0.5 L=0.15 nf=1 mult=64 m=64}
N 1580 -30 1580 -140 {}
N 1580 30 1580 160 {}
C {lab_pin.sym} 1540 0 0 0 {name=lin6g lab=phi_bot}
C {lab_pin.sym} 1580 0 0 0 {name=lin6b lab=vss}
C {sky130_fd_pr/pfet_01v8.sym} 1660 0 2 1 {name=inp6 W=1 L=0.15 nf=1 mult=64 m=64}
N 1680 -30 1680 -140 {}
N 1680 30 1680 160 {}
C {lab_pin.sym} 1640 0 0 0 {name=linp6g lab=phi_bot_n}
C {lab_pin.sym} 1680 0 0 0 {name=linp6b lab=vdd}
N 1580 -140 1680 -140 {}
N 1580 -140 1580 -260 {}
C {iopin.sym} 1580 -260 0 0 {name=p6 lab=b6}
T {bit 6
64 units} 1540 190 0 0 0.25 0.25 {}
C {sky130_fd_pr/nfet_01v8.sym} 1820 0 0 0 {name=in7 W=0.5 L=0.15 nf=1 mult=128 m=128}
N 1840 -30 1840 -140 {}
N 1840 30 1840 160 {}
C {lab_pin.sym} 1800 0 0 0 {name=lin7g lab=phi_bot}
C {lab_pin.sym} 1840 0 0 0 {name=lin7b lab=vss}
C {sky130_fd_pr/pfet_01v8.sym} 1920 0 2 1 {name=inp7 W=1 L=0.15 nf=1 mult=128 m=128}
N 1940 -30 1940 -140 {}
N 1940 30 1940 160 {}
C {lab_pin.sym} 1900 0 0 0 {name=linp7g lab=phi_bot_n}
C {lab_pin.sym} 1940 0 0 0 {name=linp7b lab=vdd}
N 1840 -140 1940 -140 {}
N 1840 -140 1840 -260 {}
C {iopin.sym} 1840 -260 0 0 {name=p7 lab=b7}
T {bit 7
128 units} 1800 190 0 0 0.25 0.25 {}
C {sky130_fd_pr/nfet_01v8.sym} 2080 0 0 0 {name=in8 W=0.5 L=0.15 nf=1 mult=256 m=256}
N 2100 -30 2100 -140 {}
N 2100 30 2100 160 {}
C {lab_pin.sym} 2060 0 0 0 {name=lin8g lab=phi_bot}
C {lab_pin.sym} 2100 0 0 0 {name=lin8b lab=vss}
C {sky130_fd_pr/pfet_01v8.sym} 2180 0 2 1 {name=inp8 W=1 L=0.15 nf=1 mult=256 m=256}
N 2200 -30 2200 -140 {}
N 2200 30 2200 160 {}
C {lab_pin.sym} 2160 0 0 0 {name=linp8g lab=phi_bot_n}
C {lab_pin.sym} 2200 0 0 0 {name=linp8b lab=vdd}
N 2100 -140 2200 -140 {}
N 2100 -140 2100 -260 {}
C {iopin.sym} 2100 -260 0 0 {name=p8 lab=b8}
T {bit 8
256 units} 2060 190 0 0 0.25 0.25 {}
C {sky130_fd_pr/nfet_01v8.sym} 2340 0 0 0 {name=in9 W=0.5 L=0.15 nf=1 mult=512 m=512}
N 2360 -30 2360 -140 {}
N 2360 30 2360 160 {}
C {lab_pin.sym} 2320 0 0 0 {name=lin9g lab=phi_bot}
C {lab_pin.sym} 2360 0 0 0 {name=lin9b lab=vss}
C {sky130_fd_pr/pfet_01v8.sym} 2440 0 2 1 {name=inp9 W=1 L=0.15 nf=1 mult=512 m=512}
N 2460 -30 2460 -140 {}
N 2460 30 2460 160 {}
C {lab_pin.sym} 2420 0 0 0 {name=linp9g lab=phi_bot_n}
C {lab_pin.sym} 2460 0 0 0 {name=linp9b lab=vdd}
N 2360 -140 2460 -140 {}
N 2360 -140 2360 -260 {}
C {iopin.sym} 2360 -260 0 0 {name=p9 lab=b9}
T {bit 9
512 units} 2320 190 0 0 0.25 0.25 {}
C {sky130_fd_pr/nfet_01v8.sym} 2600 0 0 0 {name=ind W=0.5 L=0.15 nf=1 mult=1 m=1}
N 2620 -30 2620 -140 {}
N 2620 30 2620 160 {}
C {lab_pin.sym} 2580 0 0 0 {name=lindg lab=phi_bot}
C {lab_pin.sym} 2620 0 0 0 {name=lindb lab=vss}
C {sky130_fd_pr/pfet_01v8.sym} 2700 0 2 1 {name=inpd W=1 L=0.15 nf=1 mult=1 m=1}
N 2720 -30 2720 -140 {}
N 2720 30 2720 160 {}
C {lab_pin.sym} 2680 0 0 0 {name=linpdg lab=phi_bot_n}
C {lab_pin.sym} 2720 0 0 0 {name=linpdb lab=vdd}
N 2620 -140 2720 -140 {}
N 2620 -140 2620 -260 {}
C {iopin.sym} 2620 -260 0 0 {name=p10 lab=bd}
T {dummy
1 unit} 2580 190 0 0 0.25 0.25 {}
C {ipin.sym} -180 -220 0 0 {name=pphi_bot lab=phi_bot}
C {ipin.sym} -180 -180 0 0 {name=pphi_bot_n lab=phi_bot_n}
C {iopin.sym} -180 -140 0 0 {name=pvdd lab=vdd}
C {iopin.sym} -180 -100 0 0 {name=pvss lab=vss}
