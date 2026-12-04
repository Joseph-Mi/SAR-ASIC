"""Convert many inputs through the circuit and compare against the model.

The inputs that matter are the ones next to a threshold, where a small error
in the circuit -- charge not conserved, a branch weighted wrong, a node not
settled -- flips a decision. So inputs sit a small, named distance either side
of a threshold, and the circuit agrees with the model only if its thresholds
are within that distance of the model's.

Conversions run back to back, many to a simulation, the pin changing between
them. The array only sees the pin while sampling, so a batch is as good as
separate runs, and far faster -- and it is also the only honest way to test
sampling that does not settle, whose error depends on the conversion before.
"""

from __future__ import annotations

import pathlib

import bench
import ngspice
from bench import Bench, Block, Phase, Supplies
from ngspice import BATCH
from protocol import EVALUATE, SAMPLE, conversion_sequence
from sar import ideal_units, sar_convert

VDD = 1.8
VREF = 1.0

#: How close to a threshold each input sits, in LSB. The criterion: the
#: circuit's thresholds are within this of the model's. Charge conservation in
#: the solver is good to about a thousandth of an LSB at the target resolution,
#: so this has a wide margin and still catches any real error.
EDGE_OFFSET_LSB = 0.05

#: Phases after the sample before the pin may move. The sampling switch opens
#: on the edge that ends the sample phase, and a pin moving on that same edge
#: is sampled mid-move -- the aperture, a real constraint on whatever drives
#: the pin. One clear phase keeps the two apart.
APERTURE_GUARD = 1


def lsb(n_bits: int, vref: float = VREF) -> float:
    return vref / 2**n_bits


def carry_codes(n_bits: int) -> list[int]:
    """Codes whose lower threshold is a carry: 2^k, and the top code."""
    return sorted({1 << k for k in range(n_bits)} | {2**n_bits - 1})


def either_side(codes, n_bits: int, vref: float = VREF) -> list[float]:
    """An input just below and just above each code's lower threshold."""
    step = lsb(n_bits, vref)
    return [
        k * step + sign * EDGE_OFFSET_LSB * step for k in codes for sign in (-1, +1) if k > 0
    ] + [EDGE_OFFSET_LSB * step]


#: Where in a code the designed block's inputs sit. Mid-code, because a
#: criterion whose margin is finer than the offset it is measuring reports the
#: measurement rather than the circuit.
MID_CODE = 0.5


def acceptance_inputs(offset: float, n_bits: int, vref: float = VREF) -> list[float]:
    """Mid-code inputs either side of every carry, and mid-scale, shifted by
    `offset` volts.

    The shift is the whole point and was missing from one of the two callers
    for a while. These inputs are graded against a model told the block's
    measured offset, so an input placed on the *ideal* grid is not half a code
    from the threshold it is actually judged against -- it is half a code from
    a threshold the converter does not have. At the slow corner the offset is
    0.52 LSB, which walks the model's decision point onto the input and leaves
    hundredths of an LSB of margin while grading an error of 0.055.

    Here rather than in either caller for the same reason `bench.at_corner` is
    in `bench`: the gate and the table drawn from it have to be one
    experiment. They were not, and the committed table reported a wrong code
    that was its own input placement.
    """
    step = lsb(n_bits, vref)
    codes = [k + side * MID_CODE for k in carry_codes(n_bits) for side in (-1, +1)]
    return [c * step + offset for c in codes + [MID_CODE]]


