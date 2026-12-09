"""Experiments reported in the paper.

Every experiment writes its outputs to ``results/``:
    results/tables/*.csv              summary tables
    results/simulation_results/*      raw per-run metrics and mean curves

Reproducibility: every Monte Carlo run draws from its own
``numpy.random.SeedSequence``, derived from (base_seed, experiment key,
scenario key, run index). Results therefore do not depend on the number of
worker processes. Parameter sweeps reuse the same seeds for every parameter
value (common random numbers), which reduces the variance of comparisons.
"""
from __future__ import annotations

import json
import time
import zlib
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import ode_model as ode
from .config import PACKAGE_ROOT, ModelConfig
from .metrics import age_attack_rates, conservation_ok, outbreak_metrics, summarize_runs
from .population import build_town
from .simulation import (ABMModel, build_level1_model, build_level2_model,
                         calibrate_transmission, estimate_R0)

RESULTS_DIR = PACKAGE_ROOT / "results"


# ----------------------------------------------------------------------
# Infrastructure
# ----------------------------------------------------------------------
def _key(text: str) -> int:
    return zlib.crc32(text.encode("utf-8"))


def seed_sequences(base_seed: int, key: str, n_runs: int) -> list[np.random.SeedSequence]:
    return np.random.SeedSequence([base_seed, _key(key)]).spawn(n_runs)


def _run_chunk(args):
    model, run_kwargs, seeds, collect_curves, major_fraction = args
    rows, curves, ages = [], [], []
    for ss in seeds:
        res = model.run(np.random.default_rng(ss), **run_kwargs)
        if not conservation_ok(res):
            raise RuntimeError("population not conserved")
        rows.append(outbreak_metrics(res, major_fraction))
        if collect_curves:
            curves.append(res.counts)
            if res.age is not None:
                ages.append(age_attack_rates(res))
    return rows, curves, ages


@dataclass
class Runner:
    """Executes Monte Carlo batches, optionally in parallel."""

    cfg: ModelConfig
    workers: int = 1

    def __post_init__(self) -> None:
        self._pool = ProcessPoolExecutor(self.workers) if self.workers > 1 else None

    def close(self) -> None:
        if self._pool is not None:
            self._pool.shutdown()

    def monte_carlo(self, model: ABMModel, n_runs: int, key: str, collect_curves: bool = False,
                    **run_kwargs):
        """Run ``n_runs`` replicates. Returns (metrics DataFrame, curves, age rates)."""
        run_kwargs.setdefault("efficacy", self.cfg.disease.vaccine_efficacy)
        run_kwargs.setdefault("n_seed", self.cfg.simulation.n_seed)
        run_kwargs.setdefault("t_max", self.cfg.simulation.t_max)
        seeds = seed_sequences(self.cfg.simulation.base_seed, key, n_runs)
        major = self.cfg.simulation.major_outbreak_fraction
        if self._pool is None:
            chunks = [(model, run_kwargs, seeds, collect_curves, major)]
            outputs = [_run_chunk(c) for c in chunks]
        else:
            size = max(1, int(np.ceil(n_runs / (self.workers * 2))))
            chunks = [(model, run_kwargs, seeds[i:i + size], collect_curves, major)
                      for i in range(0, n_runs, size)]
            outputs = list(self._pool.map(_run_chunk, chunks))
        rows = [r for out in outputs for r in out[0]]
        curves = [c for out in outputs for c in out[1]]
        ages = [a for out in outputs for a in out[2]]
        df = pd.DataFrame(rows)
        return (df, np.asarray(curves) if curves else None,
                np.asarray(ages) if ages else None)


def _save_table(df: pd.DataFrame, name: str) -> Path:
    path = RESULTS_DIR / "tables" / f"{name}.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, float_format="%.6g")
    return path


