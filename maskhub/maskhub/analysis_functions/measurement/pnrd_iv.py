from itertools import cycle

import matplotlib.pyplot as plt
import numpy as np
from lmfit.models import LinearModel
from matplotlib.ticker import EngFormatter

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import (
    extract_common_metadata,
    format_electrical_iv_data,
    measurement_to_dataframe,
    metadata_header_str,
)
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png,
)


def _split_at_jumps(i, v, thresh_percentile=0.95):
    """
    Splits IV data based on size of jump between adjacent points at given percentile.

    The current array is divided by 1e-4 to help equalize the contribitions from I and V.
    """
    if len(i) < 1:
        return np.array([]), None
    elif len(i) == 1:
        return np.array([True]), None
    ip = i / 1e-4
    vp = v
    iv = np.array([ip, vp]).T
    d = np.linalg.norm(iv[1:] - iv[:-1], axis=1)
    thresh = 2 * np.quantile(d, thresh_percentile) - np.quantile(d, 1 - thresh_percentile)

    breakpoints = np.argwhere(d > thresh).flatten()
    capped_breakpoints = np.sort(np.unique(np.concatenate([[0, d.size, np.argmin(v), np.argmax(v)], breakpoints])))
    break_pairs = np.array([capped_breakpoints[:-1], capped_breakpoints[1:]]).T
    idx = np.arange(i.size)
    splits = (break_pairs[:, [0]] < idx) & (idx <= break_pairs[:, [1]])

    fig, ax = plt.subplots(figsize=(6.4, 4.8), constrained_layout=True)
    ax.set_title("Split at jumps")
    ax.plot(d, label="distance between points")
    ax.plot(np.sort(d), label="sorted distance between points")
    ax.axhline(thresh, color="r", label=f"threshold = {100 * thresh_percentile}th percentile")
    ax.set_yscale("log")
    ax.legend()
    plt.close(fig)

    return splits, fig


def _filter_low_r_branch(i, v, v_thresh, split_percentile=0.95):
    """
    Creates a mask for the low-resistance branch.

    Only data within plus or minus the threshold voltage is considered.  With this limited data,
    the IV curve is split into branches based on the given percentile of jump size, and the two
    branches closest to the origin are taken together as the low-resistivity branch.
    """
    v_mask = np.abs(v) < v_thresh
    splits_masks, fig = _split_at_jumps(i[v_mask], v[v_mask], thresh_percentile=split_percentile)
    masks = np.full((len(splits_masks), *i.shape), False)
    masks[:, v_mask] = splits_masks
    if len(masks) == 1:
        return masks[0], fig
    r = np.linalg.norm(np.array([i / 1e-4, v]).T, axis=1)
    min_r = [r[mask].min() for mask in masks]
    # take the up- and down-swept branches closest to origin
    low_r_branch = np.logical_or(*[masks[j] * (i * np.median(np.sign(np.diff(i[masks[j]]))) > 0) for j in np.argsort(min_r)[:2]])

    return low_r_branch, fig


