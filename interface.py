"""
Monitor of the simulations in the browser:

    streamlit run interface.py
    python interface.py            (same, e.g. with Run in PyCharm)

It reads the progress files written by simulation.py (Results/simulations/<scenario>/progress/) and scenarios.xlsx every few
seconds. It never changes the simulations; the only action is the button that starts run_scenarios.py in a separate
process (closing the page or streamlit does not stop the simulations).

Requires streamlit 1.37 or later (pip install streamlit) and psutil.
"""
import datetime
import glob
import json
import os
import subprocess
import sys
import time

import pandas as pd
import streamlit as st

from parameters import read_scenario_table
from paths import LOGS, SIMULATIONS
from run_scenarios import status, differences_from_base, as_bool

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
REFRESH = 2                # seconds between two updates of the page
STALE_AFTER = 120          # seconds without updates after which a running simulation is flagged

# names of the rules as in the paper (Table 1)


def rule_name(code):
    return str(code).capitalize()


def read_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def duration(seconds):
    if seconds is None or seconds != seconds:
        return '-'
    seconds = int(max(0, seconds))
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f'{h}:{m:02d}:{s:02d}'


def clock(timestamp):
    return datetime.datetime.fromtimestamp(timestamp).strftime('%H:%M') if timestamp else '-'


RUN_SCRIPTS = ('run_scenarios.py', 'simulation.py', 'plots.py')


def run_processes():
    """Processes of this folder running run_scenarios.py, simulation.py or plots.py (empty without psutil)."""
    try:
        import psutil
    except ImportError:
        return []
    found = []
    for p in psutil.process_iter(['cmdline', 'cwd']):
        try:
            args = p.info.get('cmdline') or []
            cwd = p.info.get('cwd') or ''
        except Exception:
            continue
        # one of the arguments must be the script itself (not a longer command that mentions it)
        if any(os.path.basename(a) in RUN_SCRIPTS for a in args) \
                and os.path.normcase(cwd) == os.path.normcase(CODE_DIR):
            found.append(p)
    return found


def runner_active():
    """True if a run of this folder is in progress."""
    return bool(run_processes())


def stop_everything():
    """Stop the runner first (so that it does not start the next scenario), then the simulations and their
    worker processes. Mark the run and the unfinished combinations as stopped."""
    import psutil
    procs = run_processes()
    procs.sort(key=lambda p: 0 if any(os.path.basename(a) == 'run_scenarios.py' for a in p.cmdline()) else 1)
    for p in procs:
        try:
            for child in p.children(recursive=True):
                child.kill()
            p.kill()
        except psutil.Error:
            pass
    for run_file in glob.glob(os.path.join(SIMULATIONS, '*', 'progress', '_run.json')):
        run = read_json(run_file)
        if run and run.get('status') == 'running':
            run.update(status='stopped', finished=time.time())
            with open(run_file, 'w', encoding='utf-8') as f:
                json.dump(run, f)
            folder = os.path.dirname(run_file)
            for c in run.get('combinations', []):
                r = read_json(os.path.join(folder, f'{c}.json'))
                if r and r.get('status') == 'running':
                    r['status'] = 'stopped'
                    with open(os.path.join(folder, f'{c}.json'), 'w', encoding='utf-8') as f:
                        json.dump(r, f)


def start_runner():
    """Start run_scenarios.py in its own process (on Windows in its own console window)."""
    if sys.platform.startswith('win'):
        subprocess.Popen([sys.executable, 'run_scenarios.py'], cwd=CODE_DIR,
                         creationflags=subprocess.CREATE_NEW_CONSOLE)
    else:
        log_path = os.path.join(LOGS, 'run_scenarios_console.log')
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        with open(log_path, 'a', encoding='utf-8') as log:
            subprocess.Popen([sys.executable, 'run_scenarios.py'], cwd=CODE_DIR, stdout=log, stderr=log,
                             start_new_session=True)


def load_table():
    try:
        return read_scenario_table()
    except Exception as error:           # the file is being saved: try again at the next update
        st.warning(f'scenarios.xlsx could not be read ({error}); retrying.')
        return None


def latest_run():
    """Scenario of the most recent run that wrote progress files."""
    records = [read_json(p) for p in glob.glob(os.path.join(SIMULATIONS, '*', 'progress', '_run.json'))]
    records = [r for r in records if r]
    if not records:
        return None
    return max(records, key=lambda r: r.get('started', 0)).get('scenario')


