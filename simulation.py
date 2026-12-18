import math
import pandas as pd
import numpy as np
import multiprocessing
import os
from tqdm import tqdm
import json
import time


# ---- parameters
from parameters import *
from tools import *


# ------------------ FUNCTIONS -----------------------------------------------------------
def make_directories(is_adaptive_consumption):
    """Folder of the files with one combination each; created if missing."""
    output_dir = os.path.join(results_dir, 'adaptive_consumption') if is_adaptive_consumption else results_dir
    os.makedirs(output_dir, exist_ok=True)
    return output_dir


def hhi_inequality_01_df(df, col="current_income"):
    # keep only positive values (more stable: avoids odd divisions)
    try:
        s = df[col]
        s = s[s > 0]

        n = int(s.shape[0])
        if n <= 1:
            return 0.0

        tot = float(s.sum())
        if tot <= 0:
            return 0.0

        h = float((s * s).sum()) / (tot * tot)  # HHI = sum(share^2)
        return (h - 1.0 / n) / (1.0 - 1.0 / n)
    except:
        return math.nan


def hhi_inequality_01_all(values):
    """Normalised HHI of incomes on all the given players, zeros included (negative incomes set to 0)."""
    v = np.clip(np.asarray(values, dtype=float), 0.0, None)
    n = len(v)
    tot = float(v.sum())
    if n <= 1 or tot <= 0:
        return 0.0
    h = float(((v / tot) ** 2).sum())
    return (h - 1.0 / n) / (1.0 - 1.0 / n)


def generate_new_players_local(seller_modality=None, buyer_modality=None, consumption_modality=None,
                               n_players=n_players_base, characters=None):
  """Initial state of the agents. Homogeneous economy: the three rules are the same for every agent. Hybrid economy
  (hybrid_study.py): characters[i] is the triple (seller, buyer, consumption) of agent i."""
  PRICE_WARNING["printed"] = False
  players_data = []

  for i in range(n_players):
      player_id = i + 1
      k_value = np.random.uniform(k_min, k_max)
      price_value = initial_income / ((k_min + k_max) / 2) / 2 # guarantees three turns at the average price without mark-up
      cost_value = price_value
      x_position = np.random.randint(0, matrix_width)    # cells 0 .. matrix_width - 1, as in the moves
      y_position = np.random.randint(0, matrix_height)
      good_produced = 'good_x' if i%2==0 else 'good_y'
      good_produced_x = good_produced == 'good_x'
      good_consumed = 'good_y' if good_produced == 'good_x' else 'good_x'
      stock_x = initial_x if good_consumed == 'good_x' else 0.0
      stock_y = initial_y if good_consumed == 'good_y' else 0.0


      if characters is not None:
        current_seller_modality, current_buyer_modality, current_consumption_modality = characters[i]
      else:
        if seller_modality is None or buyer_modality is None or consumption_modality is None:
            raise ValueError("the three rules, or characters, must be provided")
        current_seller_modality = seller_modality
        current_buyer_modality = buyer_modality
        current_consumption_modality = consumption_modality


      player_info = {
        'player_id': player_id,
        'seller_modality': current_seller_modality,
        'buyer_modality': current_buyer_modality,
        'consumption_modality': current_consumption_modality,
        'initial_income': initial_income,
        'current_income': initial_income,
        'K': k_value,
        'price': price_value,
        'cost': cost_value,
        'x_position': x_position,
        'y_position': y_position,
        'good_x': stock_x,
        'good_y': stock_y,
        'good_produced': good_produced,
        'good_produced_x': good_produced_x,
          'unsold': 0.0,
          'sold':k_value,
          'bought': np.nan,      # quantity obtained in exchange in the last turn
        'good_consumed': good_consumed,
        'usual_consumption': cost_of_living,
        'is_alive': True,
        'effective_consumption': cost_of_living,   # quantity actually consumed in the last turn; at birth, subsistence
        # 1 if the player can afford the adequate living standard (see parameters.py), 0 otherwise or if dead
        'included': int((stock_x if good_consumed == 'good_x' else stock_y) >= adequate_standard)
      }
      for z in recorded_inclusion_thresholds:
          player_info[f'included_{inclusion_tag(z)}'] = int((stock_x if good_consumed == 'good_x' else stock_y) >= z * median_k)
      players_data.append(player_info)

  players_df_local = pd.DataFrame(players_data)
  return players_df_local

PRICE_WARNING = {"printed": False}     # reset at the start of each repetition


