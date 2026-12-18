import os.path

from matplotlib.ticker import PercentFormatter
from matplotlib.lines import Line2D
from mpl_toolkits.axes_grid1 import make_axes_locatable
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
import os
from pathlib import Path
from matplotlib.path import Path as MplPath


from parameters import *
from tools import build_inequality_ors_by_turn, _parse_seller_buyer_cons_from_filename

# index of Bova (1 - O_rs) by turn and at the last turn, filled when the figures are made (see the run section)
ORS_BY_TURN = pd.DataFrame()
ORS_LAST = pd.DataFrame()
ORS_COLS = ['inequality_ors_mean', 'inequality_ors_std', 'inequality_ors_all_mean', 'inequality_ors_all_std']
KEYS = ['seller_modality', 'buyer_modality', 'consumption_modality']
# line style of each inclusion threshold in the time series
LAMBDA_STYLES = ['-', '--', ':', '-.']


def lambda_text(z):
    """Inclusion threshold for titles and folders: 0.5 -> '0.5', 1.0 -> '1'."""
    return f"{z:g}"


def with_ors(df, s, b, c):
    """Turn statistics of one combination with the columns of the index of Bova added (by turn)."""
    if ORS_BY_TURN.empty:
        return df
    sel = ORS_BY_TURN.loc[(ORS_BY_TURN['seller_modality'] == s) & (ORS_BY_TURN['buyer_modality'] == b)
                          & (ORS_BY_TURN['consumption_modality'] == c), ['turn'] + ORS_COLS]
    return df.drop(columns=[x for x in ORS_COLS if x in df.columns]).merge(sel, on='turn', how='left')


def thresholds_from_turn_stats(folder, value_col, thresholds):
    """For every combination (turn statistics files in folder): first turn at which value_col is at or below each
    threshold, with the turn statistics of that turn. If never reached: the last turn. Same rule and column names
    as all_sheets_by_survivor_thresholds.csv (survivors_threshold, turn_at_threshold, survivors_at_threshold)."""
    blocks = []
    for fp in sorted(Path(folder).glob('simulation_results_turn_stats_seller_*.csv')):
        d = pd.read_csv(fp, sep=';')
        if value_col not in d.columns or d.empty:
            continue
        d = d.dropna(subset=[value_col]).sort_values('turn', kind='mergesort').reset_index(drop=True)
        if d.empty:
            continue
        s, b, c = _parse_seller_buyer_cons_from_filename(str(fp))
        for thr in thresholds:
            cand = d[d[value_col] <= thr]
            row = (cand.head(1) if not cand.empty else d.tail(1)).copy()
            row['seller_modality'], row['buyer_modality'], row['consumption_modality'] = s, b, c
            row['survivors_threshold'] = float(thr)
            row['turn_at_threshold'] = row['turn']
            row['survivors_at_threshold'] = row[value_col]
            blocks.append(row)
    return pd.concat(blocks, ignore_index=True) if blocks else pd.DataFrame()

n_players = n_players_base

# names of the rules as in the paper (Table 1)

# False: no title inside the figures used in the paper (Figures 1, 3 and 4), as the journal asks; the title goes in
# the caption. True: titles shown, useful when exploring the results.
SHOW_TITLES = False


def rule_name(code):
    """Name of a rule as in the paper; unknown codes keep their text without underscores."""
    return str(code).strip().capitalize()


def combination_label(combination, sep=' & '):
    """'parsimonious & zero-markup & precaution' -> 'Parsimonious, Zero-markup, Precaution'."""
    return ', '.join(rule_name(part) for part in str(combination).split(sep))


def _adaptive_text_color(rgba, threshold=0.6):
    """Return black text on light cells, white on dark cells."""
    r, g, b, _ = rgba
    luminance = 0.299*r + 0.587*g + 0.114*b
    return "black" if luminance > threshold else "white"

