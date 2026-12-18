"""
Hybrid economies: which of the sufficient characters keeps the economy inclusive when not everyone shares it, and how many
agents must share it? Does the market select the agents who hold it until they are enough? (Section 4.2 of the paper.)

    python hybrid_study.py                 simulations not yet saved, then tables
    python hybrid_study.py --analyze       only tables, from the saved results
    python hybrid_study.py --only all      only one part, or more (all, insufficient, mixed, scenarios, agents,
                                           generations)
    python hybrid_study.py --force         run again also what is already saved
    python hybrid_study.py --test          short check (2 repetitions, 30 turns, 300 agents) in separate folders

The candidates are the sufficient characters of the homogeneous economies, read from Results/summaries/characters.csv: run
paper_tables.py first. Each agent is born with the candidate character with probability P, and otherwise with one of the
other characters, all equally likely.

Parts:
  all            each candidate, one at a time, against all the other 63 characters
  insufficient   each candidate, one at a time, against the characters that are not sufficient
  mixed          all the candidates together (equally likely) against the characters that are not sufficient
  scenarios      every scenario of scenarios.xlsx, all the 64 characters equally likely
  agents         scenario 'base' with other numbers of agents (AGENTS), all the 64 characters equally likely
  generations    the virtuous character (the first of the sheet candidates) against all the others, for GENERATIONS generations. The
                 first is the economy of the part all. At the end of each generation the shares of the characters among the survivors
                 become the starting shares of the next one (each new agent takes the character of a survivor drawn at random), and
                 everything else starts again: same number of agents, new productivities, the usual initial money and stocks. Every
                 repetition is a lineage of its own; it ends if fewer than MIN_AGENTS agents survive.
In the first three parts (scenario 'base') P takes the values of SHARES; for each candidate of the first two, other values are
then added by bisection, until the lowest P that keeps the economy inclusive is known to one percentage point.

The model is that of simulation.py, with n_players_hybrid agents. Repetition j uses the seed seed_base + j; the
characters are drawn with a generator of their own, [TYPE_SEED, j]: who is born with the candidate character depends only on
P and j, and an agent who is not has the same character at every lower P.

Output:
  Results/simulations/hybrid_study/<part>/[<candidate>/]<scenario>_n<agents>_P<100 P>/runs.csv, study.json   one row per repetition
                                          and turn (generations: one row per repetition and generation, with the number of
                                          survivors of every character)
  Results/summaries/hybrid_study.xlsx     sheets: candidates, all, insufficient, mixed, scenarios, agents, traits, selection,
                                          generations
"""
import argparse
import datetime
import glob
import json
import os
import time
from itertools import product
from multiprocessing import Pool

import numpy as np
import pandas as pd

from paths import CHARACTERS as CHARACTERS_FILE, HYBRID_RUNS, HYBRID_TABLES

# ------------------------------------------------------------------------------------------------------- settings
SELLERS = ['zero-markup', 'sell-seeker', 'merit-vindication', 'gain-seeker']
BUYERS = ['parsimonious', 'lowest-income', 'lowest-consumption', 'merit-praemium']
CONSUMPTIONS = ['precaution', 'temperance', 'equality', 'merit-modus']
CHARACTERS = list(product(SELLERS, BUYERS, CONSUMPTIONS))

EQUAL = 1 / 64                                   # every character has the same probability
SHARES = [0.3, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99, 1.0]
INCLUSIVE = 95.0                                 # the economy is inclusive if at least this % of agents is included at the end
REFERENCE = ('zero-markup', 'parsimonious', 'temperance')   # only a label in the parts scenarios and agents, where all are equal
PARTS = ['all', 'insufficient', 'mixed', 'scenarios', 'agents', 'generations']
CANDIDATE_PARTS = ('all', 'insufficient')
AGENTS = [500, 1000, 2000]
GENERATIONS = 8
FIRST_SHARES = [0.4, 0.45, 0.5, 0.55, 0.6, 0.7, 0.8, 0.9]   # probability of the virtuous character in the first generation
SELECTION_TURNS = [25, 50, 100, 200, 300, 400, 499]
TURNS = [25, 50, 100, 499]                       # 499 is the last turn, turn 500 in the paper
TYPE_SEED = 20261215
MIN_REPETITIONS, MIN_AGENTS = 30, 30             # reporting condition of the paper (Section 4)
RESERVED_CORES = 2
N_TURNS = [500]                                  # turns of the simulation, set by main()
OUT_FILE = [HYBRID_TABLES]                       # file of the tables, set by main()

