# Codebook

Parameters, rules, variables and output files of SurvivalGame. How to run the code is in [README.md](README.md).

Conventions:

- *Turn t* in the output files is the state at the end of the (t+1)-th turn played: the first recorded turn is 0.
- *Survivors* are the agents alive at the end of the turn.
- *Initial agents* is the population at the start: `n_players_base`, or `n_players_hybrid` in hybrid economies.
- Percentages are percentages of the initial agents unless stated otherwise.
- m₀ is subsistence (`cost_of_living`); m* = λ × median productivity is the adequate living standard (λ = `inclusion_threshold`).
  Productivity is uniform, so the median is (`k_min` + `k_max`) / 2: in the baseline m* = 0.5 × 30 = 15.

## 1. Parameters (`scenarios.xlsx`, sheet `scenarios`)

Every scenario lists every parameter. Cells that differ from the column `base` are highlighted.

| Parameter | Meaning | Unit | Base | Paper |
|---|---|---|---|---|
| `description` | Short description of the scenario | text | Baseline | |
| `do` | TRUE: `run_scenarios.py` deletes the old results of this scenario and runs it; set to FALSE automatically when the simulation has finished | TRUE/FALSE | TRUE | |
| `results_dir` | Folder of the results | path | Results/simulations/base | |
| `figures_dir` | Folder of the figures | path | Results/figures/base | |
| `combinations` | `all`, or the name of a subset in the sheet `subsets` | text | all | |
| `n_turns` | Turns per repetition | turns | 500 | |
| `n_repetitions` | Repetitions of each combination | number | 40 | |
| `seed_base` | Repetition j uses the seed `seed_base + j` | number | 1000 | |
| `n_players_base` | Agents in a homogeneous economy | agents | 500 | |
| `n_players_hybrid` | Agents in hybrid economies (`hybrid_study.py`) | agents | 3000 | |
| `grid_agents_per_row` | Agents per row of the grid; side of the grid = agents / this value. Agents move on the grid in two dimensions; buyers search sellers along one, the row-by-row order of the cells | agents | 1.75 | |
| `initial_income` | Money of each agent at the start | money | 100 | |
| `cost_of_living` | Subsistence consumption per turn; below it the agent exits | units of good | 7.5 | m₀ |
| `inclusion_threshold` | Adequate living standard as a share of the median productivity; also the target of temperate consumers | share | 0.5 | λ |
| `k_min`, `k_max` | Productivity drawn uniformly in [k_min, k_max] | units per turn | 10, 50 | K |
| `mark_up` | Mark-up parameter of the pricing rules (sell-seeker, gain-seeker, merit-vindication) | share | 0.05 | μ* |
| `a_adjust` | Speed at which consumption adjusts to its target, the same for every consumption rule | share of the distance | 0.25 | a |
| `noise_cons` | Observation error on the seller's consumption (lowest-consumption buyers) | share of the mean | 0.2 | σ |
| `noise_income` | Observation error on the seller's income (lowest-income buyers) | share of the mean | 0.2 | σ |
| `noise_product` | Observation error on productivity: of the seller (merit-praemium buyers); own (merit-vindication sellers, merit-modus consumers); mean (equality consumers) | share of the mean | 0.2 | σ |

Derived values: initial stock of the consumed good = 2 m₀ + 1; initial price = `initial_income` / ((k_min + k_max) / 2) / 2.
An observation error is noise × (mean of the variable among living agents) × N(0, 1), drawn once per agent and turn. The
error with which an agent estimates its own or the mean productivity is the same in its pricing and in its consumption rule.

Scenarios: `base`; `k_min_5`, `k_min_20`, `k_max_25`, `k_max_100` (productivity); `mark_up_half`, `mark_up_double`;
`a_0.125`, `a_0.5` (speed of adjustment); `subsistence_10` (m₀ = 10); `adequate_60` (λ = 0.6); `noise_0.1`, `noise_0.4`.

## 2. Settings that do not change across scenarios (`parameters.py`)

| Setting | Value | Meaning |
|---|---|---|
| `skip_saved_results` | True | Combinations already saved in the results folder are not run again |
| `skip_non_adaptive_consumption` | True | Only adaptive consumption is simulated |
| `recorded_inclusion_thresholds` | 0.4, 0.5, 0.6, 1 | Inclusion is also recorded at these shares of the median productivity (behavior does not change) |
| `plot_inclusion_thresholds` | 0.5, 0.6, 1 | Figures of inclusion are drawn for each of these λ (each must be recorded) |
| `reserved_cores` | 2 | Cores left free in addition to those already busy |
| `seller_modalities`, `buyer_modalities`, `consumption_modalities` | see section 3 | Rules simulated |

