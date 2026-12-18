"""
Scale study: do the results depend on the number of agents?

    python scale_study.py                 run the simulations, then the tables (see RESTART below)
    python scale_study.py --run           only the simulations
    python scale_study.py --analyze       only the tables, from the results already saved
    python scale_study.py --force         run all the simulations again

The study takes the column 'base' of scenarios.xlsx and changes only the number of agents, the number of turns and
the number of repetitions. Homogeneous economies only (for the hybrid economy see hybrid_study.py):
  - --homogeneous agents (default 100 200 300 500 800) on 16 combinations: the four seller rules (zero-markup,
    sell-seeker, merit-vindication, gain-seeker) with the four consumption rules (precaution, temperance, equality,
    merit-modus) and parsimonious buyers.
The grid grows with the number of agents as in every scenario (grid_agents_per_row).

Output:
  Results/simulations/scale_study/scale_scenarios.xlsx    the table of the study (same format as scenarios.xlsx)
  Results/simulations/scale_study/<scenario>/             simulation results, as for any scenario (homog_<N>)
  Results/summaries/scale_study.xlsx                      tables
  Results/summaries/scale_study_repetitions.csv           one row per repetition

Indicators (per repetition, then averaged): survival and inclusion (% of initial agents) at turns 25 and 50, carrying
the last value of a repetition that stopped early; first turn at which survival is at or below 50% and 25% of the
initial agents (a stopped repetition crosses at its last turn; not reached = empty).
"""
# True: delete the saved study (simulations, tables and figure) and run it again from the beginning.
# False: keep the saved simulations and run only the missing ones. Ignored with --analyze.
RESTART = False

import argparse
import datetime
import glob
import importlib.util
import itertools
import json
import os
import re
import subprocess
import sys

import numpy as np
import pandas as pd

from paths import FIGURES, SCALE_RUNS, SCALE_TABLES, SUMMARIES

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
STUDY_DIR = SCALE_RUNS
TABLE_FILE = os.path.join(STUDY_DIR, 'scale_scenarios.xlsx')
REPETITIONS_FILE = os.path.join(SUMMARIES, 'scale_study_repetitions.csv')
FILE_RE = re.compile(r"simulation_results_seller_(.+)_buyer_(.+)_cons_(.+)\.csv$")
TURNS = (25, 50)

SELLERS = [(code, code.capitalize()) for code in ('zero-markup', 'sell-seeker', 'merit-vindication', 'gain-seeker')]
STYLE = {'zero-markup': ('#1b5e20', 'o'), 'sell-seeker': ('#66bb6a', 's'), 'merit-vindication': ('#ef6c00', '^'),
         'gain-seeker': ('#b71c1c', 'D')}


# ---------------------------------------------------------------------------------------------- the study's table
def homogeneous_combinations():
    sellers = [code for code, _ in SELLERS]
    return [(s, 'parsimonious', c) for s, c in
            itertools.product(sellers, ('precaution', 'temperance', 'equality', 'merit-modus'))]


def write_table(homogeneous, n_turns, n_repetitions):
    """Scenarios of the study: the base column of scenarios.xlsx with other numbers of agents."""
    from parameters import read_scenario_table
    base = read_scenario_table(os.path.join(CODE_DIR, 'scenarios.xlsx'))['base']
    columns = {}
    for n in homogeneous:
        name = f'homog_{n}'
        c = base.copy()
        c['description'] = f'scale study: {n} agents'
        c['do'] = False
        c['results_dir'] = f'Results/simulations/scale_study/{name}'
        c['figures_dir'] = f'Results/figures/scale_study/{name}'
        c['n_turns'] = n_turns
        c['n_repetitions'] = n_repetitions
        c['combinations'] = 'scale_homog'
        c['n_players_base'] = n
        columns[name] = c
    table = pd.DataFrame(columns)
    table.index.name = 'parameter'
    subsets = [('scale_homog', s, b, c) for s, b, c in homogeneous_combinations()]
    os.makedirs(STUDY_DIR, exist_ok=True)
    with pd.ExcelWriter(TABLE_FILE, engine='openpyxl') as w:
        table.to_excel(w, sheet_name='scenarios')
        pd.DataFrame(subsets, columns=['subset', 'seller', 'buyer', 'consumption']).to_excel(
            w, sheet_name='subsets', index=False)
    return list(columns)