# ---------------------------------------------------------------------------------------------------- simulations
def table_of_characters(path=CHARACTERS_FILE):
    if not os.path.exists(path):
        raise SystemExit(f'{path} is missing: run the scenario base and paper_tables.py first')
    return pd.read_csv(path, sep=';')


def sufficient_characters():
    """The characters that keep the homogeneous economy inclusive, in the order of CHARACTERS."""
    t = table_of_characters()
    found = {tuple(r) for r in t.loc[t['sufficient'], ['seller', 'buyer', 'consumption']].itertuples(index=False)}
    return [c for c in CHARACTERS if c in found]


def draw_characters(p, j, n, virtuous, others):
    """Characters of the n agents of repetition j and boolean array of the virtuous agents. virtuous and others are the two
    lists of characters. Who is virtuous depends only on p and j, not on the design."""
    rng = np.random.default_rng([TYPE_SEED, j])
    is_virtuous = rng.random(n) < p
    k = rng.integers(len(others), size=n)
    v = rng.integers(len(virtuous), size=n) if len(virtuous) > 1 else np.zeros(n, int)
    return [virtuous[v[i]] if is_virtuous[i] else others[k[i]] for i in range(n)], is_virtuous


def start_worker(scenario):
    """Each worker reads the parameters of one scenario (parameters.py uses the environment variable)."""
    os.environ['SG_SCENARIO'] = scenario
    import warnings
    warnings.filterwarnings('ignore')
    global sim
    import simulation as sim


def run_repetition(task):
    """One repetition of one economy: one row per turn."""
    folder, p, n, virtuous, others, sufficient, j, n_turns = task
    sim.matrix_width = sim.matrix_height = sim.grid_side(n)
    characters, is_virtuous = draw_characters(p, j, n, virtuous, others)
    is_sufficient = np.array([c in sufficient for c in characters])
    np.random.seed(sim.seed_base + j)
    players = sim.generate_new_players_local(n_players=n, characters=characters)
    rules = {c: players[c].to_numpy(object) for c in ('seller_modality', 'buyer_modality', 'consumption_modality')}
    rows, turn = [], 0
    while turn < n_turns and players['is_alive'].sum() >= 3 and \
            (players['is_alive'] & (players['current_income'] > 0)).sum() >= 3:
        players = sim.turn_simulation_local(players.copy(), True)
        alive = players['is_alive'].to_numpy(bool)
        row = {'repetition': j, 'turn': turn, 'agents': n, 'virtuous at birth': int(is_virtuous.sum()),
               'alive': int(alive.sum()), 'virtuous alive': int((alive & is_virtuous).sum()),
               'included': int(players['included'].sum()),
               'mean productivity': float(players.loc[alive, 'K'].mean()) if alive.any() else np.nan}
        row['sufficient at birth'], row['sufficient alive'] = int(is_sufficient.sum()), int((alive & is_sufficient).sum())
        for z in sim.recorded_inclusion_thresholds:
            tag = sim.inclusion_tag(z)
            row[f'included_{tag}'] = int(players[f'included_{tag}'].sum())
        for column, names in (('seller_modality', SELLERS), ('buyer_modality', BUYERS),
                              ('consumption_modality', CONSUMPTIONS)):
            for name in names:
                row[f'alive {name}'] = int((alive & (rules[column] == name)).sum())
                if len(virtuous) > 1:
                    row[f'virtuous alive {name}'] = int((alive & is_virtuous & (rules[column] == name)).sum())
        rows.append(row)
        turn += 1
    return folder, j, rows