def update_prices_vectorized(players_df, merit_error):
    """New price of every living agent, by seller rule (Section 3.3 of the paper). mu = mark_up.

    zero-markup        c * m / Q : the cost of its usual consumption m, spread over all the stock Q that it has to sell
    sell-seeker        p * (1 - mu) if it sold less than it produced, otherwise p * (1 + mu)
    gain-seeker        p * max(q / min(K, q + 1) + mu, 1 - mu), with the quantity sold q at least 1
    merit-vindication  p * (1 + mu) if it obtained in exchange less than it deserves, otherwise p * (1 - mu). It deserves
                       what it contributes: the share K_i / sum(K) of the total production sum(K), that is K_i, which it
                       estimates with an error (merit_error, one value per agent). No change in the first turn.
    Quantities sold and bought are those of the previous turn. The only limit: if the new price is not positive the price does
    not change, and a warning is printed."""
    price = players_df["price"].to_numpy(float)
    alive = players_df["is_alive"].to_numpy(bool)
    if not np.any(alive):
        return players_df
    new_price = price.copy()
    rule = players_df["seller_modality"].to_numpy(object)
    K = players_df["K"].to_numpy(float)
    sold = players_df["sold"].to_numpy(float)

    m = alive & (rule == "zero-markup")
    if np.any(m):
        stock = np.where(players_df["good_produced_x"].to_numpy(bool), players_df["good_x"].to_numpy(float),
                         players_df["good_y"].to_numpy(float))          # after the production of this turn: at least K
        living_cost = players_df["cost"].to_numpy(float) * players_df["usual_consumption"].to_numpy(float)
        new_price[m] = living_cost[m] / np.maximum(stock, K)[m]

    m = alive & (rule == "sell-seeker")
    sold_all = sold >= K * (1.0 - 1e-9)                                 # tolerance: sold is a sum of rounded quantities
    new_price[m] = (price * np.where(sold_all, 1.0 + mark_up, 1.0 - mark_up))[m]

    m = alive & (rule == "gain-seeker")
    q = np.maximum(sold, 1.0)
    new_price[m] = (price * np.maximum(q / np.minimum(q + 1.0, K) + mark_up, 1.0 - mark_up))[m]

    m = alive & (rule == "merit-vindication")
    bought = players_df["bought"].to_numpy(float)                       # nan before the first exchange
    m &= ~np.isnan(bought)
    new_price[m] = (price * np.where(bought < K + merit_error, 1.0 + mark_up, 1.0 - mark_up))[m]

    not_positive = alive & ~(new_price > 0.0)                           # also catches nan
    if np.any(not_positive):
        if not PRICE_WARNING["printed"]:                                # once for each repetition
            rules = ", ".join(f"{r}: {n}" for r, n in zip(*np.unique(rule[not_positive].astype(str), return_counts=True)))
            print(f"WARNING price not positive, left unchanged ({rules}); further cases of this repetition not shown", flush=True)
            PRICE_WARNING["printed"] = True
        new_price[not_positive] = price[not_positive]

    players_df.loc[:, "price"] = new_price
    return players_df


def consumption_targets(players_df, estimate_error):
    """Target of every agent, by consumption rule (Section 3.5 of the paper). It guides both purchases and consumption.

    precaution   no target of its own before the exchange (inf): it spends what it has, and then moves its consumption
                 towards what it obtained
    temperance   adequate standard m* (what is enough: need)
    equality     mean productivity of the living agents, the equal share of total production
    merit-modus  own productivity K (what it contributes: merit)
    Own and mean productivity are estimated with the error estimate_error (one value per agent), the same error with which
    a merit-vindication seller estimates its own contribution in the same turn. No target is below subsistence."""
    rule = players_df["consumption_modality"].to_numpy(object)
    K = players_df["K"].to_numpy(float)
    alive = players_df["is_alive"].to_numpy(bool)
    target = np.full(len(players_df), np.inf)
    target[rule == "temperance"] = adequate_standard
    target[rule == "equality"] = (K[alive].mean() + estimate_error)[rule == "equality"]
    target[rule == "merit-modus"] = (K + estimate_error)[rule == "merit-modus"]
    return np.maximum(cost_of_living, target)


def update_consumption(players_df, target):
    """Usual consumption of every agent: m = e + a (target - e), never below subsistence, where e is what the agent actually
    consumed in the previous turn and a = a_adjust is the same for all. The target of a precautionary agent is what it bought."""
    target = np.where(np.isinf(target), players_df["bought"].to_numpy(float), target)
    eaten = players_df["effective_consumption"].to_numpy(float)
    return np.maximum(cost_of_living, eaten + a_adjust * (target - eaten))


# buyer decision - find the closest sellers
def build_sorted_vector(players_df):
    coordinate_x = players_df["x_position"].to_numpy(np.int32, copy=False)
    coordinate_y = players_df["y_position"].to_numpy(np.int32, copy=False)
    n = len(players_df)
    df_indices = np.arange(n, dtype=np.int32)
    # 1D key (row-major): within the same y, increases with x
    key_1d = coordinate_y * matrix_width + coordinate_x
    # order that makes key_1d increasing
    sort_order = np.argsort(key_1d, kind="mergesort")
    # 1D vector of player indices sorted in "space"
    index_vector = df_indices[sort_order]
    # inverse "dictionary": for each player i, its position in the vector
    position_in_vector = np.full(n, -1, dtype=np.int32)
    position_in_vector[index_vector] = np.arange(n, dtype=np.int32)

    return index_vector, position_in_vector

