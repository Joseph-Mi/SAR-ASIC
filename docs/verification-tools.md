# A licensed simulator, and what it would and would not buy

QuestaSim and SystemVerilog UVM are available to this project. Neither is used,
and this document says what each would add, what it would cost, and why the
work is sequenced after the mixed-signal half rather than before it.

The reason to write it down now rather than when the work starts is that the
cost is not the implementation. It is that a licensed tool cannot run in CI, so
a second verification tree appears whose results no gate reads -- and the time
to decide which tree is authoritative is before one exists, not after a green
regression on one machine has been mistaken for a passing project.

## Three things, commonly conflated

"Questa and UVM" is three separable propositions, and they have different
values here.

**The simulator.** Verilator compiles synthesizable Verilog and bolts a test
interface onto it; it implements almost none of the verification half of
IEEE 1800. Questa implements all of it. What that unlocks is concurrent SVA in
simulation, `covergroup`/`coverpoint`/`cross`, a real constraint solver, and
user-defined `nettype`. None of these require UVM.

**UVM itself.** A class library and a structural convention: transaction,
sequence, sequencer, driver, monitor, agent, scoreboard, coverage subscriber,
env, test -- plus phasing, the factory, `config_db` and objections. Its payoff
is reuse of a verification component across blocks, across testbenches and
across years, and it is therefore proportional to project and team size. This
project is one of each block.

**Real-number modelling.** A behavioural analog model written in SystemVerilog
with a resolved real-valued net, simulating at digital speed. This is the one
item with no equivalent anywhere in the tree, and it is unrelated to UVM.

## What each is worth against this design

| | Value here | Why |
|---|---|---|
| SVA in simulation | **High, and cheap** | `hdl/verification/formal/sar_fsm_props.sv` exists and is proved by SymbiYosys from reset under a bounded search. Bound into simulation, the same file watches the integration and system benches, which reach states the bounded search cannot. One property file, two tools, no second source of truth |
| Functional coverage | **High** | `make coverage` is line, toggle, branch and expression: all structural. No structural metric can state "a hold-pin request arrived in the cycle a conversion ended" or "a register was written at each of the conversion's steps". Those are crosses of state, and a covergroup states them as a claim that can go unmet |
| Constrained random | **Moderate, on one block** | `sar_spi.v` oversamples three asynchronous pins and frames on `cs_ni`. The interesting space is timing ratios -- sck:clk near the documented quarter-clock bound, truncation mid-byte, deassertion between command and data, address auto-increment past the map. That is a constrained space rather than a list, and the existing seeded soaks explore what was thought of |
| UVM structure | **Low for the chip, high for the engineer** | A minimal UVM env for `sar_spi` is several times the line count of the cocotb bench that already covers it. The reuse it exists to provide has nothing here to be reused across |
| Real-number modelling | **High, and unlike anything here** | See below |
| UVM on `sar_fsm` | **Negative** | The FSM is exhaustively proved. Constrained random is strictly weaker on a block that small, and a UVM scoreboard would have to reach `protocol.py` through DPI or reimplement it in SystemVerilog -- a second golden model, which is the defect this project's open findings are mostly made of |

## The axis the fidelity ladder is not

MATH.md's ladder -- analytic, schematic, extracted -- is a ladder of *circuit*
fidelity, and a real-number model is not a rung on it. It sits below level 2,
because it carries no devices. It is a different axis: how much of the design's
state space a run can reach.

`sim/cosim.py` runs the real FSM inside ngspice as an XSPICE `d_cosim`
element. It is the right instrument for level 2 and it costs about a tenth of a
second per conversion, which is why nothing has ever run the whole chip -- SPI,
register file, all six DFT modes -- against anything but the Python model.

A real-number model takes the RTL that cosim runs and replaces the circuit with
an analog model carrying charge redistribution, comparator offset and settling
as numbers rather than as nodes. It is less faithful than cosim by construction
and some thousands of times faster, which is what makes randomized
configuration over the DFT modes a thing that can be run at all.

Verilator does not support user-defined `nettype`, so this is the one item on
the list that the open-source flow cannot be talked into.

**The caveat is this project's own rule.** That model would be a third
description of the analog half, and `docs/authority.md` exists because two
maintained descriptions of one thing is the failure this repository keeps
catching. It is admissible on two conditions: its constants come from `tech/`
and `model/` rather than being typed, and it is labelled non-authoritative.
Its job is reaching state space. No figure for the chip comes out of it.

## The authority split

This is the part that is a decision rather than a plan.

**`make verify` is the gate, and Questa is not in it.** The cocotb benches,
the SymbiYosys proofs and the analog harness are what CI runs inside the pinned
image, and they remain the only results any gate reads. A Questa suite is
exploratory: it may find defects, and a defect it finds is fixed and then
pinned by a test in the gating suite. It never becomes the thing that says the
project passes.

The reason is DD-02 and DD-05 taken together. Every tool this project depends
on is in one pinned image, CI runs that image, and the host is not a
dependency. A licence-locked tool is outside all three and cannot be put
inside any of them. That is not an argument against using it; it is an argument
for never letting it be load-bearing.

Two consequences worth stating, because both are how this goes wrong quietly:

- **A property file may be shared; a checker may not.** `sar_fsm_props.sv`
  read by both `sby` and Questa is one authored artifact with two readers,
  which is the good case. A scoreboard that reimplements `protocol.py` is a
  second author of the same claim, which is the bad one. The test is whether
  the two could ever disagree.
- **Coverage from a tool CI cannot run is not a coverage number.** It is a
  finding. When a covergroup shows a hole, the hole is closed by adding
  stimulus to the gating suite, and the figure that gets quoted stays the one
  `make coverage` produces.

## Sequencing, and why it is after the analog half

The mixed-signal half is what the schedule is actually made of and it is
unfinished: the array and the comparator are drawn but not laid out and
verified, and the tile is not merged. None of that work is helped by a better
simulator for the digital half, and the digital half is already green against
a model-first gate plus exhaustive proofs on the block where correctness is
hardest.

So this is work for after M7, taken in this order, and the first item is worth
doing on its own even if nothing else here ever happens:

1. **Bind the existing properties into simulation.** No new properties, no new
   model, no UVM. The cheapest real gain on the list.
2. **Covergroups for the crosses structural coverage cannot express.** Start
   at the readout register: DD-14's two modes against the phase a request
   arrives in, against the flag being up for exactly one step.
3. **One UVM agent, for SPI**, plus an env and a register scoreboard,
   instantiated at the tile top, built beside the cocotb bench rather than in
   place of it. SPI is the right block: asynchronous oversampled pins and
   framing is where a solver beats a directed list, and a register scoreboard
   is the canonical exercise.
4. **A real-number model of the analog half**, under the conditions above.

Items 1 and 2 are days. Item 3 is a learning exercise whose value to this chip
is small and whose value elsewhere is not, and it should be described that way
rather than justified as verification the design needs. Item 4 is the one that
could change what is measurable, and it is also the one that most needs the
authority rule above held to.

A licence that came with a course expires with it, which is a reason to take
item 3 while it is available rather than a reason to take it first.
