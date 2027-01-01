# Build entry point for SAR-ASIC.
#
# The IIC-OSIC-TOOLS container supplies verilator, yosys, verible, cocotb, and
# the sky130A PDK. See README.md.
#
# The container is a DOOR, not a build dependency. Only `container` and `shell`
# reach for it (via `osic-tools` -> `doctor`); every digital target -- model,
# lint, format, verify -- runs against whatever is on PATH. That is why CI runs
# them with no container at all, and why a digital-only contributor never needs
# Docker or the helper repo. Keep it that way: do not add `doctor` or
# `osic-tools` as a prerequisite of anything below.
#
# `make` on its own prints help and changes nothing.

.DEFAULT_GOAL := help

# Native tool versions. Also sourced by CI.
include versions.env

# python3, not python: PEP 394 requires only the versioned name, so a host
# without python-is-python3 has no `python` for any target to run against.
PYTHON       ?= python3
VERILATOR    ?= verilator
VERILATOR_COV ?= verilator_coverage
RUFF         ?= ruff
YOSYS        ?= yosys
VERIBLE_FMT  ?= verible-verilog-format
VERIBLE_LINT ?= verible-verilog-lint
VERIBLE_LINT_FLAGS ?= --rules_config=hdl/lint/verible.rules

# Container. DESIGNS is bind-mounted to /foss/designs, so it must be the PARENT
# of this repo -- that is what puts us at /foss/designs/$(DESIGN_NAME) inside.
# An exported DESIGNS in the environment wins, which is what you want if you also
# run the start scripts by hand.
# OSIC_TOOLS_DIR assumes a sibling checkout but is an override: point it
# anywhere with `make container OSIC_TOOLS_DIR=/path/to/iic-osic-tools`, or
# export it. Nothing else in this file depends on that layout.
OSIC_TOOLS_URL   := https://github.com/iic-jku/iic-osic-tools.git
OSIC_TOOLS_DIR   ?= $(abspath $(CURDIR)/../iic-osic-tools)
OSIC_START_SCRIPT = $(OSIC_TOOLS_DIR)/start_vnc.sh
DESIGNS        ?= $(abspath $(CURDIR)/..)
DESIGN_NAME    := $(notdir $(CURDIR))
CONTAINER_NAME ?= iic-osic-tools_xvnc_uid_$(shell id -u)

# The base is what versions.env pins; what the container actually runs is that
# base plus requirements.txt, built by `make image`. Both names are spelled out
# here rather than left to the start script's defaults, because that script
# defaults the tag to `latest` -- and a container created once from `latest` is
# then reused forever, since starting an existing one never re-reads the image it
# came from.
OSIC_REGISTRY ?= docker.io
OSIC_USER     ?= hpretl
OSIC_IMAGE    ?= iic-osic-tools
BASE_IMAGE    := $(OSIC_REGISTRY)/$(OSIC_USER)/$(OSIC_IMAGE):$(OSIC_TOOLS_TAG)
IMAGE_USER    ?= sar-asic
IMAGE         := $(IMAGE_USER)/$(OSIC_IMAGE):$(OSIC_TOOLS_TAG)
DOCKERFILE    := docker/Dockerfile

# Comparing what an existing container was created from is the only way the pin
# means anything once one exists.
CHECK_CONTAINER_IMAGE = \
  from=$$(docker inspect -f '{{.Config.Image}}' $(CONTAINER_NAME) 2>/dev/null || true); \
  if [ -n "$$from" ] && [ "$$from" != "$(IMAGE)" ]; then \
    echo "$(CONTAINER_NAME) was created from $$from, not $(IMAGE)."; \
    echo "Starting it again keeps that toolchain, whatever the pin says."; \
    echo "Remove it and let make recreate it:"; \
    echo "    docker rm -f $(CONTAINER_NAME)"; \
    exit 1; \
  fi

# The container sources exactly one fixed path at shell start, and it lives
# outside any repo. So $(DESIGNS)/.designinit is reduced to a shim that sources
# pdk.env from this repo: the settings stay under git, reviewable and visible to
# anyone who clones, and the out-of-repo file never needs editing again.
# noVNC reads the password from the query string, so the URL can be clicked
# straight through. Set OPEN=0 to print it without launching a browser.
VNC_PW          ?= abc123
OPEN            ?= 1
DESIGNINIT      := $(DESIGNS)/.designinit
DESIGNINIT_MARK := managed by make designinit

RTL_DIR   := hdl/rtl
REF_DIR   := reference
MODEL_DIR := model
STUDY_DIR := studies
TECH_DIR  := tech
FIG_DIR   := figures
VERIF_DIR := hdl/verification
SIM_DIR   := sim
BUILD_DIR := build
COVERAGE_DIR := $(BUILD_DIR)/coverage
WAIVERS   := hdl/lint/waivers.vlt

RTL_SOURCES := $(shell find $(RTL_DIR) -name '*.v' 2>/dev/null)
RTL_SEARCH  := $(addprefix -y ,$(sort $(dir $(RTL_SOURCES))))
# Formal properties are SystemVerilog, bound to the design from outside. They
# are formatted with the design and proved by their own target, never linted
# as if they were a module that has to synthesise.
FORMAL_SOURCES := $(shell find $(VERIF_DIR)/formal -name '*.sv' 2>/dev/null)

# A generated header carries the register map's derived values, so the include
# path has to reach the RTL tree. Only Verilator needs telling: yosys resolves
# an include against the file that asked for it.
RTL_INCLUDE := $(addprefix -I,$(sort $(dir $(RTL_SOURCES))))

# -y lets Verilator resolve submodules by filename, so each file is linted
# standalone as its own top and uninstantiated modules still get checked.
# This relies on file name matching module name.
VERILATOR_LINT := $(VERILATOR) --lint-only -Wall --timescale 1ns/1ps \
  $(RTL_SEARCH) $(RTL_INCLUDE) $(WAIVERS)

YOSYS_CHECK := read_verilog $(RTL_SOURCES); hierarchy -check -auto-top; proc; opt_clean; check -assert

# pytest exits 5 when it collects nothing. Empty directories are normal during
# bring-up, so that is a warning; any other non-zero status is a real failure.
ALLOW_EMPTY = s=$$?; if [ $$s -eq 5 ]; then echo "WARNING: no tests collected"; else exit $$s; fi

# What the levels that simulate circuits are run with. A test there is minutes
# long and silent while it works, and the default progress line is one
# character per test, printed only once its whole file is over -- so a run
# gives no sign of which test it is in, and a solver that has wedged looks
# exactly like one still working. `-v` names each test as it starts, the live
# log carries the heartbeat each simulation prints while it runs, and the
# durations say afterwards which tests the time went to. Emptying this on the
# command line is what turns a level quiet again: a live log on at any level
# makes pytest name every test, so PYTEST_ARGS cannot undo it from behind.
PYTEST_LOUD := -v --log-cli-level=INFO --durations=25

# A run that costs an hour leaves a record of what it spent the hour on, with
# a duration per test, rather than only the lines that happened to scroll past.
PYTEST_REPORT = --junitxml=$(BUILD_DIR)/verify/$@.xml

## help: list available targets
help:
	@echo "SAR-ASIC targets:"
	@grep -hE '^## ' $(MAKEFILE_LIST) | sed 's/## /  /'
	@echo ""
	@echo "Flags:  WAVES=1  dump FST into $(BUILD_DIR)/sim/<top>/"

## doctor: check host prerequisites -- run this first on a new machine
doctor:
	@command -v git >/dev/null || { echo "git not found -- see docs/environment.md"; exit 1; }
	@command -v docker >/dev/null || { echo "docker not found -- see docs/environment.md"; exit 1; }
	@docker info >/dev/null 2>&1 || { echo "docker daemon unreachable: is it running, and are you in the docker group? -- see docs/environment.md"; exit 1; }
	@[ -d "$(DESIGNS)/$(DESIGN_NAME)" ] || { echo "DESIGNS=$(DESIGNS) does not contain $(DESIGN_NAME); the container would mount an empty tree"; exit 1; }
	@[ -r "$(CURDIR)/pdk.env" ] || { echo "pdk.env is missing from this repo"; exit 1; }
	@grep -qsF '$(DESIGNINIT_MARK)' "$(DESIGNINIT)" || { \
	  echo "$(DESIGNINIT) does not source $(DESIGN_NAME)/pdk.env."; \
	  echo "The image defaults to PDK=ihp-sg13g2, so magic, ngspice and KLayout"; \
	  echo "would silently load the wrong technology and report no error."; \
	  echo "Fix with:  make designinit"; \
	  exit 1; \
	}
	@$(CHECK_CONTAINER_IMAGE)
	@echo "host OK -- DESIGNS=$(DESIGNS), PDK from $(DESIGN_NAME)/pdk.env"