def straddles(carries, want) -> None:
    """Refuse a bench whose inputs do not sit either side of a threshold.

    Every pair is meant to be half a code below a carry and half a code above
    it, so the model must answer `k - 1` then `k`. When it answers the same
    code twice the pair is not on a threshold at all and those two conversions
    cannot fail, whatever the circuit does -- and a bench that cannot fail
    still reports a pass.

    It is checked rather than trusted because it has already not been true.
    The generic designed block sits 3.4 LSB low, and at the top of the range
    the model, told that offset, saturated at the last code for every input
    the bench offered it: four conversions agreeing on 1023 because 1023 is as
    high as the number goes. That bench passed for two years of commits and
    passed for nothing.

    Pure arithmetic on the model, so it costs nothing and runs before the
    conversions rather than after -- there is no reason to spend an hour of
    simulation to grade inputs that cannot grade anything.
    """
    pairs = {k: want[2 * i : 2 * i + 2] for i, k in enumerate(carries)}
    vacuous = {k: v for k, v in pairs.items() if len(v) == 2 and v[0] == v[1]}
    if vacuous:
        raise ValueError(
            f"inputs do not straddle their carries: {vacuous} -- the model gives one "
            "code on both sides, so these conversions cannot disagree with it. Either "
            "the pair has fallen off the end of the range (the code saturates) or the "
            "offset has moved the threshold outside the pair."
        )


def convert(
    inputs,
    n_bits: int,
    workdir: pathlib.Path,
    after_sampling=None,
    model_vref: float = VREF,
    phase: float = bench.PHASE,
    **block_args,
) -> list[list[int]]:
    """Every conversion's decisions, in order, run in batches.

    `after_sampling` moves the pin to that level once each sample is taken
    and the aperture guard has passed. `block_args` are the block's settings
    for every batch: resistances, capacitor unit, sampling, common mode.

    The replay drives the trial words the model chooses at `model_vref`, and
    must be compared against the model at that same reference: the circuit
    only answers the questions it is asked, and a replay from one reference
    graded against another asks one set and marks another.
    """
    block = Block(Supplies(vdd=VDD, vref=VREF), n_bits, **block_args)
    return [
        trace
        for start in range(0, len(inputs), BATCH)
        for trace in _batch(
            inputs[start : start + BATCH], block, workdir, after_sampling, model_vref, phase
        )
    ]


def _batch(inputs, block, workdir, after_sampling, model_vref, phase) -> list[list[int]]:
    n_bits = block.n_bits
    units = ideal_units(n_bits)
    phases, evaluate = [], []
    for vin in inputs:
        for i, step in enumerate(conversion_sequence(vin, units, model_vref)):
            held = step.phase == SAMPLE or i <= APERTURE_GUARD
            pin = vin if held or after_sampling is None else after_sampling
            if step.phase == EVALUATE:
                evaluate.append(len(phases))
            phases.append(
                Phase(sample=step.sample, dac_b=step.dac_b, cmp_clk=step.cmp_clk, vin=pin)
            )
    b = Bench(phases, block, phase=phase, read=evaluate, probes={"m_cmp": bench.PROBES["m_cmp"]})
    seen = [int(v > VDD / 2) for v in ngspice.run(bench.deck(b), workdir)["m_cmp"]]
    return [seen[i : i + n_bits] for i in range(0, len(seen), n_bits)]


def model(inputs, n_bits: int, vref: float = VREF) -> list[list[int]]:
    """The golden model's decisions, against `vref` -- the reference the array
    actually sees, which a loaded pin can pull below the source's."""
    units = ideal_units(n_bits)
    return [sar_convert(vin, units, vref)[1] for vin in inputs]


def code_of(trace) -> int:
    return int("".join(map(str, trace)), 2)


def mismatches(inputs, got, want, n_bits: int) -> list[str]:
    """Where the circuit's decisions first part from the model's.

    Only the first disagreement means anything: the bench replays the model's
    trial words, so after it the circuit is answering questions its own
    decisions would never have asked.
    """
    out = []
    for vin, g, w in zip(inputs, got, want, strict=True):
        if g != w:
            first = next(i for i, (a, b) in enumerate(zip(g, w, strict=True)) if a != b)
            out.append(
                f"vin={vin / lsb(n_bits):.3f} LSB: bit {n_bits - 1 - first} "
                f"circuit {g[first]} model {w[first]}"
            )
    return out
