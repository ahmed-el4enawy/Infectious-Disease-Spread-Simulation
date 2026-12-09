"""Publication figures, drawn only from the files saved by ``experiments.py``.

Each figure is written as vector PDF (for LaTeX) and 300-dpi PNG (for slides)
to ``results/figures``. Colours follow a fixed role per entity across all
figures: Level 1 = blue, Level 2 = orange, ODE / theory = dark grey (dashed),
vaccination scenarios = one-hue blue ordinal ramp (darker = lower coverage).
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

from .config import PACKAGE_ROOT  # noqa: E402
from .metrics import AGE_BAND_LABELS  # noqa: E402
from .ode_model import herd_immunity_coverage  # noqa: E402

RESULTS = PACKAGE_ROOT / "results"
FIG_DIR = RESULTS / "figures"
TABLES = RESULTS / "tables"
RAW = RESULTS / "simulation_results"

# ---- palette (reference categorical slots + blue sequential ramp) ----
BLUE, ORANGE, AQUA, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
MAGENTA, GREEN, VIOLET, RED = "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"
TEXT, TEXT2, GRID, AXIS = "#191919", "#666666", "#e6e6e6", "#b3b3b3"
THEORY = "#4d4d4d"
RAMP = ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced",
        "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"]
SEQ_CMAP = LinearSegmentedColormap.from_list("seq_blue", RAMP)

LEVEL_COLOR = {"ode": THEORY, "level1": BLUE, "level2": ORANGE}
LEVEL_LABEL = {"ode": "SD model (ODE)", "level1": "Level 1 ABM", "level2": "Level 2 ABM"}
COMP_COLOR = {"S": BLUE, "E": ORANGE, "I": AQUA, "R": YELLOW}
SCEN_ORDER = ("none", "low", "moderate", "high")
SCEN_COLOR = {"none": "#0e3d7e", "low": "#1b64be", "moderate": "#338ced", "high": "#84b9f3"}

SINGLE = 3.5      # IEEE column width, inches
DOUBLE = 7.16     # IEEE text width, inches


def _style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 7.5, "axes.titlesize": 8,
        "axes.titleweight": "bold", "axes.labelsize": 7.5, "xtick.labelsize": 7,
        "ytick.labelsize": 7, "legend.fontsize": 6.8, "legend.frameon": False,
        "axes.edgecolor": AXIS, "axes.linewidth": 0.6, "axes.labelcolor": TEXT,
        "xtick.color": TEXT2, "ytick.color": TEXT2, "text.color": TEXT,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "grid.linestyle": "-",
        "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 1.4,
        "lines.markersize": 4, "savefig.dpi": 300, "savefig.bbox": "tight",
        "savefig.pad_inches": 0.02, "pdf.fonttype": 42, "axes.axisbelow": True,
    })


def _save(fig, name: str) -> list[Path]:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    paths = []
    for ext in ("pdf", "png"):
        path = FIG_DIR / f"{name}.{ext}"
        fig.savefig(path)
        paths.append(path)
    plt.close(fig)
    return paths


def _err(mean, lo, hi):
    """Non-negative asymmetric error-bar lengths."""
    mean, lo, hi = (np.asarray(x, float) for x in (mean, lo, hi))
    return [np.clip(mean - lo, 0, None), np.clip(hi - mean, 0, None)]


def _scenario_label(name: str, cov: float) -> str:
    return f"{name} ({cov:.0%})"


# ----------------------------------------------------------------------
def fig_model_schematic() -> list[Path]:
    """Compartment flow and the contact structure of the two ABM levels."""
    fig, ax = plt.subplots(figsize=(DOUBLE, 2.25))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 36)
    ax.axis("off")

    def box(x, y, w, h, text, color, fs=8.5, weight="bold", fc=None):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=1.0",
                                    fc=fc or color, ec=color, lw=1.0))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
                weight=weight, color="white" if fc is None else TEXT, linespacing=1.1)

    def arrow(x0, y0, x1, y1, text=""):
        ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-|>", mutation_scale=9,
                                     lw=1.0, color=TEXT2))
        if text:
            ax.text((x0 + x1) / 2, y0 + 1.0, text, ha="center", va="bottom", fontsize=6.4,
                    color=TEXT, linespacing=1.0)

    # (a) disease states
    ax.text(0, 34.5, "(a) Disease states of every agent", fontsize=8, weight="bold", va="top")
    y, w, h = 22, 5.5, 6
    xs = {"S": 1, "E": 15, "I": 29, "R": 43}
    for c, x in xs.items():
        box(x, y, w, h, c, COMP_COLOR[c])
    arrow(xs["S"] + w + 0.6, y + h / 2, xs["E"] - 0.6, y + h / 2, "infection\nprob. $P_i(t)$")
    arrow(xs["E"] + w + 0.6, y + h / 2, xs["I"] - 0.6, y + h / 2, "after\n$D_E$ days")
    arrow(xs["I"] + w + 0.6, y + h / 2, xs["R"] - 0.6, y + h / 2, "after\n$D_I$ days")
    box(1, 9.5, w, h, "V", THEORY)
    arrow(1 + w / 2, y - 0.6, 1 + w / 2, 9.5 + h + 0.6)
    ax.text(5.8, 18.3, "t = 0: vaccinated and protected (probability $v\\,\\varepsilon$)",
            fontsize=6.6, color=TEXT, va="center")
    ax.text(10, 12.5, "$P_i(t)=1-\\exp\\!\\left(-p\\sum_k \\dfrac{c_k}{n_{g}-1}\\,"
            "I_{g_k(i)}(t)\\right)$", fontsize=7.6, color=TEXT, va="center")
    ax.text(1, 5.0, "Level 1: $D_E\\sim$Exp(mean 10 d), $D_I\\sim$Exp(mean 8 d)",
            fontsize=6.5, color=TEXT2, va="center")
    ax.text(1, 1.6, "Level 2: $D_E\\sim\\mathcal{N}(10, 0.5^2)$ d, "
            "$D_I\\sim\\mathcal{N}(8, 0.5^2)$ d (Hunter et al.)",
            fontsize=6.5, color=TEXT2, va="center")

    # (b) contact layers
    ax.plot([50.5, 50.5], [0.5, 35], color=GRID, lw=1.0)
    ax.text(52.5, 34.5, "(b) Contact layers $k$ (where agents meet)", fontsize=8,
            weight="bold", va="top")
    ax.text(52.5, 29.2, "Level 1 - baseline", fontsize=7, weight="bold", color=BLUE)
    box(53, 22.5, 46, 4.6, "All N agents mix at random ($c$ contacts/day)",
        BLUE, fs=6.6, weight="normal", fc="#eaf3fd")
    ax.text(52.5, 18.2, "Level 2 - refined (inspired by Hunter et al.)", fontsize=7,
            weight="bold", color=ORANGE)
    labels = ["Household\n(all)", "Class\n(weekdays)", "School\n(weekdays)",
              "Work\n(weekdays)", "Community\n(daily)"]
    bw, gap = 8.6, 0.75
    for k, text in enumerate(labels):
        box(53 + k * (bw + gap), 9.8, bw, 5.6, text, ORANGE, fs=5.6, weight="normal",
            fc="#fdeee6")
    ax.text(52.5, 5.0, "+ ages and synthetic households, vaccination from age 1,",
            fontsize=6.5, color=TEXT2, va="center")
    ax.text(52.5, 1.6, "  maternal immunity, weekday/weekend schedule, case isolation",
            fontsize=6.5, color=TEXT2, va="center")
    return _save(fig, "fig01_model_schematic")


# ----------------------------------------------------------------------
def fig_ode_numerics() -> list[Path]:
    df = pd.read_csv(TABLES / "ode_convergence.csv")
    tr = np.load(RAW / "ode_trajectories.npz")
    fig, (a, b) = plt.subplots(1, 2, figsize=(DOUBLE, 2.25))
    colors = {"euler": BLUE, "rk2": ORANGE, "rk4": AQUA}
    names = {"euler": "Euler", "rk2": "RK2 (Heun)", "rk4": "RK4"}
    for m in ("euler", "rk2", "rk4"):
        a.plot(tr[f"{m}_dt2_t"], tr[f"{m}_dt2_Y"][:, 2], color=colors[m], label=names[m],
               marker="o", ms=2.2, lw=1.1)
    a.plot(tr["t_ref"], tr["ref"][:, 2], color=THEORY, ls="--", lw=1.1,
           label="Reference (DOP853)")
    a.set_xlim(0, 110)
    a.set_xlabel("Time (days)")
    a.set_ylabel("Infectious persons I(t)")
    a.set_title("(a) Solutions with step $\\Delta t$ = 2 d")
    a.legend(loc="upper right")
    for m in ("euler", "rk2", "rk4"):
        g = df[df.method == m]
        b.loglog(g.dt, g.max_abs_error_I, color=colors[m], marker="o", label=names[m])
        order = g.observed_order.dropna().iloc[-1]
        b.annotate(f"order {order:.2f}", (g.dt.iloc[-1], g.max_abs_error_I.iloc[-1]),
                   xytext=(0, -9), textcoords="offset points", fontsize=6.5, color=TEXT,
                   va="center", ha="center")
    b.set_xlabel("Step size $\\Delta t$ (days)")
    b.set_ylabel("Max. error in I(t) (persons)")
    b.set_title("(b) Convergence vs reference")
    b.set_xlim(0.04, 2.6)
    b.legend(loc="lower right")
    fig.tight_layout(w_pad=2)
    return _save(fig, "fig02_ode_numerics")


# ----------------------------------------------------------------------
def fig_seir_dynamics() -> list[Path]:
    cur = np.load(RAW / "scenario_curves.npz")
    fig, axes = plt.subplots(1, 2, figsize=(DOUBLE, 2.05), sharey=True)
    for ax, level, title in ((axes[0], "level1", "(a) Level 1 ABM vs SD model"),
                             (axes[1], "level2", "(b) Level 2 ABM vs SD model")):
        mean = cur[f"{level}_none_major_mean"]
        lo, hi = cur[f"{level}_none_major_p05"], cur[f"{level}_none_major_p95"]
        t = np.arange(mean.shape[0])
        ode_t, ode_y = cur["ode_none_t"], cur["ode_none_Y"]
        for k, c in enumerate("SEIR"):
            ax.fill_between(t, lo[:, k], hi[:, k], color=COMP_COLOR[c], alpha=0.18, lw=0)
            ax.plot(t, mean[:, k], color=COMP_COLOR[c], label=c)
            ax.plot(ode_t, ode_y[:, k], color=COMP_COLOR[c], ls="--", lw=0.9, alpha=0.9)
        ax.set_xlim(0, 160)
        ax.set_xlabel("Time (days)")
        ax.set_title(title)
    axes[0].set_ylabel("Agents (N = 5000)")
    handles, labels = axes[0].get_legend_handles_labels()
    handles.append(plt.Line2D([], [], color=THEORY, ls="--", lw=0.9))
    labels.append("ODE (dashed)")
    axes[1].legend(handles, labels, loc="center right", ncol=1)
    fig.text(0.5, -0.02, "No vaccination; solid = mean of major outbreaks, band = 5-95th "
             "percentile of runs", ha="center", fontsize=6.5, color=TEXT2)
    fig.tight_layout(w_pad=1.5)
    return _save(fig, "fig03_seir_dynamics")


# ----------------------------------------------------------------------
def fig_vaccination_curves() -> list[Path]:
    cur = np.load(RAW / "scenario_curves.npz")
    summ = pd.read_csv(TABLES / "scenario_summary.csv")
    covs = dict(zip(summ[summ.level == "ode"].scenario, summ[summ.level == "ode"].coverage))
    fig, axes = plt.subplots(1, 2, figsize=(DOUBLE, 2.3), sharey=True)
    for ax, level, title in ((axes[0], "level1", "(a) Level 1 ABM"),
                             (axes[1], "level2", "(b) Level 2 ABM")):
        for s in SCEN_ORDER:
            mean = cur[f"{level}_{s}_all_mean"][:, 2]
            t = np.arange(mean.size)
            ax.plot(t, np.maximum(mean, 1e-3), color=SCEN_COLOR[s],
                    label=_scenario_label(s, covs[s]))
            ax.plot(cur[f"ode_{s}_t"], np.maximum(cur[f"ode_{s}_Y"][:, 2], 1e-3),
                    color=SCEN_COLOR[s], ls="--", lw=0.8)
        ax.set_yscale("log")
        ax.set_ylim(0.05, 4000)
        ax.set_xlim(0, 365)
        ax.set_xlabel("Time (days)")
        ax.set_title(title)
    axes[0].set_ylabel("Expected infectious agents (log)")
    handles, labels = axes[1].get_legend_handles_labels()
    handles.append(plt.Line2D([], [], color=THEORY, ls="--", lw=0.8))
    labels.append("ODE (dashed)")
    axes[1].legend(handles, labels, loc="upper right", title="Coverage", title_fontsize=6.8)
    fig.tight_layout(w_pad=1.5)
    return _save(fig, "fig04_vaccination_curves")


# ----------------------------------------------------------------------
def fig_peak_total() -> list[Path]:
    s = pd.read_csv(TABLES / "scenario_summary.csv")
    fig, axes = plt.subplots(1, 2, figsize=(DOUBLE, 2.2))
    x = np.arange(len(SCEN_ORDER))
    offsets = {"ode": -0.22, "level1": 0.0, "level2": 0.22}
    for ax, metric, ylabel, title in (
            (axes[0], "total_infected", "Total infected (agents)", "(a) Total infections"),
            (axes[1], "peak_infectious", "Peak infectious (agents)", "(b) Peak infection")):
        for level in ("ode", "level1", "level2"):
            g = s[s.level == level].set_index("scenario").loc[list(SCEN_ORDER)]
            y = g[f"{metric}_mean"].to_numpy(float)
            if level == "ode":
                ax.scatter(x + offsets[level], y, marker="D", s=16, color=THEORY,
                           label=LEVEL_LABEL[level], zorder=3)
            else:
                lo = g[f"{metric}_lo"].to_numpy(float)
                hi = g[f"{metric}_hi"].to_numpy(float)
                ax.errorbar(x + offsets[level], y, yerr=_err(y, lo, hi), fmt="o",
                            color=LEVEL_COLOR[level], ms=4, capsize=2, lw=1.0,
                            label=LEVEL_LABEL[level] + " (mean, 95% CI)", zorder=3)
        ax.set_yscale("log")
        ax.set_xticks(x, [f"{n}\n{c:.0%}" for n, c in
                          zip(SCEN_ORDER, s[s.level == "ode"].set_index("scenario")
                              .loc[list(SCEN_ORDER)].coverage)])
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.grid(axis="x", visible=False)
    axes[0].legend(loc="lower left")
    fig.text(0.5, -0.03, "Vaccination scenario (coverage); means over all runs, including "
             "minor outbreaks", ha="center", fontsize=6.5, color=TEXT2)
    fig.tight_layout(w_pad=2)
    return _save(fig, "fig05_peak_total_comparison")


# ----------------------------------------------------------------------
def fig_coverage_sweep() -> list[Path]:
    df = pd.read_csv(TABLES / "coverage_sweep.csv")
    cal = json.loads((RAW / "calibration.json").read_text())
    vc = herd_immunity_coverage(cal["target_R0"], 0.97)
    fig, (a, b) = plt.subplots(1, 2, figsize=(DOUBLE, 2.05))
    ode_df = df[df.level == "ode"]
    a.plot(ode_df.coverage, ode_df.attack_rate_mean, color=THEORY, ls="--",
           label="SD model (final-size eq.)")
    for level in ("level1", "level2"):
        g = df[df.level == level]
        a.errorbar(g.coverage, g.attack_rate_mean,
                   yerr=_err(g.attack_rate_mean, g.attack_rate_lo, g.attack_rate_hi),
                   color=LEVEL_COLOR[level], marker="o", ms=3,
                   capsize=1.5, lw=1.2, label=LEVEL_LABEL[level])
        b.errorbar(g.coverage, g.p_major, yerr=_err(g.p_major, g.p_major_lo, g.p_major_hi),
                   color=LEVEL_COLOR[level], marker="o", ms=3, capsize=1.5, lw=1.2,
                   label=LEVEL_LABEL[level])
    b.plot(ode_df.coverage, ode_df.p_major, color=BLUE, ls="--", lw=0.9,
           label="Theory, exp. periods: $1-1/R_v$")
    b.plot(ode_df.coverage, ode_df.p_major_poisson, color=ORANGE, ls="--", lw=0.9,
           label="Theory, fixed periods (Poisson)")
    for ax in (a, b):
        ax.axvline(vc, color=TEXT2, lw=0.8)
        ax.set_xlabel("Vaccination coverage $v$")
        ax.set_xlim(-0.02, 1.02)
    a.text(vc - 0.01, 0.92, f"$v_c$ = {vc:.3f}", ha="right", fontsize=6.6, color=TEXT2)
    a.set_ylabel("Mean attack rate (fraction of N)")
    a.set_title("(a) Final outbreak size")
    a.legend(loc="lower left")
    b.set_ylabel("P(major outbreak, >= 1% of N)")
    b.set_title("(b) Probability of a major outbreak")
    b.legend(loc="lower left")
    fig.tight_layout(w_pad=2)
    return _save(fig, "fig06_coverage_sweep")


# ----------------------------------------------------------------------
def fig_transmission() -> list[Path]:
    df = pd.read_csv(TABLES / "transmission_sweep.csv")
    cov_ref = sorted(df.coverage.unique())[-1]
    fig, axes = plt.subplots(1, 3, figsize=(DOUBLE, 2.2))
    a = axes[0]
    for level in ("level1", "level2"):
        g = df[(df.level == level) & (df.coverage == 0)]
        a.errorbar(g.p, g.R0, yerr=g.R0_ci if level == "level2" else None,
                   color=LEVEL_COLOR[level], marker="o", ms=3, capsize=1.5,
                   label=LEVEL_LABEL[level])
    a.axhline(12, color=TEXT2, lw=0.8)
    a.text(df.p.min(), 12.4, "$R_0$ = 12 (baseline)", fontsize=6.4, color=TEXT2)
    a.set_xlabel("Transmission probability per contact $p$")
    a.set_ylabel("Basic reproduction number $R_0$")
    a.set_title("(a) $R_0$ as a function of $p$")
    a.legend(loc="upper left")
    for ax, cov, title in ((axes[1], 0.0, "(b) No vaccination"),
                           (axes[2], cov_ref, f"(c) Coverage {cov_ref:.0%}")):
        for level in ("level1", "level2"):
            g = df[(df.level == level) & (df.coverage == cov)]
            ax.errorbar(g.p, g.attack_rate_mean,
                        yerr=_err(g.attack_rate_mean, g.attack_rate_lo, g.attack_rate_hi),
                        color=LEVEL_COLOR[level], marker="o", ms=3, capsize=1.5,
                        label=LEVEL_LABEL[level])
        ax.set_xlabel("Transmission probability $p$")
        ax.set_ylabel("Mean attack rate")
        ax.set_ylim(-0.02, 1.02)
        ax.set_title(title)
    axes[2].legend(loc="upper left")
    fig.tight_layout(w_pad=1.2)
    return _save(fig, "fig07_transmission_probability")


# ----------------------------------------------------------------------
def fig_heatmap() -> list[Path]:
    df = pd.read_csv(TABLES / "heatmap_p_coverage.csv")
    tr = pd.read_csv(TABLES / "transmission_sweep.csv")
    piv = df.pivot(index="p", columns="coverage", values="attack_rate_mean")
    fig, ax = plt.subplots(figsize=(SINGLE, 2.6))
    covs, ps = piv.columns.to_numpy(), piv.index.to_numpy()
    dc, dp = np.diff(covs).mean(), np.diff(ps).mean()
    im = ax.imshow(piv.to_numpy(), origin="lower", aspect="auto", cmap=SEQ_CMAP, vmin=0,
                   vmax=1, extent=[covs[0] - dc / 2, covs[-1] + dc / 2, ps[0] - dp / 2,
                                   ps[-1] + dp / 2])
    # Herd-immunity coverage implied by the Monte Carlo R0(p) of the Level-2 model.
    g = tr[(tr.level == "level2") & (tr.coverage == 0)].sort_values("p")
    p_fine = np.linspace(ps[0], ps[-1], 200)
    r0_fine = np.interp(p_fine, g.p, g.R0)
    vc = np.array([herd_immunity_coverage(r, 0.97) if r > 1 else np.nan for r in r0_fine])
    ax.plot(vc, p_fine, color="white", lw=2.6)
    ax.plot(vc, p_fine, color=ORANGE, lw=1.3, label="$v_c=(1-1/R_0(p))/\\varepsilon$")
    cb = fig.colorbar(im, ax=ax, pad=0.02)
    cb.set_label("Mean attack rate (fraction of N)")
    cb.outline.set_visible(False)
    ax.set_xlabel("Vaccination coverage $v$")
    ax.set_ylabel("Transmission probability $p$")
    ax.set_title("Level 2: outbreak size vs $p$ and $v$")
    ax.grid(False)
    ax.legend(loc="upper left", fontsize=6.4, labelcolor="white")
    return _save(fig, "fig08_heatmap_p_coverage")


# ----------------------------------------------------------------------
def fig_sensitivity() -> list[Path]:
    df = pd.read_csv(TABLES / "sensitivity_oat.csv")
    short = {"p": "Transmission prob. $p$", "sigma": "Progression rate $\\sigma$",
             "gamma": "Recovery rate $\\gamma$", "coverage": "Coverage 0.80 / 0.90",
             "efficacy": "Vaccine eff. 0.93 / 0.99", "class_contacts": "Class contacts*",
             "community": "Community contacts*"}
    order = ["p", "gamma", "sigma", "coverage", "efficacy", "class_contacts", "community"][::-1]
    y = np.arange(len(order))
    fig, axes = plt.subplots(2, 3, figsize=(DOUBLE, 3.25), sharey=True)
    metrics = (("attack_rate_mean", "Change in attack rate (pp)", True),
               ("peak_infectious_mean", "Change in peak infectious (%)", False))
    for row, (metric, xlabel, absolute) in enumerate(metrics):
        for col, level in enumerate(("ode", "level1", "level2")):
            ax = axes[row, col]
            g = df[df.level == level]
            base = g[g.parameter == "baseline"][metric].iloc[0]
            for variant, color, label, dy in (
                    ("low", AQUA, "low value (-20% or lower bound)", 0.19),
                    ("high", VIOLET, "high value (+20% or upper bound)", -0.19)):
                vals = []
                for p in order:
                    sel = g[(g.parameter == p) & (g.variant == variant)][metric]
                    if sel.empty:
                        vals.append(np.nan)
                    elif absolute:
                        vals.append((sel.iloc[0] - base) * 100)
                    else:
                        vals.append((sel.iloc[0] / base - 1) * 100)
                ax.barh(y + dy, vals, height=0.36, color=color, label=label)
            ax.axvline(0, color=TEXT2, lw=0.8)
            ax.grid(axis="y", visible=False)
            ax.set_xlabel(xlabel)
            if row == 0:
                ax.set_title(f"{LEVEL_LABEL[level]}\n(base attack rate {base:.1%})", fontsize=7.5)
        axes[row, 0].set_yticks(y, [short[p] for p in order])
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=2, bbox_to_anchor=(0.6, -0.04))
    fig.text(0.01, 0.005, "* Level 2 only; base coverage 85%", ha="left", fontsize=6.3,
             color=TEXT2)
    fig.tight_layout(h_pad=1.0, w_pad=0.8, rect=(0, 0.03, 1, 1))
    return _save(fig, "fig09_sensitivity_tornado")


# ----------------------------------------------------------------------
def fig_interventions() -> list[Path]:
    df = pd.read_csv(TABLES / "interventions.csv")
    fig, (a, b) = plt.subplots(1, 2, figsize=(DOUBLE, 2.2))
    ref = df[df.experiment == "refusal"]
    for mode, color, label, dx in (("random", AQUA, "Random refusal", -0.004),
                                   ("household", VIOLET, "Household-clustered refusal", 0.004)):
        g = ref[ref.refusal_mode == mode]
        a.errorbar(g.coverage + dx, g.attack_rate_mean,
                   yerr=_err(g.attack_rate_mean, g.attack_rate_lo, g.attack_rate_hi),
                   color=color, marker="o", ms=3.5, capsize=2, label=label)
    a.set_xlabel("Vaccination coverage $v$")
    a.set_ylabel("Mean attack rate")
    a.set_title("(a) Clustering of unvaccinated agents")
    a.legend(loc="upper right")
    iso = df[df.experiment == "isolation"]
    for cov, color in ((0.0, SCEN_COLOR["none"]), (iso.coverage.max(), SCEN_COLOR["moderate"])):
        g = iso[iso.coverage == cov]
        b.errorbar(g.isolation_compliance, g.attack_rate_mean,
                   yerr=_err(g.attack_rate_mean, g.attack_rate_lo, g.attack_rate_hi),
                   color=color, marker="o", ms=3.5, capsize=2, label=f"coverage {cov:.0%}")
    b.set_xlabel("Case-isolation compliance (after 3 infectious days)")
    b.set_ylabel("Mean attack rate")
    b.set_ylim(-0.02, 1.02)
    b.set_title("(b) Isolation of rash-onset cases")
    b.legend(loc="center right")
    fig.tight_layout(w_pad=2)
    return _save(fig, "fig10_interventions")


# ----------------------------------------------------------------------
def fig_settings_age() -> list[Path]:
    s = pd.read_csv(TABLES / "scenario_summary.csv")
    cur = np.load(RAW / "scenario_curves.npz")
    fig, (a, b) = plt.subplots(1, 2, figsize=(DOUBLE, 2.1))
    settings = ["household", "class", "school", "work", "community"]
    y = np.arange(len(settings))
    scen = [("none", -0.19), ("moderate", 0.19)]
    for name, dy in scen:
        row = s[(s.level == "level2") & (s.scenario == name)].iloc[0]
        vals = np.array([row[f"setting_{k}"] for k in settings])
        share = vals / vals.sum() * 100
        a.barh(y + dy, share, height=0.36, color=SCEN_COLOR[name],
               label=_scenario_label(name, row.coverage))
    a.set_yticks(y, settings)
    a.invert_yaxis()
    a.set_xlabel("Share of transmissions (%)")
    a.set_title("(a) Setting of infection (Level 2)")
    a.grid(axis="y", visible=False)
    a.legend(loc="upper right")
    x = np.arange(len(AGE_BAND_LABELS))
    for name, dx in scen:
        rates = cur[f"level2_{name}_age_rates"]
        row = s[(s.level == "level2") & (s.scenario == name)].iloc[0]
        b.bar(x + dx, np.nanmean(rates, axis=0) * 100, width=0.36, color=SCEN_COLOR[name],
              label=_scenario_label(name, row.coverage))
    b.set_xticks(x, AGE_BAND_LABELS)
    b.set_xlabel("Age group (years)")
    b.set_ylabel("Mean attack rate (%)")
    b.set_title("(b) Age-specific attack rate (Level 2)")
    b.grid(axis="x", visible=False)
    fig.tight_layout(w_pad=2)
    return _save(fig, "fig11_settings_age")


# ----------------------------------------------------------------------
# Single-column variants used in the six-page IEEE report
# ----------------------------------------------------------------------
def fig_convergence_single() -> list[Path]:
    df = pd.read_csv(TABLES / "ode_convergence.csv")
    fig, b = plt.subplots(figsize=(SINGLE, 2.05))
    colors = {"euler": BLUE, "rk2": ORANGE, "rk4": AQUA}
    names = {"euler": "Euler", "rk2": "RK2 (Heun)", "rk4": "RK4"}
    for m in ("euler", "rk2", "rk4"):
        g = df[df.method == m]
        order = g.observed_order.dropna().iloc[-1]
        b.loglog(g.dt, g.max_abs_error_I, color=colors[m], marker="o", ms=3,
                 label=f"{names[m]} (order {order:.2f})")
    b.set_xlabel("Step size $\\Delta t$ (days)")
    b.set_ylabel("Max. error in I(t) (persons)")
    b.set_title("SD model: global error vs step size")
    b.legend(loc="lower right")
    return _save(fig, "fig02b_convergence_single")


def fig_refusal_single() -> list[Path]:
    df = pd.read_csv(TABLES / "interventions.csv")
    ref = df[df.experiment == "refusal"]
    fig, a = plt.subplots(figsize=(SINGLE, 1.95))
    for mode, color, label, dx in (("random", AQUA, "Random refusal", -0.002),
                                   ("household", VIOLET, "Household-clustered refusal", 0.002)):
        g = ref[ref.refusal_mode == mode]
        a.errorbar(g.coverage + dx, g.attack_rate_mean,
                   yerr=_err(g.attack_rate_mean, g.attack_rate_lo, g.attack_rate_hi),
                   color=color, marker="o", ms=3.5, capsize=2, label=label)
    a.set_xlabel("Vaccination coverage $v$")
    a.set_ylabel("Mean attack rate")
    a.set_title("Level 2: clustering of unvaccinated agents")
    a.legend(loc="upper right")
    return _save(fig, "fig10b_refusal_single")


FIGURES = (fig_model_schematic, fig_ode_numerics, fig_seir_dynamics, fig_vaccination_curves,
           fig_peak_total, fig_coverage_sweep, fig_transmission, fig_heatmap, fig_sensitivity,
           fig_interventions, fig_settings_age, fig_convergence_single,
           fig_refusal_single)


def make_all_figures() -> list[Path]:
    _style()
    paths: list[Path] = []
    for f in FIGURES:
        try:
            paths.extend(f())
        except FileNotFoundError as exc:
            print(f"[skip] {f.__name__}: missing results ({exc.filename})")
    return paths