def run_lineage(task):
    """One repetition of the part generations: one row per generation, with the state of the economy at its last turn."""
    folder, p, n, virtuous, others, sufficient, j, n_turns, n_generations = task
    sim.matrix_width = sim.matrix_height = sim.grid_side(n)
    characters, _ = draw_characters(p, j, n, virtuous, others)
    rows = []
    for g in range(1, n_generations + 1):
        if g > 1:                                                  # children of the survivors, each equally likely to be the parent
            rng = np.random.default_rng([TYPE_SEED, j, g])
            characters = [survivors[i] for i in rng.integers(len(survivors), size=n)]
        np.random.seed(sim.seed_base + j + 1000 * (g - 1))         # the first generation is that of the part all
        players = sim.generate_new_players_local(n_players=n, characters=characters)
        turn = 0
        while turn < n_turns and players['is_alive'].sum() >= 3 and \
                (players['is_alive'] & (players['current_income'] > 0)).sum() >= 3:
            players = sim.turn_simulation_local(players.copy(), True)
            turn += 1
        alive = players['is_alive'].to_numpy(bool)
        survivors = [c for c, a in zip(characters, alive) if a]
        count = lambda people, kind: sum(c in kind for c in people)
        rows.append({'repetition': j, 'generation': g, 'agents': n, 'last turn': turn - 1,
                     'virtuous at birth': count(characters, virtuous), 'alive': len(survivors),
                     'virtuous alive': count(survivors, virtuous), 'included': int(players['included'].sum()),
                     'sufficient at birth': count(characters, sufficient), 'sufficient alive': count(survivors, sufficient),
                     **{f"alive {' / '.join(c)}": survivors.count(c) for c in CHARACTERS}})
        if len(survivors) < MIN_AGENTS:
            break
    return folder, j, rows


def economies(table, parts):
    """List of (part, scenario, number of agents, P, list of the virtuous characters, list of the other characters)."""
    n_base, candidates = int(table.at['n_players_hybrid', 'base']), sufficient_characters()
    insufficient = [c for c in CHARACTERS if c not in candidates]
    but = lambda c: [x for x in CHARACTERS if x != c]
    out = []
    for p in SHARES:
        if 'all' in parts:
            out += [('all', 'base', n_base, p, [c], but(c)) for c in candidates]
        if 'insufficient' in parts and p < 1:                      # with P = 1 the economy is that of the part all
            out += [('insufficient', 'base', n_base, p, [c], insufficient) for c in candidates]
        if 'mixed' in parts:
            out.append(('mixed', 'base', n_base, p, candidates, insufficient))
    if 'scenarios' in parts:
        out += [('scenarios', s, int(table.at['n_players_hybrid', s]), EQUAL, [REFERENCE], but(REFERENCE)) for s in table.columns]
    if 'generations' in parts:
        c = virtuous_character()
        out += [('generations', 'base', n_base, p, [c], but(c)) for p in FIRST_SHARES]
    if 'agents' in parts:
        out += [('agents', 'base', n, EQUAL, [REFERENCE], but(REFERENCE)) for n in AGENTS]
    return out


def virtuous_character():
    """The first candidate against all the other characters: known after the part all (sheet candidates)."""
    d = pd.read_excel(OUT_FILE[0], sheet_name='candidates')
    return tuple(d[d['others'] == 'all'].iloc[0][['seller', 'buyer', 'consumption']])


def part_folder(results, part, virtuous):
    return os.path.join(results, part, *(['__'.join(virtuous[0])] if part in CANDIDATE_PARTS else []))


def folder_of(results, part, scenario, n, p, virtuous):
    return os.path.join(part_folder(results, part, virtuous), f'{scenario}_n{n}_P{100 * p:06.2f}')


def record_of(table, scenario, n, p, virtuous, others, n_repetitions, n_turns):
    skip = ('description', 'do', 'results_dir', 'figures_dir', 'combinations', 'n_players_base', 'n_players_hybrid',
            'n_turns', 'n_repetitions')
    design = {'virtuous': list(virtuous[0]) if len(virtuous) == 1 else [list(c) for c in virtuous]}
    if len(others) < len(CHARACTERS) - 1:
        design['others'] = [list(c) for c in others]
    return {'P': p, 'n_agents': n, **design, 'type_seed': TYPE_SEED, 'n_turns': n_turns,
            'n_repetitions': n_repetitions, 'scenario': scenario,
            'parameters': {k: float(table.at[k, scenario]) for k in table.index if k not in skip}}


def is_done(folder, record):
    f = os.path.join(folder, 'study.json')
    if not os.path.exists(f):
        return False
    with open(f, encoding='utf-8') as h:
        saved = json.load(h)
    return all(saved.get(k) == v for k, v in record.items())