def find_two_valid_neighbours( i,index_vector,position_in_vector,is_alive,
    produce_x,stock_x, stock_y,  max_steps=None, min_stock_to_be_selected=cost_of_living):
    n = len(index_vector)
    p0 = int(position_in_vector[i])
    if p0 < 0:
        return -1, -1

    if max_steps is None:
        max_steps = n - 1

    # buyer produces x -> buys y: valid seller = produces y (produce_x False) and stock_y > 0
    buyer_produce_x = bool(produce_x[i])

    found1 = -1
    found2 = -1
    retry_search, first_attempt = True, True
    while retry_search:
        for step in range(1, max_steps + 1):
            # --- left ---
            j = int(index_vector[(p0 - step) % n])
            if j != i and is_alive[j]:
                if buyer_produce_x:
                    # search for a seller of y
                    if (not produce_x[j]) and (stock_y[j] >= min_stock_to_be_selected):
                        if found1 == -1:
                            found1 = j
                        elif j != found1:
                            found2 = j
                            return found1, found2
                else:
                    # search for a seller of x
                    if produce_x[j] and (stock_x[j] >= min_stock_to_be_selected):
                        if found1 == -1:
                            found1 = j
                        elif j != found1:
                            found2 = j
                            return found1, found2

            # --- right ---
            j = int(index_vector[(p0 + step) % n])
            if j != i and is_alive[j]:
                if buyer_produce_x:
                    if (not produce_x[j]) and (stock_y[j] >= min_stock_to_be_selected):
                        if found1 == -1:
                            found1 = j
                        elif j != found1:
                            found2 = j
                            return found1, found2
                else:
                    if produce_x[j] and (stock_x[j] >= min_stock_to_be_selected):
                        if found1 == -1:
                            found1 = j
                        elif j != found1:
                            found2 = j
                            return found1, found2
        if found1 == -1 and found2 == -1 and first_attempt:
            min_stock_to_be_selected = 1
            retry_search = True
            first_attempt = False
        else:
            retry_search = False
    return found1, found2


# Buying phase, on numpy arrays (much faster than on the rows of the DataFrame).
def buyer_decision_arrays(i, index_vector, position_in_vector, is_alive, produce_x, stock_x, stock_y,
                          buyer_modality, price, K, income, usual_consumption, err_consumption, err_income, err_k):
    j1, j2 = find_two_valid_neighbours(i, index_vector, position_in_vector, is_alive, produce_x, stock_x, stock_y,
                                       max_steps=None)
    if j1 == -1:
        return j2
    if j2 == -1:
        return j1
    modality_of_buyer = buyer_modality[i]
    if modality_of_buyer == 'parsimonious':
        return j1 if price[j1] < price[j2] else j2
    if modality_of_buyer == 'merit-praemium':
        return j1 if (K[j1] + err_k[j1]) > (K[j2] + err_k[j2]) else j2
    if modality_of_buyer == 'lowest-income':
        return j1 if (income[j1] + err_income[j1]) < (income[j2] + err_income[j2]) else j2
    if modality_of_buyer == 'lowest-consumption':
        return j1 if (usual_consumption[j1] + err_consumption[j1]) < (usual_consumption[j2] + err_consumption[j2]) else j2
    raise Exception(f"The modality of buyer ({modality_of_buyer}) is misspecified in the buyer decision function")


def perform_transaction_arrays(buyer_idx, seller_idx, produce_x, stock_x, stock_y, price, income, cost, sold, unsold, bought,
                               target):
    """The buyer spends all its money, up to its consumption target and to the stock of the seller."""
    seller_stock = stock_x if produce_x[seller_idx] else stock_y      # good produced by the seller
    buyer_stock = stock_y if produce_x[buyer_idx] else stock_x        # good consumed by the buyer
    if seller_stock[seller_idx] <= 0:
        return
    p = price[seller_idx]
    quantity = min(seller_stock[seller_idx], target[buyer_idx])
    amount = quantity * p
    if amount > income[buyer_idx]:                                    # it cannot afford it: it spends all its money
        amount = income[buyer_idx]
        quantity = amount / p
    income[buyer_idx] -= amount
    income[seller_idx] += amount
    buyer_stock[buyer_idx] += quantity
    bought[buyer_idx] += quantity
    seller_stock[seller_idx] -= quantity
    cost[buyer_idx] = p
    sold[seller_idx] += quantity
    unsold[seller_idx] -= quantity


def change_player_positions_vectorized(players_df, matrix_width, matrix_height):
    alive = players_df["is_alive"].to_numpy(dtype=bool)

    n = len(players_df)
    dx = np.random.randint(-2, 3, size=n)
    dy = np.random.randint(-2, 3, size=n)

    # apply only to living agents
    x = players_df["x_position"].to_numpy(copy=True)  # copy: pandas 3 returns read-only views
    y = players_df["y_position"].to_numpy(copy=True)  # copy: pandas 3 returns read-only views

    x[alive] += dx[alive]
    y[alive] += dy[alive]

    # clip only once (on all agents or only the living; all is fine here)
    np.clip(x, 0, matrix_width - 1, out=x)
    np.clip(y, 0, matrix_height - 1, out=y)

    # to avoid side effects copy first; otherwise this modifies in place.
    players_df["x_position"] = x
    players_df["y_position"] = y

    return players_df


# Actual simulation --------------------------------------------

