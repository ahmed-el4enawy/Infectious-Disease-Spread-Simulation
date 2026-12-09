"""Synthetic-town generator for the Level-2 agent-based model.

Hunter et al. (2018) built their agents from Irish census small-area data.
No census microdata are used here. Instead, a synthetic town is generated from
a small set of documented, *illustrative* distributions (household size,
household composition, school enrolment, employment) in ``PopulationParams``.
The generator is deterministic for a given random seed.

Every agent receives
    age                whole years
    household          household id
    role               HOME, PRESCHOOL, PRIMARY, SECONDARY or WORKER
    class_group        preschool group or school class id (-1 if none)
    school             school id (-1 if none; preschools count as schools)
    workplace          workplace id (-1 if none)
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import PopulationParams

HOME, PRESCHOOL, PRIMARY, SECONDARY, WORKER = range(5)
ROLE_NAMES = ("home", "preschool", "primary", "secondary", "worker")


@dataclass
class Town:
    age: np.ndarray
    household: np.ndarray
    role: np.ndarray
    class_group: np.ndarray
    school: np.ndarray
    workplace: np.ndarray

    @property
    def n(self) -> int:
        return self.age.size

    def summary(self) -> dict[str, float]:
        hh_sizes = np.bincount(self.household)
        wp = self.workplace[self.workplace >= 0]
        cls = self.class_group[self.class_group >= 0]
        return {
            "agents": int(self.n),
            "households": int(hh_sizes.size),
            "mean_household_size": float(hh_sizes.mean()),
            "mean_age": float(self.age.mean()),
            "share_under_18": float(np.mean(self.age < 18)),
            "share_65_plus": float(np.mean(self.age >= 65)),
            "pupils": int(np.isin(self.role, (PRESCHOOL, PRIMARY, SECONDARY)).sum()),
            "classes": int(np.unique(cls).size),
            "schools": int(np.unique(self.school[self.school >= 0]).size),
            "mean_class_size": float(np.bincount(cls).mean()) if cls.size else 0.0,
            "workers": int((self.role == WORKER).sum()),
            "workplaces": int(np.unique(wp).size),
            "mean_workplace_size": float(np.bincount(wp).mean()) if wp.size else 0.0,
        }


def _make_household(size: int, rng: np.random.Generator, pp: PopulationParams) -> list[int]:
    """Return the ages of the members of one household."""
    if size == 1:
        return [int(rng.integers(20, 86))]
    if size == 2:
        if rng.random() < pp.single_parent_prob:
            parent = int(rng.integers(22, 56))
            return [parent, int(rng.integers(0, min(18, parent - 18) + 1))]
        a = int(rng.integers(20, 86))
        b = int(np.clip(round(a + rng.normal(0, 3)), 18, 95))
        return [a, b]
    mother = int(rng.integers(22, 51))
    father = int(np.clip(round(mother + rng.normal(2, 3)), 20, 70))
    ages = [mother, father]
    n_children = size - 2
    if size >= 4 and rng.random() < pp.grandparent_prob:
        ages.append(int(rng.integers(max(mother + 18, 55), 91)))
        n_children -= 1
    oldest = max(0, min(24, mother - 17))
    ages.extend(int(a) for a in rng.integers(0, oldest + 1, size=n_children))
    return ages


def _split_into_groups(members: np.ndarray, group_size: int, rng: np.random.Generator,
                       start_id: int) -> tuple[np.ndarray, int]:
    """Randomly split ``members`` into ceil(n / group_size) near-equal groups."""
    n = members.size
    n_groups = max(1, int(np.ceil(n / group_size)))
    ids = start_id + (rng.permutation(n) % n_groups)
    return ids, start_id + n_groups


def build_town(pp: PopulationParams, rng: np.random.Generator) -> Town:
    """Generate a synthetic town of approximately ``pp.n_agents`` agents."""
    ages: list[int] = []
    household: list[int] = []
    hid = 0
    sizes = np.asarray(pp.household_sizes)
    probs = np.asarray(pp.household_size_probs)
    while len(ages) < pp.n_agents:
        size = int(rng.choice(sizes, p=probs))
        size = min(size, pp.n_agents - len(ages))   # exact population size
        members = _make_household(size, rng, pp)
        ages.extend(members)
        household.extend([hid] * len(members))
        hid += 1
    age = np.asarray(ages, np.int16)
    hh = np.asarray(household, np.int32)
    n = age.size

    role = np.full(n, HOME, np.int8)
    u = rng.random(n)
    role[(age >= 1) & (age <= 3) & (u < pp.preschool_attendance)] = PRESCHOOL
    role[(age >= 4) & (age <= 11) & (u < pp.school_enrolment)] = PRIMARY
    role[(age >= 12) & (age <= 17) & (u < pp.school_enrolment)] = SECONDARY
    role[(age >= 18) & (age <= 64) & (u < pp.employment_rate)] = WORKER

    class_group = np.full(n, -1, np.int32)
    school = np.full(n, -1, np.int32)
    next_class, next_school = 0, 0

    # Preschool: one facility, mixed-age groups.
    pre = np.flatnonzero(role == PRESCHOOL)
    if pre.size:
        class_group[pre], next_class = _split_into_groups(pre, pp.preschool_group_size, rng,
                                                          next_class)
        school[pre] = next_school
        next_school += 1

    # Primary and secondary schools: pupils split across schools, then classes by age.
    for level, capacity in ((PRIMARY, pp.primary_school_capacity),
                            (SECONDARY, pp.secondary_school_capacity)):
        pupils = np.flatnonzero(role == level)
        if pupils.size == 0:
            continue
        n_schools = max(1, int(np.ceil(pupils.size / capacity)))
        assigned = rng.permutation(pupils.size) % n_schools
        for s in range(n_schools):
            in_school = pupils[assigned == s]
            school[in_school] = next_school
            for a in np.unique(age[in_school]):
                cohort = in_school[age[in_school] == a]
                class_group[cohort], next_class = _split_into_groups(cohort, pp.class_size,
                                                                     rng, next_class)
            next_school += 1

    # Workplaces: geometric sizes with the requested mean.
    workplace = np.full(n, -1, np.int32)
    workers = rng.permutation(np.flatnonzero(role == WORKER))
    pos, wid = 0, 0
    while pos < workers.size:
        size = int(rng.geometric(1.0 / pp.mean_workplace_size))
        workplace[workers[pos:pos + size]] = wid
        pos += size
        wid += 1

    return Town(age=age, household=hh, role=role, class_group=class_group,
                school=school, workplace=workplace)
