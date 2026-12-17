import pandas as pd
import os
import glob
import shutil
import stat
from pathlib import Path


def delete_folder(path):
    """Delete a folder and its content, also when it contains read-only folders or files.
    OneDrive marks the folders it syncs as read-only, and Windows refuses to delete them (WinError 5)."""
    for folder, _, files in os.walk(path):
        for p in [folder] + [os.path.join(folder, f) for f in files]:
            mode = os.stat(p).st_mode
            if not mode & stat.S_IWUSR:
                os.chmod(p, mode | stat.S_IWUSR)
    shutil.rmtree(path)



def _parse_seller_buyer_from_filename(filename: str):
    """
    Expects: simulation_results_last_turn_stats_seller_{s_mod}_buyer_{b_mod}.csv
    Returns: (s_mod, b_mod) as strings.
    """
    base = os.path.basename(filename)
    prefix1 = "simulation_results_last_turn_stats_seller_"
    prefix2 = "simulation_results_turn_stats_seller_"
    prefix=prefix1 if base.startswith(prefix1) else prefix2

    suffix = ".csv"
    if not (base.startswith(prefix) and base.endswith(suffix)):
        raise ValueError(f"Unexpected filename format: {base}")

    mid = base[len(prefix):-len(suffix)]          # seller_{s_mod}_buyer_{b_mod}_cons{c_mod}
    # split on "_buyer_" (safe because seller modalities contain underscores but not "_buyer_")
    s_part, b_part = mid.split("_buyer_", 1)
    b_part, c_part = b_part.split("_cons_", 1)
    s_mod = s_part                                # already without "seller_" because prefix removed it
    b_mod = b_part
    c_mod = c_part
    return s_mod, b_mod, c_mod


def rebuild_all_simulation_results_from_saved_files(
    base_results_dir: str,
    output_file_name='all_simulation_results',
    file_dir = "simulation_results_last_turn_stats_seller_*_buyer_*.csv",
    also_write: bool = True
):
    """
    Rebuilds the aggregated all_simulation_results.csv by reading the already-saved
    per-(seller,buyer) last-turn summary files.
    It will look in:
      - base_results_dir
      - base_results_dir/adaptive_consumption
    and reconstruct a DataFrame with columns consistent with the in-memory summary_results dict:
      seller_modality, buyer_modality, n_simulations_last_turn,
      <metric>_mean, <metric>_std, adaptive_consumption
    """
    base = Path(base_results_dir).resolve()
    targets = [(base, False),(base / "adaptive_consumption", True),]

    rows = []
    for folder, is_ac in targets:
        if not folder.exists():
            continue

        pattern = str(folder / file_dir)
        for fp in glob.glob(pattern):
            try:
                s_mod, b_mod, c_mod = _parse_seller_buyer_from_filename(fp)
            except Exception:
                # if any stray files exist, ignore them
                continue

            df = pd.read_csv(fp, sep=";")
            # expected columns: metric, mean, std, count
            if not {"metric", "mean", "std", "count"}.issubset(df.columns):
                raise ValueError(f"Unexpected columns in {fp}: {df.columns.tolist()}")

            out = {
                "seller_modality": s_mod,
                "buyer_modality": b_mod,
                "consumption_modality": c_mod,
                "adaptive_consumption": bool(is_ac),
            }

            # count should be identical across metrics; take min for safety
            out["n_simulations_last_turn"] = int(df["count"].min())

            for _, r in df.iterrows():
                m = str(r["metric"])
                out[f"{m}_mean"] = float(r["mean"])
                out[f"{m}_std"]  = float(r["std"]) if pd.notna(r["std"]) else 0.0

            rows.append(out)

    final_summary_df = pd.DataFrame(rows)

    # Optional: write out in each folder its own all_simulation_results.csv
    if also_write and not final_summary_df.empty:
        for flag, subdf in final_summary_df.groupby("adaptive_consumption", dropna=False):
            out_dir = (base / "adaptive_consumption") if bool(flag) else base
            out_path = out_dir / f"{output_file_name}.csv"
            subdf = subdf.sort_values(["seller_modality", "buyer_modality", "consumption_modality"]).reset_index(drop=True)
            subdf.to_csv(out_path, sep=";", index=False)

    return final_summary_df



