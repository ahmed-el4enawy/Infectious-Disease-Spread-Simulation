# Mathematical Model

## 1. SD (ODE) model

The states are S, E, I, R and V, in persons; time is in days; the population is N = S + E + I + R + V.

```
dS/dt = -β S I / N
dE/dt =  β S I / N - σ E
dI/dt =  σ E - γ I
dR/dt =  γ I
V(0)  =  v ε N        (coverage v, vaccine effectiveness ε; V is constant)
```

| Symbol | Meaning | Value |
|---|---|---|
| R0 | basic reproduction number | 12 |
| σ | 1 / latent period | 0.1 d⁻¹ |
| γ | 1 / infectious period | 0.125 d⁻¹ |
| β | transmission rate = R0 γ | 1.5 d⁻¹ |
| ε | vaccine effectiveness | 0.97 |

Derived quantities:

- Effective reproduction number: R_v = R0 (1 − v ε).
- Critical coverage: v_c = (1 − 1/R0)/ε = 0.945.
- Final size, with s = S/N: ln(s∞/s0) = −R0 (s0 + i0 − s∞). This relation does not contain σ.
- Probability of a major outbreak from one case: 1 − 1/R_v for geometric offspring (exponential infectious period), or 1 − q with q = exp(R_v(q − 1)) for Poisson offspring (fixed infectious period).

### Numerical schemes (`src/epidemic/ode_model.py`)

- Euler: y_{n+1} = y_n + h f(t_n, y_n)
- Heun RK2: k1 = f(t_n, y_n), k2 = f(t_n + h, y_n + h k1), y_{n+1} = y_n + h/2 (k1 + k2)
- RK4: the classical four-stage method
- Reference: SciPy `solve_ivp` with DOP853, rtol = 1e-12.

The observed convergence orders are 1.00, 1.98 and 3.99 (`results/tables/ode_convergence.csv`).

## 2. Agent-based model

Each agent i has a state in {S, E, I, R, V}, an age, a household and, depending on age, a class, school or workplace. Each day the probability that a susceptible agent is infected is

```
P_i(t) = 1 − exp( −p Σ_k  min(c_k, n_g − 1)/(n_g − 1) · I_{k,g(i)}(t) )
```

where:

- k ranges over the contact layers active that day;
- g(i) is agent i's group in layer k, and n_g is its size;
- c_k is the number of daily contacts in layer k;
- I_{k,g} is the number of infectious agents in the group;
- p is the transmission probability per contact.

Households use c = n_g − 1, so every household member is a contact.

- **Level 1:** a single community layer containing everyone, with c = 11.57, and exponential latent and infectious durations. Then β = p c and R0 = p c / γ, so p = 0.1296.
- **Level 2:** five layers, with schools and workplaces closed at the weekend. Stage durations are drawn from N(10, 0.5²) and N(8, 0.5²) and rounded to whole days. p = 0.1613 is calibrated by Monte Carlo so that the mean number of secondary cases of a random index case (onward transmission blocked) is 12.04 ± 0.20.

The daily update order is: compute hazards → draw infections → decrement timers (E→I, I→R) → move newly infected agents to E.