def turn_simulation_local(players_df_local, adaptive_consumption):

  # Production
  alive = players_df_local["is_alive"]
  mx = alive & players_df_local["good_produced_x"]  # living agents producing x
  my = alive & ~players_df_local["good_produced_x"]  # living agents producing y
  players_df_local.loc[mx, "good_x"] += players_df_local.loc[mx, "K"]
  players_df_local.loc[my, "good_y"] += players_df_local.loc[my, "K"]


  # Movement
  players_df_local = change_player_positions_vectorized(players_df_local, matrix_width, matrix_height)

  # position information
  index_vector, position_in_vector = build_sorted_vector(players_df_local)
  is_alive = players_df_local["is_alive"].to_numpy(bool)
  produce_x = players_df_local["good_produced_x"].to_numpy(bool)

  # observation errors: drawn every turn, also when noise = 0, so the random sequence is the same across scenarios.
  # Columns: seller consumption, income and productivity as seen by buyers; own contribution as estimated by sellers
  z = np.random.standard_normal(size=(len(players_df_local), 4))

  # Price
  merit_error = noise_product * players_df_local.loc[alive, 'K'].mean() * z[:, 3]
  players_df_local = update_prices_vectorized(players_df_local, merit_error)

  # Buys: nobody buys more than its consumption target
  target = consumption_targets(players_df_local, merit_error)
  # reset
  players_df_local.loc[alive,"sold"] = [0.0] * len(players_df_local.loc[alive])
  players_df_local.loc[alive, "unsold"] = players_df_local.loc[alive,"K"]
  alive_df = players_df_local.loc[alive]
  err_consumption = noise_cons * alive_df['usual_consumption'].mean() * z[:, 0]
  err_income = noise_income * alive_df['current_income'].abs().mean() * z[:, 1]
  err_k = noise_product * alive_df['K'].mean() * z[:, 2]
  random_buyer_indices = np.random.permutation(np.flatnonzero(is_alive))  #random order

  # buying phase on numpy arrays (positions 0..n-1 = rows of players_df_local), written back once at the end
  assert isinstance(players_df_local.index, pd.RangeIndex) and players_df_local.index.start == 0
  stock_x = players_df_local["good_x"].to_numpy(dtype=float, copy=True)
  stock_y = players_df_local["good_y"].to_numpy(dtype=float, copy=True)
  income = players_df_local["current_income"].to_numpy(dtype=float, copy=True)
  cost = players_df_local["cost"].to_numpy(dtype=float, copy=True)
  sold = players_df_local["sold"].to_numpy(dtype=float, copy=True)
  unsold = players_df_local["unsold"].to_numpy(dtype=float, copy=True)
  bought = np.where(is_alive, 0.0, players_df_local["bought"].to_numpy(dtype=float))
  price = players_df_local["price"].to_numpy(dtype=float, copy=True)
  K = players_df_local["K"].to_numpy(dtype=float, copy=True)
  usual_consumption = players_df_local["usual_consumption"].to_numpy(dtype=float, copy=True)
  buyer_modality = players_df_local["buyer_modality"].to_numpy(dtype=object)
  for i in random_buyer_indices:
      closest_player_b_idx = buyer_decision_arrays(i, index_vector, position_in_vector, is_alive, produce_x,
                                                   stock_x, stock_y, buyer_modality, price, K, income,
                                                   usual_consumption, err_consumption, err_income, err_k)
      if closest_player_b_idx != -1:
          perform_transaction_arrays(i, closest_player_b_idx, produce_x, stock_x, stock_y, price, income, cost,
                                     sold, unsold, bought, target)
  players_df_local["good_x"] = stock_x
  players_df_local["good_y"] = stock_y
  players_df_local["current_income"] = income
  players_df_local["cost"] = cost
  players_df_local["sold"] = sold
  players_df_local["unsold"] = unsold
  players_df_local["bought"] = bought

  # Inclusion: alive and stock of the consumed good, after purchases and before consumption,
  # at least the adequate standard m*; dead players stay at 0
  stock_consumed = np.where(produce_x, players_df_local["good_y"].to_numpy(float),
                            players_df_local["good_x"].to_numpy(float))
  players_df_local["included"] = (is_alive & (stock_consumed >= adequate_standard)).astype(int)
  for z in recorded_inclusion_thresholds:
      players_df_local[f"included_{inclusion_tag(z)}"] = (is_alive & (stock_consumed >= z * median_k)).astype(int)

  # Consumption (living agents only) -----------
  # 1) Usual consumption moves from what was actually consumed in the previous turn towards the target of the rule
  if adaptive_consumption:
      usual = update_consumption(players_df_local, target)
  else:
      usual = players_df_local["usual_consumption"].to_numpy(float)
  # 2) The agent consumes its usual consumption if its stock exceeds it, otherwise subsistence
  eaten = np.where(stock_consumed > usual, usual, cost_of_living)
  # 3) It exits if its stock is below subsistence
  left = stock_consumed - eaten
  players_df_local["usual_consumption"] = np.where(is_alive, usual, players_df_local["usual_consumption"].to_numpy(float))
  players_df_local["effective_consumption"] = np.where(is_alive, np.minimum(eaten, np.maximum(stock_consumed, 0.0)),
                                                       players_df_local["effective_consumption"].to_numpy(float))
  stock_after = np.where(is_alive, left, stock_consumed)
  players_df_local["good_y"] = np.where(produce_x, stock_after, stock_y)
  players_df_local["good_x"] = np.where(produce_x, stock_x, stock_after)
  players_df_local["is_alive"] = is_alive & (left >= 0)

  return players_df_local


