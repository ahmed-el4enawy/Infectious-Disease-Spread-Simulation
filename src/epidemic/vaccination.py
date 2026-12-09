"""Initial immunity: vaccination (all-or-nothing) and maternal antibodies.

Vaccination model
-----------------
* A fraction ``coverage`` of *eligible* agents is vaccinated.
  Level 1: every agent is eligible. Level 2: agents aged >= ``min_age`` years.
* Each vaccinated agent is fully immune with probability ``efficacy`` and fully
  susceptible otherwise (all-or-nothing vaccine, 97 % for measles following
  Hunter et al. 2018).
* Level 2 only: infants below ``min_age`` are protected by maternal antibodies
  with probability ``maternal_immunity``.

Refusal patterns
----------------
``mode='random'``    unvaccinated agents are a simple random sample.
``mode='household'`` unvaccinated agents are concentrated in whole households
                     (vaccine-hesitant families), with the same overall coverage.
"""
from __future__ import annotations

import numpy as np


def assign_immunity(rng: np.random.Generator, n: int, coverage: float, efficacy: float,
                    age: np.ndarray | None = None, household: np.ndarray | None = None,
                    min_age: int = 1, maternal_immunity: float = 0.0,
                    mode: str = "random") -> tuple[np.ndarray, np.ndarray]:
    """Return boolean masks (immune, vaccinated) of length ``n``."""
    if not 0.0 <= coverage <= 1.0:
        raise ValueError("coverage must be in [0, 1]")
    if not 0.0 <= efficacy <= 1.0:
        raise ValueError("efficacy must be in [0, 1]")
    if mode not in ("random", "household"):
        raise ValueError("mode must be 'random' or 'household'")
    if mode == "household" and household is None:
        raise ValueError("household-clustered refusal needs household ids")

    eligible = np.ones(n, bool) if age is None else (np.asarray(age) >= min_age)
    elig_idx = np.flatnonzero(eligible)
    n_vacc = int(round(coverage * elig_idx.size))
    vaccinated = np.zeros(n, bool)

    if mode == "random":
        vaccinated[rng.choice(elig_idx, size=n_vacc, replace=False)] = True
    else:
        # Whole households refuse, in random order, until the refusal quota is met.
        n_refuse = elig_idx.size - n_vacc
        hh = np.asarray(household)
        rank = np.empty(hh.max() + 1, np.int64)
        rank[rng.permutation(hh.max() + 1)] = np.arange(hh.max() + 1)
        # Eligible agents ordered household by household in random household order.
        ordered = elig_idx[np.argsort(rank[hh[elig_idx]], kind="stable")]
        vaccinated[ordered[n_refuse:]] = True

    immune = vaccinated & (rng.random(n) < efficacy)
    if age is not None and maternal_immunity > 0:
        infants = ~eligible
        immune |= infants & (rng.random(n) < maternal_immunity)
    return immune, vaccinated
