# Reproducibility

1. Install the dependencies: `pip install -r requirements.txt` (Python ≥ 3.10).
2. Run `python run_experiments.py`. Every table in `results/tables/`, every data file in `results/simulation_results/` and every figure in `results/figures/` is regenerated.
3. Run `python -m pytest`; all 30 tests should pass.

## Determinism

- All randomness comes from `numpy.random.SeedSequence(base_seed)` with `base_seed = 20261224` (see `configs/default_parameters.json`). Each Monte Carlo run uses its own child seed, so results do not depend on the number of worker processes.
- The synthetic town is built from `town_seed = 2018`.
- `results/run_log.txt` records the configuration and timing of the last full run.

## Changing parameters

Copy `configs/default_parameters.json`, edit it, and run `python run_experiments.py --config my.json`. The `experiments` block controls run counts, grids and sweep ranges.

## Software used

- Python 3.11, NumPy, SciPy, pandas and Matplotlib.
- python-pptx for the slides.
- Tectonic 0.15 (a LaTeX engine) for the report and the presenter script.
