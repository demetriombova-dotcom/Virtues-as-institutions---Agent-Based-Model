# SurvivalGame

Agent-based model used in the paper *Virtues as Invisible Institutions for Economic Inclusiveness: An Agent-Based
Model*, by Demetrio Miloslavo Bova and Leonardo Becchetti.

Agents produce one good (x or y) and consume the other. Each turn they produce, move on a grid, set prices, buy from
one of the two nearest sellers of the good they consume, and consume. Movement is in two dimensions; to reduce
computation time the nearest sellers are searched along one, the row-by-row order of the cells. An agent whose stock of the consumed good falls
below subsistence exits the market. An agent is *included* when it is alive and, after purchases, holds at least an
adequate living standard (half of the median productivity). Agents differ in productivity and in their *character*: a seller
rule (pricing), a buyer rule (choice between the two candidate sellers) and a consumption rule (how much is enough:
precaution, temperance, equality, merit-modus), which limits both purchases and consumption.
Homogeneous economies (`simulation.py`) give all agents the same character. Hybrid economies (`hybrid_study.py`) mix
characters: each agent is born with a given character with probability P, and with another one otherwise. They can also be followed
over generations, each of which inherits the characters of the agents who survived in the previous one.

Variables, parameters and output files are described in [CODEBOOK.md](CODEBOOK.md).

The repository contains the code, the parameters, and the tables of results: those of the paper in `Results/paper/` and the
summaries from which they are built in `Results/summaries/`. The full simulation output (several gigabytes) and the figures are
not included: they are produced by running the code (see *Reproducing the paper*), and the fixed seeds make the runs
repeatable. Everything that the scripts write goes to `Results/`.

## Requirements

- Python 3.10 or later (tested with Python 3.14)
- Packages listed in `requirements.txt`; `streamlit` is needed only by `interface.py`

```
pip install -r requirements.txt
```

Without `psutil` the simulations still run, but the current load of the processor is not measured (see
*Parallel computing*).

## Files

Needed for the paper:

| File | Content |
|---|---|
| `run_all.py` | Everything the paper needs, in the right order |
| `scenarios.xlsx` | All parameters. One row per parameter, one column per scenario. Sheet `subsets` defines subsets of combinations; sheet `README` explains the table |
| `parameters.py` | Reads the scenario chosen with the environment variable `SG_SCENARIO`. Also holds the settings that do not change across scenarios |
| `paths.py` | The folders of `Results/` |
| `simulation.py` | The model. Runs the 64 homogeneous economies of one scenario in parallel |
| `run_scenarios.py` | Runs the scenarios marked `do = TRUE` |
| `hybrid_study.py` | Hybrid economies: every character with fitness among other characters, by share of the agents who hold it; selection within one economy and over generations |
| `scale_study.py` | The baseline with different numbers of agents |
| `paper_tables.py` | Tables of the paper (2, 3, A.1, A.2 and A.3) and summaries, from the saved results |
| `paper_figures.py` | Figures of the paper (1, 2, 3, 4 and A.1), from the saved results |
| `tools.py` | Aggregation of the result files and the inequality index of Bova (1 − O_rs) |

Optional, to explore the results:

| File | Content |
|---|---|
| `interface.py` | Page in the browser that shows the scenarios and the progress of the simulations, and can start them |
| `plots.py` | Figures of one scenario |
| `summarize_scenarios.py` | One workbook that compares all the scenarios |
| `post-analysis.py` | Price and survival across all the scenarios |

## Results

```
Results/
    paper/           tables of the paper (in the repository) and figures of the paper
    summaries/       summary tables (in the repository)
        characters.csv             the 64 characters when all agents share them
        hybrid_study.xlsx          hybrid economies
        scale_study.xlsx           number of agents
        dispositions.csv, survivors.csv, correlations.csv, reporting_condition.csv
        scale_study_repetitions.csv, scenarios_summary.xlsx      not in the repository
    simulations/     output of the simulations
        <scenario>/
        hybrid_study/<part>/[<candidate>/]<scenario>_n<agents>_P<100 P>/
        scale_study/homog_<agents>/
    figures/         figures of each scenario (plots.py) and of post-analysis.py
    logs/            run_log.csv (one line per step) and the text log of the last run
```

| In the paper | File |
|---|---|
| Table 1 | `scenarios.xlsx` |
| Table 2 | `Results/paper/table2_candidates.csv` |
| Table 3 | `Results/paper/table3_robustness.csv` |
| Table A.1 | `Results/paper/tableA1_configurations.csv` |
| Table A.2 | `Results/paper/tableA2_agents.csv` |
| Table A.3 | `Results/paper/tableA3_scenarios.csv` |
| Figure 1 | `Results/paper/figure1_homogeneous_economies.png` |
| Figure 2 | `Results/paper/figure2_candidates.png` |
| Figure 3 | `Results/paper/figure3_survival.png` |
| Figure 4 | `Results/paper/figure4_selection.png` |
| Figure A.1 | `Results/paper/figureA1_candidates_control.png` |
| Values of Figures 2, 3 and A.1 | `Results/summaries/hybrid_study.xlsx`, sheets `candidates`, `all` and `control` |
| Values of Figure 4 | `Results/summaries/hybrid_study.xlsx`, sheets `selection` and `generations` |
| Correlations between inclusiveness and productivity | `Results/summaries/correlations.csv` |