# We read the helper scripts and never write them. A missing checkout is created
# at the pinned tag -- there is nothing there to clobber. An existing checkout is
# only ever *verified*: if it has drifted off the pin, say so and stop rather
# than moving someone else's working tree underneath them.
# Writes one file outside the repo, and only that file: a shim with no settings
# in it. Anything it does not recognise as its own is left alone rather than
# overwritten -- the designs directory is shared with sibling projects.
## designinit: point the container's startup hook at pdk.env (idempotent)
designinit:
	@if [ -e "$(DESIGNINIT)" ] && ! grep -qsF '$(DESIGNINIT_MARK)' "$(DESIGNINIT)"; then \
	  echo "$(DESIGNINIT) exists and was not written by this repo."; \
	  echo "Refusing to overwrite it. Add this line to it yourself:"; \
	  echo '    [ -r "$$DESIGNS/$(DESIGN_NAME)/pdk.env" ] && . "$$DESIGNS/$(DESIGN_NAME)/pdk.env"'; \
	  exit 1; \
	fi
	@{ \
	  printf '%s\n' '# $(DESIGN_NAME) PDK hook -- $(DESIGNINIT_MARK). Do not edit.'; \
	  printf '%s\n' '# Settings live in $(DESIGN_NAME)/pdk.env, under git.'; \
	  printf '%s\n' '[ -r "$$DESIGNS/$(DESIGN_NAME)/pdk.env" ] && . "$$DESIGNS/$(DESIGN_NAME)/pdk.env"'; \
	} > "$(DESIGNINIT)"
	@echo "$(DESIGNINIT) -> $(DESIGN_NAME)/pdk.env"

## osic-tools: ensure the helper scripts exist at the tag in versions.env
osic-tools: doctor
	@if [ ! -d "$(OSIC_TOOLS_DIR)/.git" ]; then \
	  echo "cloning iic-osic-tools at $(OSIC_TOOLS_TAG) ..."; \
	  git clone --quiet --branch "$(OSIC_TOOLS_TAG)" $(OSIC_TOOLS_URL) "$(OSIC_TOOLS_DIR)"; \
	fi
	@got=$$(cd "$(OSIC_TOOLS_DIR)" && git describe --tags --always --exact-match 2>/dev/null || echo "<no tag>"); \
	if [ "$$got" != "$(OSIC_TOOLS_TAG)" ]; then \
	  echo "iic-osic-tools is at $$got, but versions.env pins $(OSIC_TOOLS_TAG)."; \
	  echo "The start scripts and the image must match. Fix it yourself -- this"; \
	  echo "repo does not write to that checkout:"; \
	  echo "    git -C $(OSIC_TOOLS_DIR) fetch --tags && git -C $(OSIC_TOOLS_DIR) checkout $(OSIC_TOOLS_TAG)"; \
	  exit 1; \
	fi
	@echo "iic-osic-tools $(OSIC_TOOLS_TAG) at $(OSIC_TOOLS_DIR)"

## image-name: print the image the container runs, so nothing restates it
image-name:
	@echo "$(IMAGE)"

## image: build the pinned image plus requirements.txt -- what the container runs
image:
	docker build --build-arg BASE=$(BASE_IMAGE) -t $(IMAGE) -f $(DOCKERFILE) .
	@base=$$(docker inspect -f '{{.Config.User}}' $(BASE_IMAGE)); \
	 built=$$(docker inspect -f '{{.Config.User}}' $(IMAGE)); \
	 [ "$$base" = "$$built" ] || { \
	   echo "$(IMAGE) runs as '$$built', $(BASE_IMAGE) runs as '$$base'."; \
	   echo "$(DOCKERFILE) must leave the base's own user in place."; \
	   exit 1; \
	 }
	@echo "$(IMAGE) built from $(BASE_IMAGE)"

# start_vnc.sh is interactive for both an already-running container ("press s to
# stop") and an exited one ("press s to start"), and in the exited case it can
# return 0 with nothing running. Handle both states here so restarting is one
# non-interactive command, and only fall through to the script to CREATE a
# container that does not exist yet.
## container: start the pinned container (first run pulls ~20 GB)
container: osic-tools image
	@[ -x "$(OSIC_START_SCRIPT)" ] || { \
	  echo "$(OSIC_START_SCRIPT) is missing or not executable."; \
	  echo "Upstream moved it, or OSIC_TOOLS_DIR points somewhere wrong."; \
	  echo "Override with: make container OSIC_TOOLS_DIR=/path/to/iic-osic-tools"; \
	  exit 1; \
	}
	@$(CHECK_CONTAINER_IMAGE)
	@if [ -n "$$(docker ps -q -f name=$(CONTAINER_NAME))" ]; then \
	  echo "already running"; \
	elif [ -n "$$(docker ps -aq -f name=$(CONTAINER_NAME))" ]; then \
	  echo "container exists but is stopped -- starting it"; \
	  docker start $(CONTAINER_NAME) >/dev/null; \
	  sleep 3; \
	else \
	  DESIGNS="$(DESIGNS)" DOCKER_REGISTRY="" DOCKER_USER="$(IMAGE_USER)" \
	    DOCKER_IMAGE="$(OSIC_IMAGE)" DOCKER_TAG="$(OSIC_TOOLS_TAG)" \
	    "$(OSIC_START_SCRIPT)"; \
	fi
	@port=$$(docker port $(CONTAINER_NAME) 80 2>/dev/null | head -1 | sed 's/.*://'); \
	if [ -z "$$port" ]; then \
	  echo "container is up but port 80 is not published; VNC unavailable"; \
	else \
	  if [ "$$port" = "80" ]; then host=localhost; else host=localhost:$$port; fi; \
	  url="http://$$host/?password=$(VNC_PW)"; \
	  echo "VNC: $$url"; \
	  if [ "$(OPEN)" != "0" ]; then \
	    if command -v wslview >/dev/null 2>&1; then wslview "$$url" >/dev/null 2>&1 || true; \
	    elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$$url" >/dev/null 2>&1 || true; \
	    elif command -v explorer.exe >/dev/null 2>&1; then explorer.exe "$$url" >/dev/null 2>&1 || true; \
	    else echo "(no browser opener found -- open the URL above yourself)"; fi; \
	  fi; \
	fi

## shell: bash inside the running container, at this design
shell: container
	@[ -n "$$(docker ps -q -f name=$(CONTAINER_NAME))" ] || { \
	  echo "$(CONTAINER_NAME) is not running."; \
	  echo "start_vnc.sh offers to start/remove an exited container and exits 0"; \
	  echo "if you decline, so re-run: make container"; \
	  exit 1; \
	}
	@docker exec -it -w /foss/designs/$(DESIGN_NAME) $(CONTAINER_NAME) bash

## tool-versions: print what is actually installed
tool-versions:
	@$(PYTHON) --version
	@$(VERILATOR) --version
	@$(YOSYS) -V
	@$(VERIBLE_FMT) --version | head -1
	@$(RUFF) --version
	@$(PYTHON) -c "import cocotb; print('cocotb', cocotb.__version__)"
	@$(PYTHON) -c "import pytest; print('pytest', pytest.__version__)"

## tool-manifest: record every tool version into docs/tool-manifest.txt
tool-manifest:
	@echo "probing every tool once; one that will not answer is recorded as such"
	@tmp=$$(mktemp) && \
	  OSIC_TOOLS_TAG="$(OSIC_TOOLS_TAG)" sh scripts/tool-manifest.sh > "$$tmp" && \
	  mv "$$tmp" docs/tool-manifest.txt || { rm -f "$$tmp"; exit 1; }
	@echo "wrote docs/tool-manifest.txt"

# Yosys appends build metadata after a '+', so a source build of a release
# tarball and the image's build of the same release report different strings.
# That suffix describes the build, not the release, and the pin names the
# release -- so compare the part before the '+'.
## check-tools: fail unless installed versions match versions.env
check-tools:
	@got=$$($(VERILATOR) --version | awk '{print $$2}'); [ "$$got" = "$(VERILATOR_VERSION)" ] || { echo "verilator: want $(VERILATOR_VERSION), got $$got"; exit 1; }
	@got=$$($(YOSYS) -V | awk '{print $$2}' | cut -d+ -f1); [ "$$got" = "$(YOSYS_VERSION)" ] || { echo "yosys: want $(YOSYS_VERSION), got $$got"; exit 1; }
	@$(VERIBLE_FMT) --version | grep -qF '$(VERIBLE_VERSION)' || { echo "verible: want $(VERIBLE_VERSION), got $$($(VERIBLE_FMT) --version | head -1)"; exit 1; }
	@echo "native tools match versions.env"
	@$(PYTHON) scripts/check-python-pins.py

## format: rewrite Verilog and Python in canonical style
format:
	@if [ -n "$(RTL_SOURCES)$(FORMAL_SOURCES)" ]; then $(VERIBLE_FMT) --inplace $(RTL_SOURCES) $(FORMAL_SOURCES); fi
	$(RUFF) format .
	$(RUFF) check --fix .

## format-check: fail if anything is unformatted (CI uses this, never `format`)
format-check:
	@for f in $(RTL_SOURCES) $(FORMAL_SOURCES); do $(VERIBLE_FMT) $$f | diff -u $$f - || exit 1; done
	$(RUFF) format --check .

## lint: every linter
lint: lint-rtl lint-py

## lint-rtl: verilator lint, verible style lint, yosys structural check
lint-rtl:
	@for f in $(RTL_SOURCES); do echo "lint $$f"; $(VERILATOR_LINT) --top-module $$(basename $$f .v) $$f || exit 1; done
	@if [ -n "$(RTL_SOURCES)" ]; then $(VERIBLE_LINT) $(VERIBLE_LINT_FLAGS) $(RTL_SOURCES); fi
	@if [ -n "$(RTL_SOURCES)" ]; then $(YOSYS) -qp "$(YOSYS_CHECK)"; fi