def _find_sc_branch_bounds(i, v, fit_bound_i):
    """
    Find the boundaries between the superconducting branch and the switching branches.

    If all data is within 5 sigma of a line fit to data within (-fit_bound_i, +fit_bound_i), this
    indicates a single sc branch (no switching), and bounds at the limits are returned.  Otherwise,
    a line is taken between the points furthest from the center of the data (defined by the
    quadrature squared of the distance from the median) on the -i and +i sides.  The points furthest
    away from this line are then taken to be the "elbow points" that indicate a turn from the sc
    branch to switching branch.  The data is normalized by the span in each direction before any of
    this processing to give a more equal weight to the two axes.
    """
    figs = {}
    mask = (-fit_bound_i < i) & (i < fit_bound_i)
    if len(i[mask]) < 2:
        return [], figs, np.nan
    fit = LinearModel().fit(v[mask], x=i[mask])
    residuals = v - fit.eval(x=i)
    thresh = 5 * np.std(residuals[mask])

    fig, ax = plt.subplots(figsize=(6.4, 4.8), constrained_layout=True)
    ax.set_title("Bounded fit of superconducting branch")
    ax.set_xlabel("Current")
    ax.set_ylabel("Voltage")
    ax.xaxis.set_major_formatter(EngFormatter("A"))
    ax.yaxis.set_major_formatter(EngFormatter("V"))
    ax.scatter(i, v, c="grey")
    ax.scatter(i[mask], v[mask], c="C0")
    i_range = np.array([i.min(), i.max()])
    ax.fill_between(i_range, fit.eval(x=i_range) - thresh, fit.eval(x=i_range) + thresh, color="C1", alpha=0.3)
    ax.axline((0, fit.params["intercept"].value), slope=fit.params["slope"].value, c="C1")
    figs["bounded_sc_branch"] = fig
    plt.close(fig)

    if np.all(np.abs(residuals) < thresh):
        return (i.min(), i.max()), figs, fit

    ip, vp = i / np.ptp(i), v / np.ptp(v)
    r2 = (ip - np.median(ip)) ** 2 + (vp - np.median(vp)) ** 2
    idx = np.arange(len(i))
    arg_min = idx[i < 0][r2[i < 0].argmax()]
    arg_max = idx[i > 0][r2[i > 0].argmax()]
    m = (vp[arg_max] - vp[arg_min]) / (ip[arg_max] - ip[arg_min])

    b = vp[arg_max] - m * ip[arg_max]
    # sign included below so that points on the outside of the line are always selected, rather
    # than "far" points close to the origin.
    d = -np.sign(ip) * (-m * ip + vp - b) / np.sqrt(m**2 + 1)
    idx = np.arange(len(i))
    lb_arg = idx[i < 0][d[i < 0].argmax()]
    ub_arg = idx[i > 0][d[i > 0].argmax()]

    fig, ax = plt.subplots(figsize=(6.4, 6.4), constrained_layout=True)
    ax.scatter(ip, vp, color="grey")
    ax.axline((ip[arg_max], vp[arg_max]), slope=m, color="k")
    for arg in [lb_arg, ub_arg]:
        b_ = vp[arg] + 1 / m * ip[arg]
        ip_ = (b_ - b) / (m + 1 / m)
        vp_ = m * ip_ + b
        ax.plot([ip[arg], ip_], [vp[arg], vp_], "r.-")
    ax.set_aspect(1)
    ax.set_title("Elbow-finding to split SC and switching branches")
    ax.set_xlabel("Normalized current (arb. units)")
    ax.set_ylabel("Normalized voltage (arb. units)")
    figs["low_R_branch"] = fig
    plt.close(fig)

    return (i[lb_arg], i[ub_arg]), figs, fit


def _fit_low_res_branches(i, v, i_splits):
    """Fit the SC and switching branches using the middle 80% of the appropriate current ranges.  Also returns index of SC branch."""
    i_splits = np.sort([i.min()] + list(i_splits) + [i.max()])
    fit_list = []
    mean_distance_to_origin = []
    for j in range(len(i_splits) - 1):
        i10 = i_splits[j] + 0.1 * (i_splits[j + 1] - i_splits[j])
        i90 = i_splits[j] + 0.9 * (i_splits[j + 1] - i_splits[j])
        mask = (i10 < i) & (i < i90)
        if np.sum(mask) > 1:
            fit = LinearModel().fit(v[mask], x=i[mask])
            fit_list.append((fit, mask))
            mean_distance_to_origin.append((np.mean(i[mask]) / 1e-4) ** 2 + np.mean(v[mask]) ** 2)
    return fit_list, np.argmin(mean_distance_to_origin)


def _idx_sc_from_fit_list(sc_fit_list):
    """Find index of superconducting branch from list of fits of low resistance branches."""
    return np.argmin([fit.params["slope"].value for fit, _ in sc_fit_list])


def _resistance_at_currents(i, v, currents):
    """Finds offset v0 at i=0 and calculates R=(v-v0)/i for all i in currents.  Averages over 1uA range."""
    idxs = [np.argwhere(np.abs(i - current) < 2e-6) for current in currents]
    v0 = np.mean(v[np.abs(i) < 2e-6])
    resistances = [((v - v0) / i)[idx] for idx in idxs]
    return [np.mean(res) for res in resistances]


