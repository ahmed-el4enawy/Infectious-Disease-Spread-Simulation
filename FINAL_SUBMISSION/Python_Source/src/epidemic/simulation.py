"""Daily-step stochastic agent-based SEIR engine shared by both ABM levels.

Contact structure
-----------------
Contacts happen inside *contact layers* (settings). Every layer partitions
some or all agents into groups: households, school classes, whole schools,
workplaces or the whole town (community). A member of group g with n_g
members meets c_eff = min(c, n_g - 1) other members per day, chosen
uniformly. For households, c_eff = n_g - 1: everyone meets everyone.

Transmission
------------
Each contact with an infectious agent transmits with probability p, the
per-contact *transmission probability*. The expected number of infectious
contacts of susceptible agent i in layer k on day t is

    lambda_ik(t) = c_eff,k / (n_g - 1) * I_g(t),     g = group of i in layer k,

and the daily infection probability (independent Poisson contacts) is

    P_i(t) = 1 - exp(-p * sum_k lambda_ik(t))    (always in [0, 1)).

The setting of each new infection is drawn in proportion to the layer
hazards. Level 1 has a single community layer containing all agents
(homogeneous mixing). Its expected dynamics reduce to the SEIR ODE with
beta = p * c (mean-field limit).

Time step
---------
One day. On day t the hazards are computed from the states at the start of
the day, timers of E and I agents are decremented at the end of the day,
and agents infected on day t then enter E with a freshly drawn latent period.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

from .agents import Agents
from .config import ModelConfig
from .disease import INFECTIOUS, SUSCEPTIBLE, DurationDistribution
from .population import Town
from .vaccination import assign_immunity


class ContactLayer:
    """One setting in which agents meet (household, class, school, work, community)."""

    def __init__(self, name: str, group: np.ndarray, weekday_contacts: float | None,
                 weekend_contacts: float | None, household: bool = False) -> None:
        """``*_contacts=None`` means 'meet every group member'; ``0`` means inactive."""
        self.name = name
        self.group = np.asarray(group, np.int64)
        self.household = household
        self.members = np.flatnonzero(self.group >= 0)
        self.member_group = self.group[self.members]
        self.n_groups = int(self.member_group.max()) + 1 if self.members.size else 0
        self.size = np.bincount(self.member_group, minlength=self.n_groups)
        self.weekday_contacts = weekday_contacts
        self.weekend_contacts = weekend_contacts
        self._factor = {False: self._make_factor(weekday_contacts),
                        True: self._make_factor(weekend_contacts)}

    def _make_factor(self, contacts: float | None) -> np.ndarray | None:
        if contacts is not None and contacts < 0:
            raise ValueError("contacts must be >= 0")
        if contacts == 0 or self.n_groups == 0:
            return None
        others = np.maximum(self.size - 1, 0).astype(float)
        if contacts is None:
            return (others > 0).astype(float)
        return np.where(others > 0, np.minimum(contacts, others) / np.maximum(others, 1), 0.0)

    def factor(self, weekend: bool) -> np.ndarray | None:
        """Per-group factor c_eff / (n_g - 1), or None when the layer is closed."""
        return self._factor[weekend]

    def contacts_per_agent(self, weekend: bool, n_agents: int) -> np.ndarray:
        """Effective daily contacts of each agent in this layer."""
        out = np.zeros(n_agents)
        f = self.factor(weekend)
        if f is not None:
            out[self.members] = f[self.member_group] * (self.size[self.member_group] - 1)
        return out


@dataclass
class SimulationResult:
    """Output of one stochastic run."""

    counts: np.ndarray            # (t_max+1, 5) agents in S, E, I, R, V at end of each day
    incidence: np.ndarray         # (t_max+1,) new infections per day (day 0 = index cases)
    end_day: int                  # first day with no E or I agents
    n_agents: int
    n_seed: int
    layer_names: tuple[str, ...]
    source_layer: np.ndarray      # per agent: layer index, -2 index case, -1 never infected
    vaccinated: np.ndarray        # per agent bool
    age: np.ndarray | None = None


@dataclass
class ABMModel:
    """A complete, runnable agent-based SEIR model."""

    name: str
    n: int
    layers: list[ContactLayer]
    p_transmission: float
    latent: DurationDistribution
    infectious: DurationDistribution
    age: np.ndarray | None = None
    household: np.ndarray | None = None
    vaccine_min_age: int = 1
    maternal_immunity: float = 0.0
    isolation_compliance: float = 0.0
    isolation_delay: int = 3
    meta: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not 0.0 <= self.p_transmission <= 1.0:
            raise ValueError("p_transmission must be a probability in [0, 1]")
        if not 0.0 <= self.isolation_compliance <= 1.0:
            raise ValueError("isolation_compliance must be in [0, 1]")

    @property
    def layer_names(self) -> tuple[str, ...]:
        return tuple(layer.name for layer in self.layers)

    def mean_daily_contacts(self) -> float:
        """Population-average effective contacts per day (5 weekdays + 2 weekend days)."""
        weekday = sum(layer.contacts_per_agent(False, self.n) for layer in self.layers)
        weekend = sum(layer.contacts_per_agent(True, self.n) for layer in self.layers)
        return float(np.mean((5 * weekday + 2 * weekend) / 7))

    # ------------------------------------------------------------------
    def run(self, rng: np.random.Generator, coverage: float = 0.0, efficacy: float = 0.97,
            n_seed: int = 1, t_max: int = 365, refusal_mode: str = "random",
            start_weekday: int | None = None, stop_when_no_infectious: bool = False
            ) -> SimulationResult:
        """Simulate one outbreak and return its time series and agent histories."""
        if t_max < 1:
            raise ValueError("t_max must be >= 1")
        agents = Agents(self.n, self.age, self.household)
        immune, vaccinated = assign_immunity(
            rng, self.n, coverage, efficacy, age=self.age, household=self.household,
            min_age=self.vaccine_min_age, maternal_immunity=self.maternal_immunity,
            mode=refusal_mode)
        agents.set_immunity(immune, vaccinated)
        isolation = self.isolation_compliance > 0
        if isolation:
            agents.complies = rng.random(self.n) < self.isolation_compliance
        seeds = agents.seed(rng, n_seed, self.infectious)
        offset = int(rng.integers(7)) if start_weekday is None else int(start_weekday)

        counts = np.zeros((t_max + 1, 5), np.int32)
        incidence = np.zeros(t_max + 1, np.int32)
        counts[0] = agents.counts()
        incidence[0] = seeds.size
        end_day = t_max
        p = self.p_transmission
        n_layers = len(self.layers)

        for day in range(t_max):
            weekend = (day + offset) % 7 >= 5
            infectious = agents.state == INFECTIOUS
            new = np.empty(0, np.int64)
            new_layer = np.empty(0, np.int8)
            if infectious.any():
                sus = np.flatnonzero(agents.state == SUSCEPTIBLE)
                if sus.size:
                    mobile = (infectious & ~agents.isolating(day, self.isolation_delay)
                              if isolation else infectious)
                    hazard = np.zeros((n_layers, sus.size))
                    for k, layer in enumerate(self.layers):
                        f = layer.factor(weekend)
                        if f is None:
                            continue
                        src = infectious if layer.household else mobile
                        inf_per_group = np.bincount(layer.member_group[src[layer.members]],
                                                    minlength=layer.n_groups)
                        if not inf_per_group.any():
                            continue
                        g = layer.group[sus]
                        m = g >= 0
                        gm = g[m]
                        hazard[k, m] = f[gm] * inf_per_group[gm]
                    hazard *= p
                    total = hazard.sum(axis=0)
                    hit = rng.random(sus.size) < -np.expm1(-total)
                    if hit.any():
                        new = sus[hit]
                        cum = np.cumsum(hazard[:, hit], axis=0)
                        u = (1.0 - rng.random(new.size)) * cum[-1]
                        new_layer = (cum < u).sum(axis=0).astype(np.int8)
            agents.progress(day, rng, self.infectious)
            agents.expose(new, day, new_layer, self.latent, rng)
            counts[day + 1] = agents.counts()
            incidence[day + 1] = new.size
            if stop_when_no_infectious and not (agents.state == INFECTIOUS).any():
                end_day = day + 1
                counts[day + 2:] = counts[day + 1]
                break
            if agents.n_active == 0:
                end_day = day + 1
                counts[day + 2:] = counts[day + 1]
                break

        return SimulationResult(counts=counts, incidence=incidence, end_day=end_day,
                                n_agents=self.n, n_seed=int(seeds.size),
                                layer_names=self.layer_names,
                                source_layer=agents.source_layer.copy(),
                                vaccinated=agents.vaccinated.copy(),
                                age=None if self.age is None else self.age.copy())


# ----------------------------------------------------------------------
# Model builders
# ----------------------------------------------------------------------
def build_level1_model(cfg: ModelConfig, n_agents: int | None = None,
                       contacts_per_day: float = 10.0, p_transmission: float | None = None,
                       durations: str = "exponential") -> ABMModel:
    """Level 1: homogeneous random mixing, memoryless stage durations.

    By default p is chosen so that R0 = p * c * D_I equals ``cfg.disease.R0``.
    """
    d = cfg.disease
    n = n_agents or cfg.population.n_agents
    if p_transmission is None:
        p_transmission = d.R0 / (contacts_per_day * d.infectious_mean)
    if durations == "exponential":
        latent = DurationDistribution("exponential", d.latent_mean)
        infectious = DurationDistribution("exponential", d.infectious_mean)
    else:
        latent = DurationDistribution("normal", d.latent_mean, d.latent_sd)
        infectious = DurationDistribution("normal", d.infectious_mean, d.infectious_sd)
    layer = ContactLayer("community", np.zeros(n, np.int64), contacts_per_day, contacts_per_day)
    return ABMModel(name="Level 1 (homogeneous)", n=n, layers=[layer],
                    p_transmission=p_transmission, latent=latent, infectious=infectious,
                    vaccine_min_age=0, maternal_immunity=0.0,
                    meta={"contacts_per_day": contacts_per_day})


def build_level2_model(cfg: ModelConfig, town: Town, p_transmission: float) -> ABMModel:
    """Level 2: structured town with households, schools, workplaces and community."""
    d, c, iv = cfg.disease, cfg.contacts, cfg.intervention
    n = town.n
    layers = [
        ContactLayer("household", town.household, None, None, household=True),
        ContactLayer("class", town.class_group, c.class_contacts, 0),
        ContactLayer("school", town.school, c.school_contacts, 0),
        ContactLayer("work", town.workplace, c.work_contacts, 0),
        ContactLayer("community", np.zeros(n, np.int64), c.community_weekday,
                     c.community_weekend),
    ]
    return ABMModel(name="Level 2 (structured)", n=n, layers=layers,
                    p_transmission=p_transmission,
                    latent=DurationDistribution("normal", d.latent_mean, d.latent_sd),
                    infectious=DurationDistribution("normal", d.infectious_mean,
                                                    d.infectious_sd),
                    age=town.age, household=town.household, vaccine_min_age=1,
                    maternal_immunity=d.maternal_immunity,
                    isolation_compliance=iv.isolation_compliance,
                    isolation_delay=iv.isolation_delay)


# ----------------------------------------------------------------------
# Reproduction number
# ----------------------------------------------------------------------
def estimate_R0(model: ABMModel, rng: np.random.Generator, n_trials: int = 2000
                ) -> tuple[float, float, np.ndarray]:
    """Monte Carlo estimate of R0: mean secondary cases of one random index case.

    Secondary cases are prevented from becoming infectious (latent period set to
    10^6 days), so only infections caused directly by the index case are counted
    in a fully susceptible population. Returns (mean, 95 % CI half-width, samples).
    """
    probe = replace(model, latent=DurationDistribution("fixed", 1e6), isolation_compliance=0.0)
    secondary = np.empty(n_trials)
    for k in range(n_trials):
        res = probe.run(rng, coverage=0.0, n_seed=1, t_max=400, stop_when_no_infectious=True)
        secondary[k] = res.incidence[1:].sum()
    half = 1.96 * secondary.std(ddof=1) / np.sqrt(n_trials)
    return float(secondary.mean()), float(half), secondary


def calibrate_transmission(build, target_R0: float, rng: np.random.Generator,
                           p_initial: float = 0.1, iterations: int = 4,
                           n_trials: int = 1500) -> tuple[float, float, float]:
    """Find p such that ``estimate_R0(build(p))`` matches ``target_R0``.

    ``build`` maps a transmission probability to an :class:`ABMModel`.
    Uses multiplicative fixed-point updates (R0 is nearly proportional to p).
    Returns (p, R0 estimate, CI half-width).
    """
    p = p_initial
    for _ in range(iterations):
        r0, _, _ = estimate_R0(build(p), rng, n_trials)
        p = min(1.0, p * target_R0 / max(r0, 1e-9))
    r0, half, _ = estimate_R0(build(p), rng, n_trials * 2)
    return p, r0, half
