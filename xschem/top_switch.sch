v {xschem version=3.4.8RC file_version=1.3}
G {}
K {}
V {}
S {}
F {}
E {}
T {top_switch -- the switch that returns the array's top plate to vcm.} -220 -300 0 0 0.4 0.4 {}
T {This SHEET draws the netlist's own construction: wider than the models' bin,
so parallel single-finger devices (m=2) and not one multi-finger device.
The LAYOUT is one 8 um finger and is not a copy of this -- see docs/switch-layout.md.
Both answer to the netlist, not to each other; netgen's parallel reduction is the tie.} -220 -260 0 0 0.25 0.25 {}
C {sky130_fd_pr/nfet_01v8.sym} 0 0 0 0 {name=top W=4 L=0.15 nf=1 mult=2 m=2}
N 20 -30 20 -180 {}
C {iopin.sym} 20 -180 0 0 {name=ptop lab=top}
N 20 30 20 180 {}
C {iopin.sym} 20 180 0 0 {name=pvcm lab=vcm}
N -220 0 -20 0 {}
C {ipin.sym} -220 0 0 0 {name=pphi_top lab=phi_top}
C {lab_pin.sym} 20 0 0 0 {name=lbulk lab=vss}
C {iopin.sym} -220 200 0 0 {name=pvss lab=vss}