def _parse_seller_buyer_cons_from_filename(fp: str):
    """
    Expects filename like:
      simulation_results_turn_stats_seller_{S}_buyer_{B}_cons_{C}.csv
    Returns (S, B, C).
    """
    base = os.path.basename(fp)
    base = base.replace(".csv", "")
    # remove prefix
    prefix = "simulation_results_turn_stats_seller_"
    if not base.startswith(prefix):
        raise ValueError(f"Unexpected filename: {base}")
    rest = base[len(prefix):]                 # "{S}_buyer_{B}_cons_{C}"
    s, rest = rest.split("_buyer_", 1)
    b, c = rest.split("_cons_", 1)
    return s, b, c

def _safe_sheet_name(tag: str, s_mod: str, b_mod: str, c_mod: str, fp: str, used: set):
    """
    Excel sheet name must be <=31 chars and unique.
    We create a compact base + a stable hash suffix from filename.
    """

    # base name (readable)
    base = f"{tag}_{s_mod[:7]}_{b_mod[:8]}_{c_mod[:7]}"#_{h}
    base = base[:31]  # keep within limit

    name = base
    k = 1
    while name in used:
        # append counter, still within 31 chars
        suffix = f"_{k}"
        name = (base[:31 - len(suffix)] + suffix)
        k += 1

    used.add(name)
    return name


def merge_turn_stats_to_excel(
    base_results_dir,
    pattern="simulation_results_turn_stats_seller_*_buyer_*_cons_*.csv",
    output_excel="all_turn_stats.xlsx"
):
    base = Path(base_results_dir).resolve()
    folders = [
        (base, False, "no_A"),
        (base / "adaptive_consumption", True, "A"),
    ]


    with pd.ExcelWriter(base / output_excel, engine="openpyxl") as writer:
        for folder, is_ac, tag in folders:
            if not folder.exists():
                continue
            used_sheet_names = set()

            for fp in glob.glob(str(folder / pattern)):
                # read
                df = pd.read_csv(fp, sep=";")

                # parse modalities from filename
                s_mod, b_mod, c_mod = _parse_seller_buyer_cons_from_filename(fp)

                # ADD METADATA COLUMNS
                df.insert(0, "adaptive_consumption", bool(is_ac))
                df.insert(1, "seller_modality", s_mod)
                df.insert(2, "buyer_modality", b_mod)
                df.insert(3, "consumption_modality", c_mod)

                # sheet name can be short; identity is now in columns
                sheet_name = _safe_sheet_name(tag, s_mod, b_mod, c_mod, fp, used_sheet_names)

                df.to_excel(writer, sheet_name=sheet_name, index=False)

    print(f"Excel file written to: {base / output_excel}")




def export_all_sheets_turn_and_deltas_from_columns(
    excel_path: str,
    selected_turn: int,
    output_csv_path: str,
    turn_col: str = "turn",
    seller_col: str = "seller_modality",
    buyer_col: str = "buyer_modality",
    cons_col: str = "consumption_modality",
    include_sheet_name: bool = True,
):
    """
    For every sheet in the Excel workbook:
      - read the sheet
      - read seller/buyer/cons modalities from the FIRST ROW of the corresponding columns
      - take rows at selected_turn and at turn 0
      - compute delta = x(selected_turn) - x(0) for every numeric variable
    Concatenate all sheets into ONE CSV.
    """

    xls = pd.ExcelFile(excel_path)
    out_blocks = []

    for sh in xls.sheet_names:
        df = pd.read_excel(excel_path, sheet_name=sh)

        # skip irrelevant sheets
        required_cols = {turn_col, seller_col, buyer_col, cons_col}
        if not required_cols.issubset(df.columns):
            continue

        if df.empty:
            continue

        # modalities: same everywhere in the sheet -> take from first row
        seller = str(df.loc[0, seller_col]).strip()
        buyer  = str(df.loc[0, buyer_col]).strip()
        cons   = str(df.loc[0, cons_col]).strip()

        # baseline and target turn
        df0 = df[df[turn_col] == 0].reset_index(drop=True)
        dft = df[df[turn_col] == selected_turn].reset_index(drop=True)

        if df0.empty or dft.empty:
            # no baseline or no target -> skip
            continue

        # must align rows 
        if len(df0) != len(dft):
            raise ValueError(
                f"Sheet '{sh}': row mismatch between turn 0 ({len(df0)}) "
                f"and turn {selected_turn} ({len(dft)}). Cannot compute deltas reliably."
            )

        # numeric columns for deltas (exclude turn)
        numeric_cols = df.select_dtypes(include="number").columns.tolist()
        numeric_cols = [c for c in numeric_cols if c != turn_col]

        deltas = dft[numeric_cols] - df0[numeric_cols]
        deltas.columns = [f"delta_{c}" for c in numeric_cols]

        # output block: levels at turn t + deltas + modalities
        block = pd.concat([dft.reset_index(drop=True), deltas], axis=1)
        block[turn_col] = selected_turn

        # overwrite/ensure modalities are correct and constant
        block[seller_col] = seller
        block[buyer_col]  = buyer
        block[cons_col]   = cons

        if include_sheet_name:
            block["sheet_name"] = sh

        out_blocks.append(block)

    if not out_blocks:
        raise ValueError(
            f"No usable sheets found. Ensure each sheet contains columns "
            f"{seller_col}, {buyer_col}, {cons_col}, {turn_col} and has both turn 0 and turn {selected_turn}."
        )

    out_df = pd.concat(out_blocks, ignore_index=True)

    # reorder columns nicely
    first_cols = [seller_col, buyer_col, cons_col, turn_col]
    if include_sheet_name:
        first_cols.append("sheet_name")
    remaining = [c for c in out_df.columns if c not in first_cols]
    out_df = out_df[first_cols + remaining]

    out_df.to_csv(output_csv_path, sep=";", index=False)
    return out_df



