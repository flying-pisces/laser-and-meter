from typing import List, Tuple, Union, Set

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scipy
from lmfit import Model
from lmfit.models import ConstantModel, LinearModel
from matplotlib.ticker import EngFormatter, FuncFormatter, NullFormatter
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.pnrd_iv import _find_sc_branch_bounds
from maskhub.analysis_functions.measurement.utils import (
    extract_common_metadata,
    measurement_to_dataframe,
    metadata_header_str,
    stringify,
)
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png,
)
from maskhub.models import Analysis


def _erf(x, center, width):
    """erf (actually CDF for Gaussian)"""
    return scipy.stats.norm(loc=center, scale=width).cdf(x)


def _make_weights(cps, cps_err, *, frac=0.5, boost=3.0):
    """
    Build weights starting from 1/cps_err and multiplying points with
    cps >= frac * max(cps) by an extra factor.

    NOTE: lmfit weights act as 1/sigma in least squares: residual term is (w * r)^2.
    So multiplying weights by `g` increases influence ≈ g^2.
    If you want ~3x influence in the loss, use boost=sqrt(3).
    """
    y = np.asarray(cps, float)
    err = np.maximum(np.asarray(cps_err, float), 1e-3)

    w = 1.0 / err

    thr = frac * np.nanmax(y) if y.size else 0.0
    hi = y >= thr

    w *= np.where(hi, boost, 1.0)

    # keep numerics sane (optional but recommended)
    med = np.median(w[w > 0])
    if med > 0:
        w /= med
    w = np.clip(w, 1e-3, 1e3)  # soften outliers
    return w


def _fit_single_erf(erf_model, bias, cps, cps_err, erf_params, *, threshold_points_buffer=2, weight_frac=False):
    """
    Two-stage fit for a single-erf model:
      1) global search with differential_evolution
      2) local refine with least_squares (robust loss optional)

    Returns: lmfit.ModelResult
    """
    x = np.asarray(bias, float)
    y = np.asarray(cps, float)
    w = 1.0 / np.maximum(np.asarray(cps_err, float), 1e-3)

    # Clean + sort
    m = np.isfinite(x) & np.isfinite(y) & np.isfinite(w)
    x, y, w = x[m], y[m], w[m]
    if x.size == 0:
        raise ValueError("No valid data points for erf fit")

    order = np.argsort(x)
    x, y, w = x[order], y[order], w[order]

    # Heuristic center guess from steepest change
    if x.size >= 3:
        d = np.diff(y)
        k = int(np.argmin(d)) if np.any(np.isfinite(d)) else x.size // 2
        x0_guess = float(x[min(max(k, 0), x.size - 1)])
    else:
        x0_guess = float(np.median(x))

    # Use a copy so we don’t mutate caller’s params
    pars = erf_params.copy()

    # Try to set reasonable bounds/inits if common names exist
    xr = np.percentile(x, 75) - np.percentile(x, 25)
    yr = np.ptp(y) if np.ptp(y) > 0 else 1.0

    pars["center"].set(value=x0_guess, min=np.min(x) - 2 * xr, max=np.max(x) + 2 * xr)
    default_w = 0.2 * xr if xr > 0 else max(np.std(x), 1.0)
    pars["width"].set(value=max(pars["width"].value or default_w, 1e-12), min=1e-12, max=10 * (xr if xr > 0 else default_w))
    pars["c"].set(value=pars["c"].value or float(np.median(y)), min=np.min(y) - 5 * yr, max=np.max(y) + 5 * yr)

    # If too few points for number of varying params, freeze a couple
    M = x.size
    N = sum(p.vary for p in pars.values())
    if M <= N + threshold_points_buffer:
        # Prefer to keep center; freeze width and offset
        for nm in ("width", "c"):
            if nm in pars:
                pars[nm].set(vary=False)
        N = sum(p.vary for p in pars.values())

    if weight_frac:
        w = _make_weights(cps, cps_err, frac=0.5, boost=3.0)

    # 1) Global search
    fit_global = erf_model.fit(
        y,
        x=x,
        params=pars,
        weights=w,
        method="differential_evolution",
        max_nfev=4000,
        fit_kws={"seed": 42},
        nan_policy="omit",
    )

    # 2) Local refine (robust)
    fit_refined = erf_model.fit(
        y,
        x=x,
        params=fit_global.params,
        weights=w,
        method="least_squares",
        max_nfev=10000,
        fit_kws={"loss": "soft_l1", "f_scale": 1.0},
        nan_policy="omit",
    )

    return fit_refined


def _fit_pcr(bias, cps, cps_err):
    erf_model = ConstantModel() * Model(_erf)
    erf_params = erf_model.make_params(
        center=bias[np.argmax(np.gradient(cps))],
        width=np.std(bias) / 10,
        c=cps.max(),
    )
    for name in erf_params:
        erf_params[name].min = 0

    erf_fit = _fit_single_erf(erf_model, bias, cps, cps_err, erf_params)

    model = ConstantModel() * Model(_erf, prefix="A_") * Model(_erf, prefix="B_")
    paramsA, paramsB = erf_fit.params.copy(), erf_fit.params.copy()
    paramsB["center"].value = erf_fit.params["center"].value - erf_fit.params["width"] / 2
    paramsA["center"].value = erf_fit.params["center"].value + erf_fit.params["width"] / 2
    paramsB["center"].min = paramsB["center"].value - erf_fit.params["width"]
    paramsB["center"].max = paramsB["center"].value + erf_fit.params["width"]
    paramsA["center"].min = paramsA["center"].value - erf_fit.params["width"]
    paramsA["center"].max = paramsA["center"].value + 3 * erf_fit.params["width"]
    for params in [paramsA, paramsB]:
        params["width"].min = erf_fit.params["width"] / 4
        params["width"].max = erf_fit.params["width"] * 2
    for name in erf_fit.params:
        if name == "c":
            continue
        paramsA[name].name = "A_" + name
        paramsB[name].name = "B_" + name
    params = paramsA + paramsB
    params.add(erf_params["c"])

    for name, p in params.items():
        if p.vary:
            if p.min is None or not np.isfinite(p.min):
                p.min = max(1e-6, p.value * 0.1)  # avoid 0 if value is small
            if p.max is None or not np.isfinite(p.max):
                p.max = p.value * 10 if p.value != 0 else 1.0

    fit = model.fit(
        cps,
        x=bias,
        params=params,
        weights=1 / np.maximum(cps_err, 1e-3),
        method="differential_evolution",
        max_nfev=5000,
        fit_kws={"seed": 42},
    )

    if len(cps) >= 5:
        fit_refined = model.fit(
            cps,
            x=bias,
            params=fit.params,  # use output from global fit
            weights=1 / np.maximum(cps_err, 1e-3),
            method="leastsq",
        )
        return fit_refined, erf_fit
    else:
        return fit, erf_fit