## Reproducing the paper

```
python run_all.py
```

It runs, in this order:

1. `run_scenarios.py --no-figures`: the 13 scenarios of `scenarios.xlsx`, all with `do = TRUE`. Each one took between 30
   and 50 minutes on a desktop computer with 16 threads, about 9 hours in total.
2. `paper_tables.py`: `characters.csv`, from which `hybrid_study.py` reads the candidates (the characters with fitness).
3. `hybrid_study.py`: the hybrid economies (about four hours).
4. `scale_study.py`: the number of agents (about 10 minutes).
5. `paper_tables.py` and `paper_figures.py`: all the tables and the figures. The tables are written over those of the
   repository, so `git diff` shows whether the numbers are the same.

It stops at the first step that fails. Started again, it runs only what is missing.

Reporting condition (Section 4 of the paper): a value is reported only if at least 30 repetitions are still running
and they include on average at least 30 agents. Figures for the journal are saved at 300 dpi or more and without a title
inside the image (`SHOW_TITLES = False` in `plots.py`).

The codes of the rules are the names used in the paper (`zero-markup`, `parsimonious`, `temperance`, ...); figures show them with an initial capital.

## Running single scenarios

1. Open `scenarios.xlsx`, set `do` to TRUE for the scenarios to run, check their parameters and save.
2. Check what will run:

   ```
   python run_scenarios.py --list
   ```

   For each scenario it shows `do`, the status of its results and the parameters that differ from `base`.
   Status: `none` (no results), `partial` (a run that did not finish), `complete`, `changed` (complete, but the
   parameters in the table differ from those used), `unknown` (results without a record of the parameters).
3. Run:

   ```
   python run_scenarios.py                 # all scenarios with do = TRUE
   python run_scenarios.py --only base     # one scenario (it must have do = TRUE)
   ```

   `do = TRUE` means: run this scenario from scratch. The results and figures folders of the scenario are deleted
   before the run. When the simulation has finished without errors, `do` is set to FALSE in `scenarios.xlsx`, so a
   later run does not delete those results (if the file is open in Excel it cannot be saved: the script says so and
   `do` must be set to FALSE by hand). The table is read again before each scenario, so it can be edited while other
   scenarios run (but not the column of the scenario that is running).
4. Build the summary of all scenarios:

   ```
   python summarize_scenarios.py                   # turns 25 and 50
   python summarize_scenarios.py --turns 25 50 100
   ```

The two scripts can also be run alone for one scenario:

```
set SG_SCENARIO=noise_0.4          (Windows; export SG_SCENARIO=noise_0.4 on Linux or macOS)
python simulation.py
python plots.py
```

Without `SG_SCENARIO` they use the scenario `base`.

## Following the simulations

```
streamlit run interface.py
```

or run `interface.py` as a normal script (for example from an IDE): it starts streamlit by itself. A page opens in the
browser with:

- the scenarios of `scenarios.xlsx`, with `do` and the status of their results;
- a button that starts `run_scenarios.py` for the scenarios with `do = TRUE` (on Windows in its own console window;
  disabled while a run is in progress);
- a button that, after confirmation, stops the run in progress. The scenario that was running keeps partial results
  and `do = TRUE`, so the next start runs it again from the beginning;
- for the scenario chosen (by default the most recent run): the processes used, the time elapsed, an estimate of the
  time left, the progress of each running simulation and the finished simulations;
- a chart of mean survival or inclusion by turn of the finished combinations.

Apart from the two buttons, the page only reads files (every 2 seconds): closing it, or stopping streamlit, does not
stop the simulations. It reads the progress files that every simulation process writes at most once per second to
`Results/simulations/<scenario>/progress/`.

## Scale study

```
python scale_study.py              # simulations not yet saved, then tables
python scale_study.py --analyze    # only tables, from the saved results
```

To delete a saved study and run it again from the beginning, set `RESTART = True` in `scale_study.py`.

The study takes the column `base` of `scenarios.xlsx` and changes only the number of agents (100, 200, 300,
500, 800 agents on 16 combinations: the four seller rules with the four consumption rules and parsimonious buyers), with 100 turns and 40 repetitions (options `--homogeneous`, `--turns`,
`--repetitions`). Its own table of scenarios is written to
`Results/simulations/scale_study/scale_scenarios.xlsx` and passed to `simulation.py` with the environment variable
`SG_SCENARIO_FILE`; the results go to `Results/simulations/scale_study/`, the tables to `Results/summaries/`.

