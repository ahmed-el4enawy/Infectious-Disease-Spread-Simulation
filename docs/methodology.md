# Methodology

## Model hierarchy

1. The **SD model** is the analytical, mean-field reference.
2. **ABM Level 1** changes only the representation: individual agents and chance. Its runs that take off must match the SD model, which makes it a verification step.
3. **ABM Level 2** adds town structure, a weekly schedule, realistic duration distributions and realistic vaccination eligibility.

Both ABM levels are calibrated to the same R0 = 12, so any difference between them is caused by structure, not by transmissibility.

## Experiments (`src/epidemic/experiments.py`)

| ID | Name | Design |
|---|---|---|
| E1 | `ode` | Euler/RK2/RK4 convergence (h = 2 … 1/16 d) and ODE coverage scenarios |
| E2 | `calibration` | Monte Carlo estimate of R0(p) and calibration of p for Level 2 |
| E3 | `scenarios` | Coverage of 0, 50, 85 and 95%; 200 runs per model level |
| E4 | `coverage` | Coverage sweep from 0 to 1; 100 runs per point; both levels |
| E5 | `transmission` | p sweep from 0.04 to 0.24 at 85% coverage; R0(p) |
| E6 | `heatmap` | Grid of p × coverage, 40 runs per cell (Level 2) |
| E7 | `sensitivity` | One-at-a-time ±20% sensitivity analysis (coverage ±0.05), for the ODE and Level 2 |
| E8 | `interventions` | Random vs household-clustered refusal; isolation compliance from 0 to 0.75 |

## Statistics

- Each run gets its own `numpy.random.SeedSequence`, spawned from `base_seed`. Sweeps use common random numbers, so every parameter value is run with the same set of seeds.
- An outbreak counts as **major** if at least 1% of N is infected in total. Major-outbreak probabilities are reported with Wilson 95% intervals, and means with Student-t 95% intervals.
- Reported metrics: attack rate, peak prevalence, peak day, duration, P(major), age-specific attack rates and the share of infections in each setting.

## Verification

- Convergence orders and agreement with the final-size relation (tests and the E1 tables).
- Level-1 mean of runs that take off vs the ODE, and P(major) vs 1 − 1/R_v.
- Conservation S + E + I + R + V = N at every step, and reproducibility for a fixed seed (tests).

Validation against real outbreak data is **not** done. See `assumptions.md`.
