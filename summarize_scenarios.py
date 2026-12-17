"""
Build one summary table of all scenarios from the results already saved in their folders.
It does not run any simulation and it does not depend on the 'do' row of scenarios.xlsx.

    python summarize_scenarios.py                  turns 25 and 50 (default)
    python summarize_scenarios.py --turns 25 50 100

Indicators are computed from the per-repetition files (simulation_results_seller_*_buyer_*_cons_*.csv),
for each repetition and then averaged over repetitions:
  - survival (%):        survivors at turn t / initial players
  - excluded (%):        1 - included players at turn t / initial players (dead players count as excluded)
  - exclusion ratio (%): turns lived while excluded / turns lived, summed over all players up to turn t.
                         Players alive during turn t = survivors at the end of turn t-1 (all players in the first turn).
  - excluded 60%, excluded 100% (%): as excluded, with the adequate standard at 60% and 100% of the median productivity
  - inequality survivors, inequality all (0-1): index of Bova, 1 - O_rs with O_rs = (Q - 1) / (n - 1) and
                         Q = (sum income)^2 / sum income^2, on survivors with positive income and on all initial
                         players with exited players at zero income. The version on survivors is missing for
                         repetitions that stopped before turn t; the version on all players keeps the last value.
A repetition that stopped early keeps its last recorded values in later turns, so stopped repetitions are not
dropped from the average (dropping them would overstate survival).

Output: Results/summaries/scenarios_summary.xlsx with three sheets
  - summary:      one row per scenario: parameters that differ from the base and, for each indicator, the mean
                  by seller rule with 95% confidence intervals, whether the ranking of seller rules holds, and the
                  gap between pricing without a mark-up (zero-markup, sell-seeker) and mark-up pricing (merit-vindication, gain-seeker)
  - combinations: one row per scenario x seller x buyer x consumption x turn
  - inclusion_thresholds: exclusion by seller rule at every recorded inclusion threshold (40, 50, 60, 100% of the median productivity)
  - missing:      scenarios without results
"""
import argparse
import glob
import os
import re

import numpy as np
import pandas as pd

from parameters import read_scenario_table
from paths import SUMMARIES
from tools import ors_inequality_from_hhi01

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_FILE = os.path.join(SUMMARIES, "scenarios_summary.xlsx")
FILE_RE = re.compile(r"simulation_results_seller_(.+)_buyer_(.+)_cons_(.+)\.csv$")
NO_MARKUP = ["zero-markup", "sell-seeker"]
MARKUP = ["merit-vindication", "gain-seeker"]


INDICATORS = ["survival_pct", "excluded_pct", "excluded_x60_pct", "excluded_x100_pct", "exclusion_ratio_pct",
              "inequality_survivors", "inequality_all"]
# label in the summary sheet, whether higher values are better (used for the ranking check), unit, decimals
INDICATOR_LABELS = {"survival_pct": ("survival", True, "%", 1),
                    "excluded_pct": ("excluded", False, "%", 1),
                    "excluded_x60_pct": ("excluded 60%", False, "%", 1),
                    "excluded_x100_pct": ("excluded 100%", False, "%", 1),
                    "exclusion_ratio_pct": ("exclusion ratio", False, "%", 1),
                    "inequality_survivors": ("inequality survivors", False, "0-1", 3),
                    "inequality_all": ("inequality all", False, "0-1", 3)}