def _interpolate_crossing(x0, x, y):
    """Like np.interp around the first crossing of x > x0 (no global monotonicity assumed).
    Always returns a Python float (or np.nan if no finite data)."""
    # Ensure scalar x0 and Python float output
    x0 = float(np.asarray(x0).reshape(()))  # collapses 0-d/1-d to scalar

    mask = np.isfinite(x) & np.isfinite(y)
    if not np.any(mask):
        return float("nan")

    x_, y_ = x[mask], y[mask]

    # Edge cases: all x on one side of x0
    if np.all(x_ > x0):
        return float(y_[0])
    if np.all(x_ < x0):
        return float(y_[-1])

    # First index where x_ > x0 (in original order)
    idx_cross = int(np.argmax(x_ > x0))  # guaranteed to exist due to checks above

    # Use the neighbor just before and the crossing point; guard bounds
    i0 = max(idx_cross - 1, 0)
    i1 = idx_cross

    # If x_[i0] == x_[i1], fall back to the y at that point
    if x_[i0] == x_[i1]:
        return float(y_[i1])

    # Interpolate with the two local points
    val = np.interp(x0, x_[[i0, i1]], y_[[i0, i1]])
    return float(val)


def _find_dcr_limit_V(df_dark, dcr_budget_cps):
    """Interpolates between the points where the DCR limit is crossed.  Uses log scale to account for exp. growth."""
    return _interpolate_crossing(
        dcr_budget_cps,
        df_dark.count_rate_measured_cps.values - df_dark.count_rate_measured_cps.iloc[:10].mean() + 1,
        df_dark.voltage_source_V.values,
    )


# def _generate_v_to_i(df):
#     """Perform a linear fit to correlate V and I."""
#     fit = LinearModel().fit(df.current_measure_A, x=df.voltage_source_V)
#     return lambda v: fit.eval(x=v), fit


def _generate_v_to_i(df):
    mask = np.isfinite(df.voltage_source_V) & np.isfinite(df.current_measure_A)
    x = df.voltage_source_V.to_numpy()[mask]
    y = df.current_measure_A.to_numpy()[mask]

    if x.size < 2:
        raise ValueError("Not enough finite points to fit V→I.")

    fit = LinearModel().fit(y, x=x)
    m = float(fit.params["slope"].value)
    b = float(fit.params["intercept"].value)

    def v_to_i(v):
        v_arr = np.asarray(v)
        out = m * v_arr + b
        if np.isscalar(v):
            return float(np.asarray(out).reshape(()))
        return out

    return v_to_i, fit


def _get_switching_current_iv(df):
    """Gets the switching current from using the same function as the iv analysis."""
    vcol = next(iter({"voltage_snspd_measure_V", "voltage_detector_measure_V"} & set(df.columns)))
    i_ = df.current_measure_A.values - df.current_measure_A.min()
    v_ = df[vcol].values - df[vcol].min()
    (_, i_sw_), scb_figs, _ = _find_sc_branch_bounds(
        np.concatenate([-i_, i_]), np.concatenate([-v_, v_]), fit_bound_i=df.current_measure_A.median()
    )

    i_sw = i_sw_ + df.current_measure_A.min()

    fig, (ax1, ax2) = plt.subplots(2, 1, sharex=True)
    ax2.set_xlabel("Bias current")
    ax1.set_ylabel("CPS")
    ax2.set_ylabel("Voltage")
    ax2.xaxis.set_major_formatter(EngFormatter("A"))
    ax2.yaxis.set_major_formatter(EngFormatter("V"))
    ax1.plot(df.current_measure_A, df.count_rate_measured_cps)
    ax2.plot(df.current_measure_A, df[vcol])
    ax1.axvline(i_sw, ls="--", color="k")
    ax2.axvline(i_sw, ls="--", color="k")

    figs = {"switching_current_iv": fig}
    if "low_R_branch" in scb_figs:
        figs["low_R_branch"] = scb_figs["low_R_branch"]

    return i_sw, figs


def _get_switching_current(df, *, threshold=0.10):
    """
    Find the first relative decrease > threshold and return the value
    just before the drop (i[k] where the drop is between k and k+1).
    """
    i_ = np.asarray(df.current_measure_A.values, dtype=float)

    prev = i_[:-1]
    nxt = i_[1:]
    denom = np.maximum(np.abs(prev), 1e-12)
    rel_drop = np.where(nxt < prev, (prev - nxt) / denom, 0.0)

    idxs = np.flatnonzero(rel_drop > threshold)
    idx = int(idxs[0]) if idxs.size else -1

    # Optional diagnostic plot (relative drops)
    fig, ax = plt.subplots(figsize=(6.4, 4.8), constrained_layout=True)
    ax.set_xlabel("Sample index (k for transition k→k+1)")
    ax.set_ylabel("Relative drop ΔI/|I_k|")
    x = np.arange(rel_drop.size)
    if idx >= 0:
        ax.plot(x[:idx], rel_drop[:idx])
        ax.plot(x[idx:], rel_drop[idx:])
        ax.axvline(idx, linestyle="--")
        ax.annotate(f"drop={rel_drop[idx]:.2}%", xy=(idx, rel_drop[idx]), xytext=(5, 5), textcoords="offset points")
    else:
        ax.plot(x, rel_drop)
    figs = {"switching_current": fig}

    if idx >= 0:
        i_sw = float(i_[idx])  # <-- last value before the drop
        return i_sw, idx, figs
    else:
        i_sw, figs2 = _get_switching_current_iv(df)
        return i_sw, -1, {**figs, **figs2}