def progress_of(table, name):
    folder = os.path.join(CODE_DIR, str(table.at['results_dir', name]), 'progress')
    run = read_json(os.path.join(folder, '_run.json'))
    if not run:
        return None, []
    records = []
    for c in run.get('combinations', []):
        r = read_json(os.path.join(folder, f'{c}.json'))
        records.append(r if r else {'status': 'waiting'})
    return run, records


# ------------------------------------------------------------------------------------------------------------------
# Started as a normal script (e.g. Run in PyCharm, or python interface.py): start it again through streamlit, which
# serves the page and opens the browser. Stopping this script stops the page, not the simulations.
if __name__ == '__main__':
    from streamlit import runtime
    if not runtime.exists():
        sys.exit(subprocess.call([sys.executable, '-m', 'streamlit', 'run', os.path.abspath(__file__)]))

st.set_page_config(page_title='SurvivalGame', layout='wide')
st.title('SurvivalGame')


@st.fragment(run_every=REFRESH)
def scenarios_panel():
    table = load_table()
    if table is None:
        return
    rows = [{'scenario': name, 'description': table.at['description', name],
             'do': as_bool(table.at['do', name]), 'results': status(table, name),
             'differs from base': differences_from_base(table, name)} for name in table.columns]
    st.subheader('Scenarios (scenarios.xlsx)')
    st.dataframe(pd.DataFrame(rows), hide_index=True, width='stretch')

    to_run = [r['scenario'] for r in rows if r['do']]
    active = runner_active()
    col1, col2, col3 = st.columns([1, 1, 3])
    with col1:
        clicked = st.button('Start scenarios with do = TRUE', type='primary', disabled=active or not to_run)
    with col2:
        if st.button('Stop everything', disabled=not active):
            st.session_state['confirm_stop'] = True
    with col3:
        if active:
            st.info('A run is in progress.')
        elif to_run:
            st.write('Will run, in this order: ' + ', '.join(to_run) +
                     '. Their old results and figures are deleted first.')
        else:
            st.write('No scenario has do = TRUE.')
    if clicked and not active:
        start_runner()
        st.success('run_scenarios.py started in a separate window.')

    if st.session_state.get('confirm_stop'):
        st.warning('Stop all simulations now? The scenario in progress keeps partial results and do = TRUE: '
                   'the next start runs it again from the beginning.')
        yes, no, _ = st.columns([1, 1, 4])
        if yes.button('Yes, stop everything', type='primary'):
            stop_everything()
            st.session_state['confirm_stop'] = False
            st.success('All simulations stopped.')
        if no.button('Cancel'):
            st.session_state['confirm_stop'] = False
            st.rerun(scope='fragment')


