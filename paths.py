"""Where every script writes. Everything that is generated is in Results/:

  paper/         tables and figures of the paper
  summaries/     summary tables from which those of the paper are built
  simulations/   output of the simulations: one folder per scenario, hybrid_study/ and scale_study/
  figures/       figures of each scenario (plots.py) and of post-analysis.py; not used in the paper
  logs/          logs of the runs

The folders of the scenarios are set in scenarios.xlsx (results_dir, figures_dir), relative to the folder of the code.
"""
import os

CODE_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(CODE_DIR, "Results")
PAPER = os.path.join(RESULTS, "paper")
SUMMARIES = os.path.join(RESULTS, "summaries")
SIMULATIONS = os.path.join(RESULTS, "simulations")
FIGURES = os.path.join(RESULTS, "figures")
LOGS = os.path.join(RESULTS, "logs")

CHARACTERS = os.path.join(SUMMARIES, "characters.csv")          # the 64 characters and their fitness: written by paper_tables.py, read by hybrid_study.py
HYBRID_TABLES = os.path.join(SUMMARIES, "hybrid_study.xlsx")    # written by hybrid_study.py, read by paper_tables.py and paper_figures.py
SCALE_TABLES = os.path.join(SUMMARIES, "scale_study.xlsx")
HYBRID_RUNS = os.path.join(SIMULATIONS, "hybrid_study")
SCALE_RUNS = os.path.join(SIMULATIONS, "scale_study")