## 3. Rules

| Code (as in the paper; figures show it with an initial capital) | Name in figures | Dimension |
|---|---|---|
| `zero-markup` | Zero-markup | Seller |
| `sell-seeker` | Sell-seeker | Seller |
| `gain-seeker` | Gain-seeker | Seller |
| `merit-vindication` | Merit-vindication | Seller |
| `parsimonious` | Parsimonious | Buyer |
| `lowest-income` | Lowest-income | Buyer |
| `lowest-consumption` | Lowest-consumption | Buyer |
| `merit-praemium` | Merit-praemium | Buyer |
| `precaution` | Precaution | Consumption |
| `temperance` | Temperance | Consumption |
| `equality` | Equality | Consumption |
| `merit-modus` | Merit-modus | Consumption |

Seller rules. c: price paid in the last purchase; m: usual consumption; Q: stock to sell; q: quantity sold and b: quantity
obtained in exchange in the previous turn; ε: estimation error.

| Rule | New price |
|---|---|
| `zero-markup` | c × m / Q |
| `sell-seeker` | p × (1 + μ*) if it sold at least what it produces, otherwise p × (1 − μ*) |
| `gain-seeker` | p × max(q / min(K, q + 1) + μ*, 1 − μ*), with q at least 1 |
| `merit-vindication` | p × (1 + μ*) if b < K + ε, otherwise p × (1 − μ*); no change in the first turn |

There is no minimum price. If the new price is not a positive number the price does not change, and a warning is printed once
per repetition: it happens only when prices have fallen below the smallest number the computer can represent.

Buyer rules: of the two candidate sellers, the one with the lowest price (`parsimonious`), the lowest observed income
(`lowest-income`), the lowest observed usual consumption (`lowest-consumption`), or the highest observed productivity
(`merit-praemium`).

Consumption rules. Each rule has a target T. Usual consumption is m = max(m₀, mₑ + a (T − mₑ)), where mₑ is what the agent actually
consumed in the previous turn. Nobody buys more than its target (a precautionary agent has no limit).

| Rule | Target T (at least m₀) |
|---|---|
| `precaution` | quantity obtained in exchange in the turn |
| `temperance` | adequate living standard m* |
| `equality` | mean productivity of the living agents + ε |
| `merit-modus` | own productivity K + ε |

Homogeneous economies: every seller rule × every buyer rule × every consumption rule (4 × 4 × 4 = 64 combinations).
Hybrid economies mix these rules: see section 9.

## 4. Agent state (inside `simulation.py`)

One row per agent, updated every turn.

| Column | Meaning |
|---|---|
| `player_id` | Identifier |
| `seller_modality`, `buyer_modality`, `consumption_modality` | Character of the agent |
| `K` | Productivity: units produced per turn (fixed) |
| `good_produced`, `good_consumed` | `good_x` or `good_y` |
| `good_x`, `good_y` | Stocks of the two goods |
| `current_income` | Money held |
| `price` | Price asked for the produced good |
| `cost` | Price paid in the last purchase of the consumed good |
| `sold`, `unsold` | Quantity sold in the turn and production not sold |
| `bought` | Quantity obtained in exchange in the turn |
| `usual_consumption` | Usual consumption m (section 3) |
| `effective_consumption` | mₑ: quantity actually consumed in the last turn: the usual consumption if the stock exceeds it, otherwise subsistence |
| `x_position`, `y_position` | Cell on the grid |
| `is_alive` | False after the agent exits |
| `included` | 1 if alive and, after purchases, the stock of the consumed good is at least m*; 0 otherwise (always 0 after exit) |
| `included_x40`, `included_x50`, `included_x60`, `included_x100` | Same as `included` with λ = 0.4, 0.5, 0.6, 1 |

## 5. Indicators by turn

File `Results/simulations/<scenario>/adaptive_consumption/simulation_results_seller_<S>_buyer_<B>_cons_<C>.csv`: one row per
repetition (`simulation id`) and turn.

