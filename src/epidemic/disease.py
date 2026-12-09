"""Disease states and stage-duration distributions used by the agent models."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# Disease-state codes stored in the per-agent ``state`` array.
SUSCEPTIBLE = 0
EXPOSED = 1
INFECTIOUS = 2
RECOVERED = 3
IMMUNE = 4          # protected at t = 0 (effective vaccination or maternal antibodies)
N_STATES = 5
STATE_LABELS = ("S", "E", "I", "R", "V")

# Allowed transitions; everything else is a modelling error.
VALID_TRANSITIONS = {
    (SUSCEPTIBLE, EXPOSED),
    (EXPOSED, INFECTIOUS),
    (INFECTIOUS, RECOVERED),
    (SUSCEPTIBLE, IMMUNE),     # only during initialisation (vaccination)
    (SUSCEPTIBLE, INFECTIOUS), # only for index cases at t = 0
}


@dataclass(frozen=True)
class DurationDistribution:
    """Distribution of the number of whole days spent in a disease stage.

    kind = 'exponential' : memoryless, matches the ODE (Level 1)
    kind = 'normal'      : N(mean, sd) as in Hunter et al. 2018 (Level 2)
    kind = 'fixed'       : always ``mean`` days

    Draws are rounded to the nearest whole day and floored at 1 day.
    """

    kind: str
    mean: float
    sd: float = 0.0

    def __post_init__(self) -> None:
        if self.kind not in ("exponential", "normal", "fixed"):
            raise ValueError(f"unknown duration kind {self.kind!r}")
        if self.mean <= 0 or self.sd < 0:
            raise ValueError("mean must be > 0 and sd >= 0")

    def sample(self, rng: np.random.Generator, size: int) -> np.ndarray:
        if self.kind == "exponential":
            x = rng.exponential(self.mean, size)
        elif self.kind == "normal":
            x = rng.normal(self.mean, self.sd, size)
        else:
            x = np.full(size, self.mean)
        return np.maximum(1, np.rint(x)).astype(np.int32)