@st.fragment(run_every=REFRESH)
def progress_panel(name):
    table = load_table()
    if table is None or name not in table.columns:
        return
    run, records = progress_of(table, name)
    st.subheader(f'Scenario {name}: {table.at["description", name]}')
    diff = differences_from_base(table, name)
    st.caption(f"Turns {table.at['n_turns', name]}, repetitions {table.at['n_repetitions', name]}, agents "
               f"{table.at['n_players_base', name]}."
               + (f' Differs from base: {diff}' if diff else ''))
    if run is None:
        st.write('No run of this scenario yet.')
        return

    now = time.time()
    done = [r for r in records if r.get('status') == 'done']
    running = [r for r in records if r.get('status') == 'running']
    waiting = len(records) - len(done) - len(running)
    processes = max(1, run.get('processes', 1))
    finished = run.get('status') in ('finished', 'stopped')

    # expected time left: mean time of the finished combinations, or the progress of the running ones
    remaining = None
    if done:
        mean_time = sum(r['finished'] - r['started'] for r in done) / len(done)
        left_running = sum(max(0.0, mean_time - (now - r['started'])) for r in running)
        remaining = (left_running + waiting * mean_time) / processes
    elif running:
        fractions = [((r['repetition'] - 1) + r['turn'] / max(r['n_turns'], 1)) / max(r['n_repetitions'], 1)
                     for r in running]
        mean_fraction = sum(fractions) / len(fractions)
        if mean_fraction > 0.01:
            mean_time = (now - min(r['started'] for r in running)) / mean_fraction
            remaining = mean_time * (1 - mean_fraction) + waiting * mean_time / processes

    c = st.columns(5)
    c[0].metric('Processes', f"{run.get('processes', '?')} of {run.get('cores', '?')} cores")
    c[1].metric('Started', clock(run.get('started')))
    c[2].metric('Elapsed', duration((run.get('finished') if finished else now) - run.get('started', now)))
    c[3].metric('Combinations done', f'{len(done)} of {len(records)}')
    c[4].metric('Status', run.get('status') if finished else (f'{duration(remaining)} left' if remaining else 'running'))
    st.progress(len(done) / max(len(records), 1))

    if running:
        st.markdown('**Running simulations**')
        df = pd.DataFrame([{
            'Seller': rule_name(r['seller']), 'Buyer': rule_name(r['buyer']),
            'Consumption': rule_name(r['consumption']),
            'Repetitions': (r['repetition'] - 1) / max(r['n_repetitions'], 1),
            'Repetition': f"{r['repetition']}/{r['n_repetitions']}",
            'Turns': r['turn'] / max(r['n_turns'], 1),
            'Turn': f"{r['turn']}/{r['n_turns']}",
            'Survival (%)': round(r['survivors_pct'], 1), 'Inclusion (%)': round(r['included_pct'], 1),
            'Time': duration(now - r['started']),
            'Last update': ('NO UPDATE for ' if now - r['updated'] > STALE_AFTER else '') +
                           f"{now - r['updated']:.0f} s",
        } for r in sorted(running, key=lambda r: r['started'])])
        st.dataframe(df, hide_index=True, width='stretch', column_config={
            'Repetitions': st.column_config.ProgressColumn('Repetitions done', min_value=0, max_value=1,
                                                           format='percent'),
            'Turns': st.column_config.ProgressColumn('Turns of this repetition', min_value=0, max_value=1,
                                                     format='percent'),
        })

    if done:
        st.markdown('**Finished simulations** (most recent first)')
        df = pd.DataFrame([{
            'Seller': rule_name(r['seller']), 'Buyer': rule_name(r['buyer']),
            'Consumption': rule_name(r['consumption']),
            'Time': duration(r['finished'] - r['started']), 'Finished at': clock(r['finished']),
        } for r in sorted(done, key=lambda r: r['finished'], reverse=True)])
        st.dataframe(df, hide_index=True, width='stretch', height=min(400, 38 + 35 * len(df)))


def survival_chart(name):
    """Mean survival or inclusion by turn of the finished combinations, read from their turn statistics."""
    table = load_table()
    if table is None or name not in table.columns:
        return
    folder = os.path.join(CODE_DIR, str(table.at['results_dir', name]), 'adaptive_consumption')
    files = glob.glob(os.path.join(folder, 'simulation_results_turn_stats_seller_*_buyer_*_cons_*.csv'))
    if not files:
        return
    st.subheader('Finished combinations: mean by turn')
    st.caption('Read when the page is opened or a choice below is changed (press R to read again).')
    frames = []
    for f in files:
        base = os.path.basename(f)[len('simulation_results_turn_stats_seller_'):-len('.csv')]
        seller, rest = base.split('_buyer_')
        buyer, consumption = rest.split('_cons_')
        try:
            d = pd.read_csv(f, sep=';', usecols=['turn', 'survivors_pct_mean', 'included_pct_mean'])
        except (OSError, ValueError):
            continue
        d['seller'], d['buyer'], d['consumption'] = seller, buyer, consumption
        frames.append(d)
    if not frames:
        return
    data = pd.concat(frames)
    c1, c2, c3 = st.columns(3)
    indicator = c1.radio('Indicator', ['Survival', 'Inclusion'], horizontal=True, key=f'ind_{name}')
    rules = sorted(data['consumption'].unique())
    consumption = c2.selectbox('Consumption rule', rules, format_func=rule_name, key=f'cons_{name}')
    buyers = c3.multiselect('Buyer rules', sorted(data['buyer'].unique()), format_func=rule_name,
                            default=sorted(data['buyer'].unique()), key=f'buy_{name}')
    col = 'survivors_pct_mean' if indicator == 'Survival' else 'included_pct_mean'
    sel = data[(data['consumption'] == consumption) & data['buyer'].isin(buyers)].copy()
    if sel.empty:
        st.write('No finished combination with these rules yet.')
        return
    sel['combination'] = sel['seller'].map(rule_name) + ', ' + sel['buyer'].map(rule_name)
    wide = sel.pivot_table(index='turn', columns='combination', values=col)
    st.line_chart(wide, x_label='Turn', y_label=f'{indicator} (% of initial agents)')


scenarios_panel()
st.divider()

table0 = load_table()
if table0 is not None:
    names = list(table0.columns)
    default = latest_run()
    chosen = st.selectbox('Scenario to follow', names, index=names.index(default) if default in names else 0)
    progress_panel(chosen)
    st.divider()
    survival_chart(chosen)