| Column | Meaning |
|---|---|
| `simulation id`, `turn` | Repetition (1, 2, ...) and turn |
| `seller_modality`, `buyer_modality`, `consumption_modality` | Combination |
| `survivors_count`, `survivors_pct` | Survivors; as % of initial agents |
| `included_count`, `included_pct` | Included agents (λ = `inclusion_threshold`); as % of initial agents. Included agents always survive the turn |
| `included_count_x40` … `included_pct_x100` | Included agents with λ = 0.4, 0.5, 0.6, 1 |
| `with income` | Living agents with positive income |
| `average_price_survivors` | Mean price asked by survivors |
| `average_k_survivors` | Mean productivity of survivors |
| `average_income_survivors` | Mean money held by survivors |
| `inequality_hhi_01` | Normalised Herfindahl index of income among survivors with positive income (0 = equal, 1 = one agent holds all) |
| `inequality_hhi_01_all` | Same index on all initial agents, exited agents at zero income |
| `inequality_ors` | Index of Bova (2020, 2021), b = 2: 1 − O_rs, with O_rs = (Q − 1)/(n − 1) and Q = (Σ income)² / Σ income² the equivalent number of equals; on survivors with positive income (n = `with income`). 0 = all equal, 1 = one agent holds all. Recorded by simulations run from 2026-12-08; for earlier results it is recovered exactly from `inequality_hhi_01` and `with income` (see `inequality_ors_by_turn.csv`) |
| `inequality_ors_all` | Same index on all initial agents, exited agents at zero income (n = initial agents). Q is the same as for `inequality_ors`, so O_rs on all agents ≈ survival share × O_rs on survivors. Recovered from `inequality_hhi_01_all` for earlier results |
| `average_price_good_x`, `average_k_good_x` | Mean price and productivity of survivors producing x |
| `average_price_good_y`, `average_k_good_y` | Same for y |
| `average_usual_consumption` | Mean habitual consumption of survivors |
| `average_effective_consumption` | Mean quantity consumed by survivors in the turn |
| `beyond-merit consumers` | Beyond-merit consumers (BMC): % of survivors with usual consumption above their productivity (m > K). Not used in the paper |

## 6. Aggregated results of one scenario

All in `Results/simulations/<scenario>/`. Files are `;`-separated.

| File | Content |
|---|---|
| `progress/_run.json` | The run, for `interface.py`: scenario, status (running, finished), start and end time, cores, busy cores at start, reserved cores, processes, list of combinations |
| `progress/<seller>__<buyer>__<consumption>.json` | Progress of one combination, written at most once per second: status (running, done), process id, start, last update and end time, current repetition and turn, survival and inclusion (%) of the current repetition |
| `scenario.json` | Scenario, parameters used, start and end time, MD5 of `simulation.py`, number of combinations |
| `adaptive_consumption/simulation_results_turn_stats_seller_<S>_buyer_<B>_cons_<C>.csv` | One row per turn: `<indicator>_mean`, `_std`, `_count` over repetitions. Counts (survivors, included, with income) of stopped repetitions keep their last value; the other indicators average the repetitions that still have survivors |
| `adaptive_consumption/simulation_results_last_turn_stats_seller_<S>_buyer_<B>_cons_<C>.csv` | One row per indicator (`metric`, `mean`, `std`, `count`) at the last recorded turn of each repetition, including `<indicator>_OLSB1`: slope of the indicator on the turn within each repetition, and `<indicator>_residuals`: standard deviation of the residuals of that regression |
| `adaptive_consumption/all_simulation_results.csv` | The previous files in one table: one row per combination, `<indicator>_mean` and `_std`, `n_simulations_last_turn` |
| `all_simulation_turn_stats.xlsx` | The turn statistics, one sheet per combination |
| `all_simulation_turn25_stats.csv` (also 50, 100) | Turn statistics at turn 25, one row per combination, plus `delta_<column>` = value at turn 25 − value at turn 0. Written only if the scenario reaches that turn |
| `all_sheets_by_survivor_thresholds.csv` | For thresholds 0, 25, 50, 75, 100% of initial agents: the first turn at which mean survival is at or below the threshold. Columns: `survivors_threshold` (threshold), `turn_at_threshold`, `survivors_at_threshold` (mean survival in % at that turn), the turn statistics at that turn and `delta_` columns from turn 0. If the threshold is never reached, the row is the last turn and `survivors_at_threshold` is above the threshold |
| `all_sheets_by_inclusion_thresholds.csv` | Same for mean inclusion (`included_pct_mean`). The column names are kept: `survivors_threshold` is the inclusion threshold and `survivors_at_threshold` the mean inclusion. Not used by the figures, which compute the same table for each λ of `plot_inclusion_thresholds` from the turn statistics |
| `inequality_ors_by_turn.csv` | Written by `plots.py` (function `build_inequality_ors_by_turn` of `tools.py`) from the files with one row per repetition, which are only read. One row per combination and turn: `inequality_ors_mean`, `_std`, `_count` and `inequality_ors_all_mean`, `_std`, `_count`. For stopped repetitions the version on all agents keeps its last value; the version on survivors averages the repetitions still running. Rebuilt when the results are newer |
| `inequality_ors_last_turn.csv` | Same indices at the last recorded turn of each repetition, one row per combination (as `all_simulation_results.csv`) |