def export_all_sheets_survivor_thresholds_and_deltas_from_columns(
    excel_path: str,
    thresholds,
    output_csv_path: str,
    turn_col: str = "turn",
    survivors_col: str = "survivors_count_mean",
    seller_col: str = "seller_modality",
    buyer_col: str = "buyer_modality",
    cons_col: str = "consumption_modality",
    include_sheet_name: bool = False,
    # selection rule for mapping a threshold -> one row
    how: str = "first_below",   # {"first_below","first_above","closest"}
    require_crossing: bool = False,  # if True: skip threshold if crossing cannot be identified
):
    """
    For every sheet in the Excel workbook:
      - read the sheet
      - read seller/buyer/cons modalities from the FIRST ROW of the corresponding columns
      - take baseline at turn 0
      - for each survivors threshold, select ONE row according to `how`
      - compute delta = x(selected_row) - x(turn 0) for every numeric variable
    Concatenate all sheets (and thresholds) into ONE CSV.

    Notes
    -----
    - This assumes each sheet contains per-turn observations (one row per turn).
    - Output includes:
        * 'survivors_threshold' (the requested threshold)
        * 'turn_at_threshold' (the selected row's turn)
        * 'survivors_at_threshold' (the selected row's survivors)
      plus levels at that row and deltas vs turn 0.
    """

    if isinstance(thresholds, (int, float)):
        thresholds = [thresholds]
    thresholds = [float(t) for t in thresholds]

    xls = pd.ExcelFile(excel_path)
    out_blocks = []

    required_cols = {turn_col, survivors_col, seller_col, buyer_col, cons_col}

    def _pick_row_for_threshold(df_sheet: pd.DataFrame, thr: float) -> pd.DataFrame | None:
        """Return a 1-row DF selected by the threshold rule."""
        d = df_sheet.copy()

        # drop rows missing key fields
        d = d.dropna(subset=[turn_col, survivors_col])
        if d.empty:
            return None

        # ensure numeric
        d[turn_col] = pd.to_numeric(d[turn_col], errors="coerce")
        d[survivors_col] = pd.to_numeric(d[survivors_col], errors="coerce")
        d = d.dropna(subset=[turn_col, survivors_col])
        if d.empty:
            return None

        # sort by turn (crucial for "first_*")
        d = d.sort_values(turn_col, kind="mergesort").reset_index(drop=True)

        if how == "closest":
            idx = (d[survivors_col] - thr).abs().idxmin()
            return d.loc[[idx]]

        if how == "first_below":
            cand = d[d[survivors_col] <= thr]
            if cand.empty:
                return None if require_crossing else d.tail(1)  # fallback: last available turn
            # first time (earliest turn) at/below threshold
            return cand.head(1)

        if how == "first_above":
            cand = d[d[survivors_col] >= thr]
            if cand.empty:
                return None if require_crossing else d.head(1)  # fallback: first available turn
            return cand.head(1)

        raise ValueError("`how` must be one of {'first_below','first_above','closest'}.")

    for sh in xls.sheet_names:
        df = pd.read_excel(excel_path, sheet_name=sh)

        # skip irrelevant sheets
        if not required_cols.issubset(df.columns) or df.empty:
            continue

        # modalities: assumed constant within the sheet
        seller = str(df.loc[0, seller_col]).strip()
        buyer  = str(df.loc[0, buyer_col]).strip()
        cons   = str(df.loc[0, cons_col]).strip()

        # baseline at turn 0 (must be unique)
        df0 = df[df[turn_col] == 0].reset_index(drop=True)
        if df0.empty:
            continue
        if len(df0) != 1:
            # scientifically safer: enforce uniqueness (otherwise deltas are ambiguous)
            raise ValueError(
                f"Sheet '{sh}': expected exactly 1 row at turn 0, found {len(df0)}. "
                "Please ensure turn=0 is unique."
            )

        # numeric columns for deltas (exclude turn; keep survivors_col included if numeric)
        numeric_cols = df.select_dtypes(include="number").columns.tolist()
        numeric_cols = [c for c in numeric_cols if c != turn_col]

        base_row = df0.iloc[0]

        for thr in thresholds:
            dft = _pick_row_for_threshold(df, thr)
            if dft is None or dft.empty:
                continue

            if len(dft) != 1:
                raise ValueError(f"Sheet '{sh}': threshold selection returned {len(dft)} rows; expected 1.")

            sel_row = dft.iloc[0]

            # compute deltas on aligned numeric columns (use df0 single-row baseline)
            # build 1-row frame for deltas to concatenate cleanly
            deltas = (sel_row[numeric_cols] - base_row[numeric_cols]).to_frame().T
            deltas.columns = [f"delta_{c}" for c in numeric_cols]

            block = pd.concat([dft.reset_index(drop=True), deltas.reset_index(drop=True)], axis=1)

            # overwrite/ensure modalities are correct and constant
            block[seller_col] = seller
            block[buyer_col]  = buyer
            block[cons_col]   = cons

            # add threshold metadata (and keep original turn in its own field)
            block["survivors_threshold"] = thr
            block["turn_at_threshold"] = block[turn_col]
            block["survivors_at_threshold"] = block[survivors_col]

            if include_sheet_name:
                block["sheet_name"] = sh

            out_blocks.append(block)

    if not out_blocks:
        raise ValueError(
            "No usable sheets/thresholds found. Ensure each sheet contains columns "
            f"{seller_col}, {buyer_col}, {cons_col}, {turn_col}, {survivors_col} "
            "and has at least one row (and a unique row) at turn 0."
        )

    out_df = pd.concat(out_blocks, ignore_index=True)

    # reorder columns nicely
    first_cols = [seller_col, buyer_col, cons_col, "survivors_threshold", "turn_at_threshold"]
    if include_sheet_name:
        first_cols.append("sheet_name")
    # keep original columns too (including turn and survivors), but after the metadata
    remaining = [c for c in out_df.columns if c not in first_cols]
    out_df = out_df[first_cols + remaining]

    out_df.to_csv(output_csv_path, sep=";", index=False)
    return out_df


