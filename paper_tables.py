"""
Tables of the paper, from the saved results (no simulation is run).

    python paper_tables.py

Run it after the simulations of all the scenarios of scenarios.xlsx and after hybrid_study.py and scale_study.py (before them, it
writes only what it can).

Results/paper/, the tables of the paper:
  table2_candidates.csv       the sufficient characters by the share of agents who must hold them; the first is the virtuous one
  table3_robustness.csv       sufficient characters and vices in every scenario
  tableA1_configurations.csv  inclusiveness and productivity of survivors in every homogeneous economy, and in the hybrid economies of
                              the virtuous character
  tableA2_agents.csv          inclusiveness by number of agents
  tableA3_scenarios.csv       inclusiveness by seller rule and rank correlation with the baseline, by scenario
Results/summaries/, other tables:
  characters.csv              the 64 characters by inclusiveness when all agents share them; read by hybrid_study.py
  dispositions.csv            inclusiveness of the economies that share each disposition, and vices
  survivors.csv               hybrid economy with equal probabilities: share of survivors with each disposition
  correlations.csv            correlations quoted in the text
  reporting_condition.csv     the reporting condition for every scenario, character and turn

Reporting condition (Section 4 of the paper): a value is reported only if at least 30 repetitions are still running
at that turn and they include on average at least 30 agents. Otherwise it is shown as n.r. (not reported):
inclusiveness is then below 100 * 30 / initial agents (6% with 500 agents, 1% with 3,000). Averages across characters
include every character; in them a repetition that stopped keeps its last values.
"""
import json
import math
import os
import re
from pathlib import Path

import numpy as np
import pandas as pd

import paths
from parameters import read_scenario_table

CODE_DIR = Path(os.path.dirname(os.path.abspath(__file__)))
PAPER, SUMMARIES = Path(paths.PAPER), Path(paths.SUMMARIES)
HYBRID = Path(paths.HYBRID_TABLES)
HYBRID_RUNS = Path(paths.HYBRID_RUNS) / "all"
SCALE = Path(paths.SCALE_RUNS)
SCALE_SIZES = (100, 200, 300, 500, 800)
FILE_RE = re.compile(r"^simulation_results_seller_(.+)_buyer_(.+)_cons_(.+)\.csv$")
TURNS = (25, 50, 100, 499)          # 499 is the last turn (turn 500 in the paper)
MIN_REPETITIONS = int(os.environ.get("SG_MIN_REPETITIONS", 30))   # reporting condition (change only to test)
MIN_AGENTS = 30
SUFFICIENT = 95.0                   # a character is sufficient if it keeps at least this % included at turn 500
ROLES = {"seller": ["zero-markup", "sell-seeker", "merit-vindication", "gain-seeker"],
         "buyer": ["parsimonious", "merit-praemium", "lowest-income", "lowest-consumption"],
         "consumption": ["precaution", "temperance", "equality", "merit-modus"]}
KEYS = list(ROLES)
THRESHOLDS = ("included_pct", "included_pct_x40", "included_pct_x60", "included_pct_x100")
COLUMNS = ["simulation id", "turn", "survivors_count", "included_count", *THRESHOLDS, "survivors_pct", "average_k_survivors"]


# ------------------------------------------------------------------------------------------------------ data
def load_scenario(name, results_dir):
    """One row per repetition, character and turn of TURNS, with the last values of stopped repetitions; and the mean
    inclusiveness over all the turns, by repetition and character (column 'mean'; 'mean_x40', ... for the other
    inclusion thresholds)."""
    frames, means = [], []
    for f in sorted((CODE_DIR / results_dir / "adaptive_consumption").glob("simulation_results_seller_*.csv")):
        m = FILE_RE.match(f.name)
        if not m:
            continue
        rules = dict(zip(KEYS, m.groups()))
        d = pd.read_csv(f, sep=";", usecols=COLUMNS)
        for t in TURNS:
            x = d[d["turn"] <= t].groupby("simulation id").tail(1).copy()
            x["running"] = x["turn"] == t
            frames.append(x.assign(t=t, **rules))
        over = {c.replace("included_pct", "mean"): d.pivot(index="simulation id", columns="turn", values=c)
                .reindex(columns=range(500)).ffill(axis=1).mean(axis=1) for c in THRESHOLDS}
        means.append(pd.DataFrame(over).reset_index().assign(**rules))
    if not frames:
        return pd.DataFrame(), pd.DataFrame()
    d = pd.concat(frames, ignore_index=True)
    d.loc[~d["running"], "average_k_survivors"] = np.nan              # measured among survivors
    return d.assign(scenario=name), pd.concat(means, ignore_index=True).assign(scenario=name)