def delete_study():
    """Delete the folders of the study. Nothing is deleted if a package needed by the simulations is missing."""
    missing = [m for m in ('numpy', 'pandas', 'matplotlib', 'openpyxl', 'tqdm')
               if importlib.util.find_spec(m) is None]
    if missing:
        raise SystemExit(f'Nothing deleted: install first {", ".join(missing)} in {sys.executable}')
    from tools import delete_folder
    for folder in (STUDY_DIR, os.path.join(FIGURES, 'scale_study')):
        if os.path.isdir(folder):
            delete_folder(folder)
            print(f'deleted: {folder}')


def finished(name):
    record = os.path.join(STUDY_DIR, name, 'scenario.json')
    if not os.path.exists(record):
        return False
    with open(record, encoding='utf-8') as f:
        return bool(json.load(f).get('finished'))


def run(names, force):
    env = dict(os.environ, SG_SCENARIO_FILE=TABLE_FILE)
    failed = []
    for name in names:
        if finished(name) and not force:
            print(f'{name}: results already saved, skipped (--force to run again)')
            continue
        print(f'{name}: simulating ...')
        start = datetime.datetime.now()
        result = subprocess.run([sys.executable, 'simulation.py'], cwd=CODE_DIR, env=dict(env, SG_SCENARIO=name))
        print(f'{name}: {"done" if result.returncode == 0 else "FAILED"} in '
              f'{(datetime.datetime.now() - start).seconds} s')
        if result.returncode != 0:
            failed.append(name)
    if failed:
        raise SystemExit(f'Failed: {", ".join(failed)}. Tables not updated.')


# ------------------------------------------------------------------------------------------------------- analysis
def load_repetitions():
    rows = []
    for d in sorted(glob.glob(os.path.join(STUDY_DIR, '*', 'scenario.json'))):
        folder = os.path.dirname(d)
        with open(d, encoding='utf-8') as f:
            record = json.load(f)
        if not record.get('finished'):
            continue
        params = record['parameters']
        n_turns = int(params['n_turns'])
        for path in glob.glob(os.path.join(folder, 'adaptive_consumption', 'simulation_results_seller_*.csv')):
            m = FILE_RE.search(os.path.basename(path))
            if not m or 'turn_stats' in path or 'last_turn' in path:
                continue
            seller, buyer, consumption = m.groups()
            n_agents = int(params['n_players_base'])
            r = repetition_indicators(pd.read_csv(path, sep=';'), n_agents, n_turns)
            r.insert(0, 'agents', n_agents)
            r.insert(1, 'seller', seller)
            r.insert(2, 'buyer', buyer)
            r.insert(3, 'consumption', consumption)
            rows.append(r)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def repetition_indicators(df, n_agents, n_turns):
    """Indicators of each repetition (see the module description)."""
    out = []
    for rep, g in df.groupby('simulation id'):
        g = g.sort_values('turn')
        row = {'repetition': int(rep)}
        for t in TURNS:
            past = g[g['turn'] <= t]
            row[f'survival_t{t}'] = 100 * past['survivors_count'].iloc[-1] / n_agents
            row[f'inclusion_t{t}'] = 100 * past['included_count'].iloc[-1] / n_agents
        survival = 100 * g['survivors_count'] / n_agents
        stopped = g['turn'].max() < n_turns - 1
        for thr in (50, 25):
            hit = g.loc[survival <= thr, 'turn']
            # a repetition stops when fewer than 3 agents are left: it crosses every threshold at its last turn
            row[f'turn_to_{thr}'] = hit.iloc[0] if len(hit) else (g['turn'].max() if stopped else np.nan)
        out.append(row)
    return pd.DataFrame(out)


