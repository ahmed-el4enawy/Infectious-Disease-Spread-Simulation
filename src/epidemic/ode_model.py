"""Aggregate (system-dynamics) SEIR model and its numerical solution.

State vector y = (S, E, I, R), in persons. A constant compartment V holds the
agents made immune by vaccination at t = 0, so N = S + E + I + R + V.

    dS/dt = -beta * S * I / N
    dE/dt =  beta * S * I / N - sigma * E
    dI/dt =  sigma * E - gamma * I
    dR/dt =  gamma * I

Fixed-step solvers implemented here: explicit Euler (order 1), Heun's
second-order Runge-Kutta method "RK2" (order 2) and classical RK4 (order 4).
A SciPy DOP853 solution at tight tolerance is the reference "exact" solution.
The implicit final-size relation gives an independent analytical check.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

Array = np.ndarray
RHS = Callable[[float, Array], Array]


@dataclass(frozen=True)
class SEIRParameters:
    beta: float   # 1/d
    sigma: float  # 1/d
    gamma: float  # 1/d
    N: float      # persons

    def __post_init__(self) -> None:
        if min(self.beta, self.sigma, self.gamma) < 0:
            raise ValueError("rates must be non-negative")
        if self.N <= 0:
            raise ValueError("N must be positive")

    @property
    def R0(self) -> float:
        return self.beta / self.gamma


def seir_rhs(t: float, y: Array, p: SEIRParameters) -> Array:
    """Right-hand side of the SEIR ODE system."""
    S, E, I, R = y
    infection = p.beta * S * I / p.N
    return np.array([-infection,
                     infection - p.sigma * E,
                     p.sigma * E - p.gamma * I,
                     p.gamma * I])


def initial_state(N: int, coverage: float, efficacy: float, n_seed: int = 1) -> tuple[Array, float]:
    """Return (y0, V) for a population of size N.

    A fraction ``coverage`` is vaccinated; each vaccinated person is immune with
    probability ``efficacy`` (all-or-nothing), so V = coverage*efficacy*N.
    ``n_seed`` infectious persons are introduced at t = 0.
    """
    if not 0 <= coverage <= 1 or not 0 <= efficacy <= 1:
        raise ValueError("coverage and efficacy must be in [0, 1]")
    V = coverage * efficacy * N
    S0 = N - V - n_seed
    if S0 < 0:
        raise ValueError("more seeds than susceptible persons")
    return np.array([S0, 0.0, float(n_seed), 0.0]), V


# --------------------------------------------------------------------------
# One-step methods
# --------------------------------------------------------------------------
def euler_step(f: RHS, t: float, y: Array, h: float) -> Array:
    return y + h * f(t, y)


def rk2_step(f: RHS, t: float, y: Array, h: float) -> Array:
    """Heun's method (explicit trapezoidal RK2)."""
    k1 = f(t, y)
    k2 = f(t + h, y + h * k1)
    return y + 0.5 * h * (k1 + k2)


def rk4_step(f: RHS, t: float, y: Array, h: float) -> Array:
    k1 = f(t, y)
    k2 = f(t + 0.5 * h, y + 0.5 * h * k1)
    k3 = f(t + 0.5 * h, y + 0.5 * h * k2)
    k4 = f(t + h, y + h * k3)
    return y + h / 6.0 * (k1 + 2 * k2 + 2 * k3 + k4)


STEPPERS = {"euler": euler_step, "rk2": rk2_step, "rk4": rk4_step}


def solve_fixed_step(p: SEIRParameters, y0: Array, t_end: float, dt: float,
                     method: str = "rk2") -> tuple[Array, Array]:
    """Integrate the SEIR system from 0 to ``t_end`` with a constant step ``dt``.

    Returns (t, Y) with Y of shape (n_steps + 1, 4).
    """
    if method not in STEPPERS:
        raise ValueError(f"unknown method {method!r}; choose from {sorted(STEPPERS)}")
    if dt <= 0 or t_end <= 0:
        raise ValueError("dt and t_end must be positive")
    n_steps = int(round(t_end / dt))
    if not np.isclose(n_steps * dt, t_end):
        raise ValueError("t_end must be an integer multiple of dt")
    step = STEPPERS[method]
    f = lambda t, y: seir_rhs(t, y, p)  # noqa: E731
    t = np.linspace(0.0, t_end, n_steps + 1)
    Y = np.empty((n_steps + 1, 4))
    Y[0] = y0
    for k in range(n_steps):
        Y[k + 1] = step(f, t[k], Y[k], dt)
    return t, Y