def run(table, todo, results, force, n_repetitions, n_turns, processes, n_generations=0):
    """n_generations > 0: lineages (part generations) instead of single economies."""
    jobs, sufficient = {}, set(sufficient_characters())
    work, extra = (run_lineage, (n_generations,)) if n_generations else (run_repetition, ())
    for part, scenario, n, p, virtuous, others in todo:
        folder = folder_of(results, part, scenario, n, p, virtuous)
        record = record_of(table, scenario, n, p, virtuous, others, n_repetitions, n_turns)
        if n_generations:
            record['n_generations'] = n_generations
        if force or not is_done(folder, record):
            jobs.setdefault(scenario, []).append((folder, record, p, n, virtuous, others))
    total = sum(len(v) for v in jobs.values()) * n_repetitions
    if not total:
        return
    print(f'{total} repetitions to run, {processes} processes', flush=True)
    finished, start = 0, time.time()
    for scenario, items in jobs.items():
        records = {folder: record for folder, record, *_ in items}
        collected = {folder: {} for folder in records}
        tasks = [(folder, p, n, virtuous, others, sufficient, j, n_turns, *extra) for folder, _, p, n, virtuous, others in items
                 for j in range(n_repetitions)]
        tasks.sort(key=lambda t: -t[1] * t[2])                     # the longest first
        with Pool(processes, initializer=start_worker, initargs=(scenario,)) as pool:
            for folder, j, rows in pool.imap_unordered(work, tasks, chunksize=1):
                collected[folder][j] = rows
                finished += 1
                if len(collected[folder]) == n_repetitions:
                    os.makedirs(folder, exist_ok=True)
                    frame = pd.DataFrame([r for k in sorted(collected[folder]) for r in collected[folder][k]])
                    frame.to_csv(os.path.join(folder, 'runs.csv'), sep=';', index=False)
                    with open(os.path.join(folder, 'study.json'), 'w', encoding='utf-8') as h:
                        json.dump({**records[folder], 'finished': datetime.datetime.now().isoformat(timespec='seconds')},
                                  h, indent=2)
                    collected[folder] = {}                         # frees the memory
                    print(f'{(time.time() - start) / 60:6.1f} min  {finished}/{total}  {os.path.relpath(folder, results)}', flush=True)


def saved_shares(results, part, virtuous):
    """Inclusiveness at the last turn for every saved P of a candidate."""
    out = {}
    for f in sorted(glob.glob(os.path.join(part_folder(results, part, virtuous), '*', 'study.json'))):
        with open(f, encoding='utf-8') as h:
            record = json.load(h)
        d = load(os.path.dirname(f))
        x = at_turn(d, record['n_turns'] - 1)
        out[record['P']] = (100 * x['included'] / x['agents']).mean()
    if part == 'insufficient':                                     # the economy with P = 1 is saved in the part all
        out.update({p: v for p, v in saved_shares(results, 'all', virtuous).items() if p == 1})
    return out


def lowest_inclusive_share(inclusiveness):
    """(highest P that is not enough below it, lowest P from which every saved economy is inclusive); None if there is none."""
    ps = sorted(inclusiveness)
    enough = [p for p in ps if all(inclusiveness[q] >= INCLUSIVE for q in ps if q >= p)]
    below = [p for p in ps if enough and p < enough[0]]
    return (below[-1] if below else None), (enough[0] if enough else None)


def refine(table, part, results, n, *options):
    """Bisection on P, for every candidate, until the lowest inclusive share is known to one percentage point."""
    while True:
        todo = []
        for _, scenario, _, _, virtuous, others in [e for e in economies(table, [part]) if e[3] == SHARES[0]]:
            low, high = lowest_inclusive_share(saved_shares(results, part, virtuous))
            if low is not None and high - low > 0.0101:
                todo.append((part, scenario, n, round((low + high) / 2 + 1e-9, 2), virtuous, others))
        if not todo:
            return
        print(f'{part}: {len(todo)} more values of P', flush=True)
        run(table, todo, results, False, *options)


# ------------------------------------------------------------------------------------------------------------ tables
def mean_ci(x):
    x = np.asarray(x, float)
    return x.mean(), 1.96 * x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else np.nan


def load(folder):
    f = os.path.join(folder, 'runs.csv')
    return pd.read_csv(f, sep=';') if os.path.exists(f) else None


def at_turn(d, t):
    """Values of every repetition at turn t; a repetition that stopped keeps its last values."""
    return d[d['turn'] <= t].groupby('repetition').tail(1).set_index('repetition')


def average_survival(d):
    """Agents alive, % of those born with and without the candidate character, average of all the turns of the simulation."""
    over = d.pivot(index='turn', columns='repetition', values=['virtuous alive', 'alive']).ffill()
    over = over.reindex(range(N_TURNS[0])).ffill()
    first = d.groupby('repetition')[['virtuous at birth', 'agents']].first()
    v, o = first['virtuous at birth'], first['agents'] - first['virtuous at birth']
    return ((100 * over['virtuous alive'] / v).mean().mean() if (v > 0).all() else np.nan,
            (100 * (over['alive'] - over['virtuous alive']) / o).mean().mean() if (o > 0).all() else np.nan)


