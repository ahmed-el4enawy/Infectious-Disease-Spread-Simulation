# Project Audit — Team 12, SBE4140

**Audit date:** 2026-12-10, before any change to the repository. The deadline is 2026-12-24.

## 1. Current repository status

| Item | State |
|---|---|
| Git history | One commit, `b858166 Initial commit` |
| Files | `README.md`, containing only the title line `# Infectious-Disease-Spread-Simulation` |
| Source code, data, figures, report, slides | None |
| Dependencies declared | None |

Python environment on the development machine:
- Python 3.11.5 has numpy 2.3, scipy, matplotlib 3.10 and pandas.
- Python 3.12 is also installed but has no scientific packages.
- No LaTeX distribution was installed, so the Tectonic engine (0.15) was added to compile the report.

## 2. Existing components worth preserving

- The repository name and the title in the README. The README is extended, not replaced.
- The approved topic. The instructor approved it by email on 2026-11-22: Project 3, an SEIR agent-based model, studying how transmission probability and vaccination coverage affect an outbreak, with two levels of model complexity and a sensitivity analysis.

## 3. Missing components (everything the course PDF requires)

| PDF requirement | Status before work |
|---|---|
| 1. Problem analysis and formulation | missing |
| 2. Literature review | missing |
| 3. Model formulation (framework, assumptions, variables, units, equations) | missing |
| 4. Two significant levels of refinement or simplification | missing |
| 5. Model solution (Euler / RK2 / Monte Carlo) | missing |
| 6. Six-page IEEE report (LaTeX for the bonus, with PDF and source) | missing |
| 7. Slides for a 20-minute presentation | missing |
| 8. Runnable Python files and the submission package | missing |
| Contribution of each group member | missing |

## 4. Technical problems found

- `python` is not on PATH. The interpreter is at `%LOCALAPPDATA%\Programs\Python\Python311\python.exe`, and the README explains how to call it.
- pytest, python-pptx and PyMuPDF were not installed. They were installed with `pip --user`.
- No TeX engine was installed. Tectonic is used, and it downloads the IEEEtran class on first use.

## 5. Academic requirement gaps

Every requirement in the table above has to be produced. The PDF imposes three constraints that shape the design:
- The two levels of refinement must be explicit and justified.
- The numerical methods named in the PDF (Euler, RK2) only make sense for a differential-equation model. A system-dynamics SEIR model is therefore included as the aggregate reference, solved with both methods.
- The report must fit in six IEEE pages.

## 6. Research gaps

The primary reference is Hunter, Mac Namee and Kelleher, PLOS ONE 13(12) e0208775 (2018). It was read for its methods. Their model:
- is a measles model of Irish towns built in NetLogo, with a population taken from the 2011 Irish census;
- uses 2-hour time steps and transmission per contact between agents on the same patch;
- uses latent period N(10, 0.5) days, infectious period N(8, 0.5) days and R0 = 12;
- uses a 97% effective vaccine with age-specific uptake.

Our project does **not** reproduce their implementation:
- It has no GIS patches, no census data and no 2-hour schedule.
- It uses a synthetic town and a daily contact-layer model inspired by their household, school, workplace and community structure.
- It reuses their disease-duration values, their R0 value and their vaccine effectiveness.

These differences are documented in `docs/assumptions.md` and in Section II of the report.

## 7. Recommended architecture

```
src/epidemic/      importable package (model code only)
  config.py        parameter dataclasses, JSON loading, validation
  ode_model.py     system-dynamics SEIR + Euler / RK2 / RK4 solvers + final-size relation
  disease.py       disease states and stage-duration distributions
  agents.py        per-agent state arrays (structure of arrays) and transitions
  population.py    synthetic town generator (households, schools, workplaces)
  vaccination.py   immunity assignment (random or household-clustered refusal)
  simulation.py    contact layers + daily ABM engine (Level 1 and Level 2 builders)
  metrics.py       outbreak metrics, Monte Carlo summaries, confidence intervals
  experiments.py   all experiments of the report (writes CSV / JSON)
  visualization.py figure generation from saved results
configs/default_parameters.json
run_experiments.py command-line entry point
tests/             pytest suite
results/           tables/, simulation_results/, figures/
report/            IEEE LaTeX source + compiled PDF
presentation/      PPTX + script
docs/              technical documentation
FINAL_SUBMISSION/  clean package for review and submission
```

## 8. Implementation decisions

1. **One aggregate model and two agent-based levels.**
   - *Reference model (system dynamics):* deterministic SEIR ordinary differential equations (ODEs) with vaccination. It is solved with Euler and RK2 (Heun), and RK4 and SciPy's DOP853 are used to check accuracy.
   - *Level 1, the baseline ABM:* homogeneous random mixing and exponentially distributed stage durations, so that its expected behaviour matches the ODE (the mean-field limit). The only form of vaccination is a random fraction of agents who start immune.
   - *Level 2, the refined ABM:*
     - ages and households in a synthetic town;
     - school classes, whole schools, workplaces and the community;
     - weekday and weekend schedules;
     - near-fixed stage durations as in Hunter et al.;
     - vaccination limited to agents aged 1 and over, with an explicit vaccine effectiveness and maternal immunity for infants;
     - two intervention scenarios: case isolation after rash onset, and household-clustered vaccine refusal.
2. **Disease:** measles-like, to stay consistent with the primary reference. The defaults are R0 = 12, latent period 10 d, infectious period 8 d and vaccine effectiveness 0.97.
3. **Time step:** 1 day for the ABMs. The ODE step is varied to study convergence.
4. **Monte Carlo:** independent runs, each with a seed derived from `numpy.random.SeedSequence`. Results are reported as means with 95% confidence intervals and the probability of a major outbreak.
5. **Data:** there is no real outbreak dataset. The town is synthetic, with documented illustrative distributions. No validation against observed data is claimed.
6. **Performance:** agents are stored as NumPy arrays (a structure of arrays). Contacts are aggregated per group with `bincount`, so thousands of runs are feasible on a laptop.