def indicators_at_turns(df, n_players, turns, included_col="included_count"):
    """Indicators of each repetition at the given turns, carrying the last values of stopped repetitions
    (except inequality among survivors, missing after a repetition stops).
    included_col: column with the number of included players (main threshold or one of the recorded ones)."""
    has_inclusion = included_col in df.columns
    df = df.copy()
    if "inequality_ors" not in df.columns and "inequality_hhi_01" in df.columns:
        df["inequality_ors"] = ors_inequality_from_hhi01(df["inequality_hhi_01"], df["with income"])
    if "inequality_ors_all" not in df.columns and "inequality_hhi_01_all" in df.columns:
        df["inequality_ors_all"] = ors_inequality_from_hhi01(df["inequality_hhi_01_all"], n_players)
        df.loc[df["with income"] < 1, "inequality_ors_all"] = 1.0
    out = []
    for rep, g in df.groupby("simulation id"):
        g = g.sort_values("turn").reset_index(drop=True)
        if has_inclusion:
            alive_during = g["survivors_count"].shift(1, fill_value=n_players)   # alive at the start of each turn
            excluded_alive = (alive_during - g[included_col]).clip(lower=0)
            cum_alive = alive_during.cumsum()
            cum_excluded = excluded_alive.cumsum()
        for t in turns:
            past = g.index[g["turn"] <= t]
            if len(past) == 0:
                continue
            last = past[-1]
            row = {"repetition": rep, "turn": t,
                   "survival_pct": 100.0 * g.at[last, "survivors_count"] / n_players,
                   "excluded_pct": np.nan, "exclusion_ratio_pct": np.nan,
                   "excluded_x60_pct": np.nan, "excluded_x100_pct": np.nan,
                   "inequality_survivors": np.nan, "inequality_all": np.nan}
            if has_inclusion:
                row["excluded_pct"] = 100.0 * (1.0 - g.at[last, included_col] / n_players)
                row["exclusion_ratio_pct"] = 100.0 * cum_excluded.iat[last] / cum_alive.iat[last]
            for tag in ("x60", "x100"):
                if f"included_count_{tag}" in g.columns:
                    row[f"excluded_{tag}_pct"] = 100.0 * (1.0 - g.at[last, f"included_count_{tag}"] / n_players)
            if "inequality_ors_all" in g.columns:
                row["inequality_all"] = g.at[last, "inequality_ors_all"]
            if "inequality_ors" in g.columns and g.at[last, "turn"] == t:
                row["inequality_survivors"] = g.at[last, "inequality_ors"]
            out.append(row)
    return pd.DataFrame(out, columns=["repetition", "turn"] + INDICATORS)