def _plot_sweep_vs_time(axs, color, t, i, v):
    axs[0].scatter(t, v / i, c=color)
    axs[0].set_ylabel("R")
    axs[1].scatter(t, i**2, c=color)
    axs[1].set_ylabel("P/R")
    axs[2].scatter(t, i, c=color)
    axs[2].set_ylabel("I")
    axs[3].scatter(t, v, c=color)
    axs[3].set_ylabel("V")


def _padded_bounds(data, padding_factor=0.1):
    padding = padding_factor * np.ptp(data)
    return (data.min() - padding, data.max() + padding)


def _plot_low_r_branch(ax, i, v, sc_fit_list, r_bounded_label):
    ax.scatter(i, v, c="lightgrey")
    for fit, mask in sc_fit_list:
        imin, imax = i[mask].min(), i[mask].max()
        color = "C0" if imin < 0 < imax else "C1"
        ax.scatter(
            i[mask],
            v[mask],
            color=color,
            label=f"R = {EngFormatter('Ω', 2).format_data(fit.params['slope'].value)},  R$^2$ = {fit.rsquared:.2f}",
        )
    ax.scatter([], [], c="C0", label=r_bounded_label)
    ax.set_xlim(*_padded_bounds(i))
    ax.set_ylim(*_padded_bounds(v))


def _add_markers(ax, sc_fit_list, i_latch, v_latch, i_hs, v_hs, i_sw, label=False):
    ax.scatter(
        i_latch,
        v_latch,
        marker="s",
        color="k",
        label=f"$I_{{latch}}$ = [{1e6 * i_latch[0]:.2f}, {1e6 * i_latch[1]:.2f}] $\mu$A" if label else "",
    )
    idx = 0 if len(sc_fit_list) < 3 else 1
    ax.scatter(
        i_sw,
        sc_fit_list[idx][0].eval(x=np.array(i_sw)),
        marker="d",
        color="k",
        label=f"$I_{{sw}}$ = [{1e6 * i_sw[0]:.2f}, {1e6 * i_sw[1]:.2f}] $\mu$A" if label else "",
    )
    ax.scatter(
        i_hs,
        v_hs,
        marker="*",
        color="k",
        label=f"$I_{{hs}}$ = [{1e6 * i_hs[0]:.2f}, {1e6 * i_hs[1]:.2f}] $\mu$A" if label else "",
    )


def _generate_i_to_v_fns(df):
    """Perform a linear fit to correlate V and I."""
    fit = LinearModel().fit(df.voltage_source_V, x=df.current_measure_A)
    return (lambda i: fit.eval(x=i), lambda v: (v - fit.params["intercept"].value) / fit.params["slope"].value)