def mean_ci(values):
    x = np.asarray(values, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < 2:
        return (x.mean() if len(x) else np.nan), np.nan, len(x)
    return x.mean(), 1.96 * x.std(ddof=1) / np.sqrt(len(x)), len(x)


def seller_mean_ci(homog, col):
    """Mean over the combinations of each seller rule; CI95 from the variability across repetitions within each
    combination (differences between combinations are part of the mean, not of the uncertainty)."""
    out = []
    for (seller, n), g in homog.groupby(['seller', 'agents']):
        combos = g.groupby(['buyer', 'consumption'])[col]
        means = combos.mean()
        se2 = (combos.std(ddof=1) ** 2 / combos.count())
        out.append({'seller': seller, 'agents': n, 'mean': means.mean(),
                    'ci95': 1.96 * np.sqrt(se2.sum()) / len(means)})
    return pd.DataFrame(out)


def tables(homog):
    indicators = [f'survival_t{t}' for t in TURNS] + [f'inclusion_t{t}' for t in TURNS] + ['turn_to_50', 'turn_to_25']
    out = {}

    # by seller rule and number of agents
    rows = []
    for col in indicators:
        s = seller_mean_ci(homog, col)
        for r in s.itertuples():
            rows.append({'indicator': col, 'seller': r.seller.capitalize(), 'agents': r.agents,
                         'mean': round(r.mean, 2), 'ci95 half-width': round(r.ci95, 2)})
    out['homogeneous_by_seller'] = pd.DataFrame(rows)

    # by combination
    rows = []
    for (s, b, c, n), g in homog.groupby(['seller', 'buyer', 'consumption', 'agents']):
        row = {'seller': s.capitalize(), 'buyer': b.capitalize(), 'consumption': c.capitalize(),
               'agents': n, 'repetitions': len(g)}
        for col in indicators:
            m, h, k = mean_ci(g[col])
            row[col] = round(m, 2)
            row[f'{col} ci95'] = round(h, 2)
            if col.startswith('turn_to'):
                row[f'{col} reached (%)'] = round(100 * g[col].notna().mean(), 1)
        rows.append(row)
    out['homogeneous_by_combination'] = pd.DataFrame(rows)

    # difference from the largest number of agents, by combination
    ref_n = homog['agents'].max()
    means = homog.groupby(['seller', 'buyer', 'consumption', 'agents'])[indicators[:4]].mean()
    rows = []
    for n in sorted(homog['agents'].unique()):
        if n == ref_n:
            continue
        diff = (means.xs(n, level='agents') - means.xs(ref_n, level='agents')).abs()
        row = {'agents': n, 'compared with': ref_n}
        for col in diff.columns:
            row[f'{col}: mean |difference| (pp)'] = round(diff[col].mean(), 2)
            row[f'{col}: max |difference| (pp)'] = round(diff[col].max(), 2)
        rows.append(row)
    out['difference_from_largest'] = pd.DataFrame(rows)

    # dispersion across repetitions and ranking of seller rules
    sd = homog.groupby(['seller', 'buyer', 'consumption', 'agents'])[indicators[:2]].std().groupby('agents').mean()
    sd.columns = [f'{c}: std. dev. across repetitions (pp)' for c in sd.columns]
    rank = {}
    for col in indicators[:4]:
        s = seller_mean_ci(homog, col).pivot(index='agents', columns='seller', values='mean')
        rank[f'ranking holds, {col}'] = ((s[['zero-markup', 'sell-seeker']].min(axis=1) > s['merit-vindication'])
                                         & (s['merit-vindication'] > s['gain-seeker']))
    out['dispersion_and_ranking'] = sd.round(2).join(pd.DataFrame(rank)).reset_index()

    # run times
    rows = []
    for d in sorted(glob.glob(os.path.join(STUDY_DIR, '*', 'scenario.json'))):
        with open(d, encoding='utf-8') as f:
            r = json.load(f)
        if r.get('finished'):
            seconds = (datetime.datetime.fromisoformat(r['finished'])
                       - datetime.datetime.fromisoformat(r['started'])).total_seconds()
            rows.append({'scenario': r['scenario'], 'combinations': r.get('n_combinations'),
                         'seconds': round(seconds)})
    times = pd.DataFrame(rows)
    if len(times):
        times['_kind'] = times['scenario'].str.split('_').str[0]
        times['_n'] = times['scenario'].str.split('_').str[-1].astype(int)
        times = times.sort_values(['_kind', '_n'], ascending=[True, True]).drop(columns=['_kind', '_n'])
    out['run_times'] = times
    return out


def analyze():
    reps = load_repetitions()
    if reps.empty:
        print('No finished scale-study results in', STUDY_DIR)
        return
    os.makedirs(SUMMARIES, exist_ok=True)
    reps.to_csv(REPETITIONS_FILE, index=False)
    with pd.ExcelWriter(SCALE_TABLES, engine='openpyxl') as w:
        for name, df in tables(reps).items():
            df.to_excel(w, sheet_name=name, index=False)
    print('Written:', SCALE_TABLES, 'and', REPETITIONS_FILE)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--run', action='store_true', help='only the simulations')
    parser.add_argument('--analyze', action='store_true', help='only the analysis')
    parser.add_argument('--force', action='store_true', help='run the simulations again even if saved')
    parser.add_argument('--homogeneous', nargs='+', type=int, default=[100, 200, 300, 500, 800])
    parser.add_argument('--turns', type=int, default=100)
    parser.add_argument('--repetitions', type=int, default=40)
    args = parser.parse_args()
    do_run = args.run or not args.analyze
    do_analyze = args.analyze or not args.run
    if do_run:
        if RESTART:
            delete_study()
        names = write_table(args.homogeneous, args.turns, args.repetitions)
        run(names, args.force)
    if do_analyze:
        analyze()


if __name__ == '__main__':
    main()
