"""System-dynamics model: conservation, solver accuracy and analytical checks."""
import numpy as np
import pytest

from epidemic import ode_model as ode


@pytest.fixture
def params():
    return ode.SEIRParameters(beta=1.5, sigma=0.1, gamma=0.125, N=5000)


def test_population_conserved_all_methods(params):
    y0, V = ode.initial_state(5000, 0.5, 0.97, 1)
    for method in ("euler", "rk2", "rk4"):
        _, Y = ode.solve_fixed_step(params, y0, 200.0, 0.5, method)
        assert np.allclose(Y.sum(axis=1) + V, 5000)


def test_convergence_orders(params):
    y0, _ = ode.initial_state(5000, 0.0, 0.97, 1)
    t_ref = np.arange(0, 151)
    ref = ode.solve_reference(params, y0, t_ref)
    expected = {"euler": 1, "rk2": 2, "rk4": 4}
    for method, order in expected.items():
        errs = []
        for dt in (0.25, 0.125):
            _, Y = ode.solve_fixed_step(params, y0, 150.0, dt, method)
            errs.append(np.abs(Y[::int(1 / dt), 2] - ref[:, 2]).max())
        observed = np.log2(errs[0] / errs[1])
        assert abs(observed - order) < 0.3, (method, observed)


def test_final_size_matches_ode(params):
    for cov in (0.0, 0.5, 0.85):
        y0, _ = ode.initial_state(5000, cov, 0.97, 1)
        t, Y = ode.solve_fixed_step(params, y0, 3000.0, 0.1, "rk4")
        numeric = ode.trajectory_metrics(t, Y, 5000)["attack_rate"]
        analytic = ode.final_attack_rate(12.0, cov, 0.97, 1 / 5000)
        assert numeric == pytest.approx(analytic, rel=1e-4, abs=1e-6)


def test_final_size_known_value():
    # Classical SIR result: R0 = 2 -> ~79.7 % infected in a fully susceptible population.
    assert ode.final_attack_rate(2.0, 0.0, 1.0) == pytest.approx(0.7968, abs=1e-4)
    assert ode.final_attack_rate(0.8, 0.0, 1.0) == 0.0


def test_herd_immunity_and_branching():
    assert ode.herd_immunity_coverage(12, 0.97) == pytest.approx((1 - 1 / 12) / 0.97)
    assert ode.herd_immunity_coverage(0.9, 0.97) == 0.0
    assert ode.major_outbreak_probability(2.0, "geometric") == pytest.approx(0.5)
    # Poisson offspring, R = 2: extinction q = 0.2032
    assert ode.major_outbreak_probability(2.0, "poisson") == pytest.approx(1 - 0.2032, abs=1e-3)
    assert ode.major_outbreak_probability(0.9, "poisson") == 0.0


def test_invalid_inputs(params):
    with pytest.raises(ValueError):
        ode.SEIRParameters(beta=-1, sigma=0.1, gamma=0.1, N=10)
    with pytest.raises(ValueError):
        ode.solve_fixed_step(params, np.array([1.0, 0, 0, 0]), 10.0, 0.3, "euler")
    with pytest.raises(ValueError):
        ode.solve_fixed_step(params, np.array([1.0, 0, 0, 0]), 10.0, 0.5, "rk7")
    with pytest.raises(ValueError):
        ode.initial_state(100, 1.5, 0.9)