## 7. Files for all scenarios

| File | Content |
|---|---|
| `Results/logs/run_log.csv` | One line per step: `scenario`, `step` (simulation.py or plots.py), `start`, `end`, `returncode` (0 = no error) |
| `Results/summaries/scenarios_summary.xlsx` | Written by `summarize_scenarios.py`; sheets below |

Indicators of the summary, computed for each repetition and then averaged (stopped repetitions keep their last
values):

- `survival` (%): survivors at turn t / initial agents.
- `excluded` (%): 100 − included agents at turn t / initial agents. Exited agents count as excluded.
- `exclusion ratio` (%): turns lived while not included / turns lived, summed over all agents up to turn t.
- `excluded 60%`, `excluded 100%` (%): as `excluded`, with the adequate standard at 60% and 100% of the median productivity.
- `inequality survivors`, `inequality all` (0–1): index of Bova (`inequality_ors`, `inequality_ors_all`). The version
  on survivors is missing for repetitions that stopped before turn t.

Sheets:

- `summary`: one row per scenario. Parameters that differ from `base`; for each indicator and turn, the mean by seller
  rule with the half-width of the 95% confidence interval (`ci95`); `ranking holds` (TRUE if zero-markup and
  sell-seeker are both better than merit-vindication, and merit-vindication better than gain-seeker); `gap
  no mark-up minus mark-up` (mean of zero-markup and sell-seeker minus mean of merit-vindication and gain-seeker, in
  percentage points; for inequality in index points).
- `combinations`: one row per scenario, seller, buyer, consumption and turn, with the indicators and their `ci95`.
- `inclusion_thresholds`: excluded and exclusion ratio by scenario, seller rule, turn and λ = 0.4, 0.5, 0.6, 1.
- `missing`: scenarios without results.

## 8. Figures (`Results/figures/<scenario>/`)

One folder per type of figure. In file names, `final` is the last recorded turn and `turn25` turn 25; the consumption
rule is the code of section 3.

| Folder | Content |
|---|---|
| `time_series/<seller>/` | Nine panels by turn for one combination: survival, price, income, productivity, effective consumption, inequality (index of Bova: survivors, solid; all agents with exited at zero, dashed), beyond-merit consumers, inclusion and survivors below λ × median productivity (one line per λ of `plot_inclusion_thresholds`) |
| `survival_thresholds_<shade>_<shape>/`, `inclusion_thresholds_<shade>_<shape>/lambda_<λ>/` | Turn at which survival (inclusion with threshold λ) falls to 50% and 25% of initial agents, one row per buyer and seller rule; shade and shape show effective consumption, productivity or beyond-merit consumers. `all_consumption.png` and one file per consumption rule, with common scales |
| `matrix_survival/`, `matrix_inclusion/lambda_<λ>/` | Survival and inclusion (threshold λ) by seller and buyer rule, at the final turn and at turns 25, 50, 100 |
| `matrix_inequality_survivors/`, `matrix_inequality_all/` | Index of Bova (1 − O_rs) on survivors and on all agents (exited at zero income), by seller and buyer rule, at the final turn and at turns 25, 50, 100; - = no repetition reached the turn |
| `matrix_survival_turn_to_75/`, `_to_50/`, `matrix_inclusion_turn_to_75/lambda_<λ>/`, `_to_50/lambda_<λ>/` | Turn at which survival (inclusion) falls to 75% or 50%; n.r. = not reached |
| `matrix_productivity/`, `matrix_income/`, `matrix_consumption/` | Mean productivity, income and effective consumption of survivors |
| `survival_vs_productivity/`, `inclusion_vs_productivity/lambda_<λ>/` | Survival (inclusion) as fill and productivity of survivors as border |
| `delta_survival_vs_*` | Change in survivors since turn 0 with beyond-merit consumers or productivity |
| `ols_survival_vs_*` | Trend in survivors with the trend in productivity, income or effective consumption (`log`: logarithmic colour scale) |

