"""Command-line entry point: run the experiments and/or regenerate the figures.

Examples
--------
    python run_experiments.py                       # everything (about 5-10 min with 8 workers)
    python run_experiments.py --quick               # reduced number of runs (smoke test)
    python run_experiments.py --only ode scenarios  # selected experiments
    python run_experiments.py --figures-only        # redraw figures from saved results
    python run_experiments.py --config my.json      # custom parameters
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from epidemic.config import load_config, load_experiment_settings  # noqa: E402
from epidemic.experiments import EXPERIMENTS, Context, Runner  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=None, help="JSON parameter file")
    parser.add_argument("--only", nargs="+", choices=sorted(EXPERIMENTS), default=None,
                        help="run only these experiments")
    parser.add_argument("--quick", action="store_true", help="5x fewer Monte Carlo runs")
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1),
                        help="worker processes (results do not depend on this)")
    parser.add_argument("--figures-only", action="store_true", help="skip simulations")
    parser.add_argument("--no-figures", action="store_true", help="skip figure generation")
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
    settings = load_experiment_settings(args.config)
    if not args.figures_only:
        runner = Runner(cfg, workers=max(1, args.workers))
        ctx = Context(cfg, settings, runner, quick=args.quick)
        try:
            for name in args.only or list(EXPERIMENTS):
                t0 = time.perf_counter()
                print(f"[run] {name} ...", flush=True)
                EXPERIMENTS[name](ctx)
                print(f"[done] {name} in {time.perf_counter() - t0:.1f} s", flush=True)
        finally:
            runner.close()
    if not args.no_figures:
        from epidemic.visualization import make_all_figures
        for path in make_all_figures():
            print(f"[figure] {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