## lint-py: ruff, the layers every import must run down, and the one style
## 	every figure comes out of
lint-py:
	$(RUFF) check .
	@$(PYTHON) -m pytest tests $(FIG_DIR) -q $(PYTEST_ARGS)

## model: validate the process facts, the golden model, the physics laws
## 	and the studies -- before any RTL
model:
	@$(PYTHON) -m pytest $(TECH_DIR) $(REF_DIR) $(MODEL_DIR) $(STUDY_DIR) $(PYTEST_REPORT) $(PYTEST_ARGS); $(ALLOW_EMPTY)

## regmap: regenerate the firmware register map -- commit the diff
regmap:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR) $(PYTHON) $(REF_DIR)/regmap.py

## info: regenerate info.yaml from the pin map -- commit the diff
info:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR) $(PYTHON) $(REF_DIR)/submission.py

## study: regenerate the mismatch sweep artifact -- commit the diff
## 	ARGS="--gradient 0.01 --out build/studies/grad.txt" for an exploratory run
study:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):$(STUDY_DIR) $(PYTHON) $(STUDY_DIR)/yield_study.py $(ARGS)

## unit: regenerate the unit-capacitor table -- commit the diff
## 	ARGS="--sides 1 2 --out build/studies/sides.txt" for an exploratory run
unit:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):$(STUDY_DIR) $(PYTHON) $(STUDY_DIR)/unit_study.py $(ARGS)

## placement: regenerate the placement sweep -- commit the diff
## 	DD-17's evidence: what a die gradient costs at each placement. Pure
## 	model, no simulator and no PDK tree, so it is about a minute
## 	ARGS="--gradients 0 0.01 --out build/studies/grad.txt" for an exploratory run
placement:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):$(STUDY_DIR) $(PYTHON) $(STUDY_DIR)/placement_study.py $(ARGS)

## noise: regenerate the comparator noise artifact -- commit the diff
noise:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):$(STUDY_DIR) $(PYTHON) $(STUDY_DIR)/noise_study.py $(ARGS)

## offset: regenerate the comparator offset spread -- commit the diff
## 	ARGS="--draws 20 --out build/offset.txt" for an exploratory run
offset:
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/offset.py $(ARGS)

## corners: regenerate the corner acceptance table -- commit the diff
## 	About an hour: every row is a batch of closed-loop conversions with
## 	transistor switches and the controller compiled into the deck. Needs the
## 	PDK, ngspice and verilator
corners:
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/corner_study.py $(ARGS)

## leakage: regenerate the off-switch leakage table -- commit the diff
## 	What an off switch leaks at its worst bias, what the finger split costs
## 	it, and the solver floor it is shown not to follow. Minutes; needs the
## 	PDK and ngspice
leakage:
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/leak_study.py $(ARGS)

## switch-study: regenerate the input switches' drawing study -- commit the diff
## 	What finger width the input switches are drawn at. Six ngspice decks,
## 	about five minutes: one per flavour per corner, every width sharing a
## 	deck because the PDK library costs fifty seconds to load and the
## 	devices cost nothing. Reports which axes can discriminate and which
## 	cannot, and carries the strong-inversion control that makes the
## 	governing rows a measurement rather than the instrument's own slope.
switch-study:
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/switch_study.py $(ARGS)

## thresholds: regenerate the located-threshold table -- commit the diff
## 	Where each code transition actually sits, bisected with the real
## 	controller. Says what the corner acceptance cannot: how large the error
## 	is and what shape it has. Hours; needs the PDK, ngspice and verilator
thresholds:
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/threshold_study.py $(ARGS)

## schematic: regenerate each generated symbol, and each sheet that is still
## 	generated -- commit the diff. A sheet is drawn by hand from its module's
## 	ARRANGEMENT onward, so this leaves those alone and writes what it would
## 	have produced to build/ instead; FORCE=--force throws the drawing away.
## 	Needs the editor and the PDK: it reads each device symbol's own pin
## 	positions, which the two FET flavours do not agree on
schematic:
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/schematic.py $(FORCE)
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/cap_array.py $(FORCE)
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/phase_gen.py $(FORCE)
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/top_switch.py $(FORCE)
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/input_switches.py $(FORCE)
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/dac_switches.py $(FORCE)
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/glue.py $(FORCE)

## figures: draw every figure the model can produce, into build/
figures: plots diagrams floorplan-figure

## measured: draw the committed circuit measurements into build/sim/
## 	The offset spread and the corner acceptance. Reads the artifacts a run
## 	committed rather than re-running them, so these are seconds and the
## 	picture is always of the numbers under review
measured:
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/circuit_plots.py

## phases: draw the generator handing over, into build/show/
## 	VDD=1.8  TEMP=27  CORNER=tt. Runs ngspice against sky130, so it is a
## 	minute rather than seconds
phases:
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/show_phases.py \
	  $(if $(VDD),--vdd $(VDD)) $(if $(TEMP),--temp $(TEMP)) $(if $(CORNER),--corner $(CORNER))

## diagrams: pictures of the conversion, the bounds and the physics
diagrams:
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(STUDY_DIR) $(PYTHON) $(STUDY_DIR)/diagrams.py

## floorplan-figure: draw the tile's floorplan into build/figures/
## 	Every number read at draw time from what measured it: the die and pins
## 	from the vendored DEF, block sizes from each written GDS, the digital
## 	shares from hdl/openlane/area_baseline.txt
floorplan-figure:
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(STUDY_DIR) $(PYTHON) $(STUDY_DIR)/floorplan_diagram.py

## digital-area: measure the digital half per module into a committed baseline
## 	Needs the PDK, so it runs in the container. Pass a hardened run directory
## 	to record its placed area alongside: make digital-area RUN=build/lane2/runs/committed
digital-area: RUN ?=
digital-area:
	@$(PYTHON) hdl/openlane/area_report.py $(RUN)

.PHONY: floorplan-figure digital-area

## plots: draw the committed sweep into build/studies/
plots:
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(STUDY_DIR) $(PYTHON) $(STUDY_DIR)/plots.py

## readme-figures: redraw the four figures the README shows, into docs/img/
## 	Committed, because a README cannot point at a file nobody has. Each one
## 	records the digest of everything it was drawn from, so that
## 	`readme-figures-check` can say when one has gone stale
readme-figures:
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(STUDY_DIR):$(SIM_DIR) $(PYTHON) scripts/readme_figures.py

## readme-figures-check: has anything a committed figure was drawn from moved?
## 	Standard library only -- no plotting stack and no PDK -- so every CI job
## 	can run it. Compares provenance, never pixels: antialiasing moves with
## 	the toolchain and a check that cries wolf is one somebody turns off
readme-figures-check:
	@$(PYTHON) scripts/readme_figures.py --check

.PHONY: readme-figures readme-figures-check

#: The sheets and what each is held to: the comparator's, the array's, the
#: phase generator's and both switch blocks' against the netlists every bench
#: and every closed loop ran, and the tile's against all five of theirs.
#:
#: `test_top_switch.py` was missing from this list from the commit that added
#: that sheet until the input switches' arrived. It still ran, under
#: `verify-analog`, which is all of `sim/` -- so it was covered, and covered
#: inside the eighty-minute simulation step rather than this two-second parse.
#: That is exactly the split this variable exists to make, so a sheet left out
#: of it is not an untested sheet but it is an unheeded one.
SHEET_TESTS = $(SIM_DIR)/tests/test_schematic.py $(SIM_DIR)/tests/test_cap_array.py \
	$(SIM_DIR)/tests/test_phase_gen.py $(SIM_DIR)/tests/test_top_switch.py \
	$(SIM_DIR)/tests/test_input_switches.py $(SIM_DIR)/tests/test_dac_switches.py \
	$(SIM_DIR)/tests/test_top_sheet.py

## verify-schematic: the sheets against the netlists the benches use
## 	seconds, and the only analog check that is: it is a parse and a netlist,
## 	no solver. Split out of verify-analog (which still runs it, being all of
## 	sim/) so that a sheet edited into the wrong circuit says so before the
## 	hour of simulation rather than inside it
verify-schematic:
	@$(PYTHON) -m pytest $(SHEET_TESTS) $(PYTEST_LOUD) $(PYTEST_REPORT) $(PYTEST_ARGS)

LEDGER_TEST = $(TECH_DIR)/tests/test_floorplan.py

## verify-rules: the declared process rules against the PDK's own decks
## 	seconds, like the sheets, and for the same reason: it reads text. It runs
## 	where the process tree is mounted, which is the only place it can -- the
## 	tests skip without one, so `make model` runs them on a bare machine and
## 	checks the arithmetic while this checks the numbers
verify-rules:
	@$(PYTHON) -m pytest $(TECH_DIR) --ignore=$(LEDGER_TEST) $(PYTEST_LOUD) $(PYTEST_REPORT) $(PYTEST_ARGS)

## verify-ledger: the floorplan ledger's footprints against the built GDS
## 	its own target because it reads build products where verify-rules reads
## 	only the process: run it after the *-layout targets. It checks whichever
## 	blocks are built, and skips with none -- a failure under
## 	SAR_REQUIRE_TOOLS. `make model` still runs it on a developer's checkout
verify-ledger:
	@$(PYTHON) -m pytest $(LEDGER_TEST) $(PYTEST_LOUD) $(PYTEST_REPORT) $(PYTEST_ARGS)

