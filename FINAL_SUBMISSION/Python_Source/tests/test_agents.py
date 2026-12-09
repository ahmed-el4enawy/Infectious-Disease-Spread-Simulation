"""Agent state container and disease-state transitions."""
import numpy as np
import pytest

from epidemic.agents import INDEX_CASE, Agents
from epidemic.disease import (EXPOSED, IMMUNE, INFECTIOUS, RECOVERED, SUSCEPTIBLE,
                              DurationDistribution)

FIXED3 = DurationDistribution("fixed", 3)
FIXED2 = DurationDistribution("fixed", 2)


def test_stage_timing_is_exact():
    rng = np.random.default_rng(0)
    a = Agents(3)
    a.expose(np.array([0]), day=0, layer=np.array([0], np.int8), latent=FIXED3, rng=rng)
    states = []
    for day in range(7):
        a.progress(day, rng, FIXED2)
        states.append(int(a.state[0]))
    # 3 latent days (end of days 0,1,2) -> infectious on days 3, 4 -> recovered end of day 4
    assert states == [EXPOSED, EXPOSED, INFECTIOUS, INFECTIOUS, RECOVERED, RECOVERED, RECOVERED]
    assert a.onset_day[0] == 3


def test_invalid_transitions_raise():
    rng = np.random.default_rng(0)
    a = Agents(2)
    a.expose(np.array([0]), 0, np.array([0], np.int8), FIXED3, rng)
    with pytest.raises(RuntimeError):
        a.expose(np.array([0]), 1, np.array([0], np.int8), FIXED3, rng)   # E -> E
    with pytest.raises(RuntimeError):
        a.set_immunity(np.array([True, False]), np.array([True, False]))  # E -> V


def test_seed_and_immunity():
    rng = np.random.default_rng(1)
    a = Agents(100)
    immune = np.zeros(100, bool)
    immune[:40] = True
    a.set_immunity(immune, immune)
    seeds = a.seed(rng, 5, FIXED2)
    assert np.all(seeds >= 40)
    assert np.all(a.source_layer[seeds] == INDEX_CASE)
    counts = a.counts()
    assert counts[IMMUNE] == 40 and counts[INFECTIOUS] == 5 and counts[SUSCEPTIBLE] == 55
    assert counts.sum() == 100


def test_isolation_mask():
    rng = np.random.default_rng(2)
    a = Agents(2)
    a.seed(rng, 2, DurationDistribution("fixed", 8), agents=np.array([0, 1]))
    a.complies[:] = [True, False]
    assert not a.isolating(day=2, delay=3).any()
    assert a.isolating(day=3, delay=3).tolist() == [True, False]


def test_duration_distributions():
    rng = np.random.default_rng(3)
    norm = DurationDistribution("normal", 10, 0.5).sample(rng, 20000)
    expo = DurationDistribution("exponential", 8).sample(rng, 20000)
    assert norm.min() >= 1 and expo.min() >= 1
    assert norm.mean() == pytest.approx(10, abs=0.05)
    assert expo.mean() == pytest.approx(8, abs=0.25)
    with pytest.raises(ValueError):
        DurationDistribution("gamma", 3)
