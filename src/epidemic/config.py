"""Parameter containers, JSON loading and validation.

Every model parameter lives in one of the frozen dataclasses below.
``load_config`` builds them from ``configs/default_parameters.json`` (or any
JSON file with the same layout) and validates every value, so invalid inputs
fail early with an explicit message instead of producing silent nonsense.

Units
-----
* time: days (d)
* rates (beta, sigma, gamma): 1/d
* probabilities and fractions: dimensionless, in [0, 1]
* contacts: contacts per agent per day
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PACKAGE_ROOT / "configs" / "default_parameters.json"


def _check_range(name: str, value: float, low: float, high: float,
                 low_inclusive: bool = True, high_inclusive: bool = True) -> None:
    ok_low = value >= low if low_inclusive else value > low
    ok_high = value <= high if high_inclusive else value < high
    if not (ok_low and ok_high):
        lo = "[" if low_inclusive else "("
        hi = "]" if high_inclusive else ")"
        raise ValueError(f"{name}={value!r} outside the valid range {lo}{low}, {high}{hi}")


@dataclass(frozen=True)
class DiseaseParams:
    """Natural history of a measles-like infection (Hunter et al., 2018).

    R0                basic reproduction number (dimensionless)
    latent_mean/sd    duration of the exposed (E) stage, days
    infectious_mean/sd duration of the infectious (I) stage, days
    vaccine_efficacy  probability that a vaccinated agent is immune (all-or-nothing)
    maternal_immunity probability that an infant (< 1 year) is protected by
                      maternal antibodies (Level 2 only)
    """

    R0: float = 12.0
    latent_mean: float = 10.0
    latent_sd: float = 0.5
    infectious_mean: float = 8.0
    infectious_sd: float = 0.5
    vaccine_efficacy: float = 0.97
    maternal_immunity: float = 0.5

    def __post_init__(self) -> None:
        _check_range("R0", self.R0, 0.0, 100.0, low_inclusive=False)
        _check_range("latent_mean", self.latent_mean, 0.0, 60.0, low_inclusive=False)
        _check_range("infectious_mean", self.infectious_mean, 0.0, 60.0, low_inclusive=False)
        _check_range("latent_sd", self.latent_sd, 0.0, 30.0)
        _check_range("infectious_sd", self.infectious_sd, 0.0, 30.0)
        _check_range("vaccine_efficacy", self.vaccine_efficacy, 0.0, 1.0)
        _check_range("maternal_immunity", self.maternal_immunity, 0.0, 1.0)

    @property
    def sigma(self) -> float:
        """Progression rate E -> I (1/d)."""
        return 1.0 / self.latent_mean

    @property
    def gamma(self) -> float:
        """Recovery rate I -> R (1/d)."""
        return 1.0 / self.infectious_mean

    @property
    def beta(self) -> float:
        """Effective transmission rate (1/d) implied by R0 = beta / gamma."""
        return self.R0 * self.gamma


@dataclass(frozen=True)
class PopulationParams:
    """Synthetic-town generator settings (Level 2). Illustrative values."""

    n_agents: int = 5000
    household_sizes: tuple[int, ...] = (1, 2, 3, 4, 5, 6, 7)
    household_size_probs: tuple[float, ...] = (0.10, 0.17, 0.18, 0.22, 0.17, 0.10, 0.06)
    single_parent_prob: float = 0.30
    grandparent_prob: float = 0.20
    preschool_attendance: float = 0.30
    school_enrolment: float = 0.97
    employment_rate: float = 0.60
    class_size: int = 30
    preschool_group_size: int = 15
    primary_school_capacity: int = 600
    secondary_school_capacity: int = 900
    mean_workplace_size: float = 12.0

    def __post_init__(self) -> None:
        if self.n_agents < 50:
            raise ValueError("n_agents must be >= 50")
        if len(self.household_sizes) != len(self.household_size_probs):
            raise ValueError("household_sizes and household_size_probs differ in length")
        if any(s < 1 for s in self.household_sizes):
            raise ValueError("household sizes must be >= 1")
        if abs(sum(self.household_size_probs) - 1.0) > 1e-6:
            raise ValueError("household_size_probs must sum to 1")
        for name in ("single_parent_prob", "grandparent_prob", "preschool_attendance",
                     "school_enrolment", "employment_rate"):
            _check_range(name, getattr(self, name), 0.0, 1.0)
        for name in ("class_size", "preschool_group_size", "primary_school_capacity",
                     "secondary_school_capacity"):
            if getattr(self, name) < 2:
                raise ValueError(f"{name} must be >= 2")
        _check_range("mean_workplace_size", self.mean_workplace_size, 1.0, 10_000.0)


@dataclass(frozen=True)
class ContactParams:
    """Daily contacts per agent in each non-household setting (Level 2).

    Household members contact every other member every day.
    """

    class_contacts: float = 10.0
    school_contacts: float = 3.0
    work_contacts: float = 6.0
    community_weekday: float = 3.0
    community_weekend: float = 6.0

    def __post_init__(self) -> None:
        for f in fields(self):
            _check_range(f.name, getattr(self, f.name), 0.0, 1000.0)


@dataclass(frozen=True)
class InterventionParams:
    """Level-2 intervention settings.

    isolation_compliance  probability that a case withdraws to the household
                          after ``isolation_delay`` infectious days (rash onset)
    refusal_mode          'random' or 'household' (clustered vaccine refusal)
    """

    isolation_compliance: float = 0.0
    isolation_delay: int = 3
    refusal_mode: str = "random"

    def __post_init__(self) -> None:
        _check_range("isolation_compliance", self.isolation_compliance, 0.0, 1.0)
        if self.isolation_delay < 0:
            raise ValueError("isolation_delay must be >= 0")
        if self.refusal_mode not in ("random", "household"):
            raise ValueError("refusal_mode must be 'random' or 'household'")


@dataclass(frozen=True)
class SimulationParams:
    """Run-control settings shared by both ABM levels."""

    t_max: int = 365
    n_seed: int = 1
    major_outbreak_fraction: float = 0.01
    base_seed: int = 20261224
    n_runs: int = 200

    def __post_init__(self) -> None:
        if self.t_max < 1:
            raise ValueError("t_max must be >= 1")
        if self.n_seed < 1:
            raise ValueError("n_seed must be >= 1")
        if self.n_runs < 1:
            raise ValueError("n_runs must be >= 1")
        _check_range("major_outbreak_fraction", self.major_outbreak_fraction, 0.0, 1.0,
                     low_inclusive=False)


@dataclass(frozen=True)
class ModelConfig:
    disease: DiseaseParams = field(default_factory=DiseaseParams)
    population: PopulationParams = field(default_factory=PopulationParams)
    contacts: ContactParams = field(default_factory=ContactParams)
    intervention: InterventionParams = field(default_factory=InterventionParams)
    simulation: SimulationParams = field(default_factory=SimulationParams)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def with_updates(self, **sections: dict[str, Any]) -> "ModelConfig":
        """Return a copy with some fields replaced, e.g.
        ``cfg.with_updates(disease={"R0": 15})``."""
        new = self
        for section, updates in sections.items():
            current = getattr(new, section)
            new = replace(new, **{section: replace(current, **updates)})
        return new


_SECTIONS = {
    "disease": DiseaseParams,
    "population": PopulationParams,
    "contacts": ContactParams,
    "intervention": InterventionParams,
    "simulation": SimulationParams,
}


def config_from_dict(data: dict[str, Any]) -> ModelConfig:
    """Build and validate a :class:`ModelConfig` from a nested dictionary."""
    unknown = set(data) - set(_SECTIONS) - {"_comment", "experiments"}
    if unknown:
        raise ValueError(f"unknown configuration section(s): {sorted(unknown)}")
    kwargs = {}
    for name, cls in _SECTIONS.items():
        section = {k: v for k, v in data.get(name, {}).items() if not k.startswith("_")}
        allowed = {f.name for f in fields(cls)}
        bad = set(section) - allowed
        if bad:
            raise ValueError(f"unknown parameter(s) in '{name}': {sorted(bad)}")
        for key, value in section.items():
            if isinstance(value, list):
                section[key] = tuple(value)
        kwargs[name] = cls(**section)
    return ModelConfig(**kwargs)


def load_config(path: str | Path | None = None) -> ModelConfig:
    """Load a JSON configuration (defaults to ``configs/default_parameters.json``)."""
    path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return config_from_dict(data)


def load_experiment_settings(path: str | Path | None = None) -> dict[str, Any]:
    """Return the ``experiments`` block of the JSON configuration (may be empty)."""
    path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return data.get("experiments", {})