def _generate_pcr_fig(
    df_dark,
    df_bright,
    dcr_limit_V,
    pcr_fit,
    v_to_i,
    dcr_budget_cps,
    i_sw,
    i_sw_dark,
    rel_current_switch_decrease_with_light,
    bias_f,
    pcr_f,
    fit_name,
    efficiency_at_dc_budget,
    efficiency_at_bias_filter,
    pcr_bias_filter_A,
    pcr_fit_smap_error,
    pcr_fit_smap_error_99p9_per,
    smap_error_last_point_off_per,
    dcr_max,
    relative_counts_change_last_500nA,
    log_slope_pcr_A,
    x_slope,
    y_slope,
    x_log_slope,
    y_log_slope,
    points_for_slope,
):
    fig, (ax_legend, ax, ax_log) = plt.subplots(
        1,
        3,
        figsize=(13.5, 5.0),
        gridspec_kw={
            "width_ratios": [3, 6, 6],
            "wspace": 0.15,  # <-- smaller number = less distance
        },
    )
    fig.subplots_adjust(left=0.05, right=0.95, top=0.8, bottom=0.05, wspace=0.2)
    # Share x between the two data axes only
    ax_log.sharex(ax)
    # keep subplots square
    ax.set_box_aspect(1)
    ax_log.set_box_aspect(1)
    # common plotting — only add labels on the *linear* axis so the legend is clean

    for axis in (ax, ax_log):
        axis.set_xlabel("$I_{bias}$")
        if axis == ax:
            axis.set_ylabel("Count rate (cps)")
        axis.xaxis.set_major_formatter(EngFormatter("A"))

        add_labels = axis is ax  # labels only on the left plot

        axis.plot(v_to_i(df_dark.voltage_source_V), df_dark.count_rate_measured_cps, ".-", label=("Dark counts" if add_labels else None))
        axis.plot(
            v_to_i(df_bright.voltage_source_V), df_bright.count_rate_measured_cps, ".-", label=("Bright counts" if add_labels else None)
        )
        axis.plot(v_to_i(bias_f), pcr_f, ".-", label=("(Bright-dark) filtered for fit" if add_labels else None))

        label_str = f"DCR budget [{1e-3 * dcr_budget_cps}k]: {v_to_i(dcr_limit_V) / 1e-6:.1f}uA"
        if dcr_max < dcr_budget_cps:
            label_str += f"\n>max_dcr={1e-3 * dcr_max:.1f}k"
        axis.axvline(v_to_i(dcr_limit_V), ls="--", c="k", label=(label_str if add_labels else None))

        label_str = (
            fit_name
            + " fit\n"
            + f"IDE: {100 * efficiency_at_dc_budget:.1f}% @budget\n"
            + f"IDE: {100 * efficiency_at_bias_filter:.1f}% @max bias filter\n"
            + f"SMAPE full: {100 * pcr_fit_smap_error:.1f}%\n"
            + f"SMAPE top 99.9% counts: {100 * pcr_fit_smap_error_99p9_per:.1f}%\n"
            + f"SMAPE last point: {100 * smap_error_last_point_off_per:.1f}%"
        )
        axis.plot(
            v_to_i(df_bright.voltage_source_V),
            pcr_fit.eval(x=df_bright.voltage_source_V),
            "k:",
            label=(label_str if add_labels else None),
        )
        axis.axvline(i_sw, ls=":", c="k", lw=1, label=(f"Switching current bright: {i_sw / 1e-6:.1f}uA" if add_labels else None))
        label_str = f"Switching current dark: {i_sw_dark / 1e-6:.1f}uA\n Relative: {rel_current_switch_decrease_with_light * 100:.1f}%"
        axis.axvline(i_sw_dark, ls="--", c="k", lw=1, label=(label_str if add_labels else None))
        axis.axvline(
            pcr_bias_filter_A,
            ls=":",
            c="lightgrey",
            lw=1,
            label=(f"Fit filter max bias current: {pcr_bias_filter_A / 1e-6:.1f}uA" if add_labels else None),
        )
        axis.axhline(pcr_fit.params["c"].value, c="k", label="100% efficiency")
        axis.set_xlim([min(v_to_i(df_dark.voltage_source_V)), max(v_to_i(df_dark.voltage_source_V))])
        axis_label = (
            f"Rel slope 500nA, {points_for_slope} points: "
            f"{relative_counts_change_last_500nA * 100:.1f}%\n"
            f"Log-Slope: {log_slope_pcr_A:.1f} dec/A"
        )
        if axis == ax:
            ax.plot(
                x_slope,
                y_slope,
                "r--",
                label=axis_label,
            )
        else:
            ax_log.plot(x_log_slope, 10**y_log_slope, "r--")

    # Linear y-axis (middle)
    bright_max = np.nanmax(pcr_f[v_to_i(bias_f) < i_sw])
    ymax = 1.2 * bright_max
    ax.set_ylim([0, ymax])

    if fit_name == "derf":
        for prefix in ["A", "B"]:
            ax.plot(
                v_to_i(df_bright.voltage_source_V),
                0.01
                * ymax
                * scipy.stats.norm(loc=pcr_fit.params[f"{prefix}_center"].value, scale=pcr_fit.params[f"{prefix}_width"].value).pdf(
                    df_bright.voltage_source_V
                ),
                c="lightgrey",
                lw=1,
            )

    # Log y-axis (right)
    ax_log.set_yscale("log")
    all_counts = np.concatenate(
        [
            df_dark.count_rate_measured_cps.values,
            df_bright.count_rate_measured_cps.values,
            pcr_f,
            pcr_fit.eval(x=df_bright.voltage_source_V),
        ]
    )
    ymax_log = 2 * np.nanmax(all_counts)
    ax_log.set_ylim([0.1, ymax_log])

    # Build the legend in the first (left) panel
    ax_legend.axis("off")
    handles, labels = ax.get_legend_handles_labels()
    # Deduplicate while preserving order
    seen = set()
    uniq = [(h, l) for h, l in zip(handles, labels) if not (l in seen or seen.add(l))]
    if uniq:
        handles, labels = zip(*uniq)
        ax_legend.legend(
            handles,
            labels,
            loc="center left",  # anchor legend to the left edge
            bbox_to_anchor=(-0.25, 0.5),  # shift left relative to ax_legend
            frameon=False,
        )
    fig.tight_layout(w_pad=2.0)
    # Add white space at the top (increase top margin)
    fig.subplots_adjust(top=0.85)  # smaller = more white space, try 0.8–0.9

    plt.close(fig)
    return fig


def _generate_plateau_length_fig(
    plateau_length_V,
    efficiency,
    v_to_i,
    efficiency_targets,
    plateau_length_at_efficiency_targets_V,
    plateau_length_targets_A,
    efficiency_at_plateau_length_targets,
    efficiency_at_dc_budget,
    dc_budget_V,
    pcr_fit,
    fit_name,
):
    fig, ax = plt.subplots(figsize=(6.4, 4.8), constrained_layout=True)
    ax.set_yscale("log")
    ax.set_ylabel("Efficiency")
    ax.set_xlabel("Plateau length")
    ax.invert_yaxis()
    ax.grid(True)
    ax.xaxis.set_major_formatter(EngFormatter("A"))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{100 * (1 - x)}%"))
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.plot(v_to_i(plateau_length_V), 1 - efficiency, ".-")
    ylim = ax.get_ylim()
    (fit_line,) = ax.plot(
        v_to_i(plateau_length_V),
        1 - pcr_fit.eval(x=dc_budget_V - plateau_length_V) / pcr_fit.params["c"].value,
        "k:",
    )

    left_bound = v_to_i(plateau_length_V[np.isfinite(efficiency)].min())
    eff_target_line, plateau_target_line = None, None
    for eff, plateau_length in zip(efficiency_targets, plateau_length_at_efficiency_targets_V):
        (eff_target_line,) = ax.plot([left_bound, v_to_i(plateau_length)], 2 * [1 - eff], "r--", label="red")
        ax.plot(2 * [v_to_i(plateau_length)], [1, 1 - eff], "r--")
    for eff, plateau_length in zip(efficiency_at_plateau_length_targets, plateau_length_targets_A):
        (plateau_target_line,) = ax.plot([left_bound, plateau_length], 2 * [1 - eff], "b--", label="blue")
        ax.plot(2 * [plateau_length], [1, 1 - eff], "b--")

    ax.scatter([0], [1 - efficiency_at_dc_budget], c="k", marker="*")
    ax.text(0, 1 - efficiency_at_dc_budget, f"{100 * efficiency_at_dc_budget:.1f}%", ha="left", va="bottom")

    ax.set_xlim(left=left_bound, right=6e-6)
    ax.set_ylim([1, ylim[1]])
    ax.legend(
        [eff_target_line, plateau_target_line, fit_line],
        [
            f"Efficiency targets\n[{', '.join(f'{100 * x:.1f}%' for x in efficiency_targets)}]",
            f"Plateau length targets\n[{', '.join(EngFormatter('A').format_ticks(plateau_length_targets_A))}]",
            fit_name + "fit",
        ],
    )

    plt.close(fig)

    return fig