# ---------------------------------------------------------------------------------------------------------------
# Inequality: rescaled overlapping index of Bova (2020, 2021), b = 2
#   Q = (sum x)^2 / sum x^2        equivalent number of equals (1 <= Q <= n)
#   O_rs = (Q - 1) / (n - 1)       rescaled overlapping index: 1 = all equal, 0 = one element holds everything
#   inequality = 1 - O_rs
# Two versions: survivors with positive income (n = number of them) and all initial agents with exited agents at
# zero income (n = initial agents). Q is the same in the two versions, so only n changes.
# ---------------------------------------------------------------------------------------------------------------
import numpy as np


def ors_inequality(values, n=None):
    """1 - O_rs of the non-negative values (negatives set to 0). n: number of elements (default: len(values)).
    NaN if n <= 1; 1.0 if nobody holds anything."""
    v = np.clip(np.asarray(values, dtype=float), 0.0, None)
    n = len(v) if n is None else int(n)
    if n <= 1:
        return float("nan")
    tot = float(v.sum())
    if tot <= 0:
        return 1.0
    q = tot * tot / float((v * v).sum())
    return 1.0 - (q - 1.0) / (n - 1.0)


def ors_inequality_from_hhi01(hhi01, n):
    """1 - O_rs recovered exactly from a normalised HHI (as saved by simulation.py) computed on n elements.
    Vectorised. NaN where n <= 1."""
    h01 = np.asarray(hhi01, dtype=float)
    n = np.asarray(n, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        h = h01 * (1.0 - 1.0 / n) + 1.0 / n          # raw Herfindahl index (sum of squared shares)
        q = 1.0 / h
        out = 1.0 - (q - 1.0) / (n - 1.0)
    return np.where(n > 1, out, np.nan)


INEQUALITY_ORS_FILE = "inequality_ors_by_turn.csv"
INEQUALITY_ORS_LAST_FILE = "inequality_ors_last_turn.csv"


def build_inequality_ors_by_turn(results_dir, n_players_base, force=False):
    """Index of Bova by turn for every combination of a scenario, from the files with one row per repetition
    (adaptive_consumption/simulation_results_seller_*.csv), which are only read.

    Uses the columns inequality_ors and inequality_ors_all when the files have them (simulations run after
    2026-12-08); otherwise recovers them exactly from inequality_hhi_01 ('with income' elements) and
    inequality_hhi_01_all (all initial agents).
    Repetitions that stopped early: the version on all agents keeps its last value (as the counts of survivors);
    the version on survivors is averaged over the repetitions still running.
    Writes results_dir/inequality_ors_by_turn.csv (one row per combination and turn) and
    results_dir/inequality_ors_last_turn.csv (one row per combination: mean, std and count over repetitions of the
    value at the last recorded turn of each repetition, as all_simulation_results.csv). Returns the two tables.
    The files are rebuilt when one is missing, older than a result file, or force=True."""
    folder = os.path.join(results_dir, "adaptive_consumption")
    files = [f for f in glob.glob(os.path.join(folder, "simulation_results_seller_*.csv"))]
    out_path = os.path.join(results_dir, INEQUALITY_ORS_FILE)
    last_path = os.path.join(results_dir, INEQUALITY_ORS_LAST_FILE)
    if not files:
        return pd.DataFrame(), pd.DataFrame()
    newest = max(os.path.getmtime(f) for f in files)
    if (not force and all(os.path.exists(p) and os.path.getmtime(p) >= newest for p in (out_path, last_path))):
        return pd.read_csv(out_path, sep=";"), pd.read_csv(last_path, sep=";")
    last_rows = []

    usecols_new = ["simulation id", "turn", "inequality_ors", "inequality_ors_all"]
    usecols_old = ["simulation id", "turn", "with income", "inequality_hhi_01", "inequality_hhi_01_all"]
    blocks = []
    for fp in sorted(files):
        base = os.path.basename(fp)[len("simulation_results_seller_"):-len(".csv")]
        s_mod, rest = base.split("_buyer_", 1)
        b_mod, c_mod = rest.split("_cons_", 1)
        header = pd.read_csv(fp, sep=";", nrows=0).columns
        if "inequality_ors" in header and "inequality_ors_all" in header:
            df = pd.read_csv(fp, sep=";", usecols=usecols_new)
        else:
            df = pd.read_csv(fp, sep=";", usecols=usecols_old)
            df["inequality_ors"] = ors_inequality_from_hhi01(df["inequality_hhi_01"], df["with income"])
            df["inequality_ors_all"] = ors_inequality_from_hhi01(df["inequality_hhi_01_all"], n_players_base)
            # nobody with positive income: everything is held by nobody, inequality on all agents set to 1
            df.loc[df["with income"] < 1, "inequality_ors_all"] = 1.0
        # value at the last recorded turn of each repetition
        at_last = df.loc[df.groupby("simulation id")["turn"].idxmax(), ["inequality_ors", "inequality_ors_all"]]
        row = {"seller_modality": s_mod, "buyer_modality": b_mod, "consumption_modality": c_mod}
        for col in ("inequality_ors", "inequality_ors_all"):
            row[f"{col}_mean"] = at_last[col].mean()
            row[f"{col}_std"] = at_last[col].std()
            row[f"{col}_count"] = at_last[col].count()
        last_rows.append(row)
        last = int(df["turn"].max())
        filled = []
        for rep_id, g in df.groupby("simulation id"):
            g = g.set_index("turn").reindex(range(0, last + 1))
            g["inequality_ors_all"] = g["inequality_ors_all"].ffill()
            filled.append(g.rename_axis("turn").reset_index())
        df = pd.concat(filled, ignore_index=True)
        st = df.groupby("turn")[["inequality_ors", "inequality_ors_all"]].agg(["mean", "std", "count"])
        st.columns = [f"{a}_{b}" for a, b in st.columns]
        st = st.reset_index()
        st.insert(0, "consumption_modality", c_mod)
        st.insert(0, "buyer_modality", b_mod)
        st.insert(0, "seller_modality", s_mod)
        blocks.append(st)
    res = pd.concat(blocks, ignore_index=True)
    res.to_csv(out_path, sep=";", index=False)
    res_last = pd.DataFrame(last_rows)
    res_last.to_csv(last_path, sep=";", index=False)
    return res, res_last