def reporting_condition(d):
    g = d[d["running"]].groupby(["scenario"] + KEYS + ["t"])
    c = pd.DataFrame({"repetitions": g.size(), "included_mean": g["included_count"].mean()})
    c["reported"] = (c["repetitions"] >= MIN_REPETITIONS) & (c["included_mean"] >= MIN_AGENTS)
    return c


def best_candidate():
    """The sufficient character that keeps the hybrid economy inclusive with the lowest share of agents who hold it, against all
    the other characters (first row of the sheet candidates of hybrid_study.xlsx); at equal share, the most inclusive on average."""
    d = pd.read_excel(HYBRID, sheet_name="candidates")
    return tuple(d[d["others"] == "all"].iloc[0][KEYS])


def hybrid_by_probability(candidate):
    """Every saved share P of one candidate against all the other characters, one row per P and turn."""
    d = pd.read_excel(HYBRID, sheet_name="all")
    return d[(d[KEYS] == list(candidate)).all(axis=1)].drop(columns=KEYS)


def economies_by_turn():
    """Baseline, every turn: mean inclusiveness of each economy (a repetition that stopped keeps its last value) and
    whether it is reported. Keys: (seller, buyer, consumption), or ('hybrid', P) for the hybrid economies."""
    sources = {}
    folder = CODE_DIR / str(read_scenario_table().at["results_dir", "base"]) / "adaptive_consumption"
    for f in folder.glob("simulation_results_seller_*.csv"):
        m = FILE_RE.match(f.name)
        if m:
            d = pd.read_csv(f, sep=";", usecols=["simulation id", "turn", "included_count", "included_pct"])
            sources[m.groups()] = d.set_axis(["repetition", "turn", "count", "pct"], axis=1)
    for f in (HYBRID_RUNS / "__".join(best_candidate())).glob("*/runs.csv") if HYBRID.exists() else ():
        d = pd.read_csv(f, sep=";", usecols=["repetition", "turn", "included", "agents"])
        p = json.loads((f.parent / "study.json").read_text(encoding="utf-8"))["P"]
        sources[("hybrid", p)] = d.assign(count=d["included"], pct=100 * d["included"] / d["agents"])
    out = {}
    for key, d in sources.items():
        pct = d.pivot(index="turn", columns="repetition", values="pct").reindex(range(500)).ffill().mean(axis=1)
        g = d.groupby("turn")["count"]
        reported = (g.size() >= MIN_REPETITIONS) & (g.mean() >= MIN_AGENTS)
        out[key] = pd.DataFrame({"inclusiveness": pct, "reported": reported.reindex(range(500), fill_value=False)})
    return out


def ci(x):
    return 1.96 * x.std(ddof=1) / math.sqrt(len(x))


# ------------------------------------------------------------------------------------------------------ tables
def classify(d, means):
    """Dispositions of one scenario: inclusiveness at each turn and over the 500 turns (average of the 16 characters that share the
    disposition) and number of sufficient characters that include it, that is, that keep at least SUFFICIENT % of the agents
    included at turn 500 when all agents share them. A disposition that is in none is a vice. The virtues are found in a second
    step, among the sufficient characters, with hybrid economies (hybrid_study.py)."""
    char = d.groupby(KEYS + ["t"])["included_pct"].mean().unstack("t")
    sufficient = char[499] >= SUFFICIENT
    rows = []
    for role, rules in ROLES.items():
        by_turn = char.groupby(level=role).mean().loc[rules]
        area = means.groupby(role)["mean"].mean().loc[rules]
        n = sufficient.groupby(level=role).sum().loc[rules]
        for r in rules:
            half = max([ci(d[(d[role] == r) & (d["t"] == t)].groupby("simulation id")["included_pct"].mean()) for t in TURNS])
            rows.append({"role": role, "trait": r, "sufficient characters": int(n[r]),
                         "vice": "n.a." if not sufficient.any() else not n[r],
                         **{f"turn {500 if t == 499 else t}": by_turn.at[r, t] for t in TURNS}, "mean": area[r],
                         "largest ci95 half-width": half})
    return pd.DataFrame(rows), sufficient, char