## verify-analog: ngspice harness -- tests needing ngspice skip without it
verify-analog:
	@$(PYTHON) -m pytest $(SIM_DIR) $(PYTEST_LOUD) $(PYTEST_REPORT) $(PYTEST_ARGS); $(ALLOW_EMPTY)

## show-loop: run the controller against the analog block and draw it
## 	VIN="0.3 0.95" (volts)  BITS=4  DESIGNED=1 (transistor switches)  ZOOM=1
## 	-> build/show/loop.png, and loop.raw for any ngspice raw viewer
show-loop:
	@PYTHONPATH=$(TECH_DIR):$(FIG_DIR):$(REF_DIR):$(MODEL_DIR):$(SIM_DIR) $(PYTHON) $(SIM_DIR)/show.py \
	  $(if $(VIN),--vin $(VIN)) $(if $(BITS),--bits $(BITS)) \
	  $(if $(DESIGNED),--designed) $(if $(ZOOM),--zoom $(ZOOM))

## verify-unit: cocotb unit tests
verify-unit:
	@$(PYTHON) -m pytest $(VERIF_DIR)/unit $(PYTEST_LOUD) $(PYTEST_REPORT) $(PYTEST_ARGS); $(ALLOW_EMPTY)

## verify-integration: the RTL running the analog block, loop closed
verify-integration:
	@$(PYTHON) -m pytest $(VERIF_DIR)/integration $(PYTEST_LOUD) $(PYTEST_REPORT) $(PYTEST_ARGS); $(ALLOW_EMPTY)

## coverage: how much of the design and of the model the suite actually reaches
coverage: coverage-rtl coverage-py

## coverage-rtl: verilator line, toggle, branch and expression coverage,
## 	merged across every bench that builds the design
coverage-rtl:
	@rm -rf $(COVERAGE_DIR)/rtl $(BUILD_DIR)/sim
	@mkdir -p $(COVERAGE_DIR)
	@RTL_COVERAGE=1 $(PYTHON) -m pytest $(VERIF_DIR)/unit $(VERIF_DIR)/system $(PYTEST_ARGS); $(ALLOW_EMPTY)
	@found=$$(find $(BUILD_DIR)/sim -name '*.dat'); \
	  if [ -z "$$found" ]; then echo "no coverage data: did any bench build?"; exit 1; fi; \
	  $(VERILATOR_COV) --annotate $(COVERAGE_DIR)/rtl --annotate-all $$found

## coverage-py: which lines of the model and the contract the suite reaches
coverage-py:
	@$(PYTHON) -m pytest $(TECH_DIR) $(REF_DIR) $(MODEL_DIR) $(STUDY_DIR) \
	  --cov=$(TECH_DIR) --cov=$(REF_DIR) --cov=$(MODEL_DIR) --cov=$(STUDY_DIR) \
	  --cov-report=term-missing:skip-covered \
	  --cov-report=html:$(COVERAGE_DIR)/python $(PYTEST_ARGS); $(ALLOW_EMPTY)

## verify-formal: prove the control FSM's properties, and that they still bite
verify-formal:
	@$(PYTHON) -m pytest $(VERIF_DIR)/formal $(PYTEST_LOUD) $(PYTEST_REPORT) $(PYTEST_ARGS); $(ALLOW_EMPTY)

## verify-system: full-converter tests (slow)
verify-system:
	@$(PYTHON) -m pytest $(VERIF_DIR)/system $(PYTEST_LOUD) $(PYTEST_REPORT) $(PYTEST_ARGS); $(ALLOW_EMPTY)

## verify: model, then every verification level, in order
# `lint-py` is first because it is the only thing that collects `tests/` and
# `figures/`, and this target did not depend on it -- so the documented
# pre-merge gate ran none of the gates in `tests/`, while the two NARROW
# targets (verify-array, verify-glue) both did.
verify: lint-py model verify-layout verify-rules verify-schematic verify-analog verify-unit verify-formal verify-integration verify-system

## verify-array: the gates a cap-array LAYOUT change can move -- minutes, not hours
#
# `verify` is the gate before a merge and this is the one to iterate on. What
# it leaves out is the circuit benches, and the reason is that they do not
# build the array from drawn geometry: they use `analog.MIM_SIZED`, an ideal
# capacitor valued from the PDK's own expression, so where a plate sits cannot
# reach them. That is worth about two and a half hours a run -- the integration
# stage alone is eighty minutes blind to this.
#
# The reason is asserted, not assumed: `tests/test_verify_scope.py` fails if a
# bench ever starts reading the placement. Run the full `verify` before merging.
verify-array: format-check lint verify-layout model drc-array lvs-array pex-array

## verify-glue: every gate the forced-input glue has, in one command
#
# Ordered so a failure is readable: the block is drawn, then DRC says the
# geometry is drawable, then LVS says it is the circuit -- neither is
# evidence without the other, since a short is one legal polygon to every
# deck -- then the three checks the decks are configured not to ask, then
# the extraction.
#
# `antenna` will fail here while `dac_switches` carries its 2 violations,
# which is the gate working: that block is drawn, so it is asked.
verify-glue: format-check lint model drc-glue lvs-glue antenna density erc pex-glue

## clean: remove generated output
clean:
	rm -rf $(BUILD_DIR) .pytest_cache .ruff_cache
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +

.PHONY: show-loop offset corners thresholds measured phases noise unit placement blocks trunk-physics schematic help doctor designinit osic-tools image image-name container shell tool-versions tool-manifest check-tools format format-check lint lint-rtl lint-py model regmap study plots verify-rules verify-ledger verify-schematic verify-analog verify-unit verify-formal verify-integration verify-system verify verify-array coverage coverage-rtl coverage-py figures diagrams clean

## array-layout: stream the interleaved MiM placement and dummy ring
array-layout:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):layout $(PYTHON) layout/array_gds.py $(ARGS)

## verify-layout: check coordinates and GDS readback against the golden permutation
verify-layout:
	@$(PYTHON) -m pytest layout $(PYTEST_REPORT) $(PYTEST_ARGS)

## drc-array: check the generated placement with Magic and KLayout
drc-array: array-layout
	@sak-drc.sh -b -w $(BUILD_DIR)/layout/drc $(BUILD_DIR)/layout/cap_array.gds

## lvs-array: device LVS -- Magic extracts, xschem netlists, netgen compares
lvs-array: array-layout
	@OUT=$(BUILD_DIR)/lvs GDS=$(BUILD_DIR)/layout/cap_array.gds PYTHON=$(PYTHON) sh scripts/array-lvs.sh

## comparator-layout: place the comparator's devices and ring the two rows
comparator-layout:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):sim:layout $(PYTHON) scripts/comparator-layout.py

## drc-comparator: all five decks on the comparator layout
drc-comparator: comparator-layout
	@sak-drc.sh -b -w $(BUILD_DIR)/cmp/drc $(BUILD_DIR)/layout/strongarm.gds

## pex-comparator: extract the comparator's parasitics -- PEX_R=1 adds resistance.
## 	LVS asks whether the layout is the right circuit; this asks what it added,
## 	so run it after lvs-comparator and not instead of it.
pex-comparator: comparator-layout
	@sh scripts/comparator-pex.sh

## pex-array: extract the capacitor array's parasitics -- CTHRESH=<fF> to sweep.
## 	The top-plate parasitic and the coupling onto it are the two axes DD-16
## 	parked for want of a layout; this is what measures them.
pex-array: array-layout
	@sh scripts/array-pex.sh

## pex-top-switch: extract the top switch's parasitics -- CTHRESH=<fF> to sweep
pex-top-switch: top-switch-layout
	@BLOCK=top_switch GDS=$(BUILD_DIR)/layout/top_switch.gds \
	 OUT=$(BUILD_DIR)/topsw/pex sh scripts/comparator-pex.sh

## pex-input-switch: extract the input switches' parasitics -- PEX_R=1 adds R
## 	The drawn transmission-gate row, which is what the DAC switches will be
## 	drawn as. Two things only an extraction can say, and both gate the DAC
## 	switch block: what a folded binary row costs per branch in parasitic
## 	load, and whether the junction the benches netlist is the junction the
## 	layout has. `w_unit` is 0.5 um and `device_strap` needs 0.780 um of
## 	diffusion, so the width this block is drawn at is the open question.
pex-input-switch: input-switch-layout
	@BLOCK=input_switches GDS=$(BUILD_DIR)/layout/input_switches.gds \
	 OUT=$(BUILD_DIR)/insw/pex sh scripts/comparator-pex.sh

.PHONY: pex-input-switch

## pex-phase-gen: extract the phase generator's parasitics -- PEX_R=1 adds R
## 	The baseline the repack milestone is measured against. DD-11's ordering
## 	is a race of 92-310 ps between two gate lines and every figure for it so
## 	far is schematic-level, with no wire in it at all; this is what puts the
## 	wire in. Area is not the quantity -- per-net C and the skew between
## 	those two lines is -- so repacking has to be judged on this and not on
## 	how much smaller the block got.
pex-phase-gen: phase-gen-layout
	@BLOCK=phase_gen GDS=$(BUILD_DIR)/layout/phase_gen.gds \
	 OUT=$(BUILD_DIR)/phasegen/pex sh scripts/comparator-pex.sh

