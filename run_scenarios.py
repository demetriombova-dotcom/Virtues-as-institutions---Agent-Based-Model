"""
Run the scenarios listed in scenarios.xlsx.

    python run_scenarios.py --list               show every scenario, its status and how it differs from the base
    python run_scenarios.py                      run every scenario with do = TRUE (one at a time)
    python run_scenarios.py --only noise_0.4     run only the named scenarios (they must have do = TRUE)
    python run_scenarios.py --no-figures         without plots.py (its figures are not used in the paper)

For each scenario with do = TRUE the script:
  1. re-reads scenarios.xlsx, so a change saved during a run applies from the next scenario;
  2. deletes the results and figures folders of the scenario, if they exist (the run starts from scratch);
  3. runs simulation.py and then plots.py in new processes, with SG_SCENARIO set;
  4. when the simulation has finished without errors, sets do = FALSE for the scenario in scenarios.xlsx,
     so that a later run does not delete its results;
  5. appends one line per step to Results/logs/run_log.csv.
Set do = TRUE only for the scenarios to run (again).
"""
import argparse
import csv
import datetime
import json
import os
import subprocess
import sys
import traceback

import pandas as pd

from parameters import read_scenario_table, SCENARIO_FILE
from paths import FIGURES, LOGS, SIMULATIONS
from tools import delete_folder

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = LOGS
LOG_FILE = os.path.join(LOG_DIR, "run_log.csv")
RUN_LOG = os.path.join(LOG_DIR, "run_scenarios.log")   # text log, rewritten at every start of a run
NOT_COMPARED = ("do", "description", "results_dir", "figures_dir")      # settings that do not change the results


def as_bool(value):
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes")
    return bool(value) and not pd.isna(value)


def plain(value):
    """Turn numpy / pandas scalars into plain Python values, for comparisons and json."""
    return value.item() if hasattr(value, "item") else value


def scenario_parameters(table, name):
    return {p: plain(table.at[p, name]) for p in table.index if p not in NOT_COMPARED}


def status(table, name):
    """Return 'complete', 'partial', 'changed' (results made with other parameters), 'unknown' or 'none'."""
    results_dir = os.path.join(CODE_DIR, str(table.at["results_dir", name]))
    if not os.path.isdir(results_dir) or not os.listdir(results_dir):
        return "none"
    record_file = os.path.join(results_dir, "scenario.json")
    if not os.path.exists(record_file):
        return "unknown"
    with open(record_file, encoding="utf-8") as f:
        record = json.load(f)
    used = {k: v for k, v in record.get("parameters", {}).items() if k not in NOT_COMPARED}
    wanted = scenario_parameters(table, name)
    same = set(used) == set(wanted) and all(
        (abs(float(used[k]) - float(wanted[k])) < 1e-12) if isinstance(wanted[k], (int, float)) and not isinstance(wanted[k], bool)
        else str(used[k]) == str(wanted[k])
        for k in wanted)
    if not same:
        return "changed"
    return "complete" if record.get("finished") else "partial"


def differences_from_base(table, name):
    if name == "base" or "base" not in table.columns:
        return ""
    out = []
    for p in table.index:
        if p in ("description", "do", "results_dir", "figures_dir"):
            continue
        a, b = plain(table.at[p, "base"]), plain(table.at[p, name])
        if str(a) != str(b):
            out.append(f"{p}={b}")
    return ", ".join(out)


def check_table(table):
    for key in ("results_dir", "figures_dir"):
        folders = [str(v) for v in table.loc[key]]
        repeated = sorted({f for f in folders if folders.count(f) > 1})
        if repeated:
            raise ValueError(f"Two or more scenarios share the same {key}: {repeated}")


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def start_log():
    """Start a new text log: the log of the previous run is overwritten."""
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(RUN_LOG, "w", encoding="utf-8") as f:
        f.write(f"{now()} run_scenarios.py started\n")


def note(message):
    """Print a message and add it as one line to Results/logs/run_scenarios.log."""
    print(message)
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(RUN_LOG, "a", encoding="utf-8") as f:
            f.write(f"{now()} {message.strip()}\n")
    except OSError:
        pass


