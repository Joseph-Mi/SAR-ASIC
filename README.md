# SAR-ASIC

Successive-approximation-register ADC: RTL, verification, system models, and
physical design monorepo.

## Layout

Deliberately not listed here. Paths change, and a layout table is the first
thing to go stale without anyone noticing. The layers and which may import
which are declared in a test that `make lint` runs;
[docs/architecture.md](docs/architecture.md) explains them.

Coding rules live in [STYLE.md](STYLE.md). Read it before writing RTL.

Order of work is golden model -> tests -> RTL, and it is not optional.
STYLE.md's "Order of work" explains why.

## Setup

Everything runs in the **IIC-OSIC-TOOLS** container, pinned by dated tag in
`versions.env` — never `latest`. It ships the sky130A PDK plus Verilator,
cocotb, Yosys, xschem, ngspice, magic, KLayout, and netgen, so there is no venv
and no per-tool install.

On a machine that already has Docker, `make`, and git:

```bash
make designinit   # point the container's startup hook at pdk.env (once)
make doctor       # is this host ready? names what is missing if not
make container    # clone helpers at the pinned tag, then start the container
make shell        # bash inside it, at this design
```

`pdk.env` holds the sky130A selection and is the source of truth for it; the
image otherwise defaults to a different PDK. See
[docs/environment.md](docs/environment.md#pdk-selection).

`make container` clones `iic-osic-tools` beside this repo at the pinned tag if it
is missing, and verifies the tag if it is already there, so the helper scripts
and the image cannot drift apart unnoticed. Do not clone it by hand. That
checkout is read-only to us — make will refuse to move it and will print the
command instead.

From a bare machine, the one-time host bootstrap — WSL2, Docker Engine, `make` —
is in **[docs/environment.md](docs/environment.md)**. Those are the only steps
that are not a make target, because they need `sudo` and a restart.

Verilator has no native Windows build, so the container (or WSL2) is the only
place the suite actually runs. The Windows checkout is for editing and git.

The container already has the Python pins. `make image` builds the pinned tool
image plus `requirements.txt` and `make container` starts that, so the versions
in that file are installed rather than merely written down. `make check-tools`
fails if what is installed has drifted from it, and `make doctor` fails if the
running container was created from a different image.

Native tool versions are recorded in [docs/tool-versions.md](docs/tool-versions.md);
`make check-tools` enforces them.

How the Python models fit together, and the physics under them, is in
[docs/model.md](docs/model.md). How a SAR converts at the level of charge on a
capacitor, walked through by hand, is in [docs/sar-primer.md](docs/sar-primer.md).

How the tile is divided between the digital macro and the analog block, and the
`DIE_AREA` that follows from it, is in [docs/floorplan.md](docs/floorplan.md).
Why the converter is single-ended with conventional switching, what each analog
pin is for, and how the single-ended top plate is protected, is in
[docs/topology.md](docs/topology.md).

What the comparator is, why its tail is a switch rather than a current
source, and what its noise costs the converter, is in
[docs/comparator.md](docs/comparator.md).

Which description of a circuit is the authored one, which are produced from it,
and the three points where that moves, is in
[docs/authority.md](docs/authority.md).

What a licensed simulator would add to the digital half, why it gates nothing,
and the order to take it in, is in
[docs/verification-tools.md](docs/verification-tools.md).

The analog side of the workflow — reaching the noVNC desktop, xschem, ngspice,
and the disposable experiments under `sandbox/` — is in
[docs/sandbox.md](docs/sandbox.md). None of it is a make target.

## Running

`make` is the entry point. `make` alone prints the target list.

```bash
make container           # start the container; make shell to get into it
make model               # validate golden models -- do this first
make verify-unit         # cocotb unit tests
make show-loop           # run the closed loop and draw it -> build/show/
make verify              # model, then every verification level in order
make lint                # verilator + verible + yosys structural check + ruff + layers
make format              # rewrite Verilog and Python in canonical style
make format-check        # read-only; what CI runs
make clean
```

Flags: `WAVES=1 make verify-unit` dumps FST into `build/sim/<top>/`.

Hardening is ours. An analog tile is submitted as finished GDS, so TinyTapeout
synthesizes nothing on our behalf
([analog specs](https://tinytapeout.com/specs/analog/)): the digital macro is
hardened by LibreLane from the pinned container, and that run is what gets
fabricated. What is deterministic without placing anything -- inferred latches,
combinational loops, multiple drivers, undriven nets -- is a
`yosys check -assert` pass inside `make lint-rtl`.

Testbenches use cocotb's Python runner rather than cocotb Makefiles, so `make`
is not required. Each `test_*.py` holds both its `@cocotb.test()` coroutines and
a pytest entry point that builds the DUT.

`hdl/verification/unit/tb_smoke/` is a toolchain check, not part of the design —
delete it once real RTL has tests.