def _generate_figures(
    i,
    v,
    low_r_branch_mask,
    sc_fit_list,
    i_latch,
    v_latch,
    i_hs,
    v_hs,
    i_sw,
    splits,
    bounded_sc_slope,
    bounded_sc_slope_rsquared,
    i_to_v_fns,
):
    t = np.arange(len(i))
    prop_cycle = plt.rcParams["axes.prop_cycle"]
    colors = cycle(prop_cycle.by_key()["color"])

    r_sc = sc_fit_list[_idx_sc_from_fit_list(sc_fit_list)][0].params["slope"].value

    mainfig, ax = plt.subplots(figsize=(6.4, 4.8), constrained_layout=True)
    ax.xaxis.set_major_formatter(EngFormatter("A"))
    ax.yaxis.set_major_formatter(EngFormatter("V"))
    ax.set_xlabel("Current")
    ax.set_ylabel("Voltage")
    plt.close(mainfig)

    ax_v = ax.secondary_xaxis("top", functions=i_to_v_fns)
    ax_v.set_xlabel("Source Voltage")
    ax_v.xaxis.set_major_formatter(EngFormatter("V"))

    ax_sc = mainfig.add_axes([0.6, 0.18, 0.35, 0.23])
    ax_sc.xaxis.set_major_formatter(EngFormatter("A"))
    ax_sc.yaxis.set_major_formatter(EngFormatter("V"))
    next(colors)  # we are using C0 and C1 for the sc branch plot
    next(colors)

    low_r_fig, ax_sc2 = plt.subplots(figsize=(6.4, 4.8), constrained_layout=True)
    ax_sc2.xaxis.set_major_formatter(EngFormatter("A"))
    ax_sc2.yaxis.set_major_formatter(EngFormatter("V"))
    ax_sc2.set_xlabel("Current")
    ax_sc2.set_ylabel("Voltage")
    ax_sc2.set_title("Low-R branch normalized by superconducting R")
    plt.close(low_r_fig)

    supp_figs = {}

    sweep_fig, sweep_axs = plt.subplots(4, 1, figsize=(6.4, 7), sharex=True, constrained_layout=True)
    supp_figs["sweeps"] = sweep_fig
    supp_figs["normalized_low_r_branch"] = low_r_fig
    plt.close(sweep_fig)

    ax.plot(i, v, color="lightgrey", zorder=-1)
    ax.scatter(i, v, c="lightgrey", zorder=-1)

    _plot_sweep_vs_time(sweep_axs, "lightgrey", t, i, v)

    # low resistivity branch with fits
    r_formatted = EngFormatter("Ω", 2).format_data(bounded_sc_slope) if np.isfinite(bounded_sc_slope) else np.nan
    r_bounded_label = f"R$_{{[]}}$ = {r_formatted}, R$^2$ = {bounded_sc_slope_rsquared:.2f}"
    _plot_low_r_branch(ax_sc, i[low_r_branch_mask], v[low_r_branch_mask], sc_fit_list, r_bounded_label)
    _plot_low_r_branch(
        ax_sc2,
        i[low_r_branch_mask],
        v[low_r_branch_mask] - r_sc * i[low_r_branch_mask],
        sc_fit_list,
        r_bounded_label,
    )

    # colored splits
    for mask in splits:
        i_mask = i[~low_r_branch_mask][mask]
        v_mask = v[~low_r_branch_mask][mask]
        color = next(colors)
        ax.scatter(i_mask, v_mask, c=color, zorder=-1)
        ax_sc.scatter(i_mask, v_mask, ec="darkgrey", fc="none", s=5, zorder=-2)
        for i_ in i_hs:
            if np.isin(i_, i_mask):
                ax_sc.axvline(i_, color=color, linewidth=2)
                ax_sc2.axvline(i_, color=color, linewidth=2)
        _plot_sweep_vs_time(sweep_axs, color, t[~low_r_branch_mask][mask], i_mask, v_mask)

    ax.scatter(i[low_r_branch_mask], v[low_r_branch_mask], c="lightgrey", zorder=-1)

    # markers for I_latch, I_sw, I_hs
    _add_markers(ax, sc_fit_list, i_latch, v_latch, i_hs, v_hs, i_sw, label=False)
    _add_markers(ax_sc, sc_fit_list, i_latch, v_latch, i_hs, v_hs, i_sw, label=True)
    _add_markers(
        ax_sc2,
        sc_fit_list,
        i_latch,
        v_latch - r_sc * np.array(i_latch),
        i_hs,
        v_hs - r_sc * np.array(i_hs),
        i_sw,
        label=True,
    )

    lines, labels = ax.get_legend_handles_labels()
    lines_sc, labels_sc = ax_sc.get_legend_handles_labels()
    ax.legend(lines + lines_sc, labels + labels_sc, loc="upper left", fontsize=9, ncol=2)
    plt.close()

    return mainfig, supp_figs


