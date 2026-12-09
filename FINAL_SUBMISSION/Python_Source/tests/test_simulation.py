"""Agent-based engine: conservation, reproducibility, mean-field limit, metrics, config."""
import json

import numpy as np
import pytest

from epidemic import ode_model as ode
from epidemic.config import ModelConfig, config_from_dict, load_config
from epidemic.metrics import conservation_ok, mean_ci, outbreak_metrics, wilson_ci
from epidemic.simulation import (ContactLayer, build_level1_model, build_level2_model,
                                 estimate_R0)


def test_level2_conservation_and_valid_states(small_cfg, town):
    model = build_level2_model(small_cfg, town, 0.16)
    res = model.run(np.random.default_rng(1), coverage=0.5)
    assert conservation_ok(res)
    # Cumulative R + E + I can only grow; S can only shrink.
    S, E, I, R = (res.counts[:, k] for k in range(4))
    assert np.all(np.diff(S) <= 0) and np.all(np.diff(R) >= 0)
    assert np.all(np.diff(R + E + I) >= 0)
    m = outbreak_metrics(res)
    assert m["total_infected"] == res.incidence.sum()
    assert m["final_recovered"] == m["total_infected"]       # run ends with no E or I
    assert sum(v for k, v in m.items() if k.startswith("setting_")) == m["total_infected"]


def test_reproducible_with_same_seed(small_cfg, town):
    model = build_level2_model(small_cfg, town, 0.16)
    a = model.run(np.random.default_rng(42), coverage=0.8)
    b = model.run(np.random.default_rng(42), coverage=0.8)
    c = model.run(np.random.default_rng(43), coverage=0.8)
    assert np.array_equal(a.counts, b.counts)
    assert not np.array_equal(a.counts, c.counts) or a.counts[-1, 3] <= 2


def test_full_immunity_prevents_spread(small_cfg, town):
    model = build_level2_model(small_cfg, town, 0.3)
    res = model.run(np.random.default_rng(3), coverage=1.0, efficacy=1.0, n_seed=1)
    # Only the index case (an unvaccinated infant) and possibly other infants can be infected.
    assert outbreak_metrics(res)["total_infected"] <= (town.age < 1).sum() + 1


def test_zero_transmission(small_cfg, town):
    res = build_level2_model(small_cfg, town, 0.0).run(np.random.default_rng(0), n_seed=3)
    assert outbreak_metrics(res)["total_infected"] == 3


def test_level1_matches_ode_mean_field(cfg):
    model = build_level1_model(cfg, n_agents=4000, contacts_per_day=10.0)
    finals = []
    for k in range(40):
        res = model.run(np.random.default_rng(k), coverage=0.5, efficacy=0.97, n_seed=5)
        m = outbreak_metrics(res)
        if m["major_outbreak"]:
            finals.append(m["attack_rate"])
    expected = ode.final_attack_rate(cfg.disease.R0, 0.5, 0.97, 5 / 4000)
    assert np.mean(finals) == pytest.approx(expected, abs=0.02)


def test_R0_estimate_level1(cfg):
    model = build_level1_model(cfg, n_agents=3000, contacts_per_day=10.0)
    r0, half, _ = estimate_R0(model, np.random.default_rng(9), 1500)
    # Rounded exponential durations have mean ~8.05 d -> R0 ~ 12.07
    assert abs(r0 - 12.07) < max(3 * half, 0.6)


def test_contact_layer_factors():
    group = np.array([0, 0, 0, 1, 1, -1])
    layer = ContactLayer("x", group, 1.0, None)
    f = layer.factor(False)
    assert f[0] == pytest.approx(0.5) and f[1] == pytest.approx(1.0)
    assert np.allclose(layer.factor(True), 1.0)
    assert ContactLayer("y", group, 0, 0).factor(False) is None
    per_agent = layer.contacts_per_agent(False, 6)
    assert per_agent.tolist() == [1, 1, 1, 1, 1, 0]


def test_isolation_reduces_spread(small_cfg, town):
    def mean_size(compliance):
        c = small_cfg.with_updates(intervention={"isolation_compliance": compliance})
        model = build_level2_model(c, town, 0.16)
        return np.mean([outbreak_metrics(model.run(np.random.default_rng(s), n_seed=3))
                        ["attack_rate"] for s in range(15)])
    assert mean_size(0.9) < mean_size(0.0)


def test_statistics_helpers():
    mean, sd, lo, hi = mean_ci([1, 2, 3, 4, 5])
    assert mean == 3 and lo < 3 < hi and sd == pytest.approx(np.std([1, 2, 3, 4, 5], ddof=1))
    p, lo, hi = wilson_ci(0, 50)
    assert p == 0 and lo == pytest.approx(0, abs=1e-12) and 0 < hi < 0.1


def test_config_loading_and_validation(tmp_path):
    cfg = load_config()
    assert isinstance(cfg, ModelConfig)
    assert cfg.disease.beta == pytest.approx(cfg.disease.R0 / cfg.disease.infectious_mean)
    with pytest.raises(ValueError):
        config_from_dict({"disease": {"R0": -1}})
    with pytest.raises(ValueError):
        config_from_dict({"disease": {"unknown_param": 1}})
    with pytest.raises(ValueError):
        config_from_dict({"population": {"household_size_probs": [0.5, 0.2]}})
    with pytest.raises(ValueError):
        config_from_dict({"intervention": {"refusal_mode": "sometimes"}})
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"disease": {"R0": 15}}))
    assert load_config(path).disease.R0 == 15
