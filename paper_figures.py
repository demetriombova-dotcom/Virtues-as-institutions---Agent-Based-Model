"""
Figures of the paper, from the saved results (no simulation is run).

    python paper_figures.py

Output in Results/paper/:
  figure1_homogeneous_economies.png   inclusiveness over time in the 64 homogeneous economies of the baseline, one bar for each,
                                      lighter as inclusiveness declines
  figure2_candidates.png              hybrid economies: inclusiveness at turn 500 with each sufficient character, by share of the
                                      agents born with it, against all the other characters
  figure3_survival.png                survival of the agents born with each sufficient character and of the others, average of the 500 turns
  figureA1_candidates_control.png     as Figure 2, against the characters that are not sufficient
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, Normalize

import paths
from paper_tables import HYBRID, ROLES, SUFFICIENT, best_candidate, economies_by_turn

OUT = Path(paths.PAPER)
SHADES = LinearSegmentedColormap.from_list("inclusiveness", ["#eaf2fb", "#b7d3f0", "#6da7e0", "#2a6fb8", "#0b2f5e"])
STEPS = (75, 50, 25)                   # a point where inclusiveness falls below each of these values
P = "P (virtuous at birth)"
BUYER_STYLE = {"parsimonious": ("#1c5fa8", "-", "o"), "lowest-income": ("#ef7d1a", "-", "s"),
               "lowest-consumption": ("#12a07a", "-", "^"), "merit-praemium": ("#b0246e", (0, (3, 1.6)), "D")}
INK, GREY, MARK = "#1a1a1a", "#666666", "#d9480f"


def falls_below(x, level):
    """First turn after which the series never reaches the level again (0 if it never does, None if it ends above it)."""
    above = x.to_numpy() >= level
    if above[-1]:
        return None
    return len(above) - int(np.argmax(above[::-1])) if above.any() else 0


def draw_bars(ax, rows, data, title, axis, virtuous):
    """One bar for each row (label, key); a row with key None is a header. The time axis is in square roots."""
    n = len(rows)
    edges = np.sqrt(np.concatenate([[0], np.arange(0.5, 499), [500]]))
    for i, (label, key) in enumerate(rows):
        if key is None:
            ax.text(0, i + 0.12, label, fontsize=6.6, style="italic", va="center", color=GREY)
            continue
        d = data[key]
        x = d["inclusiveness"].where(d["reported"]).to_numpy()
        ax.pcolormesh(edges, [i - 0.39, i + 0.39], np.ma.masked_invalid(x)[None, :], cmap=SHADES, norm=Normalize(0, 100),
                      rasterized=True, linewidth=0)
        ax.add_patch(plt.Rectangle((0, i - 0.39), edges[-1], 0.78, fill=False, ec="#b5b5b5", lw=0.4))
        t = falls_below(d["inclusiveness"], SUFFICIENT)
        if t is not None:
            ax.plot([np.sqrt(t)] * 2, [i - 0.39, i + 0.39], color=MARK, lw=1.3, solid_capstyle="butt")
        bold = "bold" if key[:3] == virtuous else "normal"
        ax.text(-0.35, i, label, ha="right", va="center", fontsize=6.6, color=INK, fontweight=bold)
        ax.text(edges[-1] + 0.35, i, f"{x[-1]:.1f}" if np.isfinite(x[-1]) else "n.r.", va="center", fontsize=6.6,
                color=INK if np.isfinite(x[-1]) else GREY, fontweight="bold" if t is None else "normal")
        points = [p for p in (falls_below(d["inclusiveness"], level) for level in STEPS) if p is not None]
        ax.plot(np.sqrt(points), [i] * len(points), "o", ms=3, mfc=INK, mec="white", mew=0.5, clip_on=False)
    ax.set_xlim(0, edges[-1])
    ax.set_ylim(n - 0.4, -0.6)
    ax.set_yticks([])
    ax.set_xticks(np.sqrt([0, 25, 50, 100, 250, 500]), ["0", "25", "50", "100", "250", "500"] if axis else [], fontsize=6.6)
    ax.tick_params(length=2, width=0.5, color=GREY, pad=1.5)
    for side in ax.spines.values():
        side.set_visible(False)
    if axis:
        ax.set_xlabel("Turn", fontsize=6.8, labelpad=1)
    if title:
        ax.set_title(title, fontsize=8, fontweight="bold", loc="left", pad=3, x=-0.5)


def homogeneous_economies(data):
    """The 64 homogeneous economies, one panel for each seller rule."""
    virtuous = best_candidate()
    fig = plt.figure(figsize=(6.5, 7.0))
    top, bottom, gap, width = 0.968, 0.1, 0.036, 0.285
    left, height = (0.16, 0.66), (top - bottom - gap) / 2
    frames = [fig.add_axes([x, y, width, height]) for y in (top - height, bottom) for x in left]
    for ax, seller, letter in zip(frames, ROLES["seller"], "abcd"):
        rows = []
        for consumption in ROLES["consumption"]:
            rows.append((consumption.capitalize(), None))
            rows += [(buyer.capitalize(), (seller, buyer, consumption)) for buyer in ROLES["buyer"]]
        draw_bars(ax, rows, data, f"({letter}) {seller.capitalize()} sellers", letter in "cd", virtuous)
    bar = fig.add_axes([left[0], 0.026, width, 0.011])
    bar.pcolormesh(np.linspace(0, 100, 201), [0, 1], np.linspace(0, 100, 200)[None, :], cmap=SHADES, rasterized=True)
    bar.set_yticks([])
    bar.set_xticks([0, 25, 50, 75, 100])
    bar.tick_params(labelsize=6.6, length=2, width=0.5, pad=1.5)
    for side in bar.spines.values():
        side.set_linewidth(0.4)
    fig.text(left[0], 0.042, "Inclusiveness (% of initial agents)", fontsize=6.8)
    key = fig.add_axes([left[1] - 0.06, 0.004, 0.36, 0.054])
    key.set_axis_off()
    key.set_xlim(0, 100)
    key.set_ylim(0, 3)
    key.plot([2, 2], [2.15, 2.85], color=MARK, lw=1.3, solid_capstyle="butt")
    key.plot(2, 1.5, "o", ms=3, mfc=INK, mec="white", mew=0.5)
    key.text(6, 1.5, "It falls below 75%, 50% and 25%, in this order", fontsize=6.8, va="center")
    key.text(6, 2.5, "Inclusiveness falls below 95%", fontsize=6.8, va="center")
    key.add_patch(plt.Rectangle((0, 0.2), 4, 0.6, fill=False, ec="#b5b5b5", lw=0.6))
    key.text(6, 0.5, "Not reported (n.r.). On the right: value at turn 500", fontsize=6.8, va="center")
    fig.savefig(OUT / "figure1_homogeneous_economies.png", dpi=400)
    plt.close(fig)


def small_axes(ax, first_column, last_row):
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.set_xticks(range(0, 101, 20))
    ax.set_yticks(range(0, 101, 20))
    ax.tick_params(labelsize=6.6, length=2, width=0.5, color=GREY, pad=1.5, labelleft=first_column, labelbottom=last_row)
    ax.grid(axis="y", color="#e6e6e6", lw=0.5)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_linewidth(0.5)


def candidates_by_probability(others, file):
    """Inclusiveness at turn 500 of the sufficient characters in hybrid economies, by share of the agents born with them: one
    panel for each consumption rule, one line for each buying rule. others: 'all' or 'insufficient' (sheets of hybrid_study.xlsx)."""
    book = pd.read_excel(HYBRID, sheet_name=None)
    d = book[others]
    if others != "all":                                                # with P = 1 the economy is the same
        d = pd.concat([d, book["all"][book["all"][P] == 1]])
    d = d[(d["turn"] == 500) & (d[P] >= 0.3)]
    fig, axes = plt.subplots(1, 3, figsize=(6.5, 2.55), sharey=True)
    fig.subplots_adjust(left=0.07, right=0.985, top=0.8, bottom=0.155, wspace=0.12)
    for k, (ax, consumption) in enumerate(zip(axes, ("temperance", "equality", "merit-modus"))):
        small_axes(ax, k == 0, True)
        ax.axhline(SUFFICIENT, color=GREY, lw=0.8, ls=(0, (4, 3)), zorder=1)
        for buyer, (color, style, marker) in BUYER_STYLE.items():
            g = d[(d["consumption"] == consumption) & (d["buyer"] == buyer)].sort_values(P)
            ax.plot(100 * g[P], g["inclusiveness"], ls=style, marker=marker, color=color, lw=1.4, ms=3.4, mec="white", mew=0.35, label=buyer.capitalize(),
                    clip_on=False, zorder=3)
        ax.set_xlim(28, 100)
        ax.set_xticks(range(30, 101, 10))
        ax.set_title(f"({'abc'[k]}) {consumption.capitalize()}", fontsize=8, fontweight="bold", loc="left", pad=4)
        ax.set_xlabel("Share born with the character (%)", fontsize=6.8, labelpad=2)
    axes[0].text(29.5, SUFFICIENT - 1.5, "95%", fontsize=6.6, color=GREY, va="top")
    axes[0].set_ylabel("Inclusiveness at turn 500 (%)", fontsize=6.8, labelpad=2)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=4, fontsize=7.2, frameon=False, bbox_to_anchor=(0.53, 1.01), handlelength=2.2)
    fig.savefig(OUT / file, dpi=400)
    plt.close(fig)


def survival_of_candidates(others, file):
    """Survival of the agents born with each sufficient character and of the other agents, average of the 500 turns."""
    d = pd.read_excel(HYBRID, sheet_name=others)
    d = d[(d["turn"] == 500) & (d[P] >= 0.3) & (d[P] < 1)]
    buyers = list(BUYER_STYLE)
    fig, axes = plt.subplots(4, 3, figsize=(6.5, 6.0), sharex=True, sharey=True)
    fig.subplots_adjust(left=0.085, right=0.985, top=0.925, bottom=0.065, wspace=0.1, hspace=0.28)
    for r, buyer in enumerate(buyers):
        for k, consumption in enumerate(("temperance", "equality", "merit-modus")):
            ax = axes[r][k]
            small_axes(ax, k == 0, r == 3)
            g = d[(d["consumption"] == consumption) & (d["buyer"] == buyer)].sort_values(P)
            ax.plot(100 * g[P], g["others alive, average of the turns (%)"], "-s", color=MARK, lw=1.3, ms=3, mec="white", mew=0.3, label="Other agents",
                    clip_on=False)
            ax.plot(100 * g[P], g["virtuous alive, average of the turns (%)"], "-o", color="#2a6fb8", lw=1.3, ms=3.3, mec="white", mew=0.3,
                    label="Agents born with the character", clip_on=False)
            ax.set_xlim(28, 100)
            ax.set_xticks(range(30, 101, 10))
            ax.set_title(f"{buyer.capitalize()}, {consumption}", fontsize=7.4, fontweight="bold", loc="left", pad=3)
            if r == 3:
                ax.set_xlabel("Share born with the character (%)", fontsize=6.8, labelpad=2)
            if k == 0:
                ax.set_ylabel("Survival (%)", fontsize=6.8, labelpad=2)
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles[::-1], labels[::-1], loc="upper center", ncol=2, fontsize=7.4, frameon=False, bbox_to_anchor=(0.53, 0.995))
    fig.savefig(OUT / file, dpi=400)
    plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.family"] = ["Arial", "DejaVu Sans"]
    homogeneous_economies(economies_by_turn())
    candidates_by_probability("all", "figure2_candidates.png")
    survival_of_candidates("all", "figure3_survival.png")
    if len(pd.read_excel(HYBRID, sheet_name="insufficient")):
        candidates_by_probability("insufficient", "figureA1_candidates_control.png")
    print(f"figures in {OUT}")


if __name__ == "__main__":
    main()