def pnrd_iv(
    measurement_id: int,
    switching_voltage_bound: float = 100e-3,
    sc_branch_current_fit_limit: float = 5e-6,
    low_r_branch_split_percentile=0.95,
    normal_branch_split_percentile=0.95,
    resistance_test_points_A=[5e-6],
    hotspot_exclusion_multiplier: float = 5,
) -> AnalysisFunctionOutput:
    """
    Extract FOMs from IV measurements on PNRDs. This function has an associated analysis view (analysis_pnrd_iv).

    The low-resistivity branch is isolated by splitting the data at large jumps, and taking the two
    branches closest to the origin.  Taking the positive side of up-sweeping branches, and the
    negative side of down-sweeping branches allows insignificant hotspot branches to be avoided.
    The low-resistivity branch is then split (giving a switching current) into superconducting and
    switching branches using an elbow-finding algorithm, and each of these branch is fit to find
    resistances.  The hotspot current is found by taking the part of the normal branch with the
    smallest absolute current.

    Args:
        measurement_id:
        switching_voltage_bound (float): Defines window within which the switching and SC branches
            reside.  Helps isolate low-resisitivity branch from normal branches.
        sc_branch_current_fit_limit (float): Points within this limit are used for an initial fit of
            the superconducting branch.  This fit is then used to determine if all points are along
            this line.
        low_r_branch_split_percentile (float): The percentile of jump sizes used as a threshold to
            determine where to split off the low-R branch.
        normal_branch_split_percentile (float): The percentile of jump sizes used as a threshold to
            determine where to split the normal branch into segments.
        hotspot_exclusion_multiplier (float): The hotspot branch is separated from the superconducting branch by
            extending the zone of the superconducting branch by this multiplier times the mean.

    Returns:
        The Analysis output given the measurement id.

        The :code:`output` fields is specified as follows:

        :code:`output`: ::

            {
                "current_latch_A": float,               # current at which the switching branch ends and goes normal
                "current_switch_A": float,              # current at which slope changes, indicating SC -> SW
                "current_hotspot_A": float,             # minimum current that normal branch reaches
                "resistance_sc_ohm": float,             # average resistance (slope) of SC branch
                "resistance_sc_rel_err": float          # error for resistance of SC branch
                "resistance_switching_ohm": float,      # average resistance (slope) of switching branch
                "resistance_bounded_sc_ohm": float      # average resistance (slope) of bounded SC branch
                "resistance_sc_ohm_rsquared": float     # r2 value for resistance (slope) of SC branch
                "resistance_test_points_A": List(float) # bias currents at which to calculate the resistance along the
                                                        #   low-resistivity branch
            }

    Owner:
        Chris Wilen (cwilen@psiquantum.com)
    """
    measurement = models.db.session.get(models.Measurement, measurement_id)
    df = measurement_to_dataframe(measurement)
    df = df if {"current_measure_A", "voltage_snspd_measure_V", "voltage_source_V"}.issubset(df.columns) else format_electrical_iv_data(df)
    metadata = extract_common_metadata(measurement)
    i, v = df.current_measure_A.values, df.voltage_snspd_measure_V.values

    supp_figs = {}

    if np.ptp(i) < 1e-6:
        raise ValueError("The current covers a range of less than 1uA, indicating bad data.")

    low_r_branch_mask, sc_split_fig = _filter_low_r_branch(
        i,
        v,
        v_thresh=switching_voltage_bound,
        split_percentile=low_r_branch_split_percentile,
    )
    if sc_split_fig:
        supp_figs["isolate_low_R_branch"] = sc_split_fig

    # SC & SW branch
    try:
        bounds, figs_sc_bounds, bounded_sc_fit = _find_sc_branch_bounds(
            i[low_r_branch_mask],
            v[low_r_branch_mask],
            fit_bound_i=sc_branch_current_fit_limit,
        )
        bounded_sc_slope = bounded_sc_fit.params["slope"].value
        bounded_sc_slope_rsquared = bounded_sc_fit.rsquared
        if figs_sc_bounds:
            supp_figs.update(figs_sc_bounds)
    except (ValueError, AttributeError):
        bounds = []
        bounded_sc_slope = np.nan
        bounded_sc_slope_rsquared = np.nan
    sc_fit_list, idx_sc_branch = _fit_low_res_branches(i[low_r_branch_mask], v[low_r_branch_mask], bounds)

    splits, splits_fig = _split_at_jumps(
        i[~low_r_branch_mask],
        v[~low_r_branch_mask],
        thresh_percentile=normal_branch_split_percentile,
    )
    if splits_fig:
        supp_figs["split_normal_branch"] = splits_fig
    if len(i[~low_r_branch_mask]) > 2:
        arg_latch = [i[low_r_branch_mask].argmin(), i[low_r_branch_mask].argmax()]
        i_latch = i[low_r_branch_mask][arg_latch]
        v_latch = v[low_r_branch_mask][arg_latch]
        # hotspot current is point closest to origin that is > multiplier * std from sc branch
        sc_fit, sc_mask = sc_fit_list[_idx_sc_from_fit_list(sc_fit_list)]
        sc_zone = hotspot_exclusion_multiplier * np.std(
            np.abs(v[low_r_branch_mask][sc_mask] - sc_fit.eval(x=i[low_r_branch_mask][sc_mask]))
        )
        sc_branch_with_buffer_mask = np.abs(v - sc_fit.eval(x=i)) < sc_zone
        i_hs = [
            np.nanmax(
                i[~low_r_branch_mask & ~sc_branch_with_buffer_mask & (i < 0)],
                initial=np.nan,
            ),
            np.nanmin(
                i[~low_r_branch_mask & ~sc_branch_with_buffer_mask & (i > 0)],
                initial=np.nan,
            ),
        ]
        arg_hs = np.argwhere(i == i_hs[0]), np.argwhere(i == i_hs[1])
        v_hs = [np.squeeze(v[idx][0]) if not np.size(idx) == 0 else np.nan for idx in arg_hs]
    else:
        i_latch = [np.nan, np.nan]
        v_latch = [np.nan, np.nan]
        i_hs = [np.nan, np.nan]
        v_hs = [np.nan, np.nan]
    i_sw = bounds or i_latch
    slopes = [fit.params["slope"] for fit, _ in sc_fit_list]
    sc_slope = slopes[idx_sc_branch]
    sc_r2 = sc_fit_list[idx_sc_branch][0].rsquared
    if len(slopes) == 1:
        r_sw = np.nan, np.nan
    elif len(slopes) == 2:
        r_sw = slopes[:]
        r_sw[idx_sc_branch] = np.nan
    else:  # len(slopes) == 3
        r_sw = slopes[0], slopes[-1]

    mainfig, supp_figs2 = _generate_figures(
        i,
        v,
        low_r_branch_mask,
        sc_fit_list,
        i_latch,
        v_latch,
        i_hs,
        v_hs,
        i_sw,
        splits,
        bounded_sc_slope,
        bounded_sc_slope_rsquared,
        _generate_i_to_v_fns(df),
    )
    supp_figs.update(supp_figs2)
    mdata_str = metadata_header_str(metadata, measurement_id)
    for fig in [mainfig] + list(supp_figs.values()):
        title = fig.suptitle(mdata_str, fontfamily="monospace")
        title.set_fontsize(title.get_fontsize() * min(1, fig.get_window_extent().width / title.get_window_extent().width))

    foms = {
        "current_hotspot_A": np.max(i_hs),
        "current_switch_A": np.max(i_sw),
        "current_latch_A": np.max(i_latch),
        "resistance_sc_ohm": sc_slope.value,
        "resistance_sc_ohm_rsquared": sc_r2,
        "resistance_sc_rel_err": sc_slope.stderr / sc_slope.value,
        "resistance_switching_ohm": np.mean(np.abs(r_sw)),
        "resistance_bounded_sc_ohm": bounded_sc_slope,
        "resistance_bounded_sc_ohm_rsquared": bounded_sc_slope_rsquared,
        "resistance_at_test_points": _resistance_at_currents(i[low_r_branch_mask], v[low_r_branch_mask], resistance_test_points_A),
    }
    return AnalysisFunctionOutput(
        output=foms,
        summary_plot=matplotlib_fig_to_png(mainfig, layout_engine=None),
        measurement_id=measurement_id,
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supp_figs, layout_engine=None),
        meta=metadata,
    )