def share_of_the_living(x):
    """% of the living agents who hold the candidate character, by repetition."""
    return 100 * x['virtuous alive'] / x['alive'].where(x['alive'] > 0)


def selection_rows(key, d):
    """Does the share of the agents who hold the character grow as the others exit?"""
    rows = []
    for t in SELECTION_TURNS:
        x, running = at_turn(d, t), d[d['turn'] == t]
        share, half = mean_ci(share_of_the_living(x).dropna())
        rows.append({**key, 'turn': 500 if t == 499 else t,
                     'reported': len(running) >= MIN_REPETITIONS and running['included'].mean() >= MIN_AGENTS,
                     'virtuous among the living (%)': share, 'ci95': half,
                     'all the repetitions together (%)': 100 * x['virtuous alive'].sum() / max(1, x['alive'].sum()),
                     'alive (%)': (100 * x['alive'] / x['agents']).mean(), 'inclusiveness': (100 * x['included'] / x['agents']).mean()})
    return rows


def generations_rows(record, d):
    """One row per generation. A lineage that has ended counts as 0 in the following generations, except in the columns that refer
    to the lineages that have not ended. The last columns are the two most common characters among the survivors who are not virtuous,
    with their share of all the survivors."""
    rows, n = [], record['n_repetitions']
    for g in range(1, record['n_generations'] + 1):
        x = d[d['generation'] == g]
        if x.empty:
            break
        values = np.concatenate([(100 * x['included'] / x['agents']).to_numpy(), np.zeros(n - len(x))])
        birth, alive = 100 * x['virtuous at birth'] / x['agents'], share_of_the_living(x).dropna()
        row = {'P, first generation': record['P'], 'generation': g, 'lineages': len(x),
               'virtuous at birth (%)': birth.sum() / n,
               'virtuous at birth, lineages not ended (%)': birth.mean(), 'virtuous at birth ci95': mean_ci(birth)[1],
               'virtuous at birth, lowest': birth.min(), 'virtuous at birth, highest': birth.max(),
               'virtuous among the survivors, lineages not ended (%)': alive.mean(),
               'sufficient at birth (%)': (100 * x['sufficient at birth'] / x['agents']).mean(),
               'alive (%)': 100 * x['alive'].sum() / (n * record['n_agents']),
               'inclusiveness': values.mean(), 'inclusiveness ci95': mean_ci(values)[1],
               'inclusive lineages': int((values >= INCLUSIVE).sum()),
               'lineages without virtuous': int((birth < 0.5).sum())}
        others = x[[c for c in x if c.startswith('alive ') and c[6:] != ' / '.join(record['virtuous'])]].sum()
        for k, (c, v) in enumerate(others.sort_values(ascending=False).head(2).items(), 1):
            row[f'other character {k}'], row[f'other character {k} (%)'] = c[6:], 100 * v / max(1, x['alive'].sum())
        rows.append(row)
    return rows


def summary_row(d, t):
    x = at_turn(d, t)
    running = d[d['turn'] == t]
    n = x['agents']
    row = {'turn': 500 if t == 499 else t, 'repetitions running': len(running),
           'reported': len(running) >= MIN_REPETITIONS and running['included'].mean() >= MIN_AGENTS}
    row['inclusiveness'], row['inclusiveness ci95'] = mean_ci(100 * x['included'] / n)
    row['survival'], row['survival ci95'] = mean_ci(100 * x['alive'] / n)
    for z in ('x40', 'x60', 'x100'):
        row[f'inclusiveness {z}'] = (100 * x[f'included_{z}'] / n).mean()
    v, o = x['virtuous at birth'], n - x['virtuous at birth']
    row['virtuous alive (%)'] = (100 * x['virtuous alive'] / v).mean() if (v > 0).all() else np.nan
    row['others alive (%)'] = (100 * (x['alive'] - x['virtuous alive']) / o).mean() if (o > 0).all() else np.nan
    v_all, o_all = average_survival(d)
    row['virtuous alive, average of the turns (%)'], row['others alive, average of the turns (%)'] = v_all, o_all
    row['mean productivity of survivors'] = running['mean productivity'].mean() if len(running) else np.nan
    return row


