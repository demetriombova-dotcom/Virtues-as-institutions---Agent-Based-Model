"""
Everything the paper needs, in the right order, from the simulations to the tables and the figure.

    python run_all.py

  1. scenarios.xlsx: every scenario with do = TRUE (run_scenarios.py, without the figures of plots.py, which the paper does
     not use: to draw them, set SG_SCENARIO=<scenario> and run plots.py)
  2. Table 2, which gives the virtuous character (paper_tables.py)
  3. hybrid economies, with the sufficient characters, and generations (hybrid_study.py)
  4. number of agents (scale_study.py)
  5. all the tables and the figure (paper_tables.py, paper_figures.py)
It stops at the first step that fails. Started again, it repeats only what is missing: run_scenarios.py sets do = FALSE for
the scenarios that are finished, hybrid_study.py and scale_study.py skip the results already saved.
"""
import datetime
import os
import subprocess
import sys

from parameters import read_scenario_table
from run_scenarios import as_bool

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
STEPS = ["run_scenarios.py", "paper_tables.py", "hybrid_study.py", "scale_study.py", "paper_tables.py", "paper_figures.py"]
OPTIONS = {"run_scenarios.py": ["--no-figures"]}

if __name__ == "__main__":
    start = datetime.datetime.now()
    for k, step in enumerate(STEPS, 1):
        print(f"\n===== {k}/{len(STEPS)} {step}, {datetime.datetime.now():%d/%m %H:%M}", flush=True)
        if subprocess.run([sys.executable, step] + OPTIONS.get(step, []), cwd=CODE_DIR).returncode != 0:
            raise SystemExit(f"{step} failed: fix it and start run_all.py again")
        if step == "run_scenarios.py":                  # it sets do = FALSE only for the scenarios that are finished
            left = [n for n, do in read_scenario_table().loc["do"].items() if as_bool(do)]
            if left:
                raise SystemExit(f"not finished: {', '.join(left)}. See Results/logs/run_scenarios.log, then start run_all.py again")
    print(f"\nAll done in {datetime.datetime.now() - start}")
