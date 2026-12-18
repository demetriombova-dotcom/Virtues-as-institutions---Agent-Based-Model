"""
Post-analysis of the saved results: price and survival across all the scenarios.
It does not run any simulation. It reads the results of every scenario of scenarios.xlsx that has them.

    python post-analysis.py                               price at turn 25, survival at turn 50
    python post-analysis.py --price-turn 25 --survival-turn 100
    python post-analysis.py --x level                     price level at turn 25 instead of its growth

For each scenario and combination:
  - price growth:  mean price of survivors at the price turn / mean price of survivors at turn 0
                   (turn 0 price = value at the price turn - delta_average_price_survivors)
  - price level:   mean price of survivors at the price turn
  - survival (%):  survivors at the survival turn / initial agents. A combination missing from the file of the
                   survival turn (all its repetitions stopped before that turn) takes its last recorded value.
Combinations that do not reach the price turn have no price and are left out (the figure says how many).

Output in Results/figures/price_vs_survival/:
  price_<x>_turn<P>_vs_survival_turn<S>_all_consumption.png    all combinations
  price_<x>_turn<P>_vs_survival_turn<S>_by_consumption.png     one panel per consumption rule, same axes
  price_<x>_turn<P>_vs_survival_turn<S>_<consumption>.png      one file per consumption rule, same axes
  price_vs_survival.csv                                         the points, one row per scenario x combination
"""
import argparse
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from parameters import read_scenario_table
from paths import FIGURES

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(FIGURES, "price_vs_survival")
KEYS = ["seller_modality", "buyer_modality", "consumption_modality"]

# same colours and markers as scale_study.py; drawn in this order (rules without a mark-up last, on top)
SELLERS = [("gain-seeker", "Gain-seeker", "#b71c1c", "D"),
           ("merit-vindication", "Merit-vindication", "#ef6c00", "^"),
           ("sell-seeker", "Sell-seeker", "#66bb6a", "s"),
           ("zero-markup", "Zero-markup", "#1b5e20", "o")]
CONSUMPTION = [("precaution", "Precaution"),
               ("temperance", "Temperance"),
               ("equality", "Equality"),
               ("merit-modus", "Merit-modus")]


def read_csv(path):
    return pd.read_csv(path, sep=";")


def scenario_points(name, results_dir, price_turn, survival_turn):
    """One row per combination of one scenario: price at price_turn and survival at survival_turn."""
    price_file = os.path.join(results_dir, f"all_simulation_turn{price_turn}_stats.csv")
    survival_file = os.path.join(results_dir, f"all_simulation_turn{survival_turn}_stats.csv")
    last_file = os.path.join(results_dir, "adaptive_consumption", "all_simulation_results.csv")
    if not (os.path.exists(price_file) and os.path.exists(last_file)):
        return None

    last = read_csv(last_file).set_index(KEYS)
    out = pd.DataFrame(index=last.index)
    out["survival_last"] = last["survivors_pct_mean"]
    out["last_turn"] = last["turn_mean"]

    price = read_csv(price_file).set_index(KEYS)
    out["price"] = price["average_price_survivors_mean"]
    out["price_turn0"] = price["average_price_survivors_mean"] - price["delta_average_price_survivors_mean"]

    # survival: value at the survival turn, or the last recorded value if no repetition reached it
    survival = read_csv(survival_file).set_index(KEYS)["survivors_pct_mean"] if os.path.exists(survival_file) \
        else pd.Series(dtype=float)
    out["survival"] = survival.reindex(out.index)
    out["survival_carried"] = out["survival"].isna()
    out["survival"] = out["survival"].fillna(out["survival_last"])

    out = out.reset_index()
    out.insert(0, "scenario", name)
    return out


def spearman(x, y):
    """Spearman rank correlation (ranks, then Pearson), without scipy."""
    ok = x.notna() & y.notna()
    if ok.sum() < 3:
        return np.nan
    return float(np.corrcoef(x[ok].rank(), y[ok].rank())[0, 1])


