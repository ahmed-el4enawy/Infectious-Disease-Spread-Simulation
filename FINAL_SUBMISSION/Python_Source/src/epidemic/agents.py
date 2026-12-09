"""Individual agents, stored as a structure of NumPy arrays.

Each agent ``i`` holds the attributes

    state[i]          disease state (S, E, I, R or V; see ``disease.py``)
    timer[i]          whole days left in the current E or I stage
    exposure_day[i]   day on which the agent was infected (-1 if never)
    onset_day[i]      first day on which the agent was infectious (-1 if never)
    source_layer[i]   setting of infection (index of the contact layer,
                      -2 for an index case, -1 if never infected)
    vaccinated[i]     received the vaccine (whether or not it took)
    complies[i]       would withdraw to the household after rash onset
    age[i]            age in whole years (Level 2; -1 if not modelled)
    household[i]      household identifier (Level 2; -1 if not modelled)

Storing agents column-wise (rather than one Python object per agent) keeps
the model a genuine individual-level simulation, because every agent has its
own state, timers and history, while letting NumPy update thousands of agents
per time step.
"""
from __future__ import annotations

import numpy as np

from .disease import (EXPOSED, IMMUNE, INFECTIOUS, N_STATES, RECOVERED, SUSCEPTIBLE,
                      DurationDistribution)

INDEX_CASE = -2
NEVER = -1


class Agents:
    def __init__(self, n: int, age: np.ndarray | None = None,
                 household: np.ndarray | None = None) -> None:
        if n < 1:
            raise ValueError("need at least one agent")
        self.n = n
        self.age = np.full(n, -1, np.int16) if age is None else np.asarray(age, np.int16)
        self.household = (np.full(n, -1, np.int32) if household is None
                          else np.asarray(household, np.int32))
        if self.age.shape != (n,) or self.household.shape != (n,):
            raise ValueError("age and household arrays must have length n")
        self.reset()

    # ------------------------------------------------------------------
    def reset(self) -> None:
        n = self.n
        self.state = np.full(n, SUSCEPTIBLE, np.int8)
        self.timer = np.zeros(n, np.int32)
        self.exposure_day = np.full(n, NEVER, np.int32)
        self.onset_day = np.full(n, NEVER, np.int32)
        self.source_layer = np.full(n, NEVER, np.int8)
        self.vaccinated = np.zeros(n, bool)
        self.complies = np.zeros(n, bool)

    def set_immunity(self, immune: np.ndarray, vaccinated: np.ndarray) -> None:
        """Apply initial immunity (S -> V) before the simulation starts."""
        immune = np.asarray(immune, bool)
        if immune.shape != (self.n,):
            raise ValueError("immune mask has wrong shape")
        if np.any(self.state[immune] != SUSCEPTIBLE):
            raise RuntimeError("immunity can only be given to susceptible agents")
        self.state[immune] = IMMUNE
        self.vaccinated = np.asarray(vaccinated, bool).copy()

    def seed(self, rng: np.random.Generator, n_seed: int,
             infectious: DurationDistribution, agents: np.ndarray | None = None) -> np.ndarray:
        """Make ``n_seed`` random susceptible agents infectious at day 0."""
        if agents is None:
            candidates = np.flatnonzero(self.state == SUSCEPTIBLE)
            if candidates.size == 0:
                return candidates
            agents = rng.choice(candidates, size=min(n_seed, candidates.size), replace=False)
        agents = np.asarray(agents)
        if np.any(self.state[agents] != SUSCEPTIBLE):
            raise RuntimeError("index cases must be susceptible")
        self.state[agents] = INFECTIOUS
        self.timer[agents] = infectious.sample(rng, agents.size)
        self.exposure_day[agents] = 0
        self.onset_day[agents] = 0
        self.source_layer[agents] = INDEX_CASE
        return agents

    def expose(self, idx: np.ndarray, day: int, layer: np.ndarray,
               latent: DurationDistribution, rng: np.random.Generator) -> None:
        """S -> E for the agents in ``idx`` (infected during ``day``)."""
        if idx.size == 0:
            return
        if np.any(self.state[idx] != SUSCEPTIBLE):
            raise RuntimeError("only susceptible agents can be exposed")
        self.state[idx] = EXPOSED
        self.timer[idx] = latent.sample(rng, idx.size)
        self.exposure_day[idx] = day
        self.source_layer[idx] = layer

    def progress(self, day: int, rng: np.random.Generator,
                 infectious: DurationDistribution) -> tuple[int, int]:
        """End-of-day progression: E -> I and I -> R when the stage timer expires.

        Returns the number of E->I and I->R transitions.
        """
        active = (self.state == EXPOSED) | (self.state == INFECTIOUS)
        self.timer[active] -= 1
        done = active & (self.timer <= 0)
        to_recovered = done & (self.state == INFECTIOUS)
        to_infectious = done & (self.state == EXPOSED)
        self.state[to_recovered] = RECOVERED
        k = int(to_infectious.sum())
        if k:
            self.state[to_infectious] = INFECTIOUS
            self.timer[to_infectious] = infectious.sample(rng, k)
            self.onset_day[to_infectious] = day + 1
        return k, int(to_recovered.sum())

    # ------------------------------------------------------------------
    def isolating(self, day: int, delay: int) -> np.ndarray:
        """Infectious agents that have withdrawn to their household."""
        return (self.complies & (self.state == INFECTIOUS)
                & (day - self.onset_day >= delay))

    def counts(self) -> np.ndarray:
        """Number of agents in S, E, I, R, V."""
        return np.bincount(self.state, minlength=N_STATES)

    def ever_infected(self) -> np.ndarray:
        return self.exposure_day >= 0

    @property
    def n_active(self) -> int:
        return int(np.count_nonzero((self.state == EXPOSED) | (self.state == INFECTIOUS)))


__all__ = ["Agents", "INDEX_CASE", "NEVER", "SUSCEPTIBLE", "EXPOSED", "INFECTIOUS",
           "RECOVERED", "IMMUNE"]