def _raw_path(name: str) -> Path:
    path = RESULTS_DIR / "simulation_results" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _curve_stats(curves: np.ndarray, mask: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """Mean and 5/50/95th percentiles of each compartment over runs."""
    data = curves if mask is None else curves[mask]
    if data.size == 0:
        shape = curves.shape[1:]
        nan = np.full(shape, np.nan)
        return {"mean": nan, "p05": nan, "p50": nan, "p95": nan, "n": 0}
    return {"mean": data.mean(axis=0), "p05": np.percentile(data, 5, axis=0),
            "p50": np.percentile(data, 50, axis=0), "p95": np.percentile(data, 95, axis=0),
            "n": int(data.shape[0])}


# ----------------------------------------------------------------------
# Shared objects (town, calibrated transmission probability)
# ----------------------------------------------------------------------
@dataclass
class Context:
    cfg: ModelConfig
    settings: dict
    runner: Runner
    quick: bool = False

    def __post_init__(self) -> None:
        self.town = build_town(self.cfg.population,
                               np.random.default_rng(self.settings.get("town_seed", 2018)))
        self._p_level2: float | None = None
        self.calibration: dict = {}

    def n(self, name: str, default: int) -> int:
        n = int(self.settings.get(name, default))
        return max(10, n // 5) if self.quick else n

    @property
    def n_runs(self) -> int:
        n = self.cfg.simulation.n_runs
        return max(20, n // 5) if self.quick else n

    def level2(self, p: float | None = None, cfg: ModelConfig | None = None) -> ABMModel:
        return build_level2_model(cfg or self.cfg, self.town, p if p is not None else self.p_level2)

    @property
    def mean_contacts(self) -> float:
        return self.level2(p=0.1).mean_daily_contacts()

    def level1(self, p: float | None = None, cfg: ModelConfig | None = None) -> ABMModel:
        """Level 1 uses the same mean daily contacts as the Level-2 town."""
        return build_level1_model(cfg or self.cfg, n_agents=self.town.n,
                                  contacts_per_day=self.mean_contacts, p_transmission=p)

    @property
    def p_level2(self) -> float:
        if self._p_level2 is None:
            path = _raw_path("calibration.json")
            if path.exists():
                data = json.loads(path.read_text())
                if (data.get("target_R0") == self.cfg.disease.R0
                        and data.get("quick", False) == self.quick
                        and np.isclose(data.get("mean_daily_contacts", -1), self.mean_contacts)):
                    self._p_level2 = data["p_level2"]
                    self.calibration = data
            if self._p_level2 is None:
                exp_calibration(self)
        return self._p_level2


# ----------------------------------------------------------------------
# E1 - ODE numerics (Euler vs RK2 vs RK4 vs reference) and final size check
# ----------------------------------------------------------------------
def exp_ode_numerics(ctx: Context) -> None:
    cfg, d = ctx.cfg, ctx.cfg.disease
    N = ctx.town.n
    p = ode.SEIRParameters(d.beta, d.sigma, d.gamma, N)
    t_end = 200.0
    y0, _ = ode.initial_state(N, 0.0, d.vaccine_efficacy, cfg.simulation.n_seed)
    t_days = np.arange(0, t_end + 1)
    ref = ode.solve_reference(p, y0, t_days)
    ref_metrics = ode.trajectory_metrics(t_days, ref, N)
    ref_fine = ode.solve_reference(p, y0, np.linspace(0, t_end, 20001))
    ref_peak = ref_fine[:, 2].max()

    rows, store = [], {"t_ref": t_days, "ref": ref}
    for method in ("euler", "rk2", "rk4"):
        for dt in ctx.settings.get("ode_dt_grid", [2.0, 1.0, 0.5, 0.25, 0.125, 0.0625]):
            t0 = time.perf_counter()
            t, Y = ode.solve_fixed_step(p, y0, t_end, dt, method)
            elapsed = time.perf_counter() - t0
            stride = int(round(1.0 / dt)) if dt <= 1 else None
            if stride:
                on_days = Y[::stride]
            else:   # dt = 2: compare on even days only
                on_days = Y
            ref_on = ref[::int(round(dt))] if dt > 1 else ref
            err = np.abs(on_days - ref_on)
            m = ode.trajectory_metrics(t, Y, N)
            rows.append({
                "method": method, "dt": dt, "steps": len(t) - 1,
                "max_abs_error_I": float(err[:, 2].max()),
                "max_abs_error_all": float(err.max()),
                "peak_I": m["peak_infectious"], "peak_error": m["peak_infectious"] - ref_peak,
                "time_to_peak": m["time_to_peak"],
                "final_size_error": (m["attack_rate"] - ref_metrics["attack_rate"]) * N,
                "min_value": m["min_value"], "runtime_ms": elapsed * 1e3,
            })
            if dt in (2.0, 1.0):
                store[f"{method}_dt{dt:g}_t"] = t
                store[f"{method}_dt{dt:g}_Y"] = Y
    df = pd.DataFrame(rows)
    # Observed order of convergence between successive step sizes.
    df["observed_order"] = np.nan
    for method, grp in df.groupby("method"):
        e = grp["max_abs_error_I"].to_numpy()
        h = grp["dt"].to_numpy()
        orders = np.log(e[:-1] / e[1:]) / np.log(h[:-1] / h[1:])
        df.loc[grp.index[1:], "observed_order"] = orders
    _save_table(df, "ode_convergence")

    # Vaccination scenarios with RK2 (dt = 0.1 d) and the analytic final size.
    scen_rows = []
    for name, cov in ctx.settings["scenario_coverages"].items():
        y0c, V = ode.initial_state(N, cov, d.vaccine_efficacy, cfg.simulation.n_seed)
        # Long horizon: near-critical outbreaks (R_eff ~ 1) take years to die out.
        t, Y = ode.solve_fixed_step(p, y0c, 3650.0, 0.1, "rk2")
        m = ode.trajectory_metrics(t, Y, N)
        i0 = cfg.simulation.n_seed / N
        analytic = ode.final_attack_rate(d.R0, cov, d.vaccine_efficacy, i0)
        store[f"scenario_{name}_t"] = t[:3651:10]
        store[f"scenario_{name}_Y"] = Y[:3651:10]
        scen_rows.append({"scenario": name, "coverage": cov,
                          "R_eff": ode.effective_R(d.R0, cov, d.vaccine_efficacy),
                          "attack_rate_rk2": m["attack_rate"],
                          "attack_rate_final_size_eq": analytic,
                          "peak_infectious": m["peak_infectious"],
                          "time_to_peak": m["time_to_peak"], "max_exposed": m["max_exposed"]})
    _save_table(pd.DataFrame(scen_rows), "ode_scenarios")
    np.savez_compressed(_raw_path("ode_trajectories.npz"), **store)


# ----------------------------------------------------------------------
# E2 - calibration of the Level-2 transmission probability, R0(p)
# ----------------------------------------------------------------------
def exp_calibration(ctx: Context) -> None:
    cfg = ctx.cfg
    rng = np.random.default_rng(np.random.SeedSequence([cfg.simulation.base_seed,
                                                        _key("calibration")]))
    n_trials = ctx.n("n_runs_r0", 1500)
    p2, r0_2, half_2 = calibrate_transmission(lambda p: ctx.level2(p=p), cfg.disease.R0, rng,
                                              p_initial=0.15, n_trials=n_trials)
    ctx._p_level2 = p2
    level1 = ctx.level1()
    r0_1, half_1, _ = estimate_R0(level1, rng, n_trials)
    data = {"target_R0": cfg.disease.R0, "quick": ctx.quick, "p_level2": p2,
            "R0_level2_estimate": r0_2, "R0_level2_ci": half_2,
            "p_level1": level1.p_transmission, "R0_level1_estimate": r0_1,
            "R0_level1_ci": half_1, "mean_daily_contacts": ctx.mean_contacts,
            "town": ctx.town.summary()}
    ctx.calibration = data
    _raw_path("calibration.json").write_text(json.dumps(data, indent=2))
    _save_table(pd.DataFrame([{k: v for k, v in data.items() if k != "town"}]), "calibration")
    _save_table(pd.DataFrame([ctx.town.summary()]), "town_summary")


# ----------------------------------------------------------------------
# E3 - Level 1 ABM vs ODE and Level 1 vs Level 2 in four vaccination scenarios
# ----------------------------------------------------------------------
def exp_scenarios(ctx: Context) -> None:
    cfg, d = ctx.cfg, ctx.cfg.disease
    N = ctx.town.n
    n_runs = ctx.n_runs
    rows, store = [], {}
    for level, model in (("level1", ctx.level1()), ("level2", ctx.level2())):
        for name, cov in ctx.settings["scenario_coverages"].items():
            df, curves, ages = ctx.runner.monte_carlo(model, n_runs, f"scenario/{name}",
                                                      collect_curves=True, coverage=cov)
            df.insert(0, "level", level)
            df.insert(1, "scenario", name)
            df.insert(2, "coverage", cov)
            df.to_csv(_raw_path(f"runs_{level}_{name}.csv"), index=False)
            major = df["major_outbreak"].to_numpy()
            for tag, mask in (("all", None), ("major", major)):
                st = _curve_stats(curves, mask)
                for k in ("mean", "p05", "p50", "p95"):
                    store[f"{level}_{name}_{tag}_{k}"] = st[k]
            if ages is not None:
                store[f"{level}_{name}_age_rates"] = ages
            summary = summarize_runs(df)
            summary_major = summarize_runs(df, conditional_on_major=True)
            row = {"level": level, "scenario": name, "coverage": cov, **summary}
            for k in ("attack_rate", "peak_infectious", "time_to_peak", "duration"):
                row[f"{k}_major_mean"] = summary_major[f"{k}_mean"]
                row[f"{k}_major_sd"] = summary_major[f"{k}_sd"]
            setting_cols = [c for c in df.columns if c.startswith("setting_")]
            for c in setting_cols:
                row[c] = float(df[c].mean())
            rows.append(row)

    # Deterministic ODE and branching-process references for the same scenarios.
    for name, cov in ctx.settings["scenario_coverages"].items():
        r_eff = ode.effective_R(d.R0, cov, d.vaccine_efficacy)
        p = ode.SEIRParameters(d.beta, d.sigma, d.gamma, N)
        y0, _ = ode.initial_state(N, cov, d.vaccine_efficacy, cfg.simulation.n_seed)
        t, Y = ode.solve_fixed_step(p, y0, 3650.0, 0.1, "rk2")
        m = ode.trajectory_metrics(t, Y, N)
        keep = slice(0, 10 * cfg.simulation.t_max + 1, 10)
        store[f"ode_{name}_t"] = t[keep]
        store[f"ode_{name}_Y"] = Y[keep]
        rows.append({"level": "ode", "scenario": name, "coverage": cov,
                     "attack_rate_mean": m["attack_rate"],
                     "total_infected_mean": m["attack_rate"] * N,
                     "peak_infectious_mean": m["peak_infectious"],
                     "time_to_peak_mean": m["time_to_peak"],
                     "max_exposed_mean": m["max_exposed"],
                     "p_major": ode.major_outbreak_probability(r_eff, "geometric"),
                     "p_major_poisson": ode.major_outbreak_probability(r_eff, "poisson"),
                     "R_eff": r_eff})
    _save_table(pd.DataFrame(rows), "scenario_summary")
    np.savez_compressed(_raw_path("scenario_curves.npz"), **store)


# ----------------------------------------------------------------------
# E4 - vaccination coverage sweep (ODE, Level 1, Level 2)
# ----------------------------------------------------------------------
def exp_coverage_sweep(ctx: Context) -> None:
    d = ctx.cfg.disease
    n_runs = ctx.n("n_runs_sweep", 100)
    rows = []
    i0 = ctx.cfg.simulation.n_seed / ctx.town.n
    for cov in ctx.settings["coverage_grid"]:
        rows.append({"level": "ode", "coverage": cov,
                     "attack_rate_mean": ode.final_attack_rate(d.R0, cov, d.vaccine_efficacy, i0),
                     "p_major": ode.major_outbreak_probability(
                         ode.effective_R(d.R0, cov, d.vaccine_efficacy), "geometric"),
                     "p_major_poisson": ode.major_outbreak_probability(
                         ode.effective_R(d.R0, cov, d.vaccine_efficacy), "poisson")})
    for level, model in (("level1", ctx.level1()), ("level2", ctx.level2())):
        for cov in ctx.settings["coverage_grid"]:
            df, _, _ = ctx.runner.monte_carlo(model, n_runs, "coverage_sweep", coverage=cov)
            rows.append({"level": level, "coverage": cov, **summarize_runs(df)})
    _save_table(pd.DataFrame(rows), "coverage_sweep")


# ----------------------------------------------------------------------
# E5 - transmission probability: R0(p) and outbreak size at two coverages
# ----------------------------------------------------------------------
def exp_transmission_sweep(ctx: Context) -> None:
    d = ctx.cfg.disease
    p_ref = ctx.p_level2
    n_runs = ctx.n("n_runs_sweep", 100)
    n_trials = ctx.n("n_runs_r0", 1500) // 2
    rng = np.random.default_rng(np.random.SeedSequence([ctx.cfg.simulation.base_seed,
                                                        _key("R0_of_p")]))
    rows = []
    for mult in ctx.settings["p_multipliers"]:
        p = mult * p_ref
        m1, m2 = ctx.level1(p=p), ctx.level2(p=p)
        r0_2, half_2, _ = estimate_R0(m2, rng, n_trials)
        r0_1 = p * m1.meta["contacts_per_day"] * d.infectious_mean
        for level, model, r0 in (("level1", m1, r0_1), ("level2", m2, r0_2)):
            for cov in (0.0, ctx.settings["reference_coverage"]):
                df, _, _ = ctx.runner.monte_carlo(model, n_runs, "transmission_sweep",
                                                  coverage=cov)
                rows.append({"level": level, "p": p, "p_multiplier": mult, "coverage": cov,
                             "R0": r0, "R0_ci": half_2 if level == "level2" else 0.0,
                             **summarize_runs(df)})
    _save_table(pd.DataFrame(rows), "transmission_sweep")


# ----------------------------------------------------------------------
# E6 - two-way sweep: transmission probability x coverage (Level 2)
# ----------------------------------------------------------------------
def exp_heatmap(ctx: Context) -> None:
    p_ref = ctx.p_level2
    n_runs = ctx.n("n_runs_heatmap", 40)
    mults = np.round(np.arange(0.25, 1.51, 0.125), 4)
    rows = []
    for mult in mults:
        model = ctx.level2(p=mult * p_ref)
        for cov in ctx.settings["heatmap_coverages"]:
            df, _, _ = ctx.runner.monte_carlo(model, n_runs, "heatmap", coverage=cov)
            rows.append({"p": mult * p_ref, "p_multiplier": mult, "coverage": cov,
                         **summarize_runs(df)})
    _save_table(pd.DataFrame(rows), "heatmap_p_coverage")


# ----------------------------------------------------------------------
# E7 - one-at-a-time sensitivity analysis (ODE, Level 1, Level 2)
# ----------------------------------------------------------------------
def _sensitivity_variants(ctx: Context, change: float):
    """(name, label, low cfg/p, high cfg/p) for the one-at-a-time analysis."""
    d, c = ctx.cfg.disease, ctx.cfg.contacts
    lo, hi = 1 - change, 1 + change
    return [
        ("p", f"Transmission prob. p (x{lo:g}/x{hi:g})", {"p_mult": lo}, {"p_mult": hi}),
        ("sigma", f"Progression rate sigma (x{lo:g}/x{hi:g})",
         {"disease": {"latent_mean": d.latent_mean / lo}},
         {"disease": {"latent_mean": d.latent_mean / hi}}),
        ("gamma", f"Recovery rate gamma (x{lo:g}/x{hi:g})",
         {"disease": {"infectious_mean": d.infectious_mean / lo}},
         {"disease": {"infectious_mean": d.infectious_mean / hi}}),
        ("coverage", "Vaccination coverage (0.80/0.90)", {"coverage": 0.80}, {"coverage": 0.90}),
        ("efficacy", "Vaccine effectiveness (0.93/0.99)",
         {"disease": {"vaccine_efficacy": 0.93}}, {"disease": {"vaccine_efficacy": 0.99}}),
        ("class_contacts", f"Class contacts (x{lo:g}/x{hi:g})",
         {"contacts": {"class_contacts": c.class_contacts * lo}},
         {"contacts": {"class_contacts": c.class_contacts * hi}}),
        ("community", f"Community contacts (x{lo:g}/x{hi:g})",
         {"contacts": {"community_weekday": c.community_weekday * lo,
                       "community_weekend": c.community_weekend * lo}},
         {"contacts": {"community_weekday": c.community_weekday * hi,
                       "community_weekend": c.community_weekend * hi}}),
    ]


def exp_sensitivity(ctx: Context) -> None:
    base_cov = ctx.settings["reference_coverage"]
    change = ctx.settings.get("sensitivity_change", 0.2)
    n_runs = ctx.n_runs
    p2 = ctx.p_level2
    p1 = ctx.level1().p_transmission
    c1 = ctx.mean_contacts
    N = ctx.town.n
    rows = []

    def evaluate(level: str, spec: dict) -> dict:
        cfg = ctx.cfg
        if "disease" in spec or "contacts" in spec:
            cfg = cfg.with_updates(**{k: v for k, v in spec.items()
                                      if k in ("disease", "contacts")})
        cov = spec.get("coverage", base_cov)
        mult = spec.get("p_mult", 1.0)
        eff = cfg.disease.vaccine_efficacy
        if level == "ode":
            beta = mult * p1 * c1
            p = ode.SEIRParameters(beta, cfg.disease.sigma, cfg.disease.gamma, N)
            y0, _ = ode.initial_state(N, cov, eff, ctx.cfg.simulation.n_seed)
            t, Y = ode.solve_fixed_step(p, y0, 3650.0, 0.1, "rk2")
            m = ode.trajectory_metrics(t, Y, N)
            return {"attack_rate_mean": m["attack_rate"],
                    "peak_infectious_mean": m["peak_infectious"],
                    "time_to_peak_mean": m["time_to_peak"], "p_major": np.nan}
        model = (ctx.level1(p=mult * p1, cfg=cfg) if level == "level1"
                 else ctx.level2(p=mult * p2, cfg=cfg))
        df, _, _ = ctx.runner.monte_carlo(model, n_runs, "sensitivity",
                                          coverage=cov, efficacy=eff)
        return summarize_runs(df)

    for level in ("ode", "level1", "level2"):
        base = evaluate(level, {})
        rows.append({"level": level, "parameter": "baseline", "label": "baseline",
                     "variant": "base", **base})
        for name, label, low, high in _sensitivity_variants(ctx, change):
            if level != "level2" and name in ("class_contacts", "community"):
                continue
            for variant, spec in (("low", low), ("high", high)):
                rows.append({"level": level, "parameter": name, "label": label,
                             "variant": variant, **evaluate(level, spec)})
    _save_table(pd.DataFrame(rows), "sensitivity_oat")


# ----------------------------------------------------------------------
# E8 - Level-2 interventions: clustered refusal and case isolation
# ----------------------------------------------------------------------
def exp_interventions(ctx: Context) -> None:
    n_runs = ctx.n_runs
    rows = []
    model = ctx.level2()
    for cov in (0.80, 0.85, 0.90, 0.95):
        for mode in ("random", "household"):
            df, _, _ = ctx.runner.monte_carlo(model, n_runs, "refusal", coverage=cov,
                                              refusal_mode=mode)
            rows.append({"experiment": "refusal", "coverage": cov, "refusal_mode": mode,
                         "isolation_compliance": 0.0, **summarize_runs(df)})
    for compliance in (0.0, 0.25, 0.5, 0.75):
        cfg = ctx.cfg.with_updates(intervention={"isolation_compliance": compliance})
        m = ctx.level2(cfg=cfg)
        for cov in (0.0, ctx.settings["reference_coverage"]):
            df, _, _ = ctx.runner.monte_carlo(m, n_runs, "isolation", coverage=cov)
            rows.append({"experiment": "isolation", "coverage": cov, "refusal_mode": "random",
                         "isolation_compliance": compliance, **summarize_runs(df)})
    _save_table(pd.DataFrame(rows), "interventions")


EXPERIMENTS = {
    "ode": exp_ode_numerics,
    "calibration": exp_calibration,
    "scenarios": exp_scenarios,
    "coverage": exp_coverage_sweep,
    "transmission": exp_transmission_sweep,
    "heatmap": exp_heatmap,
    "sensitivity": exp_sensitivity,
    "interventions": exp_interventions,
}