def draw(ax, data, xcol, sellers):
    for code, label, colour, marker in sellers:
        d = data[data["seller_modality"] == code]
        if d.empty:
            continue
        ax.scatter(d[xcol], d["survival"], color=colour, marker=marker, s=22, alpha=0.55,
                   edgecolor="none", label=label)
    ax.set_xscale("log")
    ax.grid(True, color="#e7e7e7", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def legend(ax):
    handles, labels = ax.get_legend_handles_labels()
    order = [lab for _, lab, _, _ in reversed(SELLERS) if lab in labels]   # zero-markup first
    leg = ax.legend([handles[labels.index(o)] for o in order], order, frameon=False, loc="upper right",
                    fontsize=10, markerscale=1.5)
    for h in leg.legend_handles:
        h.set_alpha(1)


def main():
    parser = argparse.ArgumentParser(description="Price and survival across scenarios")
    parser.add_argument("--price-turn", type=int, default=25)
    parser.add_argument("--survival-turn", type=int, default=50)
    parser.add_argument("--x", choices=["growth", "level"], default="growth",
                        help="growth: price relative to turn 0; level: price at the price turn")
    args = parser.parse_args()
    P, S = args.price_turn, args.survival_turn

    table = read_scenario_table()
    frames, missing = [], []
    for name in table.columns:
        results_dir = os.path.join(CODE_DIR, str(table.at["results_dir", name]))
        points = scenario_points(name, results_dir, P, S)
        if points is None:
            missing.append(name)
        else:
            frames.append(points)
    if not frames:
        raise SystemExit(f"No scenario has results for turn {P}.")
    data = pd.concat(frames, ignore_index=True)
    data["price_growth"] = data["price"] / data["price_turn0"]
    data["price_level"] = data["price"]

    os.makedirs(OUT_DIR, exist_ok=True)
    data.to_csv(os.path.join(OUT_DIR, "price_vs_survival.csv"), sep=";", index=False)

    xcol = "price_growth" if args.x == "growth" else "price_level"
    xlabel = (f"Price at turn {P} relative to turn 0 (log scale)" if args.x == "growth"
              else f"Mean price of survivors at turn {P} (log scale)")
    plotted = data.dropna(subset=[xcol, "survival"])
    plotted = plotted[plotted[xcol] > 0]
    n_out = len(data) - len(plotted)
    n_scen = plotted["scenario"].nunique()
    lo, hi = plotted[xcol].min(), plotted[xcol].max()
    xlim = (lo / 1.5, hi * 1.5)
    stem = f"price_{args.x}_turn{P}_vs_survival_turn{S}"

    def note(d):
        txt = (f"Each point: one combination in one of the {n_scen} scenarios ({len(d)} points). "
               f"Spearman correlation {spearman(d[xcol], d['survival']):.2f}.")
        return txt

    # 1) all combinations
    fig, ax = plt.subplots(figsize=(8.5, 5.6))
    draw(ax, plotted, xcol, SELLERS)
    if args.x == "growth":
        ax.axvline(1, color="#999999", lw=1)
    ax.set_xlim(*xlim)
    ax.set_ylim(-4, 104)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(f"Survival at turn {S} (%)")
    title = f"Price {'growth in the first' if args.x == 'growth' else 'at turn'} {P}{' turns' if args.x == 'growth' else ''} and survival at turn {S}"
    ax.set_title(title, loc="left", fontsize=13, pad=22)
    extra = f" {n_out} combinations without a price at turn {P} left out." if n_out else ""
    ax.text(0, 1.02, note(plotted) + extra, transform=ax.transAxes, fontsize=9, color="#666666")
    legend(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, f"{stem}_all_consumption.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)

    # 2) one panel per consumption rule, same axes
    fig, axes = plt.subplots(2, 2, figsize=(12, 8.5), sharex=True, sharey=True)
    for ax, (code, label) in zip(axes.flat, CONSUMPTION):
        d = plotted[plotted["consumption_modality"] == code]
        draw(ax, d, xcol, SELLERS)
        if args.x == "growth":
            ax.axvline(1, color="#999999", lw=1)
        ax.set_xlim(*xlim)
        ax.set_ylim(-4, 104)
        ax.set_title(label, loc="left", fontsize=12, pad=16)
        ax.text(0, 1.01, f"{len(d)} points, Spearman {spearman(d[xcol], d['survival']):.2f}",
                transform=ax.transAxes, fontsize=9, color="#666666")
    for ax in axes[1]:
        ax.set_xlabel(xlabel)
    for ax in axes[:, 0]:
        ax.set_ylabel(f"Survival at turn {S} (%)")
    legend(axes[0, 0])
    fig.suptitle(title + ", by consumption rule", x=0.01, ha="left", fontsize=13)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT_DIR, f"{stem}_by_consumption.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)

    # 3) one file per consumption rule, same axes as the panels
    for code, label in CONSUMPTION:
        d = plotted[plotted["consumption_modality"] == code]
        fig, ax = plt.subplots(figsize=(8.5, 5.6))
        draw(ax, d, xcol, SELLERS)
        if args.x == "growth":
            ax.axvline(1, color="#999999", lw=1)
        ax.set_xlim(*xlim)
        ax.set_ylim(-4, 104)
        ax.set_xlabel(xlabel)
        ax.set_ylabel(f"Survival at turn {S} (%)")
        ax.set_title(f"{title}: {label.lower()}", loc="left", fontsize=13, pad=22)
        ax.text(0, 1.02, note(d), transform=ax.transAxes, fontsize=9, color="#666666")
        legend(ax)
        fig.tight_layout()
        fig.savefig(os.path.join(OUT_DIR, f"{stem}_{code}.png"), dpi=300, bbox_inches="tight")
        plt.close(fig)

    print(f"{len(plotted)} points from {n_scen} scenarios, figures in {OUT_DIR}")
    if n_out:
        print(f"{n_out} combinations without a price at turn {P} left out")
    if missing:
        print(f"scenarios without results: {missing}")
    print("Spearman by consumption rule:")
    for code, label in CONSUMPTION:
        d = plotted[plotted["consumption_modality"] == code]
        print(f"  {label}: {spearman(d[xcol], d['survival']):.2f} ({len(d)} points)")


if __name__ == "__main__":
    main()