## 9. Hybrid economies (`hybrid_study.py`)

The candidates are the characters with fitness (at least 95% of the initial agents included at turn 500 when all agents share them), read
from `Results/summaries/characters.csv`; the parts are described in the README. Settings at the
top of the script: `SHARES` (values of P, the probability of being born with the candidate character), `INCLUSIVE` (95%), `AGENTS`, `TURNS` (499 is turn 500 in the paper), `TYPE_SEED`
(seed of the draws of the characters), `MIN_REPETITIONS`, `MIN_AGENTS` (reporting condition), `SELECTION_TURNS` (turns of the sheet `selection`), `GENERATIONS` and
`FIRST_SHARES` (part `generations`). All the other parameters
are those of `scenarios.xlsx`.

`Results/simulations/hybrid_study/<part>/[<candidate>/]<scenario>_n<agents>_P<100 P>/study.json` records the settings and the end time; `runs.csv`
has one row per repetition and turn:

| Column | Meaning |
|---|---|
| `repetition`, `turn`, `agents` | Repetition (from 0), turn, initial agents |
| `virtuous at birth`, `virtuous alive` | Agents born with the candidate character (part `mixed`: one of the candidates); those alive at the end of the turn |
| `with fitness at birth`, `with fitness alive` | The same for all the characters with fitness, also when drawn among the others |
| `alive` | Agents alive at the end of the turn |
| `included`, `included_x40` … `included_x100` | Included agents with the main λ and with λ = 0.4, 0.5, 0.6, 1 |
| `mean productivity` | Mean productivity of the agents alive |
| `alive <rule>` | Agents alive that hold the rule |
| `virtuous alive <rule>` | The same among the candidates (part `mixed` only) |

In the part `generations`, `runs.csv` has one row per repetition and generation, with the state of the economy at its last turn:
`generation` (from 1), `last turn`, the columns above from `agents` to `included`, and `alive <seller> / <buyer> / <consumption>`, the agents
alive with each of the 64 characters: their shares are the starting shares of the next generation.

`Results/summaries/hybrid_study.xlsx`. The sheet `candidates` has one row per candidate and
type of the other agents (`others`: `all` or `control`, the characters without fitness), from the lowest to the highest `lowest inclusive share (%)`: the lowest share P from
which the economy is inclusive at turn 500 (empty: none); `average inclusiveness`: average over the values of `SHARES`; then inclusiveness at
each of them. The sheets `all`, `control`, `mixed`, `scenarios` and `agents` (parts of the same name) have one row per economy and turn:

| Column | Meaning |
|---|---|
| `scenario`, `agents`, `P (virtuous at birth)`, `turn` | Economy and turn |
| `repetitions running` | Repetitions that have not stopped by that turn |
| `reported` | TRUE if the reporting condition of the paper holds |
| `inclusiveness`, `survival` and their `ci95` | % of initial agents, mean over the repetitions, and half-width of the 95% confidence interval |
| `inclusiveness x40`, `x60`, `x100` | Inclusiveness with λ = 0.4, 0.6, 1 |
| `virtuous alive (%)`, `others alive (%)` | Agents alive, % of those born with (without) the candidate character |
| `virtuous alive, average of the turns (%)`, `others alive, average of the turns (%)` | The same, average of the 500 turns (the same value in every row of an economy) |
| `mean productivity of survivors` | Mean over the repetitions running |

A repetition that stopped keeps its last values. The sheet `traits` has one row per rule: share (%) of the agents alive
that hold it, at birth and at each turn, when all the characters are equally likely (P = 1/64).

Sheet `selection` (parts `all` and `control`): does the share of the agents who hold the candidate character grow as the others exit? One
row per economy and turn.

