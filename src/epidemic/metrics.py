"""Outbreak metrics and Monte Carlo summary statistics."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from .agents import INDEX_CASE
from .disease import EXPOSED, IMMUNE, INFECTIOUS, RECOVERED, SUSCEPTIBLE
from .simulation import SimulationResult

AGE_BANDS = ((0, 4), (5, 11), (12, 17), (18, 39), (40, 64), (65, 120))
AGE_BAND_LABELS = ("0-4", "5-11", "12-17", "18-39", "40-64", "65+")


def outbreak_metrics(res: SimulationResult, major_fraction: float = 0.01) -> dict:
    """Scalar outcomes of one run.

    total_infected        agents ever infected, including index cases
    attack_rate           total_infected / N
    attack_rate_susc      total_infected / agents susceptible at t = 0
    peak_infectious       maximum number of simultaneously infectious agents
    time_to_peak          day on which the peak occurs (d)
    max_exposed           maximum number of simultaneously exposed agents
    duration              day on which no E or I agents remain (d)
    final_recovered       agents in R at the end of the run
    vaccination_coverage  fraction of all agents vaccinated
    immune_fraction       fraction of agents immune at t = 0
    major_outbreak        total_infected >= major_fraction * N
    """
    c = res.counts
    n = res.n_agents
    infected = int((res.source_layer != -1).sum())
    susceptible0 = int(c[0, SUSCEPTIBLE] + c[0, INFECTIOUS])   # index cases were susceptible
    k_peak = int(np.argmax(c[:, INFECTIOUS]))
    out = {
        "total_infected": infected,
        "attack_rate": infected / n,
        "attack_rate_susc": infected / max(susceptible0, 1),
        "peak_infectious": int(c[k_peak, INFECTIOUS]),
        "time_to_peak": k_peak,
        "max_exposed": int(c[:, EXPOSED].max()),
        "duration": int(res.end_day),
        "final_recovered": int(c[-1, RECOVERED]),
        "vaccination_coverage": float(res.vaccinated.mean()),
        "immune_fraction": float(c[0, IMMUNE] / n),
        "major_outbreak": bool(infected >= major_fraction * n),
    }
    infected_by_layer = np.bincount(res.source_layer[res.source_layer >= 0],
                                    minlength=len(res.layer_names))
    for name, k in zip(res.layer_names, infected_by_layer):
        out[f"setting_{name}"] = int(k)
    out["setting_index"] = int((res.source_layer == INDEX_CASE).sum())
    return out


def conservation_ok(res: SimulationResult) -> bool:
    """Every day S+E+I+R+V must equal N and all counts must be non-negative."""
    return bool(np.all(res.counts.sum(axis=1) == res.n_agents) and res.counts.min() >= 0)


def age_attack_rates(res: SimulationResult) -> np.ndarray:
    """Fraction infected within each age band (Level 2 only)."""
    if res.age is None:
        raise ValueError("run has no ages")
    infected = res.source_layer != -1
    rates = []
    for lo, hi in AGE_BANDS:
        band = (res.age >= lo) & (res.age <= hi)
        rates.append(infected[band].mean() if band.any() else np.nan)
    return np.asarray(rates)


# ----------------------------------------------------------------------
# Monte Carlo summaries
# ----------------------------------------------------------------------
def mean_ci(values, confidence: float = 0.95) -> tuple[float, float, float, float]:
    """Mean, standard deviation and Student-t confidence interval of the mean."""
    x = np.asarray(values, float)
    n = x.size
    mean = float(x.mean())
    if n < 2:
        return mean, 0.0, mean, mean
    sd = float(x.std(ddof=1))
    half = float(stats.t.ppf(0.5 + confidence / 2, n - 1) * sd / np.sqrt(n))
    return mean, sd, mean - half, mean + half


def wilson_ci(successes: int, n: int, confidence: float = 0.95) -> tuple[float, float, float]:
    """Proportion with its Wilson score interval."""
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    z = stats.norm.ppf(0.5 + confidence / 2)
    phat = successes / n
    denom = 1 + z ** 2 / n
    centre = (phat + z ** 2 / (2 * n)) / denom
    half = z * np.sqrt(phat * (1 - phat) / n + z ** 2 / (4 * n ** 2)) / denom
    lo = min(phat, max(0.0, centre - half))
    hi = max(phat, min(1.0, centre + half))
    if successes == 0:
        lo = 0.0
    if successes == n:
        hi = 1.0
    return phat, lo, hi


SUMMARY_METRICS = ("total_infected", "attack_rate", "peak_infectious", "time_to_peak",
                   "max_exposed", "duration", "final_recovered", "vaccination_coverage")


def summarize_runs(df: pd.DataFrame, metrics=SUMMARY_METRICS, conditional_on_major: bool = False
                   ) -> dict:
    """Summary of a Monte Carlo batch: mean, SD and 95 % CI of each metric,
    plus the probability of a major outbreak with its Wilson interval."""
    out = {"n_runs": int(len(df))}
    k = int(df["major_outbreak"].sum())
    out["p_major"], out["p_major_lo"], out["p_major_hi"] = wilson_ci(k, len(df))
    data = df[df["major_outbreak"]] if conditional_on_major else df
    for m in metrics:
        if len(data) == 0:
            mean = sd = lo = hi = float("nan")
        else:
            mean, sd, lo, hi = mean_ci(data[m])
        out[f"{m}_mean"], out[f"{m}_sd"] = mean, sd
        out[f"{m}_lo"], out[f"{m}_hi"] = lo, hi
    return out