## Hybrid economies

```
python hybrid_study.py                         # simulations not yet saved, then tables
python hybrid_study.py --analyze               # only tables, from the saved results
python hybrid_study.py --only all control      # only some parts
python hybrid_study.py --force                 # run again also what is saved
python hybrid_study.py --test                  # short check: 2 repetitions of 30 turns with 300 agents, separate folders
```

The candidates are the characters with fitness: those that keep the homogeneous economy inclusive (at least 95% of the initial agents
included at turn 500). They are read from `Results/summaries/characters.csv`.
Each agent is born with the candidate character with probability P and otherwise with one of the other characters, all
equally likely.

| Part | Agents born with probability P | The others | P | Scenario and agents |
|---|---|---|---|---|
| `all` | each candidate, one at a time | all the other 63 characters | `SHARES`, then refined | `base`, 3,000 |
| `control` | each candidate, one at a time | the characters without fitness | `SHARES`, then refined | `base`, 3,000 |
| `mixed` | all the candidates together | the characters without fitness | `SHARES` | `base`, 3,000 |
| `scenarios` | all the 64 characters equally likely | | 1/64 | every scenario, 3,000 |
| `agents` | all the 64 characters equally likely | | 1/64 | `base`, 500, 1,000 and 2,000 |
| `generations` | the virtuous character | in the first generation, all the other 63 characters | `FIRST_SHARES` | `base`, 3,000 |

For each candidate of the first two parts other values of P are added by bisection, until the lowest share that keeps the
economy inclusive (at least 95% of the agents at turn 500) is known to one percentage point: see the sheet `candidates` of
`hybrid_study.xlsx`.

The part `generations` repeats the economy `GENERATIONS` times. The first generation is the economy of the part `all`. At the end of
each generation the shares of the characters among the survivors become the starting shares of the next one (each new agent takes the
character of a survivor drawn at random), and everything else starts again: the same number of agents, new productivities, the usual
initial money and stocks. The shares of the characters change only because of selection: there is no imitation, learning or mutation. Each repetition is a lineage of its own, which ends if
fewer than 30 agents survive. It needs the sheet `candidates`, from which it reads the virtuous character.

The assumption that all the other characters are equally likely is a choice, not a calibration: to change it, change
`draw_characters`.

The model is that of `simulation.py`. Repetition j uses the seed `seed_base + j`; the characters are drawn with a
generator of their own (seed `[TYPE_SEED, j]`), so who is born with the candidate character depends only on P and j, and an
agent who is not has the same character at every lower P. An economy already saved with the same settings is skipped.

## Reproducibility

- Repetition `j` of every combination uses the seed `seed_base + j`, in every scenario. Scenarios therefore differ
  only in their parameters (common random numbers).
- The observation errors are drawn in every turn even when the noise is 0, so the sequence of random numbers is the
  same with and without noise.
- `Results/simulations/<scenario>/scenario.json` records the scenario, the parameters used, the start and end time and the MD5 of
  `simulation.py`.

## Parallel computing

Each combination runs in its own process. Before starting, `simulation.py` measures for one second how many cores are
busy and uses the free ones minus `reserved_cores` (2, set in `parameters.py`), with at least one process.

## Notes

- A repetition stops before the last turn when fewer than 3 agents are alive or have positive income. In the turn
  averages, the counts of stopped repetitions (survivors, included, agents with income) keep their last value; the
  other indicators are averaged over the repetitions that still have survivors.
- On Windows, `multiprocessing` starts new processes that read `parameters.py` again: this is why the scenario is
  passed through the environment variable `SG_SCENARIO`.

## Extending the model

The paper is a first step. The criterion by which it identifies virtues (fitness: the goal is reached when everyone holds a
character; perfection: with the fewest holders) can be applied with other rules, parameters, populations and goals, and extensions
are welcome. The most common ones:

| To change | Where |
|---|---|
| Parameters and scenarios | a column of `scenarios.xlsx` |
| A selling rule | `update_prices_vectorized` in `simulation.py` |
| A buying rule | `buyer_decision_arrays` in `simulation.py` |
| A consumption rule | `consumption_targets` in `simulation.py` |
| The distribution of the characters (equally likely in the paper, for lack of evidence) | `draw_characters` in `hybrid_study.py` |
| The goal | `included` in `simulation.py` (who reaches the goal in each turn); the thresholds `FITNESS` in `paper_tables.py` and `INCLUSIVE` in `hybrid_study.py` |

The name of a new rule must also be added to the lists of rules in `parameters.py`, `hybrid_study.py`, `paper_tables.py` and
`scale_study.py`. Questions, errors and extensions can be shared by opening an issue on GitHub.

## License

The code, the parameters and the documentation are under the [MIT License](LICENSE); the tables of results are under
[CC BY 4.0](LICENSE-TABLES.md). To cite the paper and the code, see [CITATION.cff](CITATION.cff).