## phase-gen-pex-table: the committed per-net and per-pair capacitance
## 	Writes studies/output/phase_gen_pex_baseline.txt. This is what a repack of the
## 	router is judged against -- worst_net is what shorter wires buy and
## 	worst_pair is what closer tracks cost, and a repack trades one for the
## 	other rather than simply winning.
phase-gen-pex-table: pex-phase-gen
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):studies $(PYTHON) studies/pex_table.py phase_gen

## pex-tables: rewrite the committed capacitance table of every block
## 	that has been extracted. One reader for all five -- a block's identity
## 	is a value in studies/pex_table.py BLOCKS and its netlist and baseline
## 	paths are derived from it, so the two cannot disagree about which
## 	block they describe. A block not yet extracted is reported and
## 	skipped rather than silently omitted.
pex-tables:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):studies $(PYTHON) studies/pex_table.py

## blocks: sweep block-interleave granularity, extracting every placement
## 	Writes studies/output/block_baseline.txt. Each point draws an array and runs
## 	Magic over it, so this needs the PDK; a few minutes for the ten rows.
blocks:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):layout:$(STUDY_DIR) $(PYTHON) $(STUDY_DIR)/block_study.py

## trunk-physics: fit the trunk parasitic to a track term and a per-unit term
## 	Reads the extractions `make blocks` leaves under build/blocks.
trunk-physics:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):$(STUDY_DIR) $(PYTHON) $(STUDY_DIR)/trunk_physics.py

## lvs-comparator: device LVS -- Magic extracts, xschem netlists, netgen compares
lvs-comparator: comparator-layout
	@OUT=$(BUILD_DIR)/cmp/lvs GDS=$(BUILD_DIR)/layout/strongarm.gds PYTHON=$(PYTHON) sh scripts/comparator-lvs.sh

## input-switch-layout: draw the input switches, folded into segments and
## 	packed into rows. The first block too wide for one row a flavour: the
## 	MSB branch draws as 512 fingers in a cell 246 um wide, so each branch
## 	is split into parallel segments and the rows wrap. Refuses to write a
## 	block that does not fit the analog strip, and DRCs what it wrote.
input-switch-layout:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):sim:layout $(PYTHON) scripts/input-switch-layout.py

## drc-input-switch: all five decks on the input switch block
drc-input-switch: input-switch-layout
	@sak-drc.sh -b -w $(BUILD_DIR)/insw/drc $(BUILD_DIR)/layout/input_switches.gds

## lvs-input-switch: device LVS -- Magic extracts, xschem netlists, netgen compares
lvs-input-switch: input-switch-layout
	@OUT=$(BUILD_DIR)/insw/lvs GDS=$(BUILD_DIR)/layout/input_switches.gds PYTHON=$(PYTHON) sh scripts/input-switch-lvs.sh

## phase-gen-layout: draw the phase generator, two rows ordered by anneal
phase-gen-layout:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):sim:layout $(PYTHON) scripts/phase-gen-layout.py

## lvs-phase-gen: device LVS, the drawn block against its sheet
lvs-phase-gen: phase-gen-layout
	@sh scripts/phase-gen-lvs.sh

## drc-phase-gen: all five decks on the phase generator layout
drc-phase-gen: phase-gen-layout
	@sak-drc.sh -b -w $(BUILD_DIR)/phasegen/drc $(BUILD_DIR)/layout/phase_gen.gds

## glue-layout: draw the forced-input glue -- the fifty-one gates that stand
## 	between `dac_b` and `bit_dac`. Without it ten of the sixteen
## 	digital-to-analog nets have no analog-side port to be routed to
glue-layout:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):sim:layout $(PYTHON) scripts/glue-layout.py

## drc-glue: all five decks on the forced-input glue layout
drc-glue: glue-layout
	@sak-drc.sh -b -w $(BUILD_DIR)/glue/drc $(BUILD_DIR)/layout/glue.gds

## lvs-glue: extract the forced-input glue and compare it with its netlist
lvs-glue: glue-layout
	@PYTHON=$(PYTHON) sh scripts/glue-lvs.sh

## pex-glue: extract the forced-input glue's parasitics -- PEX_R=1 adds R
## 	The block sits between the digital macro's `dac_b` and the DAC
## 	switches' `bit_dac`, so what its wire adds lands on the one boundary
## 	DD-18 reduced to a single number: 4.00 um of gate on every bit. This is
## 	the first measurement of the rename's own contribution to it.
pex-glue: glue-layout
	@BLOCK=glue GDS=$(BUILD_DIR)/layout/glue.gds \
	 OUT=$(BUILD_DIR)/glue/pex sh scripts/comparator-pex.sh

## glue-pex-table: the committed per-net and per-pair capacitance
## 	Writes studies/output/glue_pex_baseline.txt. A repack of this block is judged
## 	on worst_net and worst_pair rather than on area: the gated bus is ten
## 	nets that must stay alike, so a spread between them is the quantity.
glue-pex-table: pex-glue
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):studies $(PYTHON) studies/pex_table.py glue

## dac-switch-layout: draw the DAC switches -- a binary ladder and the
## 	per-branch logic that drives it, in one cell. Two placers, because the
## 	ladder abuts and the logic cannot: see layout/dac_switch_place.py
dac-switch-layout:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):sim:layout $(PYTHON) scripts/dac-switch-layout.py

#: Every block with a drawn layout. One list, so a check added here asks the
#: same blocks as the others and a block added to the tree is not quietly
#: left out of one of them.
DRAWN_BLOCKS = strongarm top_switch phase_gen input_switches dac_switches cap_array glue

#: Which target draws each of those. A map rather than a naming rule, because
#: two of the stems do not match their target: the comparator's GDS is
#: `strongarm.gds`, and the array's target is `array-layout`.
#: `test_every_drawn_block_has_a_target_that_draws_it` holds the two together.
LAYOUT_TARGET_strongarm      = comparator-layout
LAYOUT_TARGET_top_switch     = top-switch-layout
LAYOUT_TARGET_phase_gen      = phase-gen-layout
LAYOUT_TARGET_input_switches = input-switch-layout
LAYOUT_TARGET_dac_switches   = dac-switch-layout
LAYOUT_TARGET_cap_array      = array-layout
LAYOUT_TARGET_glue           = glue-layout

## layouts: draw every block of DRAWN_BLOCKS
## 	So that a gate which loops over them grades the DESIGN rather than
## 	whichever blocks happen to be on disk. CI built three of the seven, so
## 	`antenna`, `density` and `erc` -- the three checks added precisely
## 	because no deck asks them -- were each reporting on three blocks and
## 	saying "not drawn" for the rest, including the one block with real
## 	antenna violations. Measured: 2 s + 11 s + 44 s + 15 s for the four
## 	that were missing, so the coverage was not bought with runtime.
layouts: $(foreach b,$(DRAWN_BLOCKS),$(LAYOUT_TARGET_$(b)))

## check-controls: draw the four layouts built to fail
## 	Each check below refuses to report a pass until the same command has
## 	been seen to report a failure. The controls used to live in gitignored
## 	build/, which made the antenna gate's control a phantom: the script
## 	exits 2 when Magic cannot read its input, and a non-zero exit was read
## 	as "violates, as it must", so on a clean checkout the control passed
## 	because its layout was MISSING -- the very failure a control is for.
check-controls:
	@mkdir -p $(BUILD_DIR)/controls
	@for c in antenna density floating duplicate; do \
	    PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):layout $(PYTHON) \
	        scripts/check-controls.py $$c $(BUILD_DIR)/controls/$$c.gds || exit 1; \
	done

## antenna: Magic's antenna check on every drawn block, graded by the baseline
## 	Never run on this project before 2026-12-26, and not by sak-drc.sh: the
## 	running KLayout decks carry no antenna rule at all and Magic's ten are
## 	reached by a command the DRC flow never issues. The control is a layout
## 	built to violate, so a clean result means the check ran rather than that
## 	nothing was asked.
## 	The verdict is studies/output/antenna_baseline.txt, which records the two known
## 	and unfixed violations in dac_switches -- the one-unit LSB and dummy
## 	branches, whose gate area is 1/512 of the MSB's while the wire reaching
## 	them does not shrink at all. A new violation, a worse ratio, a recorded
## 	row that no longer reproduces, or a block with no log are each red.
antenna: check-controls
	@OUT=$(BUILD_DIR)/controls/antenna GDS=$(BUILD_DIR)/controls/antenna.gds \
	    sh scripts/antenna-check.sh > $(BUILD_DIR)/controls/antenna.out 2>&1; \
	  if [ $$? -eq 0 ]; then \
	    echo "the antenna control passed, so the check is not checking"; exit 1; \
	  elif grep -q "antenna violations in antenna: [1-9]" $(BUILD_DIR)/controls/antenna.out; then \
	    echo "control: $$(grep 'antenna violations' $(BUILD_DIR)/controls/antenna.out)"; \
	  else \
	    echo "the antenna control did not run at all:"; \
	    cat $(BUILD_DIR)/controls/antenna.out; exit 1; \
	  fi