def clear(folder):
    """Delete the folder of a scenario (results or figures) before a new run."""
    path = os.path.abspath(os.path.join(CODE_DIR, folder))
    allowed = [SIMULATIONS, FIGURES]
    if not any(path.startswith(a + os.sep) for a in allowed):
        raise ValueError(f"{folder} is not inside Results/simulations/ or Results/figures/: not deleted")
    if os.path.isdir(path):
        try:
            delete_folder(path)
            note(f"  deleted {folder}")
        except Exception as e:
            note(f"  ERROR: could not delete {folder}: {e}")
            return False
    return True


def set_do_false(name):
    """Write do = FALSE for the scenario in scenarios.xlsx. If the file is open in Excel it cannot be saved."""
    from openpyxl import load_workbook
    try:
        wb = load_workbook(SCENARIO_FILE)
        ws = wb["scenarios"]
        row = next(r for r in range(1, ws.max_row + 1) if ws.cell(r, 1).value == "do")
        col = next(c for c in range(2, ws.max_column + 1) if ws.cell(1, c).value == name)
        ws.cell(row, col).value = False
        wb.save(SCENARIO_FILE)
        note(f"  do set to FALSE for {name} in scenarios.xlsx")
    except PermissionError:
        note(f"  scenarios.xlsx is open in another program: set do = FALSE for {name} by hand")


def log(name, step, start, end, returncode):
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    new_file = not os.path.exists(LOG_FILE)
    with open(LOG_FILE, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["scenario", "step", "start", "end", "returncode"])
        w.writerow([name, step, start, end, returncode])


def run_step(name, script):
    start = datetime.datetime.now().isoformat(timespec="seconds")
    print(f"  {script} ...")
    env = dict(os.environ, SG_SCENARIO=name)
    result = subprocess.run([sys.executable, script], cwd=CODE_DIR, env=env)
    end = datetime.datetime.now().isoformat(timespec="seconds")
    log(name, script, start, end, result.returncode)
    return result.returncode


def print_list(table):
    rows = []
    for name in table.columns:
        rows.append({
            "scenario": name,
            "do": as_bool(table.at["do", name]),
            "status": status(table, name),
            "results_dir": table.at["results_dir", name],
            "differences from base": differences_from_base(table, name),
        })
    with pd.option_context("display.max_colwidth", 80, "display.width", 200):
        print(pd.DataFrame(rows).to_string(index=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", action="store_true", help="show the scenarios and their status, run nothing")
    parser.add_argument("--only", nargs="+", default=None, help="run only these scenarios")
    parser.add_argument("--no-figures", action="store_true", help="do not run plots.py after each simulation")
    args = parser.parse_args()

    table = read_scenario_table()
    check_table(table)
    if args.list:
        print_list(table)
        return

    start_log()
    handled = set()
    while True:
        table = read_scenario_table()          # re-read at every cycle
        check_table(table)
        todo = [n for n in table.columns
                if as_bool(table.at["do", n]) and n not in handled
                and (args.only is None or n in args.only)]
        if not todo:
            break
        name = todo[0]
        handled.add(name)
        note(f"\nScenario {name}: {table.at['description', name]}")
        if not clear(str(table.at["results_dir", name])):
            # with old results left in place the simulation would skip the saved combinations: do not run
            note(f"  scenario {name} skipped: its old results could not be deleted")
            continue
        clear(str(table.at["figures_dir", name]))        # old figures are overwritten anyway

        if run_step(name, "simulation.py") != 0:
            note("  simulation failed: see the messages above; figures not produced")
            continue
        note(f"  simulation of {name} finished")
        set_do_false(name)
        if args.no_figures:
            continue
        if run_step(name, "plots.py") != 0:
            note(f"  figures failed: see the messages above. The results are kept; to redo only the figures, "
                 f"set SG_SCENARIO={name} and run plots.py")
        else:
            note(f"  figures of {name} done")

    note("\nDone. Run `python summarize_scenarios.py` to build the summary table.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        note("ERROR: run_scenarios.py stopped\n" + traceback.format_exc())
        raise