| Column | Meaning |
|---|---|
| `others`, `seller`, `buyer`, `consumption`, `scenario`, `agents`, `P (virtuous at birth)`, `turn`, `reported` | As above |
| `virtuous among the living (%)`, `ci95` | Agents who hold the candidate character, % of the agents alive: mean over the repetitions and half-width of its 95% confidence interval |
| `all the repetitions together (%)` | The same, on the agents alive in all the repetitions |
| `alive (%)`, `inclusiveness` | % of initial agents |

Sheet `generations`: one row per share in the first generation and generation.

| Column | Meaning |
|---|---|
| `P, first generation`, `generation` | Probability of the virtuous character in the first generation; generation, from 1 |
| `lineages` | Repetitions that reach the generation (a lineage ends if fewer than 30 agents survive) |
| `virtuous at birth (%)` | Agents born with the virtuous character, mean over all the repetitions: a lineage that has ended counts as 0 |
| `virtuous at birth, lineages not ended (%)`, its `ci95`, `lowest` and `highest` | The same over the lineages that have not ended: mean, half-width of the 95% confidence interval and range |
| `virtuous among the survivors, lineages not ended (%)`, `with fitness at birth (%)` | Virtuous among the agents alive at turn 500; agents born with any character with fitness |
| `alive (%)`, `inclusiveness`, `inclusiveness ci95` | % of the agents born in the generation, over all the repetitions: a lineage that has ended counts as 0 |
| `inclusive lineages`, `lineages without virtuous` | Repetitions in which at least 95% of the agents are included at turn 500; lineages not ended in which the virtuous have disappeared (less than 0.5% at birth) |
| `other character 1`, `other character 2` and their `(%)` | The two most common characters, after the virtuous one, among the survivors, and their share of the survivors |

## 10. Tables of the paper (`paper_tables.py`)

`Results/summaries/characters.csv`: the 64 characters of the baseline by inclusiveness at turn 500 when all agents share them.

| Column | Meaning |
|---|---|
| `rank`, `seller`, `buyer`, `consumption` | Position and character |
| `inclusiveness`, `ci95 half-width` | Inclusiveness at turn 500 and half-width of its 95% confidence interval |
| `fitness` | TRUE if inclusiveness is at least 95%: the candidates of the hybrid economies |

`Results/paper/table2_candidates.csv`: the characters with fitness, from the one that requires the lowest share of agents who hold it; the
first is the virtuous character. Columns as in the sheet `candidates` (section 9), against all the other characters; `lowest inclusive
share, control (%)` and `rank, control`: against the characters without fitness; `share that favors its holders (%)`: share from which the agents born with the
character survive more than the others, on average over the 500 turns (linear interpolation; empty: never).

`Results/summaries/dispositions.csv`: one row per disposition (rule), baseline.

| Column | Meaning |
|---|---|
| `role`, `trait` | Role (seller, buyer, consumption) and rule |
| `characters with fitness` | Characters with fitness (at least 95% of the initial agents included at turn 500) that include the rule, out of 16 |
| `vice` | TRUE if the disposition is in no character with fitness (`n.a.` if no character has fitness). The virtues are the dispositions of the virtuous character |
| `turn 25` … `turn 500`, `mean` | Inclusiveness, average of the 16 characters that include the trait, at each turn and over the 500 turns |
| `largest ci95 half-width` | Largest half-width of the 95% confidence interval over the four turns |

`Results/paper/table3_robustness.csv`: one row per scenario, and the baseline with inclusion measured at λ = 0.4, 0.6 and 1 (`Threshold ...`): number of characters
with fitness; inclusiveness at turn 500 of the virtuous character and of the best character without fitness in the
baseline; the characters that `lost fitness` and `gained fitness` with
respect to the baseline; the dispositions that are `no longer vices` and the `new vices`; inclusiveness of the hybrid economy in which all the characters are equally likely.

`Results/summaries/survivors.csv` is the sheet `traits` of section 9; `tableA1_configurations.csv` has one row per
character and one per hybrid economy of the baseline (`Hybrid, P = ...`); `n.r.` is not reported;
`tableA2_agents.csv` inclusiveness by seller rule and of the hybrid economy at turns 25 and 50 by number of agents, with the
half-width of the 95% confidence interval, and of the virtuous character at turn 100; `tableA3_scenarios.csv` inclusiveness
by seller rule, rank correlation with the baseline and lowest value of the characters with fitness in the baseline, by scenario; `correlations.csv` the correlations quoted in the text; `reporting_condition.csv` the
reporting condition for every scenario, character and turn.
