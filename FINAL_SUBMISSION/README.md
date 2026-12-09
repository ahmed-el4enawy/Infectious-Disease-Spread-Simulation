# Infectious-Disease-Spread-Simulation

**SBE4140 Course Project 3 (Team 12): Agent-Based Modeling and Simulation of Infectious Disease Spread Using the SEIR Framework**

The project models a measles-like outbreak (R0 = 12, latent period 10 d, infectious period 8 d,
vaccine effectiveness 97%) and studies how **vaccination coverage** and **transmission
probability** affect outbreak size and timing. It adapts Hunter et al. (2018),
*An open-data-driven agent-based model to simulate infectious disease outbreaks*, PLoS ONE
13(12): e0208775.

It contains three models:

| Model | Description |
|---|---|
| **SD (ODE)** | Deterministic SEIR model with vaccination, solved with Euler, Heun RK2 and RK4 (and checked against SciPy DOP853) |
| **ABM Level 1** | Stochastic agents in one well-mixed contact layer with exponential stage durations, so its mean-field limit is the SD model |
| **ABM Level 2** | A synthetic town with household, class, school, work and community layers; a weekday/weekend schedule; near-fixed stage durations N(10, 0.5) and N(8, 0.5); vaccination from age 1; maternal immunity; clustered vaccine refusal; optional isolation |

## Repository structure

```
configs/default_parameters.json   all model and experiment parameters
src/epidemic/                     Python package (config, ode_model, disease, agents,
                                  population, vaccination, simulation, metrics,
                                  experiments, visualization)
run_experiments.py                command-line entry point that reproduces every result
tests/                            pytest suite (30 tests)
results/tables/                   CSV summary tables
results/simulation_results/       calibration, per-run data, trajectories
results/figures/                  figures (PDF + PNG)
report/                           IEEE paper: main.tex, references.bib, figures/, report.pdf
presentation/                     presentation.pptx, its builder, the presenter script (.tex/.pdf)
docs/                             mathematical model, methodology, assumptions, reproducibility
PROJECT_AUDIT.md                  requirement audit of the course brief
Team_Contributions.md             proposed responsibility allocation (to be confirmed by the team)
```

## Installation

Python 3.10 or newer is required (development used 3.11).

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (source .venv/bin/activate on Linux/macOS)
pip install -r requirements.txt
```

## Running

```bash
python run_experiments.py                 # full study (~30,000 ABM runs; about 2 min with 10 workers)
python run_experiments.py --quick         # reduced run counts, for a smoke test
python run_experiments.py --only ode coverage   # selected experiments
python run_experiments.py --figures-only  # redraw figures from saved results
python run_experiments.py --workers 4 --config configs/default_parameters.json
```

Experiments: `ode`, `calibration`, `scenarios`, `coverage`, `transmission`, `heatmap`,
`sensitivity`, `interventions`. Outputs are written to `results/`.

## Tests

```bash
python -m pytest
```

The tests cover RK convergence orders, the final-size relation, the herd-immunity threshold,
state conservation, town construction invariants, vaccination targeting, seed reproducibility
and the Level-1/ODE agreement.

## Rebuilding the documents

```bash
cd report && tectonic main.tex                                   # IEEE report (6 pages)
python presentation/build_presentation.py                         # slides (18)
cd presentation && tectonic presentation_script.tex               # presenter script
```

## Main results (default parameters, 5000 agents)

- Numerical orders of accuracy are 1.00, 1.98 and 3.99 for Euler, RK2 and RK4.
- Level-1 ABM runs that take off reproduce the ODE final size, and the probability of a major outbreak follows 1 − 1/R_v.
- At 85% coverage, the probability of a major outbreak is 0.52 in Level 1 and 0.80 in Level 2. Level-2 durations are nearly fixed, so the offspring distribution is close to Poisson.
- Without vaccination, the Level-2 epidemic peak is 58% higher than in Level 1 (2210 vs 1402 agents infectious at once).
- At 90% coverage, clustered refusal raises the attack rate from 4.4% to 10.0%. At 85% coverage, isolation with 75% compliance lowers it from 11.1% to 3.5%.

See `report/report.pdf` for the full analysis.

## Team 12

Ahmed Salah Geoushy El-Shennawy · Ahmed Wael Sheneif Mahmoud · Ahmed Hashem Ahmed Saleh ·
Mohamed El-Sayed Abdelaziz · Mostafa Ayman Mohamed El-Sayed

## References

Primary reference: E. Hunter, B. Mac Namee, J. Kelleher, PLoS ONE 13(12): e0208775, 2018,
doi:10.1371/journal.pone.0208775. The full bibliography is in `report/references.bib`.