def characters_table(d, means):
    """The 64 characters of the baseline by inclusiveness at turn 500 when all agents share them: the sufficient ones (first step of
    the definition of virtue, Section 3.6) are the candidates that hybrid_study.py reads."""
    traits, sufficient, char = classify(d, means)
    x = char[499].rename("inclusiveness").reset_index()
    half = d[d["t"] == 499].groupby(KEYS)["included_pct"].apply(ci)
    x["ci95 half-width"] = [half[tuple(r[k] for k in KEYS)] for _, r in x.iterrows()]
    x["sufficient"] = [bool(sufficient[tuple(r[k] for k in KEYS)]) for _, r in x.iterrows()]
    x = x.sort_values("inclusiveness", ascending=False, kind="stable")
    x.insert(0, "rank", range(1, len(x) + 1))
    return x


def configurations_table(d, cond):
    """Table A.1: homogeneous and hybrid economies of the baseline, in the order of Figure 1."""
    rows, base = [], d[d["scenario"] == "base"].set_index(KEYS + ["t"]).sort_index()
    for key in ((s, b, c) for s in ROLES["seller"] for c in ROLES["consumption"] for b in ROLES["buyer"]):
        row = dict(zip(KEYS, (k.capitalize() for k in key)))
        for t in TURNS:
            x, turn = base.loc[key + (t,)], 500 if t == 499 else t
            ok = cond["reported"].get(("base",) + key + (t,), False)
            row[f"inclusion t{turn}"] = f"{x['included_pct'].mean():.1f} ({ci(x['included_pct']):.1f})" if ok else "n.r."
            if t in (25, 50):
                row[f"K t{t}"] = f"{x['average_k_survivors'].mean():.1f}" if ok else "n.r."
        rows.append(row)
    if HYBRID.exists():
        for p, g in hybrid_by_probability(best_candidate()).groupby("P (virtuous at birth)"):
            row = {"seller": f"Hybrid, P = {'1/64' if p < 0.02 else f'{100 * p:.0f}%'}", "buyer": "", "consumption": ""}
            for x in g.itertuples(index=False):
                x = dict(zip(g.columns, x))
                t = x["turn"]
                row[f"inclusion t{t}"] = f"{x['inclusiveness']:.1f} ({x['inclusiveness ci95']:.1f})" if x["reported"] else "n.r."
                if t in (25, 50):
                    row[f"K t{t}"] = f"{x['mean productivity of survivors']:.1f}" if x["reported"] else "n.r."
            rows.append(row)
    return pd.DataFrame(rows)[KEYS + [f"inclusion t{t}" for t in (25, 50, 100, 500)] + ["K t25", "K t50"]]


def correlations_table(d, cond):
    """Correlations quoted in the text (baseline), across the characters that satisfy the reporting condition."""
    m = d[d["scenario"] == "base"].groupby(KEYS + ["t"]).agg(
        inc=("included_pct", "mean"), k=("average_k_survivors", "mean")).reset_index()
    m["reported"] = [cond["reported"].get(("base", r.seller, r.buyer, r.consumption, r.t), False) for r in m.itertuples()]
    rows = []
    for t in TURNS:
        x, turn = m[m["t"] == t], 500 if t == 499 else t
        if t in (25, 50):
            r = x[x["reported"]]
            rows.append({"quantity": "correlation: inclusiveness and productivity of survivors", "turn": turn,
                         "characters": len(r), "value": round(r["inc"].corr(r["k"]), 2)})
    return pd.DataFrame(rows)


SCENARIO_LABELS = {
    "base": "Baseline", "k_min_5": "Minimum productivity 5", "k_min_20": "Minimum productivity 20",
    "k_max_25": "Maximum productivity 25", "k_max_100": "Maximum productivity 100", "mark_up_half": "μ* = 0.025",
    "mark_up_double": "μ* = 0.1", "a_0.125": "a = 0.125", "a_0.5": "a = 0.5",
    "subsistence_10": "Subsistence 10", "adequate_60": "Adequate standard 60%", "noise_0.1": "σ = 0.1", "noise_0.4": "σ = 0.4"}