def mean_ci(values):
    values = np.asarray(values, dtype=float)
    n = len(values)
    if n == 0:
        return np.nan, np.nan, 0
    mean = values.mean()
    half = 1.96 * values.std(ddof=1) / np.sqrt(n) if n > 1 else np.nan
    return mean, half, n


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--turns", nargs="+", type=int, default=[25, 50])
    args = parser.parse_args()

    table = read_scenario_table()
    combo_rows, summary_rows, missing = [], [], []
    threshold_values = {}   # (scenario, seller, threshold, turn) -> {"excluded_pct": [...], "exclusion_ratio_pct": [...]}

    for name in table.columns:
        results_dir = os.path.join(CODE_DIR, str(table.at["results_dir", name]), "adaptive_consumption")
        files = glob.glob(os.path.join(results_dir, "simulation_results_seller_*_buyer_*_cons_*.csv"))
        files = [f for f in files if FILE_RE.search(os.path.basename(f)) and "turn_stats" not in f and "last_turn" not in f]
        if not files:
            missing.append({"scenario": name, "results_dir": table.at["results_dir", name]})
            continue

        n_turns = int(table.at["n_turns", name])
        turns = [t for t in args.turns if t < n_turns]
        per_seller = {}
        for f in files:
            seller, buyer, cons = FILE_RE.search(os.path.basename(f)).groups()
            n_players = int(table.at["n_players_base", name])
            df = pd.read_csv(f, sep=";")
            ind = indicators_at_turns(df, n_players, turns)
            for t in turns:
                at_t = ind[ind["turn"] == t]
                combo = {"scenario": name, "seller": seller, "buyer": buyer, "consumption": cons, "turn": t,
                         "repetitions": len(at_t)}
                for col in INDICATORS:
                    vals = at_t[col].dropna()
                    m, h, n = mean_ci(vals)
                    combo[col] = m
                    combo[f"{col} ci95"] = h
                    per_seller.setdefault((col, seller, t), []).extend(vals.tolist())
                combo_rows.append(combo)
            # exclusion at every recorded inclusion threshold
            for col in [c for c in df.columns if re.fullmatch(r"included_count_x\d+", c)]:
                thr = int(col.split("_x")[1]) / 100.0
                ind_thr = indicators_at_turns(df, n_players, turns, included_col=col)
                for t in turns:
                    at_t = ind_thr[ind_thr["turn"] == t]
                    store = threshold_values.setdefault((name, seller, thr, t), {"excluded_pct": [], "exclusion_ratio_pct": []})
                    for key in store:
                        store[key].extend(at_t[key].dropna().tolist())

        row = {"scenario": name, "description": table.at["description", name]}
        for p in table.index:
            if p in ("description", "do", "results_dir", "figures_dir"):
                continue
            if name != "base" and "base" in table.columns and str(table.at[p, name]) != str(table.at[p, "base"]):
                row.setdefault("differences from base", [])
                row["differences from base"].append(f"{p}={table.at[p, name]}")
        row["differences from base"] = ", ".join(row.get("differences from base", []))

        for col in INDICATORS:
            label, higher_is_better, unit, digits = INDICATOR_LABELS[col]
            gap_unit = "pp" if unit == "%" else unit
            for t in turns:
                means = {}
                for seller in NO_MARKUP + MARKUP:
                    m, h, n = mean_ci(per_seller.get((col, seller, t), []))
                    means[seller] = m
                    row[f"{label} {seller} t{t} ({unit})"] = round(m, digits) if not np.isnan(m) else np.nan
                    row[f"{label} {seller} t{t} ci95"] = round(h, digits) if not np.isnan(h) else np.nan
                if any(np.isnan(means[s]) for s in NO_MARKUP + MARKUP):
                    row[f"{label} ranking holds t{t}"] = np.nan
                    row[f"{label} gap no mark-up minus mark-up t{t} ({gap_unit})"] = np.nan
                    continue
                sign = 1.0 if higher_is_better else -1.0   # for exclusion, lower is better
                v = {s: sign * means[s] for s in NO_MARKUP + MARKUP}
                row[f"{label} ranking holds t{t}"] = bool(
                    min(v["zero-markup"], v["sell-seeker"]) > v["merit-vindication"] > v["gain-seeker"])
                row[f"{label} gap no mark-up minus mark-up t{t} ({gap_unit})"] = round(
                    np.mean([means[s] for s in NO_MARKUP]) - np.mean([means[s] for s in MARKUP]), digits)
        summary_rows.append(row)

    os.makedirs(os.path.dirname(OUT_FILE), exist_ok=True)
    with pd.ExcelWriter(OUT_FILE, engine="openpyxl") as w:
        pd.DataFrame(summary_rows).to_excel(w, sheet_name="summary", index=False)
        pd.DataFrame(combo_rows).to_excel(w, sheet_name="combinations", index=False)
        threshold_rows = []
        for (scen, seller, thr, t), vals in sorted(threshold_values.items()):
            row = {"scenario": scen, "seller": seller, "inclusion threshold (share of median K)": thr, "turn": t}
            for key, label in (("excluded_pct", "excluded (%)"), ("exclusion_ratio_pct", "exclusion ratio (%)")):
                m, h, n = mean_ci(vals[key])
                row[label] = round(m, 1) if not np.isnan(m) else np.nan
                row[f"{label} ci95"] = round(h, 1) if not np.isnan(h) else np.nan
            threshold_rows.append(row)
        pd.DataFrame(threshold_rows).to_excel(w, sheet_name="inclusion_thresholds", index=False)
        pd.DataFrame(missing, columns=["scenario", "results_dir"]).to_excel(w, sheet_name="missing", index=False)
    print(f"Summary written to {OUT_FILE}: {len(summary_rows)} scenarios with results, {len(missing)} without.")


if __name__ == "__main__":
    main()