def analyze(results, out_file, turns):
    """Tables from everything that is saved."""
    os.makedirs(os.path.dirname(out_file), exist_ok=True)
    sheets, traits, selection = {part: [] for part in PARTS}, [], []
    for part in PARTS:
        for f in sorted(glob.glob(os.path.join(results, part, '**', 'study.json'), recursive=True)):
            with open(f, encoding='utf-8') as h:
                record = json.load(h)
            d = load(os.path.dirname(f))
            if part == 'generations':
                sheets[part] += generations_rows(record, d)
                continue
            key = {'scenario': record['scenario'], 'agents': record['n_agents'], 'P (virtuous at birth)': record['P']}
            if part in CANDIDATE_PARTS:
                key = {**dict(zip(('seller', 'buyer', 'consumption'), record['virtuous'])), **key}
            rows = [{**key, **summary_row(d, t)} for t in turns]
            sheets[part] += rows
            if part in CANDIDATE_PARTS:
                selection += selection_rows({'others': part, **key}, d)
            if part == 'scenarios' and record['scenario'] == 'base':
                sheets['agents'] += rows
                for role, names in (('seller', SELLERS), ('buyer', BUYERS), ('consumption', CONSUMPTIONS)):
                    for rule in names:
                        row = {'role': role, 'trait': rule, 'birth': 25.0}
                        for t in turns:
                            x = at_turn(d, t)
                            row[f'turn {500 if t == 499 else t}'] = 100 * x[f'alive {rule}'].mean() / x['alive'].mean()
                        traits.append(row)
    candidates = []
    for part in CANDIDATE_PARTS:
        for c in sufficient_characters():
            y = saved_shares(results, part, [c])
            if y:
                candidates.append({'others': part, **dict(zip(('seller', 'buyer', 'consumption'), c)),
                                   'lowest inclusive share (%)': 100 * (lowest_inclusive_share(y)[1] or np.nan),
                                   'average inclusiveness': np.mean([y[p] for p in SHARES if p in y]),
                                   **{f'P = {100 * p:.0f}%': y.get(p, np.nan) for p in SHARES}})
    candidates = pd.DataFrame(candidates)
    if len(candidates):
        candidates = candidates.sort_values(['others', 'lowest inclusive share (%)', 'average inclusiveness'], ascending=[True, True, False])
    with pd.ExcelWriter(out_file, engine='openpyxl') as w:
        for sheet, rows in [('candidates', candidates), *sheets.items(), ('traits', traits), ('selection', selection)]:
            pd.DataFrame(rows).to_excel(w, sheet_name=sheet, index=False)
    print(f'tables in {out_file}')


# ------------------------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description='Hybrid economies by share of the candidate characters')
    ap.add_argument('--only', choices=PARTS, nargs='+', default=PARTS)
    ap.add_argument('--analyze', action='store_true')
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--test', action='store_true')
    ap.add_argument('--processes', type=int, default=max(1, (os.cpu_count() or 1) - RESERVED_CORES))
    a = ap.parse_args()
    from parameters import read_scenario_table
    table = read_scenario_table()
    results, out_file, turns = HYBRID_RUNS, HYBRID_TABLES, TURNS
    n_repetitions, n_turns = int(table.at['n_repetitions', 'base']), int(table.at['n_turns', 'base'])
    print(f'candidates: {len(sufficient_characters())} sufficient characters')
    if a.test:
        results, turns, n_repetitions, n_turns = results + '_test', [5, 10, 20, 29], 2, 30
        out_file = os.path.join(results, 'hybrid_study.xlsx')
    N_TURNS[0], OUT_FILE[0] = n_turns, out_file
    for part in [x for x in PARTS if x in a.only and not a.analyze]:
        todo = [(x, s, 300 if a.test else n, p, v, o) for x, s, n, p, v, o in economies(table, [part])
                if not (a.test and part == 'agents' and n != AGENTS[0])]
        print(f'part {part}', flush=True)
        run(table, todo, results, a.force, n_repetitions, n_turns, a.processes,
            *([2 if a.test else GENERATIONS] if part == 'generations' else []))
        if part in CANDIDATE_PARTS:
            refine(table, part, results, todo[0][2], n_repetitions, n_turns, a.processes)
        analyze(results, out_file, turns)
    if a.analyze:
        analyze(results, out_file, turns)


if __name__ == '__main__':
    main()
