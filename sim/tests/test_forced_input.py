"""Forced-input mode in transistors: the array samples a rail through the DAC
switches, with the input switches held off.

`test_analog.py` holds the ideal block's multiplexer to the model. This holds
the designed block's gates to their logic, to the converter's own normal mode,
and to DD-11's order, which the generator has to keep by a different input
once the input lines stop moving.
"""

from __future__ import annotations

import shutil

import pytest

import analog
import bench
import ngspice
from bench import NOMINAL_TEMP, Bench, Block, Phase, Supplies
from interface import N_BITS

pytestmark = pytest.mark.skipif(shutil.which("ngspice") is None, reason="ngspice not on PATH")

VDD = 1.8
VREF = 1.0
LSB = VREF / 2**N_BITS

#: A pin level the forced mode must ignore.
IGNORED_PIN = 0.3 * VREF

MSB = 1 << (N_BITS - 1)
ALTERNATING = 0b0101010101

PHASE = 4 * bench.PHASE

#: How close to a rail counts as there, as a fraction of the supply.
RAIL = 0.02

#: A branch's input must not dip below this fraction of the supply while the
#: forced rail hands over to a bus bit of the same value.
NO_DIP = 0.9

#: Forced and pin-driven samples of one rail differ by less than this, in LSB.
#: A tenth of the half-LSB budget.
SAME = 0.05

#: Forced low and forced high. The dummy has no switch to the reference, so
#: high is one unit short of it: the level of the all-ones word.
RAILS = (0, 1)

#: Load on the top switch's line, farads, that makes it far the slowest line.
SLOW_TOP = 20e-12
SLOW_PHASE = 20 * bench.PHASE


def block(vin: float = IGNORED_PIN, vdd: float = VDD, temp: float = NOMINAL_TEMP, **scheme):
    return Block(
        Supplies(vdd=vdd, vref=VREF, vin=vin),
        N_BITS,
        unit=analog.MIM_SIZED,
        sampling=analog.NonOverlap(**scheme),
        temp=temp,
    )


def test_the_gates_compute_the_two_expressions(tmp_path):
    """`phi_dac = phi_conv OR force_en`, and each bit is `force_hi` while
    forced and not yet converting, the bus otherwise."""
    cases = [(en, hi, sample) for en in (0, 1) for hi in (0, 1) for sample in (1, 0)]
    phases = [
        Phase(sample=sample, dac_b=ALTERNATING, force_en=en, force_hi=hi)
        for en, hi, sample in cases
    ]
    nodes = ["phi_conv", "phi_dac", "phi_bot", "phi_bot_n"] + [
        f"bit_dac[{k}]" for k in range(N_BITS)
    ]
    b = Bench(
        phases,
        block(),
        phase=PHASE,
        probes={f"m_{i}": f"v(xdut.{n})" for i, n in enumerate(nodes)},
        read=list(range(len(cases))),
    )
    got = ngspice.run(bench.deck(b), tmp_path)
    for at, (en, hi, sample) in enumerate(cases):
        high = {n: got[f"m_{i}"][at] / VDD > 1 - RAIL for i, n in enumerate(nodes)}
        for i, n in enumerate(nodes):
            level = got[f"m_{i}"][at] / VDD
            assert level < RAIL or level > 1 - RAIL, f"{n} is at {level:.3f} of the supply"
        converting = not sample
        assert high["phi_conv"] == converting
        assert high["phi_dac"] == (converting or bool(en))
        assert high["phi_bot"] == (bool(sample) and not en)
        assert high["phi_bot_n"] != high["phi_bot"]
        for k in range(N_BITS):
            want = hi if en and not converting else ALTERNATING >> k & 1
            assert high[f"bit_dac[{k}]"] == bool(want), f"bit {k} with {en=} {hi=} {sample=}"


@pytest.mark.parametrize("force_hi", RAILS)
def test_a_forced_rail_is_the_sample_the_pin_would_have_taken(force_hi, tmp_path):
    """The top plate against Vcm with the sampled word on the array, which is
    what a threshold is decided on: forced, against pin-driven at the same
    level, so the switches' own offset is on both sides."""
    word = force_hi * (2**N_BITS - 1)
    tops = []
    for vin, force in ((IGNORED_PIN, {"force_en": 1, "force_hi": force_hi}), (word * LSB, {})):
        phases = [Phase(sample=1, dac_b=word, **force)] * 2 + [Phase(dac_b=word, **force)]
        b = Bench(phases, block(vin), phase=PHASE, probes={"m_top": "v(xdut.top)"}, read=[2])
        tops.append(ngspice.run(bench.deck(b), tmp_path)["m_top"][0])
    assert abs(tops[0] - tops[1]) / LSB < SAME


@pytest.mark.parametrize("vdd", (0.9 * VDD, 1.1 * VDD))
@pytest.mark.parametrize("temp", (-40, 125))
def test_forced_conversion_still_waits_for_the_top_switch(vdd, temp, tmp_path):
    """With the input lines held off there is nothing for the conversion line
    to wait for there, so it waits on the top line itself -- shown with that
    line made far the slowest, where a phase not watching it would overtake."""
    off = 0.4 * vdd
    force = {"force_en": 1, "force_hi": 1}
    b = Bench(
        [Phase(sample=1, dac_b=MSB, **force), Phase(dac_b=MSB, **force)],
        block(vdd=vdd, temp=temp, top_line_load=SLOW_TOP),
        phase=SLOW_PHASE,
        probes={},
        read=[],
        extra_control=[
            f"meas tran top_off when v(xdut.phi_top)={off:.6g} fall=1",
            f"meas tran cnv_moving when v(xdut.phi_conv)={off:.6g} rise=1",
        ],
    )
    t = {k: v[0] for k, v in ngspice.run(bench.deck(b), tmp_path).items()}
    assert t["top_off"] < t["cnv_moving"]


def test_a_bit_high_in_both_does_not_dip_as_conversion_starts(tmp_path):
    """Forced high hands the MSB, high on the bus too, from one source to the
    other: the new one takes hold before the old one lets go."""
    force = {"force_en": 1, "force_hi": 1}
    b = Bench(
        [Phase(sample=1, dac_b=MSB, **force), Phase(dac_b=MSB, **force)],
        block(),
        phase=PHASE,
        probes={},
        read=[],
        extra_control=[
            f"meas tran low MIN v(xdut.bit_dac[{N_BITS - 1}]) "
            f"from={PHASE / 2:.6e} to={2 * PHASE:.6e}"
        ],
    )
    assert ngspice.run(bench.deck(b), tmp_path)["low"][0] > NO_DIP * VDD