def favorable_share(g, p):
    """Share of agents born with a character from which they survive more than the others, on average over the 500 turns (linear
    interpolation between the simulated shares); empty if it never happens."""
    x = 100 * g[p].to_numpy()
    gap = (g["virtuous alive, average of the turns (%)"] - g["others alive, average of the turns (%)"]).to_numpy()
    k = np.flatnonzero((gap[:-1] < 0) & (gap[1:] >= 0))
    return x[k[-1]] - gap[k[-1]] * (x[k[-1] + 1] - x[k[-1]]) / (gap[k[-1] + 1] - gap[k[-1]]) if len(k) else np.nan


def candidates_table():
    """Table 2: the sufficient characters, from the one that needs the lowest share of agents who hold it to keep the hybrid economy
    inclusive; the first is the virtuous character. Also the control against the characters that are not sufficient."""
    d = pd.read_excel(HYBRID, sheet_name="candidates")
    base = d[d["others"] == "all"].drop(columns="others").reset_index(drop=True)
    base.insert(0, "rank", range(1, len(base) + 1))
    runs, p = pd.read_excel(HYBRID, sheet_name="all"), "P (virtuous at birth)"
    runs = runs[(runs["turn"] == 500) & (runs[p] < 1)].sort_values(p)
    base["share that favors its holders (%)"] = [favorable_share(runs[(runs[KEYS] == list(c)).all(axis=1)], p) for c in base[KEYS].itertuples(index=False)]
    control = d[d["others"] == "insufficient"].reset_index(drop=True)
    if len(control) == len(base) and control["P = 99%"].notna().all():
        control["rank, control"] = range(1, len(control) + 1)
        control = control[KEYS + ["lowest inclusive share (%)", "rank, control"]]
        base = base.merge(control.rename(columns={"lowest inclusive share (%)": "lowest inclusive share, control (%)"}), on=KEYS)
    return base


def robustness_table(data, means, virtuous):
    """Table 3: for every scenario (and for the baseline with other inclusion thresholds) the sufficient characters, those that are
    gained or lost with respect to the baseline, the vices that change, the virtuous character of the baseline, the best character
    that is not sufficient in the baseline, and the hybrid economy in which all the characters are equally likely."""
    hybrid = pd.read_excel(HYBRID, sheet_name="scenarios") if HYBRID.exists() else pd.DataFrame()
    base_traits, base_sufficient, _ = classify(data["base"], means["base"])
    vices = lambda traits: list(traits.loc[traits["vice"] == True, "trait"])
    names = lambda index: "; ".join(" / ".join(c) for c in index)
    rows = []

    def add(label, scenario, d, mean, hybrid_column):
        traits, sufficient, char = classify(d, mean)
        char, reference = char[499], base_sufficient.reindex(char.index)
        row = {"scenario": label, "sufficient characters": int(sufficient.sum()),
               "virtuous character, t500": char[virtuous] if virtuous else np.nan,
               "best character not sufficient in the baseline, t500": char[~reference].max(),
               "no longer sufficient": names(char.index[reference & ~sufficient]), "newly sufficient": names(char.index[~reference & sufficient]),
               "no longer vices": ", ".join(v for v in vices(base_traits) if v not in vices(traits)),
               "new vices": ", ".join(v for v in vices(traits) if v not in vices(base_traits))}
        for t in (25, 50, 100, 500):
            x = hybrid[(hybrid["scenario"] == scenario) & (hybrid["turn"] == t)] if len(hybrid) else hybrid
            row[f"hybrid, t{t}"] = x[hybrid_column].iloc[0] if len(x) else np.nan
        rows.append(row)

    for name, label in SCENARIO_LABELS.items():
        if name in data:
            add(label, name, data[name], means[name], "inclusiveness")
    for tag, label in (("x40", "Threshold 40%"), ("x60", "Threshold 60%"), ("x100", "Threshold 100%")):
        add(label, "base", data["base"].assign(included_pct=data["base"][f"included_pct_{tag}"]),
            means["base"].assign(mean=means["base"][f"mean_{tag}"]), f"inclusiveness {tag}")
    return pd.DataFrame(rows)


