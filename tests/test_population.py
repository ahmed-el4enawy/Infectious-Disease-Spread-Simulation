"""Synthetic town and vaccination assignment."""
import numpy as np
import pytest

from epidemic.population import PRESCHOOL, PRIMARY, SECONDARY, WORKER, build_town
from epidemic.vaccination import assign_immunity


def test_town_size_and_roles(town, small_cfg):
    assert town.n == small_cfg.population.n_agents
    assert np.all(town.age >= 0)
    school_age = (town.age >= 4) & (town.age <= 17)
    pupils = np.isin(town.role, (PRIMARY, SECONDARY))
    assert np.all(~pupils | school_age)
    assert np.all(town.class_group[pupils] >= 0) and np.all(town.school[pupils] >= 0)
    workers = town.role == WORKER
    assert np.all((town.age[workers] >= 18) & (town.age[workers] <= 64))
    assert np.all(town.workplace[workers] >= 0)
    assert np.all(town.workplace[~workers] == -1)
    assert np.all(town.class_group[~np.isin(town.role, (PRESCHOOL, PRIMARY, SECONDARY))] == -1)


def test_classes_are_single_age_and_bounded(town, small_cfg):
    pupils = np.isin(town.role, (PRIMARY, SECONDARY))
    for c in np.unique(town.class_group[pupils]):
        members = town.class_group == c
        assert np.unique(town.age[members]).size == 1
        assert members.sum() <= small_cfg.population.class_size


def test_households_have_an_adult(town):
    for h in np.unique(town.household):
        assert town.age[town.household == h].max() >= 18


def test_town_is_reproducible(small_cfg):
    a = build_town(small_cfg.population, np.random.default_rng(11))
    b = build_town(small_cfg.population, np.random.default_rng(11))
    assert np.array_equal(a.age, b.age) and np.array_equal(a.workplace, b.workplace)


@pytest.mark.parametrize("mode", ["random", "household"])
def test_vaccination_coverage_exact(town, mode):
    rng = np.random.default_rng(5)
    immune, vacc = assign_immunity(rng, town.n, 0.85, 0.97, age=town.age,
                                   household=town.household, min_age=1,
                                   maternal_immunity=0.0, mode=mode)
    eligible = town.age >= 1
    assert vacc[eligible].sum() == round(0.85 * eligible.sum())
    assert not vacc[~eligible].any()
    assert np.all(vacc[immune])          # immunity only through vaccination here
    assert immune.sum() / vacc.sum() == pytest.approx(0.97, abs=0.02)


def test_household_refusal_is_clustered(town):
    rng = np.random.default_rng(6)
    _, v_rand = assign_immunity(rng, town.n, 0.8, 1.0, age=town.age, household=town.household,
                                mode="random")
    _, v_hh = assign_immunity(rng, town.n, 0.8, 1.0, age=town.age, household=town.household,
                              mode="household")

    def households_with_refuser(v):
        refusers = (~v) & (town.age >= 1)
        return np.unique(town.household[refusers]).size

    assert households_with_refuser(v_hh) < 0.6 * households_with_refuser(v_rand)


def test_maternal_immunity_only_for_infants(town):
    rng = np.random.default_rng(8)
    immune, vacc = assign_immunity(rng, town.n, 0.0, 0.97, age=town.age, maternal_immunity=1.0)
    assert np.array_equal(immune, town.age < 1)
    assert not vacc.any()


def test_invalid_vaccination_inputs(town):
    rng = np.random.default_rng(0)
    with pytest.raises(ValueError):
        assign_immunity(rng, town.n, 1.2, 0.9)
    with pytest.raises(ValueError):
        assign_immunity(rng, town.n, 0.5, 0.9, mode="household")