def write_progress(path, record, attempts=1):
    """Write the progress of a simulation for interface.py. Written to a temporary file and then renamed, so the
    monitor never reads half a file. If the file is busy (for example open in another program) the update is skipped,
    because the next one will be written; the last update of a simulation is tried again, up to `attempts` times."""
    tmp = path + '.tmp'
    for attempt in range(attempts):
        try:
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(record, f)
            os.replace(tmp, path)
            return
        except OSError:
            if attempt + 1 < attempts:
                time.sleep(0.2)


def progress_folder():
    folder = os.path.join(results_dir, 'progress')
    os.makedirs(folder, exist_ok=True)
    return folder


def run_single_simulation_parallel(s_mod, b_mod,c_mod, n_turns, adaptive_consumption):
    global matrix_width, matrix_height

    # grid for this population (this runs in its own worker process, so changing the module values is safe)
    matrix_width = matrix_height = grid_side(n_players_base)
    output_dir = make_directories(adaptive_consumption)
    appendix = f'_seller_{s_mod}_buyer_{b_mod}_cons_{c_mod}'


    simulation_data = []

    # progress of this combination, read by interface.py (written at most once per second)
    progress_path = os.path.join(progress_folder(), f'{s_mod}__{b_mod}__{c_mod}.json')
    progress = {'seller': s_mod, 'buyer': b_mod, 'consumption': c_mod, 'pid': os.getpid(), 'status': 'running',
                'started': time.time(), 'updated': time.time(), 'repetition': 1, 'n_repetitions': n_repetitions,
                'turn': 0, 'n_turns': n_turns, 'survivors_pct': 100.0, 'included_pct': 100.0}
    write_progress(progress_path, progress)
    last_write = time.time()

    for j in range(n_repetitions):
        np.random.seed(seed_base + j)  # same seed per repetition across scenarios
        players_df_local = generate_new_players_local(seller_modality=s_mod, buyer_modality=b_mod,
                                                      consumption_modality=c_mod)
        turn = 0
        # turn initialised
        while turn < n_turns and sum(players_df_local['is_alive'] == True) >= 3 and sum(
                players_df_local['is_alive'] & (players_df_local['current_income'] > 0)) >= 3:
            # Pass players_df_local to turn_simulation and update it
            players_df_local = turn_simulation_local(players_df_local.copy(), adaptive_consumption)


            # stats
            survivors_count = sum(players_df_local['is_alive'] == True)
            included_count = int(players_df_local['included'].sum())
            n_players_initial = len(players_df_local)
            with_income = sum(players_df_local['is_alive'] & (players_df_local['current_income'] > 0))
            survivors_df = players_df_local[players_df_local['is_alive'] == True]
            average_price_survivors = survivors_df['price'].mean() if survivors_count > 0 else 0
            average_k_survivors = survivors_df['K'].mean() if survivors_count > 0 else 0
            average_income_survivors = survivors_df['current_income'].mean() if survivors_count > 0 else 0
            survivors_good_x_df = survivors_df[survivors_df['good_produced'] == 'good_x']
            num_good_x_survivors = len(survivors_good_x_df)
            average_price_good_x = survivors_good_x_df['price'].mean() if num_good_x_survivors > 0 else 0
            average_k_good_x = survivors_good_x_df['K'].mean() if num_good_x_survivors > 0 else 0
            survivors_good_y_df = survivors_df[survivors_df['good_produced'] == 'good_y']
            num_good_y_survivors = len(survivors_good_y_df)
            average_price_good_y = survivors_good_y_df['price'].mean() if num_good_y_survivors > 0 else 0
            average_k_good_y = survivors_good_y_df['K'].mean() if num_good_y_survivors > 0 else 0
            inequality = hhi_inequality_01_df(survivors_df, 'current_income') if survivors_count > 0 else 0.0
            inequality_all = hhi_inequality_01_all(
                players_df_local['current_income'].where(players_df_local['is_alive'], 0.0))
            # index of Bova (1 - rescaled overlapping index, b = 2): survivors with positive income; all initial
            # players with exited players at zero income
            income_alive = players_df_local['current_income'].where(players_df_local['is_alive'], 0.0)
            inequality_ors = ors_inequality(income_alive[income_alive > 0])
            inequality_ors_all = ors_inequality(income_alive)
            average_usual_consumption = survivors_df['usual_consumption'].mean()        # desired level
            average_effective_consumption = survivors_df['effective_consumption'].mean()  # actually consumed


            beyond_merit_consumers = (   # share of survivors whose usual consumption exceeds their productivity
                (survivors_df["usual_consumption"] > survivors_df["K"]).sum() * 100 / survivors_count
                if survivors_count > 0 else 0.0
            )


            simulation_data.append({
                'simulation id': j+1,
                'turn': turn,
                'seller_modality': s_mod,
                'buyer_modality': b_mod,
                'consumption_modality': c_mod,
                'survivors_count': survivors_count,
                'survivors_pct': 100.0 * survivors_count / n_players_initial,
                'included_count': included_count,
                'included_pct': 100.0 * included_count / n_players_initial,
                **{f'included_count_{inclusion_tag(z)}': int(players_df_local[f'included_{inclusion_tag(z)}'].sum())
                   for z in recorded_inclusion_thresholds},
                **{f'included_pct_{inclusion_tag(z)}': 100.0 * players_df_local[f'included_{inclusion_tag(z)}'].sum() / n_players_initial
                   for z in recorded_inclusion_thresholds},
                'with income': with_income,
                'average_price_survivors': average_price_survivors,
                'average_k_survivors': average_k_survivors,
                'average_income_survivors': average_income_survivors,
                'inequality_hhi_01': inequality,            # survivors with positive income
                'inequality_hhi_01_all': inequality_all,    # all players, dead players at zero income
                'inequality_ors': inequality_ors,           # 1 - O_rs, survivors with positive income
                'inequality_ors_all': inequality_ors_all,   # 1 - O_rs, all players, dead players at zero income
                'average_price_good_x': average_price_good_x,
                'average_k_good_x': average_k_good_x,
                'average_price_good_y': average_price_good_y,
                'average_k_good_y': average_k_good_y,
                'average_usual_consumption': average_usual_consumption,
                'average_effective_consumption': average_effective_consumption,
                'beyond-merit consumers': beyond_merit_consumers
            })

            turn += 1

            now = time.time()
            if now - last_write >= 1.0:
                progress.update(repetition=j + 1, turn=turn, updated=now,
                                survivors_pct=100.0 * survivors_count / n_players_initial,
                                included_pct=100.0 * included_count / n_players_initial)
                write_progress(progress_path, progress)
                last_write = now

    progress.update(status='done', repetition=n_repetitions, turn=n_turns, updated=time.time(),
                    finished=time.time())
    write_progress(progress_path, progress, attempts=50)

    # store final results
    simulation_df_result = pd.DataFrame(simulation_data)
    simulation_df_result.to_csv(os.path.join(output_dir, f'simulation_results{appendix}.csv'), sep=';', index=False)

    # =========================
    # (1) Mean & Std per turn
    # =========================
    # numeric columns only (excludes seller/buyer modality)
    # A repetition stops when fewer than 3 players are alive (or have income). For the count indicators its last
    # values are carried to the later turns, so the mean over repetitions is not computed only on the repetitions
    # still running (that would overstate survival and inclusion). Indicators measured on survivors (prices,
    # productivity, income...) are averaged over the repetitions that still have survivors.
    carried_cols = [c for c in simulation_df_result.columns
                    if c in ('survivors_count', 'survivors_pct', 'with income', 'inequality_ors_all')
                    or c.startswith('included_')]
    last_recorded_turn = int(simulation_df_result['turn'].max())
    filled = []
    for rep_id, g in simulation_df_result.groupby('simulation id'):
        g = g.set_index('turn').reindex(range(0, last_recorded_turn + 1))
        g['simulation id'] = rep_id
        g[carried_cols] = g[carried_cols].ffill()
        filled.append(g.rename_axis('turn').reset_index())
    stats_input = pd.concat(filled, ignore_index=True)

    numeric_cols = simulation_df_result.select_dtypes(include="number").columns.tolist()
    agg_cols = [c for c in numeric_cols if c != 'simulation id']

    # mean/std/count per turn
    turn_stats = (
        stats_input
        .groupby('turn')[agg_cols]
        .agg(['mean', 'std', 'count'])
        .reset_index()
    )

    # flatten the column MultiIndex: survivors_count_mean, survivors_count_std, ...
    turn_stats.columns = [
        col[0] if col[1] == '' else f"{col[0]}_{col[1]}"
        for col in turn_stats.columns.to_flat_index()
    ]

    turn_stats_path = os.path.join(output_dir,f'simulation_results_turn_stats{appendix}.csv')
    turn_stats.to_csv(turn_stats_path, sep=';', index=False)

    # ==========================================
    # (2) Mean & Std of the LAST TURN per run
    # ==========================================
    # last observation (maximum turn) for each simulation id
    last_turn_per_run = (
        simulation_df_result
        .sort_values(['simulation id', 'turn'])
        .groupby('simulation id', as_index=False)
        .tail(1)
    )
    # ------------trend----------
    df_sorted = simulation_df_result.sort_values(['simulation id', 'turn'])
    # center time within run
    t_c = df_sorted['turn'] - df_sorted.groupby('simulation id')['turn'].transform('mean')
    # center variables within run
    x_c = df_sorted[agg_cols] - df_sorted.groupby('simulation id')[agg_cols].transform('mean')
    # Cov(t, x) per run
    cov_tx = (x_c.mul(t_c, axis=0).groupby(df_sorted['simulation id']).mean())
    # Var(t) per run
    var_t = ( t_c.groupby(df_sorted['simulation id']).var(ddof=0))
    var_t = var_t.replace(0.0, np.nan)
    # OLS slope
    OLSB1_per_run = (cov_tx .div(var_t, axis=0) .reset_index() .rename(columns={c: f'{c}_OLSB1' for c in agg_cols}) )

    # fitted values: beta * t_c
    beta_aligned = OLSB1_per_run.set_index('simulation id')[[f'{c}_OLSB1' for c in agg_cols]].reindex(df_sorted['simulation id']).to_numpy()
    fitted = t_c.to_numpy()[:, None] * beta_aligned
    # residuals
    resid = x_c.to_numpy() - fitted
    resid_df = pd.DataFrame(resid, columns=agg_cols)
    resid_df['simulation id'] = df_sorted['simulation id'].to_numpy()
    residual_per_run = ( resid_df.groupby('simulation id')[agg_cols].std(ddof=1).reset_index().rename(columns={c: f'{c}_residuals' for c in agg_cols}))

    last_turn_per_run = (
        last_turn_per_run
        .merge(OLSB1_per_run, on='simulation id', how='left')
        .merge(residual_per_run, on='simulation id', how='left')
    )
    # update
    agg_cols_with_trend = (
            list(agg_cols)
            + [f'{c}_OLSB1' for c in agg_cols]
            + [f'{c}_residuals' for c in agg_cols]
    )

    # end trend -------

    # mean/std/count of the metrics (keys excluded)
    final_stats = last_turn_per_run[agg_cols_with_trend].agg(['mean', 'std', 'count']).T.reset_index()
    final_stats.columns = ['metric', 'mean', 'std', 'count']

    final_stats_path = os.path.join(output_dir,f'simulation_results_last_turn_stats{appendix}.csv')
    final_stats.to_csv(final_stats_path, sep=';', index=False)

    if len(last_turn_per_run) > 0:
        stats = last_turn_per_run[agg_cols_with_trend].agg(['mean', 'std', 'count'])

        summary_results = {
            'modality': f'seller_{s_mod}_buyer_{b_mod}_cons_{c_mod}',
            'seller_modality': s_mod,
            'buyer_modality': b_mod,
            'consumption_modality': c_mod,
            'n_simulations_last_turn': int(stats.loc['count'].min()),  # number of contributing repetitions
        }

        # adds for each metric: <metric>_mean and <metric>_std
        for col in agg_cols_with_trend:
            summary_results[f'{col}_mean'] = float(stats.loc['mean', col])
            # std can be NaN if count=1
            summary_results[f'{col}_std'] = float(stats.loc['std', col]) if pd.notna(stats.loc['std', col]) else 0.0


    else:
        summary_results = None


    summary_results["adaptive_consumption"] = adaptive_consumption
    return simulation_df_result, summary_results

