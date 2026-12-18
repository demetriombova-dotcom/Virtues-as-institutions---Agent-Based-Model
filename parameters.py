# ---------------------------------------------------------------
# Settings that do not change across scenarios
# ---------------------------------------------------------------
skip_saved_results = True
skip_non_adaptive_consumption = True
# inclusion is also recorded at these shares of the median productivity (columns included_count_x40, ...); the main
# threshold is inclusion_threshold in scenarios.xlsx. With 1.0 the threshold is an equal share of total production.
recorded_inclusion_thresholds = [0.4, 0.5, 0.6, 1.0]
# figures of inclusion and poverty are drawn for each of these thresholds (each must be in recorded_inclusion_thresholds)
plot_inclusion_thresholds = [0.5, 0.6, 1.0]


def inclusion_tag(z):
    """Column suffix for an inclusion threshold, e.g. 0.6 -> 'x60'."""
    return f"x{int(round(z * 100))}"


reserved_cores = 2   # cores left free in addition to those already busy when a simulation starts

# ------------- rules
seller_modalities = ['zero-markup', 'merit-vindication', 'gain-seeker', 'sell-seeker']
buyer_modalities = ['parsimonious', 'merit-praemium',  'lowest-income', 'lowest-consumption']
consumption_modalities = ['precaution', 'temperance', 'equality', 'merit-modus']


# ---------------------------------------------------------------
# Scenario parameters
# Read from scenarios.xlsx, sheet "scenarios": one row per parameter, one column per scenario.
# The scenario is chosen with the environment variable SG_SCENARIO (default: "base").
# ---------------------------------------------------------------
import os
import pandas as pd

# table of the scenarios: scenarios.xlsx, or another table given with SG_SCENARIO_FILE (used by scale_study.py)
SCENARIO_FILE = os.environ.get("SG_SCENARIO_FILE",
                               os.path.join(os.path.dirname(os.path.abspath(__file__)), "scenarios.xlsx"))
SCENARIO_NAME = os.environ.get("SG_SCENARIO", "base")

EXPECTED_PARAMETERS = [
    "description", "do", "results_dir", "figures_dir", "combinations",
    "n_turns", "n_repetitions", "seed_base", "n_players_base", "n_players_hybrid",
    "grid_agents_per_row", "initial_income", "cost_of_living", "inclusion_threshold",
    "k_min", "k_max", "mark_up", "a_adjust",
    "noise_cons", "noise_income", "noise_product",
]


def read_scenario_table(path=SCENARIO_FILE):
    """Read the whole table (rows = parameters, columns = scenarios) and check its rows."""
    table = pd.read_excel(path, sheet_name="scenarios", index_col=0, engine="openpyxl")
    found = list(table.index)
    missing = [p for p in EXPECTED_PARAMETERS if p not in found]
    unknown = [p for p in found if p not in EXPECTED_PARAMETERS]
    duplicated = sorted({p for p in found if found.count(p) > 1})
    if missing or unknown or duplicated:
        raise ValueError(f"{path}: missing parameters {missing}, unknown parameters {unknown}, "
                         f"duplicated parameters {duplicated}")
    return table


def read_scenario(name, path=SCENARIO_FILE):
    """Return the column of one scenario as a pandas Series (index = parameter names)."""
    table = read_scenario_table(path)
    if name not in table.columns:
        raise ValueError(f"Scenario '{name}' not found in {path}. Available: {list(table.columns)}")
    column = table[name]
    empty = [p for p in EXPECTED_PARAMETERS if p != "description" and pd.isna(column[p])]
    if empty:
        raise ValueError(f"Scenario '{name}': empty cells for {empty}")
    return column


def read_combination_subset(name, path=SCENARIO_FILE):
    """Return the set of (seller, buyer, consumption) listed under a subset name in the sheet 'subsets'."""
    subsets = pd.read_excel(path, sheet_name="subsets", engine="openpyxl")
    rows = subsets[subsets["subset"] == name]
    if rows.empty:
        raise ValueError(f"Combination subset '{name}' not found in the sheet 'subsets' of {path}")
    return {(str(r.seller), str(r.buyer), str(r.consumption)) for r in rows.itertuples()}


S = read_scenario(SCENARIO_NAME)

# where results and figures are written
results_dir = str(S["results_dir"])
figures_dir = str(S["figures_dir"])
combinations = str(S["combinations"])
combination_subset = None if combinations == "all" else read_combination_subset(combinations)

# simulations
n_turns = int(S["n_turns"])
n_repetitions = int(S["n_repetitions"])
seed_base = int(S["seed_base"])

# number of players
n_players_base = int(S["n_players_base"])
n_players_hybrid = int(S["n_players_hybrid"])

# grid
# The grid only orders the agents (row by row) for the search of sellers. Its side grows with the number of
# agents: side = number of agents / grid_agents_per_row. With 1.75 agents per row and moves of up to 2 cells per turn,
# a buyer keeps at least one of its two candidate sellers of the previous turn in about two turns out of three,
# whatever the number of agents.
grid_agents_per_row = float(S["grid_agents_per_row"])


def grid_side(n_agents):
    """Side of the square grid for a population of n_agents."""
    return max(5, int(round(n_agents / grid_agents_per_row)))


matrix_width = matrix_height = grid_side(n_players_base)   # replaced in each simulation by the side for its population

# initial parameters of the game
initial_income = float(S["initial_income"])
cost_of_living = float(S["cost_of_living"])
initial_x, initial_y = 2 * cost_of_living + 1, 2 * cost_of_living + 1   # derived, same rule as before
k_min = float(S["k_min"])
k_max = float(S["k_max"])
median_k = (k_min + k_max) / 2    # productivity is uniform: the median is also the mean, the equal share of production
# living standards: cost_of_living is subsistence m0 (below it the player exits); the adequate standard is
# m* = inclusion_threshold * median_k. included = alive and stock of the consumed good (after purchases, before
# consumption) >= m*
inclusion_threshold = float(S["inclusion_threshold"])
adequate_standard = inclusion_threshold * median_k

# mark-up: a fixed number in every scenario (it no longer changes with k_min and k_max)
mark_up = float(S["mark_up"])

# speed at which consumption adjusts to its target, the same for every consumption rule
a_adjust = float(S["a_adjust"])

# observation noise: std of a normal error, as a share of the mean among living agents
noise_cons = float(S["noise_cons"])        # seller consumption (lowest-consumption)
noise_income = float(S["noise_income"])    # seller income (lowest-income)
noise_product = float(S["noise_product"])  # productivity K: of sellers, as seen by merit-praemium buyers; own and mean, as estimated by merit-vindication sellers, equality and merit-modus consumers