def agents_table(virtuous):
    """Table A.2: inclusiveness at turns 25 and 50 by number of agents. Homogeneous economies: average of the four
    characters of the scale study that share the seller rule; hybrid economy: all the characters equally likely. Also the
    virtuous character at turn 100, the last turn of the scale study."""
    rows = {}
    for n in SCALE_SIZES:
        row, frames = rows.setdefault(n, {"agents": n}), []
        for f in sorted((SCALE / f"homog_{n}" / "adaptive_consumption").glob("simulation_results_seller_*.csv")):
            rules = dict(zip(KEYS, FILE_RE.match(f.name).groups()))
            if any(rules[k] not in ROLES[k] for k in KEYS):
                continue
            d = pd.read_csv(f, sep=";", usecols=["simulation id", "turn", "included_pct"])
            frames += [d[d["turn"] <= t].groupby("simulation id").tail(1).assign(t=t, **rules) for t in (25, 50, 99)]
        if not frames:
            return pd.DataFrame()
        d = pd.concat(frames)
        for t in (25, 50):
            for s in ROLES["seller"]:
                x = d[(d["t"] == t) & (d["seller"] == s)].groupby("simulation id")["included_pct"].mean()
                row[f"{s}, t{t}"], row[f"{s}, t{t} ci95"] = x.mean(), ci(x)
        c = d[d["t"] == 99].groupby(KEYS)["included_pct"].mean()
        if virtuous in c.index:
            row["virtuous character, t100"] = c[virtuous]
    if HYBRID.exists():
        for x in pd.read_excel(HYBRID, sheet_name="agents").to_dict("records"):
            if x["turn"] in (25, 50):
                row = rows.setdefault(x["agents"], {"agents": x["agents"]})
                row[f"hybrid, t{x['turn']}"], row[f"hybrid, t{x['turn']} ci95"] = x["inclusiveness"], x["inclusiveness ci95"]
    return pd.DataFrame([rows[n] for n in sorted(rows)])


def scenarios_table(data):
    """Table A.3 and the comparisons by seller rule: for every scenario, the average inclusiveness of each seller rule, the rank
    correlation of the 64 characters with the baseline, and the lowest inclusiveness at turn 500 among the characters that
    are sufficient in the baseline."""
    char = {n: d.groupby(KEYS + ["t"])["included_pct"].mean().unstack("t") for n, d in data.items()}
    base, rows = char["base"], []
    for name, c in char.items():
        row = {"scenario": SCENARIO_LABELS.get(name, name)}
        for t in (25, 50, 499):
            turn = 500 if t == 499 else t
            for s, x in c[t].groupby(level="seller").mean().loc[ROLES["seller"]].items():
                row[f"{s}, t{turn}"] = x
            row[f"rank correlation, t{turn}"] = c[t].rank().corr(base[t].reindex(c.index).rank())
        row["lowest of the sufficient in the baseline, t500"] = c[499][base[499].reindex(c.index) >= SUFFICIENT].min()
        rows.append(row)
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------------------------------------ main
def main():
    table = read_scenario_table()
    data, means = {}, {}
    for name in table.columns:
        d, m = load_scenario(name, str(table.at["results_dir", name]))
        if d.empty:
            print(f"no results for {name}")
            continue
        data[name], means[name] = d, m
    if "base" not in data:
        raise SystemExit("No results of the scenario base.")
    cond = reporting_condition(pd.concat(data.values(), ignore_index=True))
    virtuous = best_candidate() if HYBRID.exists() else None
    tables = {"characters": characters_table(data["base"], means["base"]),
              "dispositions": classify(data["base"], means["base"])[0]}
    if HYBRID.exists():
        tables["table2_candidates"] = candidates_table()
        tables["survivors"] = pd.read_excel(HYBRID, sheet_name="traits")
    else:
        print("hybrid_study.py has no results: the hybrid columns are missing")
    tables["table3_robustness"] = robustness_table(data, means, virtuous)
    tables["tableA1_configurations"] = configurations_table(data["base"], cond)
    tables["tableA2_agents"] = agents_table(virtuous)
    tables["tableA3_scenarios"] = scenarios_table(data)
    tables["correlations"] = correlations_table(data["base"], cond)
    tables["reporting_condition"] = cond.reset_index()
    for name, t in tables.items():
        folder = PAPER if name.startswith("table") else SUMMARIES
        folder.mkdir(parents=True, exist_ok=True)
        t.round(6).to_csv(folder / f"{name}.csv", sep=";", index=False)
    print(f"tables of the paper in {PAPER}, the others in {SUMMARIES}")


if __name__ == "__main__":
    main()