#: The measurement runs for every block and the VERDICT is the baseline's.
#: `antenna-check.sh` fails on any violation at all, which is the right gate
#: for a block with none and the wrong one for a block whose violations are
#: known and recorded: it reports the same red whether the design moved or not.
#: So its status is deliberately dropped here and `antenna-baseline.py` grades
#: the logs instead -- a new violation, a worse ratio, a stale baseline row or
#: a block it cannot find are each a failure.
#:
#: `|| true` is safe only because the grader requires `antennacheck finished`
#: in every block's log. A block that is absent is an error there rather than
#: the "not drawn" line this loop used to print and pass, which is exactly how
#: the two dac_switches violations went unseen while a green gate reported on
#: three blocks of seven.
	@for b in $(DRAWN_BLOCKS); do \
	    OUT=$(BUILD_DIR)/antenna GDS=$(BUILD_DIR)/layout/$$b.gds \
	        sh scripts/antenna-check.sh || true; \
	done; \
	$(PYTHON) scripts/antenna-baseline.py \
	    studies/output/antenna_baseline.txt $(BUILD_DIR)/antenna $(DRAWN_BLOCKS)

## extract-check: ask Magic's extractor the four questions LVS never asks
## 	A duplicate node is one name on two conductors -- an OPEN that the
## 	layout calls a net -- and nothing else here can see it: DRC grades
## 	shapes, and LVS sees it only where the net reaches the schematic, so an
## 	internal one passes. Not `erc`, which is the KLayout decks' floating
## 	metal; sky130 ships no ERC deck at all, so neither is named for one.
extract-check: check-controls
	@OUT=$(BUILD_DIR)/controls/extract GDS=$(BUILD_DIR)/controls/duplicate.gds \
	    sh scripts/extract-check.sh \
	    > $(BUILD_DIR)/controls/extract.out 2>&1; \
	  if [ $$? -eq 0 ]; then \
	    echo "the duplicate-node control passed, so the check is not checking"; \
	    cat $(BUILD_DIR)/controls/extract.out; exit 1; \
	  elif grep -q "extract-check on duplicate: [1-9]" $(BUILD_DIR)/controls/extract.out; then \
	    echo "control: $$(grep 'extract-check on duplicate' $(BUILD_DIR)/controls/extract.out)"; \
	  else \
	    echo "the duplicate-node control did not run at all:"; \
	    cat $(BUILD_DIR)/controls/extract.out; exit 1; \
	  fi
	@bad=""; for b in $(DRAWN_BLOCKS); do \
	    [ -f $(BUILD_DIR)/layout/$$b.gds ] || { echo "$$b: not drawn"; continue; }; \
	    OUT=$(BUILD_DIR)/extract/$$b GDS=$(BUILD_DIR)/layout/$$b.gds \
	        sh scripts/extract-check.sh || bad="$$bad $$b"; \
	done; \
	[ -z "$$bad" ] || { echo "nodes sharing a name in:$$bad"; exit 1; }

## pex-tile: extract the routed tile's parasitics -- PEX_R=1 adds resistance
## 	The inter-block wires are the only parasitics in this design that no
## 	block extraction can see, and two open findings want exactly them: the
## 	`set_load` on `dac_b_o`, whose gate term is measured and whose wire term
## 	is not, and DD-18's ordering race, which is two delays separated by
## 	hundreds of picoseconds with no wire in either figure.
pex-tile:
	@BLOCK=sar_tile_routed GDS=$(BUILD_DIR)/tile/sar_tile_routed.gds \
	 OUT=$(BUILD_DIR)/tile/pex sh scripts/comparator-pex.sh

## density: the maximum metal pattern density, with a stamped boundary
## 	The only density rule answerable at block scope. The minimum -- 35% for
## 	li and metal1..4 -- is measured in a 700 x 700 um window by
## 	magic/check_density.py, which refuses anything smaller than one window;
## 	the whole tile is 334.88 x 225.76 um, so no block and not the tile
## 	either has a minimum-density figure, and fill is chip assembly's.
## 	scripts/density-check.sh carries the reading and the line numbers.
density: check-controls
	@OUT=$(BUILD_DIR)/controls/density GDS=$(BUILD_DIR)/controls/density.gds \
	    sh scripts/density-check.sh > $(BUILD_DIR)/controls/density.out 2>&1; \
	  if [ $$? -eq 0 ]; then \
	    echo "the density control passed, so the check is not checking"; exit 1; \
	  elif grep -q "density violations in density: [1-9]" $(BUILD_DIR)/controls/density.out; then \
	    echo "control: $$(grep 'm1  ' $(BUILD_DIR)/controls/density.out) -> fires"; \
	  else \
	    echo "the density control did not run at all:"; \
	    cat $(BUILD_DIR)/controls/density.out; exit 1; \
	  fi
	@bad=""; for b in $(DRAWN_BLOCKS); do \
	    [ -f $(BUILD_DIR)/layout/$$b.gds ] || { echo "$$b: not drawn"; continue; }; \
	    echo "== $$b =="; \
	    OUT=$(BUILD_DIR)/density/$$b GDS=$(BUILD_DIR)/layout/$$b.gds \
	        sh scripts/density-check.sh || bad="$$bad $$b"; \
	done; \
	[ -z "$$bad" ] || { echo "density violations in:$$bad"; exit 1; }

## erc: the floating-metal rules, which default to off and have never run
## 	Magic 8.3 has no `erc` command and netgen has no ERC mode; what this
## 	toolchain has is nwell.4 and LU.2/LU.3 inside Magic's drc(full), which
## 	make drc-* already runs, and m1.x..m5.x in the KLayout deck, which sit
## 	behind -rd floating_met=true and nothing here has ever set.
erc: check-controls
	@OUT=$(BUILD_DIR)/controls/erc GDS=$(BUILD_DIR)/controls/floating.gds \
	    sh scripts/erc-check.sh > $(BUILD_DIR)/controls/erc.out 2>&1; \
	  if [ $$? -eq 0 ]; then \
	    echo "the floating-metal control passed, so the check is not checking"; exit 1; \
	  elif grep -q "floating-metal violations in floating: [1-9]" $(BUILD_DIR)/controls/erc.out; then \
	    echo "control: $$(grep 'floating-metal violations' $(BUILD_DIR)/controls/erc.out)"; \
	  else \
	    echo "the floating-metal control did not run at all:"; \
	    cat $(BUILD_DIR)/controls/erc.out; exit 1; \
	  fi
	@bad=""; for b in $(DRAWN_BLOCKS); do \
	    [ -f $(BUILD_DIR)/layout/$$b.gds ] || { echo "$$b: not drawn"; continue; }; \
	    OUT=$(BUILD_DIR)/erc/$$b GDS=$(BUILD_DIR)/layout/$$b.gds \
	        sh scripts/erc-check.sh || bad="$$bad $$b"; \
	done; \
	[ -z "$$bad" ] || { echo "erc violations in:$$bad"; exit 1; }

## drc-dac-switch: all five decks on the DAC switch block
drc-dac-switch: dac-switch-layout
	@sak-drc.sh -b -w $(BUILD_DIR)/dacsw/drc $(BUILD_DIR)/layout/dac_switches.gds

## lvs-dac-switch: device LVS -- Magic extracts, xschem netlists, netgen compares
lvs-dac-switch: dac-switch-layout
	@OUT=$(BUILD_DIR)/dacsw/lvs GDS=$(BUILD_DIR)/layout/dac_switches.gds PYTHON=$(PYTHON) sh scripts/dac-switch-lvs.sh

## tile-draft: assemble every drawn block into one tile and measure the fit
## 	Placement only, no inter-block routing: the question is whether the
## 	pieces can coexist, which geometry settles. Built before the DAC's
## 	reshape rather than after it because every floorplan figure so far is
## 	arithmetic on bounding boxes and nothing had ever been placed -- and the
## 	first thing it found is that the six blocks are 100.9% of the strip,
## 	which no packing can beat. Writes build/tile/sar_tile_draft.gds.
tile-draft:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):layout $(PYTHON) scripts/tile-draft.py
## antenna-model: what earns a gate relief, measured on synthetic layouts
## 	Eight one-gate cases through the same antennacheck the tile is graded by,
## 	each held to a documented verdict; two MUST violate. Seconds per case,
## 	against the tile's 89 minutes -- the mechanism is established here and
## 	only the conclusion is checked there.
## 	What it establishes: a junction on the net grants relief and no cell
## 	boundary or nesting depth hides it, but only once the junction is
## 	REACHABLE at the plane being etched. `far` carries a junction and still
## 	violates, because the path to it climbs to met4 while `model partial`
## 	gives plane met3 the metal up to met3 only -- which is the tile's six
## 	violations exactly, and `hop_up` is the repair.
antenna-model:
	@PYTHON=$(PYTHON) sh scripts/antenna-model.sh