def summarize_detector_pcr(analysis: Analysis):
    measurement = analysis.measurements[0]

    return {
        "Device": measurement.device.cell.name,
        "Switching Current (A)": _extract_switching_current(analysis),
    }


def _extract_switching_current(analysis):
    # default to the key from detector_pcr
    switching_current = analysis.output.get("current_switch_A")

    # fall back to the key from analyze_snspd_pcr
    if switching_current is None:
        switching_current = analysis.output.get("switching_current_A")

    if switching_current is not None:
        return round(switching_current, 3)

    return switching_current


def _pad_counts_by_voltage(dark_df: pd.DataFrame, bright_df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    zero_count_value = min(dark_df.count_rate_measured_cps)
    # sort each by voltage_source_V
    dark_df_sorted = dark_df.sort_values("voltage_source_V").reset_index(drop=True)
    bright_df_sorted = bright_df.sort_values("voltage_source_V").reset_index(drop=True)
    dark_voltages = set(dark_df_sorted["voltage_source_V"])
    bright_voltages = set(bright_df_sorted["voltage_source_V"])

    zero_count_value = dark_df_sorted["count_rate_measured_cps"].min()

    if len(dark_voltages) < len(bright_voltages):
        missing_voltages = sorted(bright_voltages - dark_voltages)
        padding = pd.DataFrame(
            {"voltage_source_V": missing_voltages, "count_rate_measured_cps": [zero_count_value] * len(missing_voltages)}
        )
        dark_df_sorted = pd.concat([dark_df_sorted, padding], ignore_index=True)
        dark_df_sorted = dark_df_sorted.sort_values("voltage_source_V").reset_index(drop=True)

    elif len(bright_voltages) < len(dark_voltages):
        missing_voltages = sorted(dark_voltages - bright_voltages)
        padding = pd.DataFrame(
            {"voltage_source_V": missing_voltages, "count_rate_measured_cps": [zero_count_value] * len(missing_voltages)}
        )
        bright_df_sorted = pd.concat([bright_df_sorted, padding], ignore_index=True)
        bright_df_sorted = bright_df_sorted.sort_values("voltage_source_V").reset_index(drop=True)

    return dark_df_sorted, bright_df_sorted


def filter_rev_monotone_increasing_y_np(y: np.ndarray, strict: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """
    Filter (_, y) NumPy arrays so that:
    1. Points with y < 0 are removed first.
    2. From right to left, y is monotonically increasing.

    Args:
    x, y : NumPy arrays of equal shape
    strict : True = strictly increasing, False = non-decreasing

    Returns:
    indices, preserving original order
    """

    # Step 1: remove y < 0
    mask = y >= 0
    y_mask = y[mask]

    # Step 2: enforce reverse monotone increasing
    keep_indices = []
    last = None

    for i in range(len(y_mask) - 1, -1, -1):
        if last is None or (y_mask[i] < last if strict else y_mask[i] > last):
            keep_indices.append(i)
            last = y_mask[i]

    return np.array(keep_indices[::-1])  # restore original order


def smape(y, yhat, eps=1e-12):
    y = np.asarray(y, float)
    yhat = np.asarray(yhat, float)
    denom = np.abs(y) + np.abs(yhat)
    return np.mean(2.0 * np.abs(y - yhat) / (denom + eps))


def empty_fig():
    fig, _ = plt.subplots(squeeze=False)
    return fig


def extrapolate_polyfit(x_data, y_data, order=1, span_factor=20, num_points=10):
    """
    Fit a polynomial to (x_data, y_data) and return (x_ext, y_ext) arrays
    covering `span_factor` times the original x span. Also returns the slope
    if order == 1, otherwise None.

    Parameters
    ----------
    x_data : array-like
        Input x values.
    y_data : array-like
        Input y values.
    order : int, default=1
        Polynomial order for np.polyfit (1 = line).
    span_factor : float, default=3
        How much to extend the x-span relative to the original.
    num_points : int, default=200
        Number of points in the output arrays.

    Returns
    -------
    x_ext : np.ndarray
        Extrapolated x values.
    y_ext : np.ndarray
        Extrapolated y values.
    slope : float or None
        Slope of the fit if order == 1, else None.
    """
    # Fit polynomial
    coeffs = np.polyfit(x_data, y_data, order)
    poly = np.poly1d(coeffs)

    # Original range
    x_min, x_max = np.min(x_data), np.max(x_data)
    x_mid = 0.5 * (x_min + x_max)
    half_span = 0.5 * (x_max - x_min)

    # Extended range
    x_min_ext = x_mid - span_factor * half_span
    x_max_ext = x_mid + span_factor * half_span
    x_ext = np.linspace(x_min_ext, x_max_ext, num_points)

    # Evaluate polynomial
    y_ext = poly(x_ext)

    # Extract slope if linear
    slope = coeffs[0] if order == 1 else None

    return x_ext, y_ext, slope


def filter_cr(bias, cr, dcr):
    """
    Remove all points where cr == 0.

    Parameters
    ----------
    cr : array-like
        Array of cr values.
    dcr : array-like
        Array of dcr values (same length as cr).

    Returns
    -------
    cr_filtered : np.ndarray
        Filtered cr values (nonzero only).
    dcr_filtered : np.ndarray
        Corresponding dcr values.
    """
    cr = np.asarray(cr)
    dcr = np.asarray(dcr)

    mask = cr != 0
    return bias[mask], cr[mask], dcr[mask]


def drop_isolated_below_threshold_global(
    df: pd.DataFrame,
    value_col: str = "count_rate_measured_cps",
    group_col: Union[List[str], None] = "attenuation_dB",
    order_col: str = "voltage_source_V",
    threshold: float = 0.1,
    inclusive: bool = False,  # True => <= threshold is “low”; False => < threshold
) -> pd.DataFrame:
    """
    Remove rows at specific `order_col` values (globally across all groups) if that
    `order_col` is an isolated-below-threshold point in ANY group whose `group_col`
    value is NOT the maximum of `group_col`.

    Isolation rule (within each eligible group, ordered by `order_col`):
      - value is below threshold
      - both immediate neighbors exist
      - both neighbors are >= threshold

    Returns
    -------
    (filtered_df, removed_order_values)
    """
    # Normalize group_col to a list for uniform handling
    if isinstance(group_col, (list, tuple)):
        by = list(group_col)
        # Determine max per first group column only (your spec implies single column;
        # if multiple, adapt as needed)
        max_group_val = df[by[0]].max()
        eligible_mask = df[by[0]] != max_group_val
    else:
        by = [group_col]
        max_group_val = df[group_col].max()
        eligible_mask = df[group_col] != max_group_val

    comp_low = (lambda s: s <= threshold) if inclusive else (lambda s: s < threshold)

    # Collect order_col values that should be removed everywhere
    order_values_to_remove: Set = set()

    # Sort stably by group then order to define neighbor relationships
    sorted_df = df.sort_values(by + [order_col], kind="mergesort")

    # Only scan eligible groups (non-max attenuation)
    for _, g in sorted_df[eligible_mask].groupby(by, sort=False):
        x = g[value_col]
        prev = x.shift(1)
        nxt = x.shift(-1)

        low = comp_low(x)
        prev_ok = prev.notna() & (~comp_low(prev))  # prev exists and >= threshold
        next_ok = nxt.notna() & (~comp_low(nxt))  # next exists and >= threshold

        isolated = low & prev_ok & next_ok
        if isolated.any():
            order_values_to_remove.update(g.loc[isolated, order_col].tolist())

    # Drop those order values globally (all groups)
    filtered = df[~df[order_col].isin(order_values_to_remove)].copy()

    return filtered


def _as_pyfloat(v):
    # Works for Python floats, np.float64, and 0-D ndarrays like array(…)
    return float(np.asarray(v).reshape(()))


def _as_pyfloat(v):
    # Collapse Python float / np.scalar / 0-D ndarray -> Python float
    return float(np.asarray(v).reshape(()))


def interpolate_crossing_strict(x0, x, y):
    """
    Match original behavior:
    - Keep the ORIGINAL order of x,y (no sorting or flipping).
    - Find the FIRST index where x > x0, in that order.
    - Interpolate between the previous point and that crossing point.
    - Return a Python float (or NaN if impossible).
    """
    x0 = float(np.asarray(x0).reshape(()))
    mask = np.isfinite(x) & np.isfinite(y)
    if not np.any(mask):
        return float("nan")

    x_, y_ = x[mask], y[mask]

    # Edge cases: everything on one side (same as your original intent)
    if np.all(x_ > x0):
        return _as_pyfloat(y_[0])
    if np.all(x_ < x0):
        return _as_pyfloat(y_[-1])

    # First index (in ORIGINAL order) where x > x0
    idx = int(np.argmax(x_ > x0))  # guaranteed to exist due to checks above
    i0 = max(idx - 1, 0)
    i1 = idx

    # If both x are equal, just pick y at the crossing index
    if x_[i0] == x_[i1]:
        return _as_pyfloat(y_[i1])

    val = np.interp(x0, x_[[i0, i1]], y_[[i0, i1]])
    return _as_pyfloat(val)


def detector_pcr(
    measurement_id: int,
    dcr_budget_cps: float = 5e3,
    cr_target_cps: float = 0.1e6,
    groupby: Union[List[str], None] = None,
    efficiency_target: float = 0.99,
    plateau_length_target_A: float = 0.5e-6,
    max_dcr_fraction: float = 0.1,
    SMAP_error_99p9_thresh: float = 0.1,
    SMAP_error_last_point_off_thresh: float = 0.05,
    efficiency_count_targets=(10e3, 500e3),
    efficiency_bright_rel_i_switch_reduction=-0.05,
    points_for_slope: int = 5,
) -> AnalysisFunctionOutput:
    """
    Extract FOMs from PCR on PNRDs.

    DCR data must be included, as it defines the upper side of the plateau.  PCR curve is fit first with single erf
    before using the parameters to seed a second fit using a double erf.

    Args:
        measurement_id:
        dcr_budget_cps (float): Dark count rate limit which defines high end of plateau.
        cr_target_cps (float): Reference count rate for single foms output, find the attn at which the plateauing counts are closest to
          target
        groupby (List[str]): Traces will be split into groups and analyzed separately based on this parameter.
        efficiency_target (float): Efficiency threshold at which to check the plateau length.
        plateau_length_target_A (float): Minimum plateau length at which to find the efficiency.
        max_dcr_fraction (float): Points that are made up of a higher dark count proportion than this are excluded if
            the dark count rate is also higher than `max_dcr`
        SMAP_error_99p9_thresh (float) : Threshold for pcr fitting SMAP error
        SMAP_error_last_point_off_thresh (float) : Threshold for pcr fitting SMAP error on last point
        efficiency_count_targets (tuple) : Lower and upper bounds for efficiency filter selection
        efficiency_bright_rel_i_switch_reduction (float) : Lower bound for relative switching current reduction with light
        points_for_slope (int) : number of points to use to calculate the slopes of pcr[~mask]
    Returns:
        The Analysis output given the measurement id.

        The :code:`output` fields is specified as follows:

        :code:`output`: ::

            {
                "df" :                                                                      # Each row in df correspond to the Groupby as
                                                                                                attenuation
                    {
                        "dcr_max": dcr.max(): float  ,                                      # Max dark count rate
                        "pcr_filtered_max": float,                                          # Max photon count rate in the filtered range
                        "is_dcr_above_budget": bool,                                        # Is max dark counts higher than budget
                        "is_dcr_max_at_highest_voltage_source": bool,                       # Is max dark counts the last voltage bias point
                        "dcr_limit_V": float,                                               # Source bias voltage at point which DCR reaches
                                                                                                input dcr_budget_cps
                        "dcr_limit_A": float,                                               # Source current at above point
                        "pcr_bias_filter_V": float,                                         # Max source bias voltage for the filtered range
                        "pcr_bias_filter_A": float,                                         # Max source bias current at above point
                        "dcr_at_pcr_latch": float,                                          # Dark count rate at latching point
                        "slope_pcr_uA": float,                                              # Slope of 4 last points in the PCR
                        "slope_pcr_uA_normalized": float,                                   # As above normalized to mean counts of 4 last
                                                                                                points
                        "log_slope_pcr": float,                                             # Slope of log(pcr) units of decade/A same range
                                                                                                as above
                        "relative_counts_change_last_500nA": float,                         # Relative change in counts in the last 500nA
                        "current_switch_A": float,                                          # Switching current with light
                        "current_switch_dark_A": float,                                     # Switching current with no light
                        "rel_current_switch_decrease_with_light": float,                    # Relative decrease of switching current with
                                                                                                light
                        # The below for fit_name = {"erf","derf"}
                        fit_name + "_SMAP_error": float,                                    # Symmetric Mean Absolute Percentage Error
                                                                                                between fit and pcr data
                        fit_name + "_SMAP_error_top_99p9_per": float,                       # Same as above but for 99.9% of the top count
                                                                                                range, removing tail
                        fit_name + "_last_point_off_per": float,                            # SMAP for last point
                        fit_name + "_efficiency100_cps": float                              # CPS corresponding to 100% efficiency
                        fit_name + "_efficiency": List[float]                               # Efficiencies corresponding to the output
                                                                                                plateau lengths
                        # fit_name + "_plateau_length_V": List[float]                       # Plateau lengths corresponding to the output
                        #                                                                       efficiencies
                        # fit_name + "_plateau_length_A": List[float]                       # Plateau lengths corresponding to the output
                        #                                                                       efficiencies
                        fit_name + "_plateau_length_at_efficiency_targets_V": List[float]   # Plateau size at the efficiencies given in
                                                                                                input
                        fit_name + "_plateau_length_at_efficiency_targets_A": List[float]   # Plateau size at the efficiencies given in
                                                                                                input
                        fit_name + "_efficiency_at_plateau_length_targets": List[float]     # Efficiencies at plateau targets given in input
                        fit_name + "_efficiency_at_dc_budget": float                        # Unlike above, this is calculated from the fit,
                                                                                                not interp the data
                        fit_name + "_efficiency_at_bias_filter": float,                     # Same as above at the last bias filter point
                        fit_name + "_pcr_fit_success": bool,                                # (May not be needed anymore), Fit success
                                                                                                metric
                        fit_name + "_pcr_fit_residual_std": float,                          # (May not be useful) Fit residuals
                        **{fit_name + "_params_" + key...}: float,                          # For erf and derf the fitting params
                        "best_fit": str,                                                    # Which fit is better based on SMAPE thresholds
                        "best_fit_efficiency_at_dc_budget": float,                          # same as above definition for the best fit
                        "best_fit_efficiency_at_bias_filter": float,                        # same as above definition for the best fit
                        "best_fit_SMAP_error": float,                                       # same as above definition for the best fit
                        "best_fit_last_point_off_per": float,                               # same as above definition for the best fit
                    }
                Copy of df for attn closest to target with "_closest_to_target" as single foms and in addition the following
                "dark_count_attenuation_ref": float,                                        # max attenuation, usually 9999
                "best_fit_efficiency_at_dc_budget_below_threshold_median": float,           # same metric as above for min SMAP errors for
                                                                                                all attn
                "best_fit_efficiency_at_dc_budget_below_threshold_mean": float,             # same metric as above for min SMAP errors for
                                                                                                all attn
                "best_fit_efficiency_at_bias_filter_below_threshold_median": float,         # same metric as above for min SMAP errors for
                                                                                                all attn
                "best_fit_efficiency_at_bias_filter_below_threshold_mean": float,           # same metric as above for min SMAP errors for
                                                                                                all attn
            }
    """
    measurement = models.db.session.get(models.Measurement, measurement_id)
    df = measurement_to_dataframe(measurement).sort_values("voltage_source_V")

    metadata = extract_common_metadata(measurement)

    if groupby is None:
        groupby = list(set(df.columns) & {"attenuation_dB", "optical_attenuation_dB", "trigger_level"})

    df = drop_isolated_below_threshold_global(
        df,
        value_col="count_rate_measured_cps",
        group_col=groupby,
        order_col="voltage_source_V",
        threshold=0.1,  # your zero_threshold
        inclusive=False,  # set True to treat == 0.1 as low
    )

    # only use the lower half of the voltages to exclude parts going above I_switch
    v_to_i, v_to_i_fit = _generate_v_to_i(df[df.voltage_source_V < np.median(df.voltage_source_V)])

    dark_count_attenuation_ref = df.attenuation_dB.max()
    df_dark_group = df[df.attenuation_dB == dark_count_attenuation_ref].groupby(groupby)

    outputs = []
    flags = []
    figs = {}
    temp_output = {}

    for param_vals, df_bright in df[df.attenuation_dB < dark_count_attenuation_ref].groupby(groupby):
        group_name = tuple([val if key != "attenuation_dB" else dark_count_attenuation_ref for key, val in zip(groupby, param_vals)])
        df_dark = df_dark_group.get_group(group_name)

        # to optimize measurement time df_dark and df_bright may have different lengths. Padding with 0 values
        df_dark, df_bright = _pad_counts_by_voltage(df_dark, df_bright)
        # i = df_bright['current_measure_A']
        i_sw, i_sw_idx, isw_figs = _get_switching_current(df_bright)
        i_sw_dark, i_sw_dark_idx, _ = _get_switching_current(df_dark)

        bias = df_bright.voltage_source_V.values

        # Use the 10 lowest voltage points to compute the baseline from df_dark
        baseline_indices = df_dark.nsmallest(10, "voltage_source_V").index
        baseline = df_dark.loc[baseline_indices, "count_rate_measured_cps"].mean()

        cr = df_bright.count_rate_measured_cps.values - baseline
        dcr = df_dark.count_rate_measured_cps.values - baseline

        pcr = cr - dcr

        if sum(pcr) < 0:
            outputs.append({})
            flags.append(f"sum(pcr)<0 for groupby={groupby}, param_vals={param_vals}")
            continue

        pcr_err = np.sqrt(cr + dcr + 2 * baseline + 1)
        # filter when dcr makes up >1% of counts, dcr > thresh, before cr falls suddenly
        cr_ = cr[v_to_i(bias) <= i_sw]
        idx_cr_jump = np.where(np.diff(cr_) < -100 * np.percentile(np.abs(np.diff(cr_)), 80))[0]
        idx_cr_jump = idx_cr_jump[0] if len(idx_cr_jump) > 0 else np.inf
        # Changed in the line below dcr_budget_cps instead of the other dcr_max
        # mask = ((dcr / cr > max_dcr_fraction) & (dcr > dcr_budget_cps)) | (v_to_i(bias) > i_sw) | (np.arange(len(cr)) > idx_cr_jump)
        # mask = (dcr / cr > max_dcr_fraction) | (dcr > dcr_budget_cps) | (v_to_i(bias) > i_sw) | (np.arange(len(cr)) > idx_cr_jump)
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.divide(dcr, cr, out=np.zeros_like(dcr, dtype=float), where=cr != 0)
        # Force True whenever cr == 0
        cond_ratio = (ratio > max_dcr_fraction) | (cr == 0)
        mask = cond_ratio | (dcr > dcr_budget_cps) | (v_to_i(bias) > i_sw) | (np.arange(len(cr)) > idx_cr_jump)
        mask[i_sw_idx:] = True
        pcr_mask = pcr[~mask]
        bias_mask = bias[~mask]
        if max(dcr) > dcr_budget_cps:
            dcr_limit_V = _find_dcr_limit_V(df_dark, dcr_budget_cps)
        else:
            dcr_limit_V = bias[np.argmax(dcr)]

        ind_mon_incr = filter_rev_monotone_increasing_y_np(pcr[~mask])
        bias_f = bias[~mask][ind_mon_incr]
        pcr_f = pcr[~mask][ind_mon_incr]
        pcr_err_f = pcr_err[~mask][ind_mon_incr]
        dcr_f = dcr[~mask][ind_mon_incr]

        pcr_bias_filter_V = max(bias_f)
        pcr_bias_filter_A = v_to_i(pcr_bias_filter_V)  # .tolist()
        dcr_at_pcr_latch = dcr_f[-1]
        if len(bias_f) < 3:
            outputs.append({})
            flags.append(f"number of data points after filtering < 3 for groupby={groupby}, param_vals={param_vals}")
            continue
        pcr_fit_derf, pcr_fit_erf = _fit_pcr(bias_f, pcr_f, pcr_err_f)
        plateau_length_V = dcr_limit_V - bias
        plateau_length_V_f = plateau_length_V[~mask][ind_mon_incr]

        # Fit a line (degree 1 polynomial) and extract the pcr slope
        x_slope, y_slope, slope_pcr_A = extrapolate_polyfit(v_to_i(bias_mask[-points_for_slope:]), pcr_mask[-points_for_slope:], 1)
        slope_pcr_uA = slope_pcr_A / 1e6
        slope_pcr_uA_normalized = slope_pcr_uA / np.mean(pcr_mask[-points_for_slope:])
        x_log_slope, y_log_slope, log_slope_pcr_A = extrapolate_polyfit(
            v_to_i(bias_mask[-points_for_slope:]), np.log10(pcr_mask[-points_for_slope:]), 1
        )

        relative_counts_change_last_500nA = slope_pcr_uA_normalized / 2
        rel_current_switch_decrease_with_light = (i_sw - i_sw_dark) / i_sw_dark
        foms = {
            "dcr_max": dcr.max(),
            "pcr_filtered_max": pcr_f.max(),
            "is_dcr_above_budget": bool(dcr.max() > dcr_budget_cps),
            "is_dcr_max_at_highest_voltage_source": bool(dcr.argmax() == df_dark.voltage_source_V.argmax()),
            "dcr_limit_V": dcr_limit_V,
            "dcr_limit_A": v_to_i(dcr_limit_V),
            "pcr_bias_filter_V": pcr_bias_filter_V,
            "pcr_bias_filter_A": pcr_bias_filter_A,
            "dcr_at_pcr_latch": dcr_at_pcr_latch,
            "slope_pcr_uA": slope_pcr_uA,
            "slope_pcr_uA_normalized": slope_pcr_uA_normalized,
            "log_slope_pcr": log_slope_pcr_A,
            "relative_counts_change_last_500nA": relative_counts_change_last_500nA,
            "current_switch_A": i_sw,
            "current_switch_dark_A": i_sw_dark,
            "rel_current_switch_decrease_with_light": rel_current_switch_decrease_with_light,
        }

        params = {param_name: float(param_vals[i]) for i, param_name in enumerate(groupby)}

        for fit_name, pcr_fit in zip(["erf", "derf"], [pcr_fit_erf, pcr_fit_derf]):
            pcr_fit_smap_error = smape(pcr_f, pcr_fit.eval(x=bias_f))

            pcr_max = np.nanmax(pcr_f)
            mask = (pcr_f >= 0.001 * pcr_max) & (pcr_f <= pcr_max)
            pcr_fit_smap_error_99p9_per = smape(pcr_f[mask], pcr_fit.eval(x=bias_f[mask]))
            efficiency = pcr_f / pcr_fit.params["c"].value
            efficiency[efficiency > 1] = np.nan

            plateau_length_at_efficiency_target_V = (
                interpolate_crossing_strict(efficiency_target, efficiency, plateau_length_V_f)
                if np.isfinite(efficiency).any() and efficiency_target <= np.nanmax(efficiency)
                else np.nan
            )

            efficiency_at_plateau_length_target = (
                interpolate_crossing_strict(plateau_length_target_A, v_to_i(plateau_length_V_f), efficiency)
                if np.isfinite(v_to_i(plateau_length_V_f)).any() and plateau_length_target_A <= np.nanmax(v_to_i(plateau_length_V_f))
                else np.nan
            )

            efficiency_at_dc_budget = pcr_fit.eval(x=dcr_limit_V) / pcr_fit.params["c"].value
            efficiency_at_bias_filter = pcr_fit.eval(x=pcr_bias_filter_V) / pcr_fit.params["c"].value
            SMAP_error_last_point_off_per = 2 * abs(pcr_fit.eval(x=max(bias_f)) - max(pcr_f)) / (pcr_fit.eval(x=max(bias_f)) + max(pcr_f))
            foms = {
                **foms,
                f"{fit_name}_SMAP_error": pcr_fit_smap_error,
                f"{fit_name}_SMAP_error_top_99p9_per": pcr_fit_smap_error_99p9_per,
                f"{fit_name}_SMAP_error_last_point_off_per": SMAP_error_last_point_off_per,
                f"{fit_name}_efficiency100_cps": pcr_fit.params["c"].value,
                f"{fit_name}_efficiency": efficiency.tolist(),
                # fit_name + "_plateau_length_V": plateau_length_V.tolist(),
                # fit_name + "_plateau_length_A": v_to_i(plateau_length_V).tolist(),
                f"{fit_name}_plateau_length_at_efficiency_target_V": plateau_length_at_efficiency_target_V,
                f"{fit_name}_plateau_length_at_efficiency_target_A": v_to_i(np.array(plateau_length_at_efficiency_target_V)),
                f"{fit_name}_efficiency_at_plateau_length_target": efficiency_at_plateau_length_target,
                f"{fit_name}_efficiency_at_dc_budget": efficiency_at_dc_budget,
                f"{fit_name}_efficiency_at_bias_filter": efficiency_at_bias_filter,
                f"{fit_name}_pcr_fit_success": pcr_fit.success,
                f"{fit_name}_pcr_fit_residual_std": np.std(pcr_fit.residual),
                **{f"{fit_name}_params_{key}": pcr_fit_derf.params[key].value for key in pcr_fit_derf.params},
            }

            pcr_fig = _generate_pcr_fig(
                df_dark,
                df_bright,
                dcr_limit_V,
                pcr_fit,
                v_to_i,
                dcr_budget_cps,
                i_sw,
                i_sw_dark,
                rel_current_switch_decrease_with_light,
                bias_f,
                pcr_f,
                fit_name,
                efficiency_at_dc_budget,
                efficiency_at_bias_filter,
                pcr_bias_filter_A,
                pcr_fit_smap_error,
                pcr_fit_smap_error_99p9_per,
                SMAP_error_last_point_off_per,
                dcr.max(),
                relative_counts_change_last_500nA,
                log_slope_pcr_A,
                x_slope,
                y_slope,
                x_log_slope,
                y_log_slope,
                points_for_slope,
            )
            plateau_fig = _generate_plateau_length_fig(
                plateau_length_V_f,
                efficiency,
                v_to_i,
                [efficiency_target],
                [plateau_length_at_efficiency_target_V],
                [plateau_length_target_A],
                [efficiency_at_plateau_length_target],
                efficiency_at_dc_budget,
                dcr_limit_V,
                pcr_fit,
                fit_name,
            )

            label = (
                "Selected fit function: "
                + fit_name
                + "\n"
                + "; ".join([f"{name} = {val}" for name, val in sorted(zip(groupby, param_vals), key=lambda pair: pair[0])])
                .replace("attenuation_dB", "Atten")
                .replace("trigger_level", "$V_{{thresh}}$")
            )
            pcr_fig.axes[0].set_title(label)
            plateau_fig.axes[0].set_title(label)
            figs[stringify({"type": fit_name + "_pcr", **params})] = pcr_fig
            figs[stringify({"type": fit_name + "_plateau", **params})] = plateau_fig
            for name, fig in isw_figs.items():
                figs[stringify({"type": name, **params})] = fig
            temp_output[f"{fit_name}_pcr_fig_name"] = stringify({"type": fit_name + "_pcr", **params})
            temp_output[f"{fit_name}_plateau_fig_name"] = stringify({"type": fit_name + "_plateau", **params})
            # outputs.append(
            #     {
            #         **{
            #             fit_name + "_pcr_fig_name": stringify({"type": fit_name + "_pcr", **params}),
            #             fit_name + "_plateau_fig_name": stringify({"type": fit_name + "_plateau", **params}),
            #         },
            #     }
            # )
        best_fit = (
            "erf"
            if (
                (foms["erf_SMAP_error_top_99p9_per"] < foms["derf_SMAP_error_top_99p9_per"])
                and (foms["erf_SMAP_error_last_point_off_per"] < foms["derf_SMAP_error_last_point_off_per"])
            )
            else "derf"
        )
        foms = {
            **foms,
            "best_fit": best_fit,
            "best_fit_efficiency_at_dc_budget": foms[best_fit + "_efficiency_at_dc_budget"],
            "best_fit_efficiency_at_bias_filter": foms[best_fit + "_efficiency_at_bias_filter"],
            "best_fit_SMAP_error_top_99p9_per": foms[best_fit + "_SMAP_error_top_99p9_per"],
            "best_fit_SMAP_error_last_point_off_per": foms[best_fit + "_SMAP_error_last_point_off_per"],
        }
        outputs.append({**params, **foms, **temp_output})

    mdata_str = metadata_header_str(metadata, measurement_id)
    for fig in figs.values():
        title = fig.suptitle(mdata_str, fontfamily="monospace")
        title.set_fontsize(title.get_fontsize() * min(1, fig.get_window_extent().width / title.get_window_extent().width))

    if len(outputs) < 1:
        raise ValueError("PCR fitting did not work for any point in sweep.")

    if not any(bool(d) for d in outputs):  # list of empty dicts
        flags.append("No output results")
        return AnalysisFunctionOutput(
            output={},
            measurement_id=measurement_id,
            summary_plot=matplotlib_fig_to_png(empty_fig(), layout_engine=None),
            meta={**metadata, "execution_flags": flags},
        )

    df_outputs = pd.DataFrame(outputs)
    df_outputs_dict = {"df": df_outputs.to_dict("list")}
    df_outputs_dict["v_to_i_slope"] = v_to_i_fit.params["slope"].value
    df_outputs_dict["v_to_i_intercept"] = v_to_i_fit.params["intercept"].value
    df_outputs_dict["groupby"] = groupby

    idx = (df_outputs["pcr_filtered_max"] - cr_target_cps).abs().argmin()
    attn_closest_to_target = df_outputs.loc[idx, "attenuation_dB"]

    mainfig = figs[
        stringify(
            {
                "type": "derf_pcr",
                # **{param_name: df[param_name] for param_name in groupby},
                "attenuation_dB": attn_closest_to_target,  # This won't work if groupby has other fields
            }
        )
    ]

    def to_py(x):
        return x.item() if hasattr(x, "item") else x

    row = df_outputs.loc[df_outputs["attenuation_dB"].eq(attn_closest_to_target)].iloc[0]
    foms_single = {
        **{f"{key}_closest_to_target": to_py(row[key]) for key in df_outputs.columns if "fig" not in key and not isinstance(row[key], list)}
    }
    foms_single["dark_count_attenuation_ref"] = float(dark_count_attenuation_ref)

    criteria_ = (
        (df_outputs["best_fit_SMAP_error_top_99p9_per"] < SMAP_error_99p9_thresh)
        & (df_outputs["best_fit_SMAP_error_top_99p9_per"] > 0.001)
        & (df_outputs["best_fit_SMAP_error_last_point_off_per"] < SMAP_error_last_point_off_thresh)
        & (df_outputs["best_fit_SMAP_error_last_point_off_per"] > 0.001)
        & (df_outputs["pcr_filtered_max"] > efficiency_count_targets[0])
        & (df_outputs["pcr_filtered_max"] < efficiency_count_targets[1])
        & (df_outputs["rel_current_switch_decrease_with_light"] > efficiency_bright_rel_i_switch_reduction)
    )
    eff_at_dc_budget_match_criteria = df_outputs["best_fit_efficiency_at_dc_budget"][criteria_]
    eff_at_bias_filter_match_criteria = df_outputs["best_fit_efficiency_at_bias_filter"][criteria_]
    foms_single["best_fit_efficiency_at_dc_budget_match_criteria_median"] = float(np.median(eff_at_dc_budget_match_criteria))
    foms_single["best_fit_efficiency_at_dc_budget_match_criteria_mean"] = float(np.mean(eff_at_dc_budget_match_criteria))
    foms_single["best_fit_efficiency_at_bias_filter_match_criteria_median"] = float(np.median(eff_at_bias_filter_match_criteria))
    foms_single["best_fit_efficiency_at_bias_filter_match_criteria_mean"] = float(np.mean(eff_at_bias_filter_match_criteria))
    return AnalysisFunctionOutput(
        output={**df_outputs_dict, **foms_single},
        summary_plot=matplotlib_fig_to_png(mainfig, layout_engine=None),
        measurement_id=measurement_id,
        supplementary_plots=matplotlib_fig_dict_to_png_dict(figs, layout_engine=None),
        meta={**metadata, "execution_flags": flags},
    )