# --------- START -------------------------------------------------------
all_combinations = []
for s_mod in seller_modalities:
    for b_mod in buyer_modalities:
        for c_mod in consumption_modalities:
            all_combinations.append((s_mod, b_mod, c_mod))

valid_combinations = all_combinations

# keep only the combinations of the scenario, if a subset is given in scenarios.xlsx
if combination_subset is not None:
    valid_combinations = [c for c in valid_combinations if c in combination_subset]
# 4. Prepare a list of argument tuples for run_single_simulation_parallel
args_list = []
for s_mod, b_mod, c_mod in valid_combinations:
    adaptive_consumption = True
    if not skip_saved_results:
        args_list.append((s_mod, b_mod, c_mod, n_turns, adaptive_consumption))
    else:
        appendix = f'_seller_{s_mod}_buyer_{b_mod}_cons_{c_mod}'
        output_dir = make_directories(adaptive_consumption)
        if not os.path.exists(os.path.join(output_dir, f'simulation_results{appendix}.csv')):
            args_list.append((s_mod, b_mod, c_mod, n_turns, adaptive_consumption))

    if not skip_non_adaptive_consumption:
        adaptive_consumption = False
        appendix = f'_seller_{s_mod}_buyer_{b_mod}_cons_{c_mod}'
        output_dir = make_directories(adaptive_consumption)
        if not os.path.exists(os.path.join(output_dir, f'simulation_results{appendix}.csv')):
            args_list.append((s_mod, b_mod, c_mod, n_turns, adaptive_consumption))