## tile-antenna: antenna on the ROUTED TILE -- routes included, macro included
## 	NOT in tile-signoff and not a PR gate: 89 minutes, because the macro's
## 	devices are extracted too. Run it deliberately, like make thresholds.
##
## 	Why the per-block run is not a weaker version of this one. Antenna is a
## 	ROUTING phenomenon -- a conductor collects plasma charge while it is
## 	etched and discharges through whatever is attached -- so the quantity
## 	depends on metal a block does not contain. make antenna checks each
## 	block against its own geometry and is structurally blind to the
## 	inter-block routes, which are the longest conductors on the die.
##
## 	Six violations live only in that gap, all on the glue block's gates.
## 	The block ALONE is clean -- build/antenna/glue.antenna.log reports 0
## 	with "antennacheck finished", so the check ran -- while in the tile the
## 	same gates read 670 to 2071 against a limit of 400, their conductors
## 	being route met3 four micrometres outside the block. They are exposed
## 	because the macro drives them from across the tile, so the gate's only
## 	connection is the route and there is no local drain to bleed into.
##
## 	Graded against studies/output/tile_antenna_baseline.txt, which records
## 	those six as KNOWN AND UNFIXED with the three candidate repairs, plus
## 	the two dac_switches rows that carry over unchanged to six digits --
## 	those are the control that this run measures the same quantity.
tile-antenna:
	@OUT=$(BUILD_DIR)/tileantenna GDS=$(BUILD_DIR)/tile/sar_tile_routed.gds \
	    sh scripts/antenna-check.sh || true
	@$(PYTHON) scripts/antenna-baseline.py \
	    studies/output/tile_antenna_baseline.txt $(BUILD_DIR)/tileantenna sar_tile_routed

## tile-density: the maximum-density deck on the routed tile
## 	Only the MAXIMUM rule, and that is the process's own limit rather than a
## 	choice: sky130A states a minimum of 35% too, but magic/check_density.py
## 	evaluates it in a 700 x 700 um window stepped by 70 um and refuses
## 	anything under ten tiles on a side, while the whole Tiny Tapeout tile is
## 	334.88 x 225.76 um -- under half a window each way. Minimum density is
## 	the shuttle's business at chip assembly, not ours.
tile-density:
	@OUT=$(BUILD_DIR)/tiledensity GDS=$(BUILD_DIR)/tile/sar_tile_routed.gds \
	    sh scripts/density-check.sh

## tile-boundary: does any route weld itself to the hardened macro?
## 	The half tile-lvs cannot reach. It drops sar_top by CELL SELECTION, so
## 	the macro's wires, the analog pads and the glue are ungraded -- and a
## 	route shorting to the macro's own metal is invisible to everything
## 	else: DRC cannot see a short (merged metal is one legal polygon), and
## 	tile-lvs compares against xschem/sar_analog.sch, which has no macro on
## 	it.
##
## 	So the macro is stripped to interconnect -- every conductor kept, all
## 	10,805 transistors gone, which LibreLane's own netgen step already
## 	matched and which nothing here can change -- and union-find over
## 	Magic's .ext grades its 60 pin labels beside the blocks' 100 terminals.
## 	No schematic is needed, which is the point: the far side of the
## 	boundary has no netlist in this repository.
##
## 	Mutation-checked both ways. A met4 bar across the macro edge is
## 	reported as a weld of four nets (it crosses the power straps), and
## 	dropping the met4 label purpose makes the script REFUSE rather than
## 	pass -- without those labels a weld collides with nothing and reads
## 	clean, which is this check's own failure mode.
##
## 	It also grades the two halves connectivity cannot reach, both of them
## 	geometry and neither needing a netlist:
##
## 	  macro identity -- the tile's sar_top against the macro on disk, as a
## 	  digest of each layer's merged geometry. LibreLane already matched
## 	  that macro to its netlist, so this is what makes that verdict
## 	  TRANSFERABLE; without it the tile merely assumes it holds the macro
## 	  that was checked. template.macro_gds records that assumption failing
## 	  once: 70 um against a declared 65, 44 of 60 pins differing.
##
## 	  internal trespass -- foreign metal on the macro's own metal away
## 	  from its pins, which is a weld to a net that has no label for the
## 	  union-find to collide with. The macro carries 1,869 um2 of internal
## 	  met2 in 3,404 pieces to land on.
##
## 	The two are complementary and do NOT substitute for one another, which
## 	was measured: a met4 bar bridging two dac_b pins lies on PIN metal, so
## 	geometry reads a legitimate landing and reports nothing, while the
## 	union-find calls it a weld of four nets. Geometry cannot tell "lands on
## 	pin A" from "bridges pin A to pin B"; connectivity can, and is blind to
## 	the internal case. Mutation-checked: a 0.6 um square on internal met2
## 	gives 0.122 um2, and one met1 shape moved 5 nm inside the tile's copy
## 	of the macro reads DIFFERENT.
##
## 	With those two, a flat tile LVS would re-derive ground these gates
## 	already hold. make tile-lvs-flat stays a stub for that reason, to be
## 	built only if a digest mismatch ever makes it necessary.
tile-boundary:
	@PYTHON=$(PYTHON) sh scripts/tile-boundary.sh
## tile-lvs-flat: NOT BUILT -- device LVS over the whole tile, macro included
## 	The pre-submission check. `tile-boundary` proves no route welds to the
## 	macro's metal, and it trusts two things it cannot test: that a weld to
## 	a macro net reaching NO pin would be caught (it would not -- there is
## 	no label to collide with), and that the tile instantiated the RIGHT
## 	macro. The second is not hypothetical; `template.macro_gds` records
## 	three callers carrying literals where two named the 70 um run against
## 	a declared split of 65, differing in 44 of 60 pins.
##
## 	Why it is a stub and not a flag: the extraction is the easy half. The
## 	work is the SCHEMATIC side, because `tile-lvs` compares against
## 	xschem/sar_analog.sch, which has no macro on it. Enumerated:
##
## 	  1. a top netlist instantiating sar_top beside the six analog blocks;
## 	     today's sheet is the analog half alone
## 	  2. sar_top's gate-level netlist (build/lane2/runs/h65/final) mapped
## 	     onto sky130_fd_sc_hd SPICE subcircuits
## 	  3. reconcile the supply names across the boundary -- the macro labels
## 	     its rails VPWR/VGND, the platform paints VDPWR/VGND, and the open
## 	     finding on this says the tree spells them three ways
## 	  4. decide what netgen does with fill, tap, decap and diode cells,
## 	     which are in the layout and may not be in the netlist
## 	  5. then extract flat: ~10,805 instances on top of the analog half's
## 	     4,787 transistors, which Magic handles but slowly
##
## 	Run `make tile-boundary` for the half that exists.
tile-lvs-flat:
	@echo "tile-lvs-flat is not built -- see 'make help' for the five steps it needs."
	@echo "The boundary half exists and runs: make tile-boundary"
	@exit 1
## tile-lvs: LVS on the routed analog half against xschem/sar_analog.sch --
## 	opens and shorts, which no DRC deck sees. The digital macro is left out.
## 	Run in the container after route-two-layer. See scripts/tile-lvs.sh.
tile-lvs:
	@PYTHON=$(PYTHON) sh scripts/tile-lvs.sh

## drc-tile: the five decks on the ROUTED tile
##
## 	There was no such target. `make tile-lvs` was the only tile gate the
## 	Makefile could reach, and the DRC half of DD-20 existed solely as a
## 	hand-typed command in docs/tile-routing.md -- which named the wrong top
## 	cell, so a reader following it DRC'd the unrouted draft and got a clean
## 	report on an artifact with none of the geometry under test.
drc-tile:
	@sak-drc.sh -b -w $(BUILD_DIR)/tile/drc $(BUILD_DIR)/tile/sar_tile_routed.gds

## tile-signoff: DD-20's pair, and the two checks neither half can make
##
## 	DRC and LVS together, never one -- a short is legal geometry, so every
## 	deck calls it clean, and three repairs scored Magic COUNT 0 on five
## 	decks while LVS reported ten bit lines welded into one net. Plus
## 	route-connected, which is the only thing that grades the macro-facing
## 	nets at all (tile-lvs drops sar_top by cell selection), and
## 	route-quality, which is the only thing that sees metal over a MiM
## 	plate -- a coupling rule no deck codes.
tile-signoff: drc-tile tile-lvs tile-boundary route-connected route-quality
	@echo "tile signoff: DRC, LVS, connectivity and quality all passed"
## tile-picture: render the routes so a person can SEE which landed
##
## 	Writes build/tile/tile.png and build/tile/routes.png. The second is the
## 	one to look at: in the whole tile the blocks' own tens of thousands of
## 	shapes drown out the ~150 the router drew, so the routes are rendered
## 	alone against block outlines and a net that stops short reads as a gap.
tile-picture:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):layout $(PYTHON) scripts/tile-picture.py


## tile-stripes: can a supply stripe cross the analog strip?
## 	The platform paints vertical met4 stripes spanning the tile and the
## 	analog blocks route on met4 too. No DRC deck states this rule.
tile-stripes:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):layout $(PYTHON) scripts/tile-stripes.py

## tile-nets: did placing the blocks together merge any of their nets?
## 	DRC cannot see a short -- two nets' metal overlapping is one legal
## 	polygon. Compares the tile against the blocks extracted one at a time.
tile-nets:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):layout $(PYTHON) scripts/tile-nets.py

## route-space: how much metal is free above each block
## 	The blocks abut at 0.2-0.4 um, so an inter-block route goes over a
## 	block or it does not exist. Occupancy and widest corridor per layer.
route-space:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):layout $(PYTHON) scripts/route-space.py