def solve_reference(p: SEIRParameters, y0: Array, t_eval: Array) -> Array:
    """High-accuracy reference solution (SciPy DOP853, rtol = 1e-12)."""
    sol = solve_ivp(lambda t, y: seir_rhs(t, y, p), (0.0, float(t_eval[-1])), y0,
                    method="DOP853", t_eval=t_eval, rtol=1e-12, atol=1e-9)
    if not sol.success:
        raise RuntimeError(sol.message)
    return sol.y.T


# --------------------------------------------------------------------------
# Analytical results
# --------------------------------------------------------------------------
def final_size(R0: float, s0: float, i0: float = 0.0) -> float:
    """Final susceptible fraction s_inf of the SEIR/SIR model.

    Solves ln(s_inf / s0) = -R0 * (s0 + i0 - s_inf), where s0 and i0 are
    initial susceptible and infected fractions of the whole population N
    (including vaccinated persons). Returns s_inf.
    """
    if s0 <= 0:
        return 0.0
    g = lambda s: np.log(s / s0) + R0 * (s0 + i0 - s)  # noqa: E731
    if i0 == 0.0:
        # s = s0 is always a (trivial) root; below threshold it is the only one.
        if R0 * s0 <= 1.0:
            return s0
        upper = s0 * (1.0 - 1e-9)   # g(upper) > 0 when R0*s0 > 1
    else:
        upper = s0                 # g(s0) = R0*i0 > 0
    return brentq(g, 1e-300, upper, xtol=1e-15)


def final_attack_rate(R0: float, coverage: float, efficacy: float, i0: float = 0.0) -> float:
    """Fraction of the *whole* population ever infected (deterministic)."""
    s0 = 1.0 - coverage * efficacy - i0
    s_inf = final_size(R0, s0, i0)
    return s0 + i0 - s_inf


def herd_immunity_coverage(R0: float, efficacy: float) -> float:
    """Critical vaccination coverage v_c = (1 - 1/R0) / efficacy (capped at 1)."""
    if R0 <= 1:
        return 0.0
    return min(1.0, (1.0 - 1.0 / R0) / efficacy)


def effective_R(R0: float, coverage: float, efficacy: float) -> float:
    """Initial effective reproduction number after vaccination."""
    return R0 * (1.0 - coverage * efficacy)


def major_outbreak_probability(R: float, offspring: str = "geometric") -> float:
    """Probability that one index case starts a major outbreak (branching process).

    'geometric': exponentially distributed infectious period (Level 1, ODE), 1 - 1/R.
    'poisson'  : fixed infectious period; q solves q = exp(R (q - 1)).
    """
    if R <= 1:
        return 0.0
    if offspring == "geometric":
        return 1.0 - 1.0 / R
    if offspring == "poisson":
        q = brentq(lambda q: q - np.exp(R * (q - 1.0)), 0.0, 1.0 - 1e-12)
        return 1.0 - q
    raise ValueError("offspring must be 'geometric' or 'poisson'")


def trajectory_metrics(t: Array, Y: Array, N: float) -> dict[str, float]:
    """Peak, timing and final size of an ODE trajectory."""
    I = Y[:, 2]
    k = int(np.argmax(I))
    return {
        "peak_infectious": float(I[k]),
        "time_to_peak": float(t[k]),
        "max_exposed": float(Y[:, 1].max()),
        "final_recovered": float(Y[-1, 3]),
        "attack_rate": float((Y[-1, 3] + Y[-1, 2] + Y[-1, 1]) / N),
        "min_value": float(Y.min()),
    }