def run_combination(args):
    """One combination, for pool.imap_unordered (which passes a single argument)."""
    return run_single_simulation_parallel(*args)


# 5. Number of processes for the multiprocessing pool
cpu_info = {}   # filled by count_processes_to_use, written to progress/_run.json


def count_processes_to_use(reserve=reserved_cores):
    """Cores free at this moment (measured over one second) minus `reserve`; at least 1."""
    n_cores = os.cpu_count() or 1
    try:
        import psutil
        busy = psutil.cpu_percent(interval=1.0) / 100.0 * n_cores   # cores in use right now
    except ImportError:
        busy = 0.0
        print('psutil is not installed: the current load is not measured (pip install psutil)')
    free = n_cores - int(round(busy))   # a core counts as busy only if it is used for at least half
    print(f'cores: {n_cores}, busy now: {busy:.1f}, reserved: {reserve}')
    cpu_info.update(cores=n_cores, busy=round(busy, 1), reserved=reserve, processes=max(1, free - reserve))
    return max(1, free - reserve)

# Initialize a list to collect all simulation results (summary_results)
all_simulations_summary_results = []


if __name__ == '__main__':
    # record the scenario used for these results
    import json, hashlib, datetime
    os.makedirs(results_dir, exist_ok=True)
    with open(__file__, 'rb') as f_code:
        code_md5 = hashlib.md5(f_code.read()).hexdigest()
    scenario_record = {
        'scenario': SCENARIO_NAME,
        'started': datetime.datetime.now().isoformat(timespec='seconds'),
        'simulation_py_md5': code_md5,
        'parameters': {k: (v.item() if hasattr(v, 'item') else v) for k, v in S.items()},
        'n_combinations': len(valid_combinations),
    }
    with open(os.path.join(results_dir, 'scenario.json'), 'w', encoding='utf-8') as f_json:
        json.dump(scenario_record, f_json, indent=2, default=str)
    print(f"Scenario: {SCENARIO_NAME} -> {results_dir}")
    num_processes = count_processes_to_use()
    print(f"Starting multiprocessing pool with {num_processes} processes.")
    # description of the run, read by interface.py
    run_record = {'scenario': SCENARIO_NAME, 'status': 'running', 'started': time.time(), **cpu_info,
                  'combinations': [f'{a[0]}__{a[1]}__{a[2]}' for a in args_list]}
    write_progress(os.path.join(progress_folder(), '_run.json'), run_record)
    print(f'number of repetition for each simulation {n_repetitions}')
    # ---------------- preliminary check

    print('\n---- price range -----')

    price_value = initial_income / ((k_min + k_max) / 2) / 2
    print(f'\nWhen price at beginning is {price_value}')
    print(
        f'markup positive {price_value * (1 + mark_up) * cost_of_living / k_max} and {price_value* (1 + mark_up) * cost_of_living / k_min}')
    print(
        f'markup negative {price_value * (1 - mark_up) * cost_of_living / k_max} and {price_value * (1 - mark_up) * cost_of_living / k_min}')

    if skip_saved_results:
        print('WARNING: skip_saved_results is on: combinations already saved are not rerun')

    with multiprocessing.Pool(processes=num_processes) as pool:
        # one progress bar for the whole scenario: it advances when a combination is finished
        with tqdm(total=len(args_list), desc=f'{SCENARIO_NAME}: combinations', unit='comb', colour='red') as bar:
            for simulation_df_result, summary_result in pool.imap_unordered(run_combination, args_list, chunksize=1):
                if summary_result is not None:  # Only collect results from valid simulations
                    all_simulations_summary_results.append(summary_result)
                bar.update(1)


    # Consolidate all summary results into a single DataFrame and save
    df_agg = rebuild_all_simulation_results_from_saved_files(results_dir, also_write=True)

    merge_turn_stats_to_excel(
        base_results_dir=results_dir,
        output_excel="all_simulation_turn_stats.xlsx"
    )

    df_out = export_all_sheets_survivor_thresholds_and_deltas_from_columns(
        excel_path=os.path.join(results_dir, "all_simulation_turn_stats.xlsx"),
        thresholds=[0,25,50,75,100],
        output_csv_path=os.path.join(results_dir, "all_sheets_by_survivor_thresholds.csv"),
        survivors_col="survivors_pct_mean",   # thresholds are percentages of the initial players
        how="first_below",  # first turn at which survivors are at or below each threshold
        require_crossing=False
    )

    # same thresholds for inclusion (share of the initial players that are alive and included)
    export_all_sheets_survivor_thresholds_and_deltas_from_columns(
        excel_path=os.path.join(results_dir, "all_simulation_turn_stats.xlsx"),
        thresholds=[0,25,50,75,100],
        output_csv_path=os.path.join(results_dir, "all_sheets_by_inclusion_thresholds.csv"),
        survivors_col="included_pct_mean",
        how="first_below",
        require_crossing=False
    )

    # export survival at fixed turns; only turns that exist in this scenario
    for selected in (25, 50, 100):
        if selected >= n_turns:
            print(f'turn {selected} not exported: the scenario has {n_turns} turns')
            continue
        try:
            export_all_sheets_turn_and_deltas_from_columns(os.path.join(results_dir, "all_simulation_turn_stats.xlsx"),
                                                           selected_turn=selected,
                                                           output_csv_path=os.path.join(results_dir, f'all_simulation_turn{selected}_stats.csv'),
                                                           include_sheet_name=False)
        except ValueError as error:
            print(f'turn {selected} not exported: {error}')

    # mark the scenario as finished (run_scenarios.py uses this to tell complete from partial results)
    scenario_record['finished'] = datetime.datetime.now().isoformat(timespec='seconds')
    with open(os.path.join(results_dir, 'scenario.json'), 'w', encoding='utf-8') as f_json:
        json.dump(scenario_record, f_json, indent=2, default=str)
    run_record.update(status='finished', finished=time.time())
    write_progress(os.path.join(progress_folder(), '_run.json'), run_record, attempts=50)
    print('\nMultiprocessing simulation completed. All results saved.')