## route-check: is each crossing net routable on metal4 over the tile?
## 	A breadth-first search between each net's terminals, met4 plus its
## 	keep-away as obstacle. An existence proof on one layer, not a route.
route-check:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):sim:layout $(PYTHON) scripts/route-check.py

## route-draw: draw what metal4 alone can carry, and show what it cannot
## 	Greedy, one layer, no vias. Six of sixteen settled nets fit; the rest
## 	need a second layer. The failures are the output.
route-draw:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):sim:layout $(PYTHON) scripts/route-draw.py

## route-two-layer: route every crossing net, on all four metals
## 	Negotiated-congestion rounds, then a connectivity self-check that is
## 	the bulk of the run (~1 h: every via cut against every polygon;
## 	ROUTE_SELFCHECK=0 skips it and says the artifact is uncertified).
## 	It REFUSES TO WRITE a layout whose nets are drawn but not connected;
## 	ROUTE_FORCE=1 writes it anyway, for inspection. Grade the result with
## 	route-quality AND the DRC decks AND LVS -- never one of the three.
## 	It names no net count here on purpose: the last one in this file said
## 	15 of 16 for a run that had become 47 of 47, and a number in prose
## 	cannot be checked by anything.
##
## 	THEN REPAIRS, and that second step is not optional. The router lands
## 	on its own grid while a block's port metal is wherever the block put
## 	it, so their union leaves notches and the odd route cut beside a
## 	block's own. `route-repair` is the pass for exactly those classes, it
## 	bounds each fill by the feature and collision-checks it per DD-20, it
## 	reports what it drew, and it is idempotent -- run twice it draws
## 	nothing. It used to write to a side path no gate reads, so a clean
## 	`tile-signoff` depended on the router happening not to need it. One
## 	re-route ended that: 22 KLayout violations and a Magic abut error,
## 	every one of them this pass's own defect class, every one cleared.
## 	Depends on `tile-draft` because it BUILDS ON IT. The router reads
## 	build/tile/sar_tile_draft.gds for the block instances and adds routes to
## 	it, so a draft older than the placement puts the routes at the ledger's
## 	coordinates and the blocks at the ledger's previous ones. That happened:
## 	lifting the array 1 um left a three-day-old draft in place and 25 nets
## 	came out drawn-but-not-connected. The self-check caught it, but only
## 	because the placement moved far enough to break connectivity outright --
## 	a change inside a block would leave the draft stale and the nets joined,
## 	and nothing would say so.
route-two-layer: tile-draft
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):sim:layout $(PYTHON) scripts/route-two-layer.py
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):sim:layout $(PYTHON) scripts/route-repair.py \
		$(BUILD_DIR)/tile/sar_tile_routed.gds $(BUILD_DIR)/tile/sar_tile_routed.repaired.gds
	@mv $(BUILD_DIR)/tile/sar_tile_routed.repaired.gds $(BUILD_DIR)/tile/sar_tile_routed.gds

## route-quality: how well the routing is drawn -- cuts, notches, grid
## 	Whether each via cut is covered above and below, whether any pair of
## 	edges on a layer is closer than that layer's width rule, and whether
## 	anything sits off the manufacturing grid. Measured on the route cell
## 	AND on the merged tile, because a notch in the route can be healed by a
## 	block's wider metal under it -- 43 against 8 on the committed route --
## 	so one number says how it is drawn and the other whether it is legal.
route-quality:
	@TILE=$${TILE:-$(BUILD_DIR)/tile/sar_tile_routed.gds} $(PYTHON) scripts/route-quality.py

## route-connected: is each routed net ONE conductor holding all its ports?
## 	With the unrouted draft as the control, which reads 0 whole of 16.
route-connected:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):sim:layout $(PYTHON) scripts/route-connected.py

## route-repair: square off the landings the router's grid leaves ragged
## 	Fills the notch where route metal overlaps a port without lining up with
## 	it, and slides or drops a cut the router put too near one of the block's.
## 	On the committed route it takes BEOL 22 -> 1 and Magic 85 -> 8, leaves
## 	FEOL, the pin check and zero-area at nil, and keeps LVS matching
## 	uniquely at 234 nets with every net whole.
## 	Judge it on DRC *and* LVS, never one: the guard that refuses to bridge
## 	two conductors is the only thing between this pass and a short, which
## 	every deck would call clean. IN= and OUT= override the two files.
route-repair:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):sim:layout $(PYTHON) scripts/route-repair.py \
		$${IN:-$(BUILD_DIR)/tile/sar_tile_routed.gds} \
		$${OUT:-$(BUILD_DIR)/tile/repair/sar_tile_routed.gds}

## route-markers: draw every marker a DRC run reported, on the layout
## 	The picture a rule name cannot give. Each marker is drawn with the two
## 	edges the deck measured between, and translated out of the cell the
## 	hierarchical run blamed -- without which two of this tile's markers point
## 	hundreds of micrometres away, at clean layout.
## 	DB= is the report database, TILE= the layout it was run on.
route-markers:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):sim:layout:figures $(PYTHON) \
		scripts/route-xray.py --markers $${DB} $${TILE:-$(BUILD_DIR)/tile/sar_tile_routed.gds}

.PHONY: extract-check pex-tile tile-draft tile-lvs tile-picture drc-tile tile-signoff tile-stripes tile-nets route-space route-check route-draw route-two-layer route-connected route-quality route-repair route-markers

## pex-dac-switch: extract the DAC switches' parasitics -- PEX_R=1 adds R
## 	The wire half of DD-18's boundary figure. The gate the bus reaches is
## 	measured -- 4.00 um, 3.07 to 4.15 fF across corners -- but the route
## 	from the macro to the array edge is not drawn, and on a few hundred
## 	micrometres the wire plausibly dominates. This is the first number for
## 	the block's own internal wire, which is what the per-branch taper
## 	charges and what the ordering margin in the open finding rides on.
pex-dac-switch: dac-switch-layout
	@BLOCK=dac_switches GDS=$(BUILD_DIR)/layout/dac_switches.gds \
	 OUT=$(BUILD_DIR)/dacsw/pex sh scripts/comparator-pex.sh

## dac-switch-pex-table: the committed per-net and per-pair capacitance
## 	Writes studies/output/dac_switches_pex_baseline.txt. The block is 103 logic
## 	nets on 121 metal4 lanes in channels between the rows, so worst_pair is
## 	the quantity a repack moves: tracks sit closer here than they would
## 	above the block, which is what buying the height back cost.
dac-switch-pex-table: pex-dac-switch
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):studies $(PYTHON) studies/pex_table.py dac_switches

## top-switch-layout: draw the sampling top switch as one 8 um finger
top-switch-layout:
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):sim:layout $(PYTHON) scripts/top-switch-layout.py

## drc-top-switch: all five decks on the top switch block
drc-top-switch: top-switch-layout
	@sak-drc.sh -b -w $(BUILD_DIR)/topsw/drc $(BUILD_DIR)/layout/top_switch.gds

## lvs-top-switch: device LVS -- Magic extracts, xschem netlists, netgen compares
lvs-top-switch: top-switch-layout
	@OUT=$(BUILD_DIR)/topsw/lvs GDS=$(BUILD_DIR)/layout/top_switch.gds PYTHON=$(PYTHON) sh scripts/top-switch-lvs.sh

.PHONY: array-layout verify-layout drc-array lvs-array comparator-layout phase-gen-layout drc-phase-gen lvs-phase-gen lvs-input-switch \
	glue-layout drc-glue lvs-glue
.PHONY: drc-comparator lvs-comparator pex-comparator pex-array pex-top-switch pex-phase-gen phase-gen-pex-table pex-tables pex-input-switch
.PHONY: top-switch-layout drc-top-switch lvs-top-switch
.PHONY: dac-switch-layout drc-dac-switch lvs-dac-switch
.PHONY: antenna density erc check-controls glue-layout drc-glue lvs-glue pex-glue glue-pex-table verify-glue
.PHONY: layouts


## harden: place and route the digital macro at the committed die height
##
## Regenerates the pin template before running, so the committed `pins_*.def`
## can never drift from `make_template.py` without this target saying so.
## DIGITAL_HEIGHT overrides the committed 70 um; the measured table of what
## closes at every height is `hdl/openlane/height_baseline.txt`.
harden: DIGITAL_HEIGHT ?= 70
harden:
	@$(PYTHON) hdl/openlane/make_template.py $(DIGITAL_HEIGHT) \
	    hdl/openlane/pins_$(DIGITAL_HEIGHT).def
	@cd hdl/openlane && librelane config.json

.PHONY: harden

## check-layout: validate exactly LAYOUT, without generating or modifying it
check-layout:
	@test -n "$(LAYOUT)" || { echo 'set LAYOUT to the saved GDS file to check'; exit 1; }
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):layout $(PYTHON) layout/array_check.py "$(LAYOUT)" $(ARGS)

## validate-layout: check saved geometry/connectivity and DRC a private snapshot
validate-layout:
	@test -n "$(LAYOUT)" || { echo 'set LAYOUT to the saved GDS file to check'; exit 1; }
	@PYTHONPATH=$(TECH_DIR):$(REF_DIR):$(MODEL_DIR):layout $(PYTHON) layout/array_check.py "$(LAYOUT)" --drc $(ARGS)

.PHONY: check-layout validate-layout