def plot_seller_buyer_matrix(
    df: pd.DataFrame,
    value_col: str,
    title: str,
    out_png: str | None = None,
    dpi: int = 300,
    order_by: str = "survivors_count_mean",   # ordering for rows/cols
    cmap: str = "viridis",
    figsize=(9, 7),
    fmt=None,  # callable: fmt(val)->str ; if None uses default below
vmin: float | None = None,
    vmax: float | None = None,
    nan_text: str | None = None,   # text written in cells without a value (e.g. 'n.r.' = not reached)
):
    """
    Generic Seller×Buyer heatmap with readable annotations and adaptive text color.

    Required columns:
      - seller_modality, buyer_modality
      - value_col (and order_by)

    Example:
      plot_seller_buyer_matrix(df, "average_k_survivors", "Average K", out_png="k.png")
    """
    # Pivot for ordering
    pivot_order = df.pivot(index="seller_modality", columns="buyer_modality", values=order_by)

    row_order = pivot_order.mean(axis=1).sort_values(ascending=False).index
    col_order = pivot_order.mean(axis=0).sort_values(ascending=False).index

    pivot = df.pivot(index="seller_modality", columns="buyer_modality", values=value_col).loc[row_order, col_order]
    pivot.index = [rule_name(r) for r in pivot.index]
    pivot.columns = [rule_name(c) for c in pivot.columns]

    pivot_order.index = pivot_order.index.str.replace("_", " ", regex=False)
    pivot_order.columns = pivot_order.columns.str.replace("_", " ", regex=False)

    if fmt is None:
        def fmt(v):
            if pd.isna(v):
                return ""
            if value_col == "survivors_count":
                return str(int(round(v)))
            if value_col == "inequality_hhi_01":
                return f"{v:.2f}"
            # else: one decimal, but drop if integer-like
            if abs(v - round(v)) < 1e-12:
                return str(int(round(v)))
            return f"{v:.1f}"

    arr = pivot.values

    if np.all(np.isnan(np.asarray(arr, dtype=float))):   # nothing to colour (e.g. threshold never reached)
        vmin, vmax = (0.0 if vmin is None else vmin), (1.0 if vmax is None else vmax)
    vmin_plot = np.nanmin(arr) if vmin is None else vmin
    vmax_plot = np.nanmax(arr) if vmax is None else vmax

    fig, ax = plt.subplots(figsize=figsize)
    cm = plt.get_cmap(cmap)
    norm = mcolors.Normalize(vmin=vmin_plot, vmax=vmax_plot)


    im = ax.imshow(arr, cmap=cm, norm=norm, aspect="auto")

    ax.set_xticks(np.arange(len(pivot.columns)))
    ax.set_yticks(np.arange(len(pivot.index)))
    ax.set_xticklabels(pivot.columns, rotation=45, ha="right")
    ax.set_yticklabels(pivot.index)
    ax.set_xlabel("Buyer rule")
    ax.set_ylabel("Seller rule")
    ax.set_title(title)

    # annotate cells
    for i in range(pivot.shape[0]):
        for j in range(pivot.shape[1]):
            v = pivot.iloc[i, j]
            if pd.isna(v):
                if nan_text:
                    ax.text(j, i, nan_text, ha="center", va="center", fontsize=9, color="black")
                continue
            rgba = cm(norm(v))
            color = _adaptive_text_color(rgba)
            ax.text(j, i, fmt(v), ha="center", va="center",
                    fontsize=10, fontweight="bold", color=color)

    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    plt.tight_layout()

    if out_png:
        plt.savefig(out_png, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    return fig, ax


def _adaptive_text_color_from_rgba(rgba, threshold=0.6):
    r, g, b, _ = rgba
    luminance = 0.299*r + 0.587*g + 0.114*b
    return "black" if luminance > threshold else "white"

def plot_survival_pct_with_k(
    df: pd.DataFrame,
    initial_players: int,
    title: str = "Survival and productivity",
    variable_x:str='survivors_count_mean',
        label_x:str="Survival (%)",
    variable_y: str = "average_k_survivors_mean",
    label_y = 'Average Productivity',
    out_png: str | None = None,
    dpi: int = 300,
    order_by: str = "survivors_count_mean",
    cmap_survival: str = "viridis",   # fill
        last_turn=100,
    cmap_k: str = "viridis",            # edge
    figsize=(10, 7),
        ln_y=False,
    edge_lw: float = 3.0
):
    """
    Heatmap where cell fill encodes survival%, and cell border encodes K.
    Cell text: "XX% (K)".
    """
    if last_turn is None:
        last_turn=n_turns
    # Order rows/cols by survival (or another column)
    df_ = df.copy()

    pivot_order = df_.pivot(index="seller_modality", columns="buyer_modality", values=order_by)
    row_order = pivot_order.mean(axis=1).sort_values(ascending=False).index
    col_order = pivot_order.mean(axis=0).sort_values(ascending=False).index

    # pivots
    surv = df_.pivot(index="seller_modality", columns="buyer_modality", values=variable_x).loc[row_order, col_order]
    k    = df_.pivot(index="seller_modality", columns="buyer_modality", values=variable_y).loc[row_order, col_order]

    surv_pct = surv
    surv_vmin, surv_vmax = np.nanmin(surv.values), np.nanmax(surv.values)
    if variable_x.endswith('_pct_mean'):
        surv_vmin, surv_vmax = 0.0, 100.0
    if variable_x == 'survivors_count_mean':
        # survival%
        surv_pct = (surv / float(initial_players)) * 100.
        surv_vmin, surv_vmax = 0.0, 100.0

    # norms
    surv_arr = surv_pct.values
    k_arr = k.values

    k_vmin, k_vmax = np.nanmin(k_arr), np.nanmax(k_arr)

    cm_surv = plt.get_cmap(cmap_survival)
    cm_k = plt.get_cmap(cmap_k)
    norm_surv = mcolors.Normalize(vmin=surv_vmin, vmax=surv_vmax)
    norm_k = mcolors.Normalize(vmin=k_vmin, vmax=k_vmax)
    # ln y
    k_color = None
    k_min = None
    eps = 1e-3
    if ln_y:
        k_min = np.nanmin(k_arr)
        k_color = k_arr - k_min + eps
        norm_k = mcolors.LogNorm(vmin=np.nanmin(k_color), vmax=np.nanmax(k_color))

    fig, ax = plt.subplots(figsize=figsize)

    # base image for fill
    im = ax.imshow(surv_arr, cmap=cm_surv, norm=norm_surv, aspect="auto")

    ax.set_xticks(np.arange(len(surv_pct.columns)))
    ax.set_yticks(np.arange(len(surv_pct.index)))
    ax.set_xticklabels([rule_name(c) for c in surv_pct.columns], rotation=45, ha="right")
    ax.set_yticklabels([rule_name(r) for r in surv_pct.index])
    ax.set_xlabel("Buyer rule", fontweight="bold")
    ax.set_ylabel("Seller rule", fontweight="bold")
    ax.set_title(title, fontweight="bold")

    # draw borders + text
    for i in range(surv_pct.shape[0]):
        for j in range(surv_pct.shape[1]):
            sp = surv_pct.iloc[i, j]
            kv = k.iloc[i, j]

            # Skip missing combos
            if pd.isna(sp) or pd.isna(kv):
                continue

            # border color by K
            if ln_y:
                kv_color = (kv - k_min) + eps
            else:
                kv_color = kv

            # halo for contrast (white or black depending on the fill)
            halo = "white" if _adaptive_text_color_from_rgba(cm_surv(norm_surv(sp))) == "black" else "black"
            dx, dy = 0.32, -0.32  # offset inside the cell

            ax.scatter(
                j + dx,
                i + dy,
                s=230,
                c=[kv_color],  # <-- pass the transformed value for the colour
                cmap=cm_k,  # <-- added
                norm=norm_k,
                edgecolors="black",
                linewidths=1.5,
                zorder=3
            )

            # text: "surv% (K)"

            if variable_x == 'survivors_count_mean':
                sp_txt = str(int(round(sp)))  # percent as integer
            else:
                sp_txt = str(round(sp, 1))
                if abs(sp - round(sp)) < 1e-12:
                    sp_txt = str(int(round(sp)))

            # K: keep 1 decimal unless integer-like
            if abs(kv - round(kv)) < 1e-12:
                k_txt = str(int(round(kv)))
            else:
                k_txt = f"{kv:.1f}"


            # adaptive text based on fill (survival color), not border
            rgba_fill = cm_surv(norm_surv(sp))
            txt_color = _adaptive_text_color_from_rgba(rgba_fill)

            ax.text(j, i, f"{sp_txt}%\n({k_txt})",
                    ha="center", va="center",
                    fontsize=10, fontweight="bold", color=txt_color)

    # colorbars: survival fill + K edge
    divider = make_axes_locatable(ax)

    # 1) Survival (inner, next to the heatmap)
    cax_surv = divider.append_axes("right", size="3%", pad=0.65)
    cbar1 = fig.colorbar(im, cax=cax_surv)
    cbar1.set_label(label_x)
    # move labels/ticks towards the heatmap (away from K)
    cbar1.ax.yaxis.set_label_position("left")
    cbar1.ax.yaxis.set_ticks_position("left")
    cbar1.ax.tick_params(pad=2)

    # 2) K (outer, further right)
    cax_k = divider.append_axes("right", size="3%", pad=0.0)  # increase if needed (e.g. 0.6)
    sm = plt.cm.ScalarMappable(cmap=cm_k, norm=norm_k)
    sm.set_array(k_arr[~np.isnan(k_arr)])
    sm = plt.cm.ScalarMappable(cmap=cm_k, norm=norm_k)
    sm.set_array(k_color if ln_y else k_arr)

    cbar2 = fig.colorbar(sm, cax=cax_k)
    lab_y = label_y + " (donut)" if not ln_y else label_y + " (donut)" +' (ln scale)'
    cbar2.set_label(lab_y)
    # keep labels/ticks on the outside (away from survival)
    cbar2.ax.yaxis.set_label_position("right")
    cbar2.ax.yaxis.set_ticks_position("right")
    cbar2.ax.tick_params(pad=2)


    plt.tight_layout()

    if out_png:
        plt.savefig(out_png, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    return fig, ax


def time_series_plot(path_csv1, path_csv2, path_figure, legend1, legend2,
                     appendix_var='_mean',std_suffix='_std',
                     band_alpha=0.15, std_mult=1.0,
                     max_turn=None, sub_selection=False):

    n_rows, n_col=3,3


    single_series = path_csv1 is None
    if not single_series:
        simulation_df_result1 = pd.read_csv(path_csv1, sep=';')
        if max_turn is not None:
            simulation_df_result1 = simulation_df_result1.iloc[0:max_turn]
    simulation_df_result2 = pd.read_csv(path_csv2, sep=';')
    if max_turn is not None:
        simulation_df_result2 = simulation_df_result2.iloc[0:max_turn]
    simulation_df_result2 = with_ors(simulation_df_result2, s_mod, b_mod, c_mod)
    series = ([] if single_series else [(simulation_df_result1, 'black')]) + [(simulation_df_result2, 'gray')]

    def plot_with_band(df, x_col, y_mean_col, y_std_col, line_color, band_color=None, label=None,
                       clip_lower=None):
        """
        Draw the mean line + band mean ± std_mult*std.
        clip_lower: truncate the lower bound at 0 (e.g. prices, income)
        """
        x = df[x_col].to_numpy()
        y = df[y_mean_col].to_numpy()

        # a missing or NaN std is treated as 0
        if y_std_col in df.columns:
            s = df[y_std_col].to_numpy()
            s = np.nan_to_num(s, nan=0.0)
        else:
            s = np.zeros_like(y)

        lower = y - std_mult * s
        upper = y + std_mult * s

        if clip_lower is not None:
            lower = np.maximum(lower, clip_lower)

        if band_color is None:
            band_color = line_color

        plt.plot(x, y, linestyle='-', color=line_color, label=label, linewidth=2)
        plt.fill_between(x, lower, upper, color=band_color, alpha=band_alpha, linewidth=0)


    plt.figure(figsize=(12, 10))

    plt.suptitle(
        f'Seller: {rule_name(s_mod)} | Buyer: {rule_name(b_mod)} | Consumption: {rule_name(c_mod)}',
        fontsize=16,
        y=0.98
    )

    # ----- 1 survivors --------------
    plt.subplot(n_rows, n_col, 1)
    max_survivors =  simulation_df_result2['survivors_count' + appendix_var].iloc[0]
    plt.ylim(0, 100)


    std_col = 'survivors_count' + std_suffix
    # mean and std in percent
    max_turns = 0
    if not single_series:
        survivors_pct1_mean = (simulation_df_result1['survivors_count' + appendix_var] / max_survivors) * 100
        survivors_pct1_std = (simulation_df_result1[std_col] / max_survivors) * 100
        tmp1 = simulation_df_result1[['turn']].copy()
        tmp1['surv_pct_mean'] = survivors_pct1_mean
        tmp1['surv_pct_std'] = survivors_pct1_std
        plot_with_band(tmp1, 'turn', 'surv_pct_mean', 'surv_pct_std', line_color='black')
        max_turns = tmp1['turn'].max()

    survivors_pct2_mean = (simulation_df_result2['survivors_count' + appendix_var] / max_survivors) * 100
    survivors_pct2_std = (simulation_df_result2[std_col] / max_survivors) * 100
    tmp2 = simulation_df_result2[['turn']].copy()
    tmp2['surv_pct_mean'] = survivors_pct2_mean
    tmp2['surv_pct_std'] = survivors_pct2_std
    plot_with_band(tmp2, 'turn', 'surv_pct_mean', 'surv_pct_std', line_color='gray')
    max_turns = max(tmp2['turn'].max(), max_turns)
    plt.xlim(left=0, right= max_turns)

    plt.title('Survival')
    plt.xlabel('Turn')
    plt.ylabel('% of initial agents')
    plt.grid(True)


    # -------- subplot 2: avg price --------
    plt.subplot(n_rows, n_col,  2)
    if not single_series:
        plot_with_band(simulation_df_result1, 'turn',
                   'average_price_survivors' + appendix_var, 'average_price_survivors' + std_suffix,
                   line_color='black')
    plot_with_band(simulation_df_result2, 'turn',
                   'average_price_survivors' + appendix_var, 'average_price_survivors' + std_suffix,
                   line_color='gray')
    plt.title('Average price')
    plt.xlabel('Turn')
    plt.ylabel('Price')
    plt.ylim(bottom=0.0)
    plt.xlim(left=0, right= max_turns)
    plt.grid(True)

    # -------- subplot 3: avg income --------
    plt.subplot(n_rows, n_col,  3)
    if not single_series:
        plot_with_band(simulation_df_result1, 'turn',
                       'average_income_survivors' + appendix_var, 'average_income_survivors' + std_suffix,
                       line_color='black')
    plot_with_band(simulation_df_result2, 'turn',
                   'average_income_survivors' + appendix_var, 'average_income_survivors' + std_suffix,
                   line_color='gray')
    plt.title('Average income')
    plt.xlabel('Turn')
    plt.ylabel('Income')
    plt.ylim(bottom=0.0)
    plt.xlim(left=0, right=max_turns)
    plt.grid(True)

    # -------- subplot 4: avg K --------
    max_k_c = max(simulation_df_result2['average_k_survivors' + appendix_var].max(),
                  simulation_df_result2['average_effective_consumption' + appendix_var].max(),
                  k_max)


    if not single_series:
        max_k_c = max(max_k_c,
                      simulation_df_result1['average_k_survivors' + appendix_var].max(),
                  simulation_df_result1['average_effective_consumption' + appendix_var].max())+ max(simulation_df_result1['average_k_survivors' + std_suffix].max(),
                  simulation_df_result1['average_effective_consumption' + std_suffix].max())


    plt.subplot(n_rows, n_col,  4)
    if not single_series:
        plot_with_band(simulation_df_result1, 'turn',
                   'average_k_survivors' + appendix_var, 'average_k_survivors' + std_suffix,
                   line_color='black')
    plot_with_band(simulation_df_result2, 'turn',
                   'average_k_survivors' + appendix_var, 'average_k_survivors' + std_suffix,
                   line_color='gray')
    plt.title('Average productivity (K)')
    plt.xlabel('Turn')
    plt.ylabel('K')
    plt.ylim(bottom=0.0, top=max_k_c)
    plt.xlim(left=0, right= max_turns)
    plt.grid(True)

    # -------- subplot 5: avg consumption --------
    plt.subplot(n_rows, n_col,  5)
    if not single_series:
        plot_with_band(simulation_df_result1, 'turn',
                       'average_effective_consumption' + appendix_var, 'average_effective_consumption' + std_suffix,
                       line_color='black')
    plot_with_band(simulation_df_result2, 'turn',
                   'average_effective_consumption' + appendix_var, 'average_effective_consumption' + std_suffix,
                   line_color='gray')
    plt.title('Average effective consumption')
    plt.xlabel('Turn')
    plt.ylabel('Units consumed')
    plt.ylim(bottom=0.0, top=max_k_c)
    plt.xlim(left=0, right=max_turns)
    plt.grid(True)

    # -------- subplot 6: inequality (index of Bova, 1 - O_rs) --------
    plt.subplot(n_rows, n_col,  6)
    drawn = False
    for df_, color_ in series:
        if 'inequality_ors' + appendix_var not in df_.columns:
            continue
        plot_with_band(df_, 'turn', 'inequality_ors' + appendix_var, 'inequality_ors' + std_suffix,
                       line_color=color_)
        plt.plot(df_['turn'], df_['inequality_ors_all' + appendix_var], color=color_, linestyle='--', linewidth=1.5)
        drawn = True
    if drawn:
        plt.legend(handles=[Line2D([0], [0], color='dimgray', lw=2, label='Survivors'),
                            Line2D([0], [0], color='dimgray', lw=1.5, linestyle='--',
                                   label='All agents (exited at zero income)')],
                   fontsize=7, frameon=False, loc='upper left')
    plt.title('Income inequality (1 - O_rs)')
    plt.xlabel('Turn')
    plt.ylabel('0 = all equal, 1 = one holds all')
    plt.ylim(0, 1)
    plt.xlim(left=0, right=max_turns)
    plt.grid(True)

    # -------- subplot 7: beyond-merit consumers
    plt.subplot(n_rows, n_col, 7)
    if not single_series:
        plot_with_band(simulation_df_result1, 'turn',
                       'beyond-merit consumers' + appendix_var, 'beyond-merit consumers' + std_suffix,
                       line_color='black')
    plot_with_band(simulation_df_result2, 'turn',
                   'beyond-merit consumers' + appendix_var, 'beyond-merit consumers' + std_suffix,
                   line_color='gray')

    plt.title('Beyond-merit consumers')
    plt.xlabel('Turn')
    plt.ylabel('% of survivors')
    plt.ylim(0, 100)
    plt.xlim(left=0, right=max_turns)
    plt.grid(True)

    if not sub_selection:
        # -------- subplot 8: inclusion (alive and at least lambda x median productivity), one line per threshold
        lambda_handles = [Line2D([0], [0], color='dimgray', lw=1.5, linestyle=LAMBDA_STYLES[k % len(LAMBDA_STYLES)],
                                 label=f'λ = {lambda_text(z)}')
                          for k, z in enumerate(plot_inclusion_thresholds)]
        plt.subplot(n_rows, n_col, 8)
        for k, z in enumerate(plot_inclusion_thresholds):
            col = f'included_pct_{inclusion_tag(z)}' + appendix_var
            for df_, color_ in series:
                if col in df_.columns:
                    plt.plot(df_['turn'], df_[col], color=color_, linewidth=1.5,
                             linestyle=LAMBDA_STYLES[k % len(LAMBDA_STYLES)])
        plt.legend(handles=lambda_handles, fontsize=7, frameon=False, loc='upper right')
        plt.title('Inclusion (at least λ × median productivity)')
        plt.xlabel('Turn')
        plt.ylabel('% of initial agents')
        plt.ylim(0, 100)
        plt.xlim(left=0, right=max_turns)
        plt.grid(True)

        # -------- subplot 9: survivors below lambda x median productivity, one line per threshold
        plt.subplot(n_rows, n_col, 9)
        for k, z in enumerate(plot_inclusion_thresholds):
            col = f'included_pct_{inclusion_tag(z)}' + appendix_var
            for df_, color_ in series:
                if col not in df_.columns:
                    continue
                surv_ = df_['survivors_pct' + appendix_var]
                below_ = 100.0 * (surv_ - df_[col]) / surv_.where(surv_ > 0)
                plt.plot(df_['turn'], below_, color=color_, linewidth=1.5,
                         linestyle=LAMBDA_STYLES[k % len(LAMBDA_STYLES)])
        plt.legend(handles=lambda_handles, fontsize=7, frameon=False, loc='upper right')
        plt.title('Survivors below λ × median productivity')
        plt.xlabel('Turn')
        plt.ylabel('% of survivors')
        plt.ylim(0, 100)
        plt.xlim(left=0, right=max_turns)
        plt.grid(True)


    # custom legend entries
    if not single_series:
        legend_lines = [
            Line2D([0], [0], color='black', lw=2, label=legend1),
            Line2D([0], [0], color='gray', lw=2, label=legend2)
        ] #if not single_series else [Line2D([0], [0], color='gray', lw=2, label=legend2)]
        plt.gcf().legend(
            handles=legend_lines,
            loc='lower center',bbox_to_anchor=(0.5, -0.02),
            ncol=2,frameon=False
        )


    plt.tight_layout(rect=[0, 0.05, 1, 0.95])
    timeseries_fig = plt.gcf()
    timeseries_fig.savefig(os.path.join(path_figure, f'seller {s_mod} & buyer {b_mod} & consumption {c_mod}.png'), bbox_inches='tight')
    plt.close(timeseries_fig)

    plt.close('all')


def _morph_triangle_to_circle(alpha: float, n_circle: int = 60) -> Path:
    a = float(np.clip(alpha, 0.0, 1.0))
    th = np.linspace(0, 2*np.pi, n_circle, endpoint=False)
    circle = np.c_[np.cos(th), np.sin(th)]

    tri_angles = np.deg2rad([90, 210, 330, 90])
    tri_vertices = np.c_[np.cos(tri_angles), np.sin(tri_angles)]

    seg_points = n_circle // 3
    rem = n_circle - 3 * seg_points
    seg_sizes = [seg_points, seg_points, seg_points + rem]

    tri = []
    for k in range(3):
        p0 = tri_vertices[k]
        p1 = tri_vertices[k+1]
        t = np.linspace(0, 1, seg_sizes[k], endpoint=False)
        tri.append((1 - t)[:, None] * p0 + t[:, None] * p1)
    tri = np.vstack(tri)

    pts = (1 - a) * tri + a * circle

    codes = np.full(len(pts), MplPath.LINETO, dtype=np.uint8)
    codes[0] = MplPath.MOVETO
    verts = np.vstack([pts, pts[0]])
    codes = np.concatenate([codes, [MplPath.CLOSEPOLY]])
    return MplPath(verts, codes)


def plot_multi_event_rows_with_survival_connectors(
    df: pd.DataFrame,
    combination_col="combination",
    turn_col="turn",
    survival_col="survival_pct",
    consumption_col="consumption",
    shape_col="beyond-merit consumers",
    threshold_col="survivors_threshold",
    max_turn=100,
    title="Fake data: multiple events per combination + connectors by survival %",
    figsize=(14, 9),
    order_threshold=50,
    s=220,
    connector_alpha=0.18,
    connector_lw=0.8,
    label_y='Consumption',
    label_z='Beyond Merit Consumers (%)',
    fig_file_name='multilevelrow.png',
    orderit=True,
    row_order=None,
    color_range=None,
    shape_range=None,
):
    """
    One row per combination, one marker per survival threshold (x = turn at which the threshold is reached).
    Marker colour = consumption_col, marker shape = shape_col.
    row_order:   list of combinations fixing the order of the rows (bottom to top); None = order by the
                 turn at order_threshold (later turn = lower row).
    color_range: (vmin, vmax) of the colour scale; None = range of this figure's data.
    shape_range: (low, high) of the shape scale; None = 5th and 95th percentiles of this figure's data.
    Pass the same row_order, color_range and shape_range to figures that must be compared.
    """
    d = df.copy()
    d[threshold_col] = pd.to_numeric(d[threshold_col], errors="coerce")
    d[turn_col] = pd.to_numeric(d[turn_col], errors="coerce")

    # one row per combination, ordered by the turn at order_threshold
    order_df = (
        d.loc[d[threshold_col].eq(order_threshold), [combination_col, turn_col]]
        .groupby(combination_col, as_index=False)[turn_col].min()  # should be unique anyway
        .sort_values(turn_col, ascending=False)  # later turn = more robust = higher rank
    )

    ordered_combinations = order_df[combination_col].tolist()

    # keep combinations that lack order_threshold (appended after the others)
    all_combos = d[combination_col].dropna().unique().tolist()
    if row_order is not None:
        ordered_combinations = [c for c in row_order if c in all_combos]
    missing = [c for c in all_combos if c not in ordered_combinations]
    ordered_combinations = ordered_combinations + missing
    # apply ordering
    d[combination_col] = pd.Categorical(d[combination_col], categories=ordered_combinations, ordered=True)
    d = d.sort_values(combination_col)

    combos = d[combination_col].cat.categories.tolist()

    y_map = {c: i for i, c in enumerate(combos)}
    d["_y"] = d[combination_col].astype(str).map(y_map).astype(float)
    d["_x"] = d[turn_col].astype(float)

    # White→black color scale for consumption
    cons = d[consumption_col].to_numpy(float)
    if len(cons)<2:
        print(f'not enough consumption columns for {fig_file_name}')
        return
    if color_range is None:
        color_range = (np.nanmin(cons), np.nanmax(cons))
    norm_c = mcolors.Normalize(vmin=color_range[0], vmax=color_range[1])
    cmap = plt.cm.Greys

    # shape_col -> morph parameter

    ext = pd.to_numeric(d[shape_col], errors="coerce").to_numpy(float)
    if shape_range is None:
        shape_range = (np.nanpercentile(ext, 5), np.nanpercentile(ext, 95))  # robust min and max (avoid outliers)
    lo, hi = shape_range


    fig, ax = plt.subplots(figsize=figsize)
    ax.set_yticks(range(len(combos)))
    ax.set_yticklabels(combos)
    ax.set_xlim(0, max_turn)
    ax.set_ylim(-1, len(combos))
    ax.set_xlabel("Turn")
    if SHOW_TITLES:
        ax.set_title(title)

    ax.grid(axis="x", linestyle=":", alpha=0.35)
    ax.grid(axis="y", linestyle="-", alpha=0.1)

    # --- connectors: group by survival_pct and connect points in turn order
    # We do NOT connect across different survival bins.
    for combo, g in d.dropna(subset=["_x", "_y"]).groupby(combination_col, sort=False):
        g = g.sort_values("_x")
        if len(g) < 2:
            continue
        ax.plot(g["_x"].to_numpy(), g["_y"].to_numpy(),
                color="0.2", linewidth=connector_lw, alpha=connector_alpha, zorder=1)

    # --- points
    for i in range(len(d)):

        alpha = np.clip((ext[i] - lo) / (hi - lo + 1e-12), 0.0, 1.0)
        marker = _morph_triangle_to_circle(alpha)
        ax.scatter(
            d["_x"].iat[i], d["_y"].iat[i],
            s=s,
            marker=marker,
            c=[cmap(norm_c(cons[i]))],
            edgecolors="black",
            linewidths=0.6,
            alpha=0.95,
            zorder=3,
        )

    # colorbar
    sm = plt.cm.ScalarMappable(norm=norm_c, cmap=cmap)
    sm.set_array([])
    cbar = fig.colorbar(sm, ax=ax, fraction=0.035, pad=0.02)
    cbar.set_label(f"{label_y}")

    # shape legend
    levels = [0.0, 0.5, 1.0]

    # reference values of the shape scale, which is continuous between lo and hi
    percent = label_z.endswith("(%)")
    unit = "%" if percent else ""
    digits = 0 if percent else 1
    labels = [
        f"{'' if percent and lo == 0 else '≤ '}{lo:.{digits}f}{unit}",
        f"{(lo + hi) / 2:.{digits}f}{unit}",
        f"≥ {hi:.{digits}f}{unit}",
    ]
    shape_title = label_z.replace(" (%)", "")
    shape_title = shape_title[0].upper() + shape_title[1:]

    handles = [
        Line2D(
            [0], [0],
            marker=_morph_triangle_to_circle(lv),
            linestyle="None",
            markersize=12,
            markerfacecolor="white",
            markeredgecolor="black",
            label=lab
        )
        for lv, lab in zip(levels, labels)
    ]


    # connector legend handle

    ax.legend(handles=handles, frameon=False, title=shape_title)
    fig.tight_layout()
    fig.savefig(fig_file_name, dpi=300)
    plt.close(fig)
    return fig, ax


# ------- run ----------------------------------------------------------------------------------------------------------
run_figures = True
run_time_series = True
if run_figures:
    BASE_DIR = Path(".").resolve()
    directory_adapt = Path(results_dir) / "adaptive_consumption"
    directories = [Path(results_dir), directory_adapt] if not skip_non_adaptive_consumption else [directory_adapt]

    def plot_folder(*parts):
        """Folder figures_dir/<plot type>/...: one folder per type of figure, created if missing."""
        folder = Path(figures_dir).joinpath(*parts)
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    # index of Bova by turn and at the last turn (inequality_ors_by_turn.csv and inequality_ors_last_turn.csv,
    # rebuilt only when the results are newer)
    print('index of Bova (inequality)')
    ORS_BY_TURN, ORS_LAST = build_inequality_ors_by_turn(results_dir, n_players_base)

    # general --------------------------------
    print('general')

    # summary

    # threshold figures --------------------------------
    # For survival and for inclusion, and for each figure type: one folder with the whole set of combinations
    # (all_consumption.png) and one file per consumption type. The files of the same type share colour scale, shape
    # scale and row order, so they can be compared; the whole-set figure uses the same colour and shape scales.
    order_threshold = 25           # rows ordered by the turn at which the indicator falls to 25%
    kept_thresholds = [25, 50]     # thresholds shown in the figures
    consumption_types = consumption_modalities
    beyond_merit_scale = (0, 50)   # shape scale of beyond-merit consumers (%): legend at 0, 25 and 50

    # (folder suffix, colour column, colour label, shape column, shape label, part of the title)
    threshold_figures = [
        ('consumption_beyond_merit', 'average_effective_consumption_mean', 'Effective consumption',
         'beyond-merit consumers_mean', 'beyond-merit consumers (%)',
         'effective consumption (shade) and beyond-merit consumers (shape)'),
        ('productivity_beyond_merit', 'average_k_survivors_mean', 'Productivity (K)',
         'beyond-merit consumers_mean', 'beyond-merit consumers (%)',
         'productivity (shade) and beyond-merit consumers (shape)'),
        ('consumption_productivity', 'average_effective_consumption_mean', 'Effective consumption',
         'average_k_survivors_mean', 'productivity (K)',
         'effective consumption (shade) and productivity (shape)'),
    ]

    # sources: survival from all_sheets_by_survivor_thresholds.csv; inclusion for each threshold of
    # plot_inclusion_thresholds from the turn statistics (columns included_pct_x50_mean, ...)
    # (measure in titles, folder name of the measure, sub-folder or None, table)
    threshold_sources = []
    survival_thresholds_path = f'{results_dir}/all_sheets_by_survivor_thresholds.csv'
    if os.path.exists(survival_thresholds_path):
        threshold_sources.append(('survival', 'survival', None, pd.read_csv(survival_thresholds_path, sep=';')))
    else:
        print(f'survival threshold figures skipped: {survival_thresholds_path} not found')
    for z in plot_inclusion_thresholds:
        table = thresholds_from_turn_stats(directory_adapt, f'included_pct_{inclusion_tag(z)}_mean', [0, 25, 50, 75, 100])
        if table.empty:
            print(f'inclusion threshold figures skipped for lambda = {lambda_text(z)}: no column')
            continue
        threshold_sources.append((f'inclusion (λ = {lambda_text(z)})', 'inclusion', f'lambda_{lambda_text(z)}', table))

    for measure, measure_folder, sub_folder, thresholds_df in threshold_sources:
        thresholds_df = thresholds_df.loc[
            thresholds_df['survivors_threshold'].isin(kept_thresholds)
            & thresholds_df['consumption_modality'].isin(consumption_types)
        ].copy()
        if thresholds_df.empty:
            continue
        thresholds_df['combination'] = (thresholds_df['buyer_modality'].map(rule_name) + ', '
                                        + thresholds_df['seller_modality'].map(rule_name))
        thresholds_df['combination_with_consumption'] = (thresholds_df['combination'] + ', '
                                                         + thresholds_df['consumption_modality'].map(rule_name))

        # common row order for the per-consumption files: mean turn at order_threshold across consumption types
        common_row_order = (
            thresholds_df.loc[thresholds_df['survivors_threshold'].eq(order_threshold)]
            .groupby('combination')['turn_at_threshold'].mean()
            .sort_values(ascending=False)
            .index.tolist()
        )

        for suffix, color_col, color_label, shape_col, shape_label, title_part in threshold_figures:
            folder_name = f'{measure_folder}_thresholds_{suffix}'
            title = f'Turn at which {measure} falls to 50% and 25% of initial agents: {title_part}'
            folder = plot_folder(folder_name) if sub_folder is None else plot_folder(folder_name, sub_folder)
            color_values = pd.to_numeric(thresholds_df[color_col], errors='coerce')
            shape_values = pd.to_numeric(thresholds_df[shape_col], errors='coerce')
            common_scales = dict(
                color_range=(np.nanmin(color_values), np.nanmax(color_values)),
                shape_range=(beyond_merit_scale if shape_col == 'beyond-merit consumers_mean'
                             else (np.nanpercentile(shape_values, 5), np.nanpercentile(shape_values, 95))),
            )
            common_settings = dict(
                turn_col='turn_at_threshold', survival_col='survivors_at_threshold',
                consumption_col=color_col, shape_col=shape_col,
                label_y=color_label, label_z=shape_label,
                max_turn=n_turns, s=400, connector_alpha=0.18, connector_lw=0.8,
                order_threshold=order_threshold, **common_scales,
            )

            # whole set: one row per buyer, seller and consumption type
            n_rows = thresholds_df['combination_with_consumption'].nunique()
            plot_multi_event_rows_with_survival_connectors(
                thresholds_df, combination_col='combination_with_consumption',
                title=f'{title}\nAll consumption rules', figsize=(14, max(7, 0.22 * n_rows)),
                fig_file_name=str(folder / 'all_consumption.png'), **common_settings)

            # one file per consumption type, same row order in all files
            for con_mod in consumption_types:
                df_con = thresholds_df.loc[thresholds_df['consumption_modality'] == con_mod]
                if df_con.empty:
                    print(f'{folder_name}: no rows for consumption {con_mod}')
                    continue
                plot_multi_event_rows_with_survival_connectors(
                    df_con, combination_col='combination', row_order=common_row_order,
                    title=f'{title}\nConsumption: {rule_name(con_mod)}', figsize=(14, 7),
                    fig_file_name=str(folder / f'{con_mod}.png'), **common_settings)

    # matrices of the turn at which survival or inclusion falls to 75% and 50% of the initial agents
    for measure, measure_folder, sub_folder, thr_df in threshold_sources:
        for thr in (75, 50):
            sel = thr_df.loc[thr_df['survivors_threshold'].eq(thr)].copy()
            # when the threshold is never reached the export keeps the last turn: shown as n.r. (not reached)
            sel['turn_reached'] = sel['turn_at_threshold'].where(sel['survivors_at_threshold'] <= thr)
            for cm in consumption_modalities:
                sel_cm = sel.loc[sel['consumption_modality'] == cm]
                if sel_cm.empty:
                    continue
                plot_seller_buyer_matrix(
                    df=sel_cm, value_col='turn_reached', order_by='turn_at_threshold',
                    title=f'Turn at which {measure} falls to {thr}% of initial agents\n'
                          f'Consumption: {rule_name(cm)} (n.r. = not reached by turn {n_turns})',
                    out_png=str((plot_folder(f'matrix_{measure_folder}_turn_to_{thr}') if sub_folder is None
                                 else plot_folder(f'matrix_{measure_folder}_turn_to_{thr}', sub_folder)) / f'{cm}.png'),
                    dpi=300, nan_text='n.r.')

    for directory in directories:
        try:
            paths=[directory / 'all_simulation_results.csv',
                   f'{results_dir}/all_simulation_turn25_stats.csv',
                   f'{results_dir}/all_simulation_turn50_stats.csv',
                   f'{results_dir}/all_simulation_turn100_stats.csv']
            for path in paths:
                turn_tags = {str(paths[0]): 'final', paths[1]: 'turn25', paths[2]: 'turn50', paths[3]: 'turn100'}
                turn_tag = turn_tags[str(path)]

                print(f'----- directory: {path}')
                if not os.path.exists(path):
                    print(f'path missing {path}')
                    continue
                # results without adaptive consumption (only when skip_non_adaptive_consumption is False)
                non_adaptive_tag = '' if directory == directory_adapt else '_non_adaptive'

                df = pd.read_csv(path, sep=";")
                # index of Bova: at the last turn of each repetition (final) or at the turn of the file
                if turn_tag == 'final':
                    ors_at = ORS_LAST
                else:
                    ors_at = ORS_BY_TURN.loc[ORS_BY_TURN['turn'] == int(turn_tag.replace('turn', ''))] \
                        if not ORS_BY_TURN.empty else ORS_BY_TURN
                if not ors_at.empty:
                    df = df.drop(columns=[x for x in ORS_COLS if x in df.columns]).merge(
                        ors_at[KEYS + ORS_COLS], on=KEYS, how='left')

                print('general')  # --------------------------------

                group_cols = ["seller_modality", "buyer_modality", "consumption_modality"]
                df["survivors_pct"] = df["survivors_count_mean"] / n_players * 100

                # -----------------------------------

                for cm in consumption_modalities:
                    df_cm = df[df["consumption_modality"] == cm].copy()
                    if df_cm.empty:
                        print(f"Skipping consumption_modality={cm}: no rows")
                        continue

                    cm_tag = str(cm).replace(" ", "_").replace("/", "_")
                    turn_label = {'final': 'final turn', 'turn25': 'turn 25', 'turn50': 'turn 50',
                                  'turn100': 'turn 100'}[turn_tag]
                    cons_label = f'Consumption: {rule_name(cm)}'

                    # one folder per plot type; file name = turn and consumption type
                    file_name = f'{turn_tag}_{cm_tag}{non_adaptive_tag}.png'
                    print(f"making plots for consumption_modality={cm} ({turn_tag})")

                    plot_seller_buyer_matrix(
                        df=df_cm,
                        value_col="survivors_pct",
                        title=f"Survival at {turn_label} (% of initial agents)\n{cons_label}",
                        out_png=str(plot_folder('matrix_survival') / file_name),
                        dpi=300,
                        vmax=100, vmin=0
                    )
                    for z in plot_inclusion_thresholds:
                        incl_col = f'included_pct_{inclusion_tag(z)}_mean'
                        if incl_col in df_cm.columns:
                            plot_seller_buyer_matrix(
                                df=df_cm,
                                value_col=incl_col,
                                title=f"Inclusion (λ = {lambda_text(z)}) at {turn_label} (% of initial agents)\n{cons_label}",
                                out_png=str(plot_folder('matrix_inclusion', f'lambda_{lambda_text(z)}') / file_name),
                                dpi=300,
                                vmax=100, vmin=0
                            )
                    # inequality: index of Bova (1 - O_rs), survivors and all agents with exited agents at zero
                    for ineq_col, ineq_folder, ineq_label in (
                            ('inequality_ors_mean', 'matrix_inequality_survivors', 'Income inequality among survivors'),
                            ('inequality_ors_all_mean', 'matrix_inequality_all',
                             'Income inequality, all agents (exited at zero income)')):
                        if ineq_col in df_cm.columns:
                            plot_seller_buyer_matrix(
                                df=df_cm,
                                value_col=ineq_col,
                                title=f"{ineq_label} (1 - O_rs) at {turn_label}\n{cons_label}",
                                out_png=str(plot_folder(ineq_folder) / file_name),
                                dpi=300,
                                vmax=1, vmin=0,
                                fmt=lambda v: '' if pd.isna(v) else f'{v:.2f}',
                                nan_text='-'
                            )
                    plot_seller_buyer_matrix(
                        df=df_cm,
                        value_col="average_k_survivors_mean",
                        title=f"Average productivity of survivors (K) at {turn_label}\n{cons_label}",
                        out_png=str(plot_folder('matrix_productivity') / file_name),
                        dpi=300
                    )
                    plot_seller_buyer_matrix(
                        df=df_cm,
                        value_col="average_income_survivors_mean",
                        title=f"Average income of survivors at {turn_label}\n{cons_label}",
                        out_png=str(plot_folder('matrix_income') / file_name),
                        dpi=300
                    )

                    plot_seller_buyer_matrix(
                        df=df_cm,
                        value_col="average_effective_consumption_mean",
                        title=f"Average effective consumption of survivors at {turn_label}\n{cons_label}",
                        out_png=str(plot_folder('matrix_consumption') / file_name),
                        dpi=300
                    )

                    plot_survival_pct_with_k(
                        df=df_cm,
                        title=f"Survival (fill) and productivity of survivors (border) at {turn_label}\n{cons_label}",
                        initial_players=n_players,
                        out_png=str(plot_folder('survival_vs_productivity') / file_name),
                        dpi=300
                    )
                    for z in plot_inclusion_thresholds:
                        incl_col = f'included_pct_{inclusion_tag(z)}_mean'
                        if incl_col in df_cm.columns:
                            plot_survival_pct_with_k(
                                df=df_cm,
                                title=f"Inclusion, λ = {lambda_text(z)} (fill) and productivity of survivors (border) "
                                      f"at {turn_label}\n{cons_label}",
                                initial_players=n_players,
                                variable_x=incl_col, label_x="Inclusion (%)", order_by=incl_col,
                                out_png=str(plot_folder('inclusion_vs_productivity', f'lambda_{lambda_text(z)}')
                                            / file_name),
                                dpi=300
                            )

                    try:
                        plot_survival_pct_with_k(
                            df=df_cm,
                            title='',
                            initial_players=n_players,
                            variable_x="delta_survivors_count_mean",
                            label_x="Change in survivors since turn 0",
                            variable_y="delta_beyond-merit consumers_mean",
                            label_y="Change in beyond-merit consumers since turn 0 (pp)",
                            out_png=str(plot_folder('delta_survival_vs_delta_beyond_merit') / file_name),
                            dpi=300
                        )

                        plot_survival_pct_with_k(
                            df=df_cm,
                            title='',
                            initial_players=n_players,
                            variable_x="delta_survivors_count_mean",
                            label_x="Change in survivors since turn 0",
                            variable_y="beyond-merit consumers_mean",
                            label_y="Beyond-merit consumers (%)",
                            out_png=str(plot_folder('delta_survival_vs_beyond_merit') / file_name),
                            dpi=300
                        )

                        plot_survival_pct_with_k(
                            df=df_cm,
                            title='',
                            initial_players=n_players,
                            variable_x="delta_survivors_count_mean",
                            label_x="Change in survivors since turn 0",
                            variable_y="delta_average_k_survivors_mean",
                            label_y="Change in average productivity since turn 0",
                            out_png=str(plot_folder('delta_survival_vs_delta_productivity') / file_name),
                            dpi=300
                        )

                    except:
                        pass

                    try:


                        plot_survival_pct_with_k(
                            df=df_cm,
                            title='',
                            initial_players=n_players,
                            variable_x="survivors_count_OLSB1_mean",
                            label_x="Trend in survivors (OLS slope per turn)",
                            variable_y="average_k_survivors_OLSB1_mean",
                            label_y="Trend in average productivity (OLS slope per turn)",
                            out_png=str(plot_folder('ols_survival_vs_productivity') / file_name),
                            dpi=300
                        )

                        plot_survival_pct_with_k(
                            df=df_cm,
                            title='',
                            initial_players=n_players,
                            variable_x="survivors_count_OLSB1_mean",
                            label_x="Trend in survivors (OLS slope per turn)",
                            variable_y="average_income_survivors_OLSB1_mean",
                            label_y="Trend in average income (OLS slope per turn)",
                            out_png=str(plot_folder('ols_survival_vs_income') / file_name),
                            dpi=300
                        )

                        plot_survival_pct_with_k(
                            df=df_cm,
                            title='',
                            initial_players=n_players,
                            variable_x="survivors_count_OLSB1_mean",
                            label_x="Trend in survivors (OLS slope per turn)",
                            variable_y="average_effective_consumption_OLSB1_mean",
                            label_y="Trend in average effective consumption (OLS slope per turn)",
                            out_png=str(plot_folder('ols_survival_vs_consumption') / file_name),
                            dpi=300
                        )

                        # ln ----
                        plot_survival_pct_with_k(
                            df=df_cm,
                            title='',
                            initial_players=n_players,
                            variable_x="survivors_count_OLSB1_mean",
                            label_x="Trend in survivors (OLS slope per turn)",
                            variable_y="average_k_survivors_OLSB1_mean",
                            label_y="Trend in average productivity (OLS slope per turn)",
                            out_png=str(plot_folder('ols_survival_vs_log_productivity') / file_name),
                            dpi=300,
                            ln_y=True
                        )

                        plot_survival_pct_with_k(
                            df=df_cm,
                            title='',
                            initial_players=n_players,
                            variable_x="survivors_count_OLSB1_mean",
                            label_x="Trend in survivors (OLS slope per turn)",
                            variable_y="average_income_survivors_OLSB1_mean",
                            label_y="Trend in average income (OLS slope per turn)",
                            out_png=str(plot_folder('ols_survival_vs_log_income') / file_name),
                            dpi=300, ln_y=True
                        )

                        plot_survival_pct_with_k(
                            df=df_cm,
                            title='',
                            initial_players=n_players,
                            variable_x="survivors_count_OLSB1_mean",
                            label_x="Trend in survivors (OLS slope per turn)",
                            variable_y="average_effective_consumption_OLSB1_mean",
                            label_y="Trend in average effective consumption (OLS slope per turn)",
                            out_png=str(plot_folder('ols_survival_vs_log_consumption') / file_name),
                            dpi=300, ln_y=True
                        )
                    except:
                        pass


        except ImportError as e:
            print(e)


    # time series of the results
    if run_time_series:
        print('making time series') # -------------------------------------
        print(os.curdir)
        for s_mod in seller_modalities:
            time_series_folder = str(plot_folder('time_series', s_mod)) + os.sep
            for b_mod in buyer_modalities:
                for c_mod in consumption_modalities:
                    if not skip_non_adaptive_consumption:
                        path_result1 = os.path.join(directories[0],
                                                    f"simulation_results_turn_stats_seller_{s_mod}_buyer_{b_mod}_cons_{c_mod}.csv")
                        path_result2 = os.path.join(directories[1],
                                                    f"simulation_results_turn_stats_seller_{s_mod}_buyer_{b_mod}_cons_{c_mod}.csv")
                        if os.path.exists(path_result2):
                            time_series_plot(None, path_result2,
                                             time_series_folder,
                                             None,
                                             'Time Series')

                        if os.path.exists(path_result1) and os.path.exists(path_result2):
                            time_series_plot(path_result1, path_result2, str(plot_folder('time_series_non_adaptive_comparison', s_mod)) + os.sep,
                                             'Without Adaptive Consumption', 'Adaptive Consumption')
                        else:
                            print(path_result1)
                    else:
                        path_result2 = os.path.join(directories[0],
                                                    f"simulation_results_turn_stats_seller_{s_mod}_buyer_{b_mod}_cons_{c_mod}.csv")

                        if os.path.exists(path_result2):
                            time_series_plot(None, path_result2,
                                             time_series_folder,
                                             None,
                                             'Time Series')
                            print(f'{s_mod} & {b_mod} & {c_mod}')


print('done')

