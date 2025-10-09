from itertools import pairwise
from types import SimpleNamespace
from typing import List, Union

import matplotlib.pyplot as plt
import numpy as np
from lmfit.models import ConstantModel, ExponentialModel, LinearModel
from matplotlib.ticker import EngFormatter
from pandas import DataFrame
from scipy.signal import find_peaks, peak_widths
from scipy.stats import norm
from sklearn.mixture import GaussianMixture
from sklearn.neighbors import KernelDensity

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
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


def _find_rise_start_idx(v, max_idx):
    """Go backwards from max until stops decreasing."""
    delta = np.sign(np.diff(v))
    flipped = np.concatenate([np.flip(delta[:max_idx]), [0]])

    return max_idx - np.argwhere(flipped != 1)[0][0]


def _fit_rise(t, v):
    model = ExponentialModel() + ConstantModel()
    params = ExponentialModel().guess(v, x=t) + ConstantModel().make_params(c=v[0])
    return model.fit(v, x=t, params=params)


def _fit_decay(t, v):
    model = ExponentialModel() + ConstantModel()
    params = ExponentialModel().guess(v, x=t) + ConstantModel().make_params(c=v[-1])
    return model.fit(v, x=t, params=params)


def _fit_decay_log(t, v, window_ratio=0.5):
    logv = np.log(v - v.min() + 1.0e-15)
    L = int(len(t) * window_ratio)
    best_fit = SimpleNamespace()
    best_fit.residual = [np.inf]
    for start in range(len(t) - L):
        for end in range(start + L, len(t)):
            params = LinearModel().guess(logv[start:end], x=t[start:end])
            fit = LinearModel().fit(logv[start:end], x=t[start:end], params=params)  # , nan_policy='omit')
            if np.sum(fit.residual) < np.sum(best_fit.residual):
                best_fit = fit

    best_fit.params.add("decay", expr="-1/slope")
    best_fit.params.add("amplitude", expr="exp(intercept)")

    return best_fit


def _fit_pulse(t, v, decay_fit_range, plot=False):
    mask = ((t.min() + 0.1 * np.ptp(t)) < t) & (t < (t.min() + 0.95 * np.ptp(t)))
    t, v = t[mask], v[mask]
    peak_idx = np.argmax(v)
    rise_start_idx = _find_rise_start_idx(v, peak_idx)
    try:
        rise_fit = _fit_rise(t[rise_start_idx:peak_idx], v[rise_start_idx:peak_idx])
    except Exception:
        rise_fit = None
    try:
        lower_bound = t[peak_idx] if decay_fit_range[0] is None else decay_fit_range[0]
        fit_mask = (lower_bound <= t) & (t <= decay_fit_range[1])
        decay_fit = _fit_decay(t[fit_mask], v[fit_mask])
        # decay_fit = _fit_decay_log(t[fit_mask], v[fit_mask])
        decay_fit.userkws["x_full"] = t[fit_mask]
    except Exception:
        decay_fit = None
    return rise_fit, decay_fit


def _trace_has_pulse(df_trace):
    std_1ns = np.std(df_trace.ch1_voltage[df_trace.time_s < df_trace.time_s.iloc[0] + 1e-9])
    return ~np.all(np.std(df_trace.ch1_voltage) < 3 * std_1ns)


def signal_max(df, groupby):
    """Use the maximum of each time trace as the signal height."""
    df_groups = df.groupby(groupby + ["trace_n"])["ch1_voltage"]
    signal_heights = df_groups.max()
    return signal_heights, None, None


def smoothed_signal_at_t(df, groupby):
    """Find the time at which the most signals have a maximum, and use as trigger to determine signal height."""
    time = np.sort(df.time_s.unique())
    df["ch1_voltage_smoothed"] = df.groupby(["voltage_source_V", "trace_n"]).ch1_voltage.rolling(10).mean().reset_index(drop=True)
    df_groups = df.groupby(groupby + ["trace_n"])

    # argmaxs = df_groups.agg(np.argmax)
    argmaxs = df_groups.ch1_voltage_smoothed.agg(np.argmax)[[_trace_has_pulse(trace) for _, trace in df_groups]]

    arg_sel = (
        argmaxs[(time.min() + 0.0 * np.ptp(time) < time[argmaxs]) & (time[argmaxs] < time.min() + 0.75 * np.ptp(time))].mode().to_numpy()[0]
    )

    mean_trace = df.groupby("time_s").ch1_voltage.mean()
    mean_trace_smoothed = df.groupby("time_s").ch1_voltage_smoothed.mean()

    signal_heights = df_groups.ch1_voltage_smoothed.agg(lambda x: x.to_numpy()[arg_sel])

    fig, ax = plt.subplots(figsize=(6.4, 4.8), tight_layout=True)
    ax2 = ax.twinx()
    ax.set_title("Optimal trigger time")
    ax.set_ylabel("Time of trace max (counts)")
    ax2.set_ylabel("Mean signal")
    ax.set_xlabel("Time")
    ax.xaxis.set_major_formatter(EngFormatter("s"))
    ax2.yaxis.set_major_formatter(EngFormatter("V"))
    ax.yaxis.label.set_color("C0")
    ax2.yaxis.label.set_color("C1")
    ax.hist(time[argmaxs], bins=time - np.diff(time)[0] / 2)
    ax2.plot(time, mean_trace, "C1")
    ax2.plot(time, mean_trace_smoothed, "C1")
    ax.axvline(time[arg_sel], color="r", lw=0.5)
    figs = {"signal_heights_signal_at_t": fig}
    plt.close(fig)

    for params, df_sel in df.groupby(groupby):
        fig, ax = plt.subplots(figsize=(6.4, 4.8), tight_layout=True)
        ax.set_ylabel("Signal")
        ax.set_xlabel("Time")
        ax.xaxis.set_major_formatter(EngFormatter("s"))
        ax.yaxis.set_major_formatter(EngFormatter("V"))
        n_traces = len(df.trace_n.unique())
        for _, df_sel_ in df.groupby("trace_n"):
            ax.plot(df_sel_.time_s, df_sel_.ch1_voltage, color="C0", linewidth=0.2, alpha=(1 - np.exp(-1 / n_traces) + 0.2))
            ax.plot(
                df_sel_.time_s,
                df_sel_.ch1_voltage_smoothed,
                color="C1",
                linewidth=0.2,
                alpha=(1 - np.exp(-1 / n_traces) + 0.2),
            )
        figs[f"signal_heights_signal_at_t_{str(params)}"] = fig
        plt.close(fig)

    def draw_trigger(ax):
        ax.axvline(time[arg_sel], ls="--", lw=1, color="r")

    return signal_heights, figs, draw_trigger


def signal_at_t(df, groupby):
    """Find the time at which the most signals have a maximum, and use as trigger to determine signal height."""
    time = np.sort(df.time_s.unique())
    df_groups = df.groupby(groupby + ["trace_n"])
    # argmaxs = df_groups.agg(np.argmax)
    argmaxs = df_groups.ch1_voltage.agg(np.argmax)[[_trace_has_pulse(trace) for _, trace in df_groups]]

    # if all traces have no signal
    if len(argmaxs) == 0:
        bin_centers = np.array([1, 2])
    else:
        bin_centers = np.arange(argmaxs.min() - 1, argmaxs.max() + 1)

    hist, _ = np.histogram(argmaxs, bins=bin_centers - 0.5)  # ignoring last bin should be fine
    peak_args, _ = find_peaks(hist, distance=5, height=0.8 * np.max(hist))
    if len(peak_args) == 0:
        peak_args = [np.argmax(hist)]
    arg_sel = bin_centers[peak_args][np.argmin(np.abs(len(time) / 2 - bin_centers[peak_args]))]

    mean_trace = df.groupby("time_s").ch1_voltage.mean()

    signal_heights = df_groups.ch1_voltage.agg(lambda x: x.to_numpy()[arg_sel])

    fig, ax = plt.subplots(figsize=(6.4, 4.8), tight_layout=True)
    ax2 = ax.twinx()
    ax.set_title("Optimal trigger time")
    ax.set_ylabel("Time of trace max (counts)")
    ax2.set_ylabel("Mean signal")
    ax.set_xlabel("Time")
    ax.xaxis.set_major_formatter(EngFormatter("s"))
    ax2.yaxis.set_major_formatter(EngFormatter("V"))
    ax.yaxis.label.set_color("C0")
    ax2.yaxis.label.set_color("C1")
    ax.hist(time[argmaxs], bins=time - np.diff(time)[0] / 2)
    ax2.plot(time, mean_trace, "C1")
    ax.axvline(time[arg_sel], color="r", lw=0.5)
    for peak in peak_args:
        ax.axvline(time[peak], color="r", lw=0.3, ls="--")
    plt.close(fig)

    def draw_trigger(ax):
        ax.axvline(time[arg_sel], ls="--", lw=1, color="r")

    return signal_heights, {"signal_heights_signal_at_t": fig}, draw_trigger


def signal_dist_at_t_minus(df, groupby, df_outputs):
    """Find the time at which the most signals have a maximum, and use 2 ns before as trigger to determine signal height."""
    time = np.sort(df.time_s.unique())
    df_groups = df.groupby(groupby + ["trace_n"])
    # argmaxs = df_groups.agg(np.argmax)
    argmaxs = df_groups.ch1_voltage.agg(np.argmax)[[_trace_has_pulse(trace) for _, trace in df_groups]]

    # if all traces have no signal
    if len(argmaxs) == 0:
        bin_centers = np.array([1, 2])
    else:
        bin_centers = np.arange(argmaxs.min() - 1, argmaxs.max() + 1)

    hist, _ = np.histogram(argmaxs, bins=bin_centers - 0.5)  # ignoring last bin should be fine
    peak_args, _ = find_peaks(hist, distance=5, height=0.8 * np.max(hist))
    if len(peak_args) == 0:
        peak_args = [np.argmax(hist)]
    arg_trig = bin_centers[peak_args][np.argmin(np.abs(len(time) / 2 - bin_centers[peak_args]))]
    arg_sel = np.argmin(np.abs(time[arg_trig] - 2e-9 - time))

    signal_heights = df_groups.ch1_voltage.agg(lambda x: x.to_numpy()[arg_sel])

    group0 = tuple([df[name].max() if name == "optical_attenuation_dB" else df[name].min() for name in groupby])

    gb = signal_heights.reset_index().groupby(groupby).ch1_voltage
    gb_outputs = df_outputs.groupby(groupby).gauss_fit_means
    mean0, std0 = gb.get_group(group0).mean(), gb.get_group(group0).std()

    fig, ax = plt.subplots()
    ax.hist(gb.get_group(group0) - mean0)
    ax.axvline(mean0 - 2 * std0, c="r")
    ax.axvline(mean0 + 2 * std0, c="r")

    ratio = []
    for group_params, df_ in gb:
        peak_shift = gb_outputs.get_group(group_params).iloc[0][0] - gb_outputs.get_group(group0).iloc[0][0]
        within_2std = np.abs(gb.get_group(group_params) - peak_shift - mean0) < 2 * std0
        ratio.append(np.sum(within_2std) / len(within_2std))

        hist, bins = np.histogram(gb.get_group(group_params) - peak_shift)
        ax.step(bins[:-1], hist, where="pre", label=", ".join([f"{x:.3f}" for x in group_params]))
    ax.legend()

    df_outputs["baseline_ratio"] = ratio

    return fig


def signal_around_t(df, groupby, pre=0, post=5):
    """
    Find the time at which the most signals have a maximum, and use the maximum within a set range around this trigger
    to determine signal height.
    """
    time = np.sort(df.time_s.unique())
    df_groups = df.groupby(groupby + ["trace_n"])["ch1_voltage"]
    argmaxs = df_groups.agg(np.argmax)
    mode_arg = argmaxs[argmaxs > 1].mode().to_numpy()[0]
    signal_heights = df_groups.agg(lambda x: x.to_numpy()[mode_arg - pre : mode_arg + post].max())

    fig, ax = plt.subplots(figsize=(6.4, 4.8), tight_layout=True)
    ax.set_title("Optimal trigger time")
    ax.set_ylabel("Time of trace max (counts)")
    ax.set_xlabel("Time")
    ax.xaxis.set_major_formatter(EngFormatter("s"))
    ax.hist(time[argmaxs], bins=time - np.diff(time)[0] / 2)
    ax.axvline(mode_arg - pre, color="r", lw=0.5)
    ax.axvline(mode_arg + post, color="r", lw=0.5)
    plt.close(fig)

    def draw_range(ax):
        ax.axvspan(time[mode_arg - pre], time[mode_arg + post], alpha=0.25, color="red")

    return signal_heights, fig, draw_range


def _calculate_peaks_dips(pdf):
    """
    First, all peaks are found in pdf.  The two peaks with the highest prominence are assumed to be next to each other.
    Peaks are removed by size until the remaining peaks are all separated by at least half the distance between the
    two most prominent peaks.  The lowest point between each of these peaks is then taken to be the optimal threshold.
    """
    peaks, props = find_peaks(pdf, prominence=0)
    d = 2 if len(peaks) <= 1 else abs(np.diff(peaks[props["prominences"].argsort()])[-1])
    peaks, _ = find_peaks(np.log(pdf), distance=int(d / 2))
    dips = [p1 + pdf[p1:p2].argmin() for p1, p2 in pairwise(peaks)]
    return peaks, dips


def _fit_with_gauss(sig_heights, hist, peak_means, peak_fwhms):
    # smoothed_hist = np.log(gaussian_filter(hist[0], 2))
    # peak_means, _ = find_peaks(smoothed_hist, prominence=2)
    # peak_fwhms = peak_widths(smoothed_hist, peak_means, 0.707)[0] * np.diff(hist[1][:2])
    # if len(peak_means) == 0:
    #     peak_means, peak_fwhms = np.array([np.argmax(smoothed_hist)]), np.array([10])

    sigma = peak_fwhms / (2 * np.sqrt(2 * np.log(2)))

    gmm = GaussianMixture(
        covariance_type="diag",
        n_components=len(peak_means),
        means_init=peak_means.reshape(-1, 1),
        precisions_init=(1 / sigma**2).reshape(-1, 1),
        random_state=0,
    )
    gmm.fit(sig_heights.reshape(-1, 1))

    return gmm.means_.ravel(), np.sqrt(gmm.covariances_.ravel()), gmm.weights_.ravel()


def _analyze_n_traces(df, signal_heights_by_method, signal_range, decay_fit_range, bandwidth=0.005, ax_mod_fns=[]):
    s_all = np.concatenate([signal_heights.to_numpy() for _, signal_heights in signal_heights_by_method.items()])
    s_range = np.arange(signal_range[0] - 3 * bandwidth, signal_range[1] + 3 * bandwidth, bandwidth / 3)
    pdfs = {}
    hists = {}
    for method_name, signal_heights in signal_heights_by_method.items():
        kde = KernelDensity(bandwidth=bandwidth).fit(signal_heights.to_numpy()[:, np.newaxis])
        pdfs[method_name] = np.exp(kde.score_samples(s_range[:, np.newaxis]))
        hists[method_name] = np.histogram(signal_heights.to_numpy()[:, np.newaxis], bins=s_range[::3])

    primary_pdf = next(iter(pdfs.values()))
    primary_hist = next(iter(hists.values()))
    density_peaks_idx, density_dips_idx = _calculate_peaks_dips(primary_pdf)
    density_peaks = s_range[density_peaks_idx]
    # thresholds = s_range[density_dips_idx].tolist()
    peak_fwhms = peak_widths(primary_pdf, density_peaks_idx)[0] * np.diff(s_range)[0]

    _sig_heights = next(iter(signal_heights_by_method.items()))[1].to_numpy()
    gauss_means, gauss_sigmas, gauss_weights = _fit_with_gauss(_sig_heights, primary_hist, density_peaks, peak_fwhms)
    thresholds = ((gauss_means[:-1] + gauss_means[1:]) / 2).tolist()
    snr = (gauss_means[1:] - gauss_means[:-1]) / gauss_sigmas[:-1] if len(gauss_means) > 1 else np.array([])

    mean_traces = []
    counts_by_photon_number = []
    n = np.array(list(df.groupby("trace_n").groups.keys()))
    for low, high in pairwise([-np.inf] + thresholds + [np.inf]):
        sig_heights = next(iter(signal_heights_by_method.values())).values
        bounded_ns = n[(low < sig_heights) & (sig_heights <= high)]
        mean_trace = df[df.trace_n.isin(bounded_ns)].groupby("time_s").mean().reset_index()
        if (len(mean_trace) == 0) or (not _trace_has_pulse(mean_trace)):
            rise_fit, decay_fit = None, None
        else:
            rise_fit, decay_fit = _fit_pulse(mean_trace.time_s.to_numpy(), mean_trace.ch1_voltage.to_numpy(), decay_fit_range)
        mean_traces.append((mean_trace, rise_fit, decay_fit))
        counts_by_photon_number.append(len(bounded_ns))

    fig, axs = plt.subplots(1, 2, sharey=True, figsize=(6.4, 4.8), width_ratios=(7, 3), tight_layout=True)
    axs[0].set_ylabel("Signal")
    axs[0].set_xlabel("Time")
    axs[0].xaxis.set_major_formatter(EngFormatter("s"))
    axs[0].yaxis.set_major_formatter(EngFormatter("V"))
    for ax_mod_fn in ax_mod_fns:
        ax_mod_fn(axs[0])
    axs[1].set_xlabel("Detection PDF")
    axs[1].set_xscale("log")
    n_traces = len(df.trace_n.unique())
    for _, df_sel in df.groupby("trace_n"):
        axs[0].plot(df_sel.time_s, df_sel.ch1_voltage, color="C0", linewidth=0.2, alpha=(1 - np.exp(-1 / n_traces) + 0.2))
    for name, pdf in pdfs.items():
        axs[1].plot(pdf / (pdf.sum() * np.diff(s_range[:2])), s_range, label=name)
    for mean, sigma, weight in zip(gauss_means, gauss_sigmas, gauss_weights):
        fit = weight * norm.pdf(s_range, loc=mean, scale=sigma)  # * len(x_pca_) * np.diff(edges[:2])
        axs[1].plot(fit, s_range, "k")
    axs[1].barh(
        primary_hist[1][:-1],
        primary_hist[0] / (primary_hist[0].sum() * np.diff(primary_hist[1][:2])),
        align="edge",
        alpha=0.5,
        height=np.diff(primary_hist[1][:2]),
        color="C1",
    )

    axs[1].scatter(primary_pdf[density_peaks_idx] / (primary_pdf.sum() * np.diff(s_range[:2])), density_peaks, c="C3")
    s_range_mask = (s_all.min() - bandwidth / 3 <= s_range) & (s_range <= s_all.max() + bandwidth / 3)
    # min_pdf = np.min([pdf[s_range_mask].min() / (pdf.sum() * np.diff(s_range[:2])) for pdf in pdfs.values()])
    min_pdf = 1 / (primary_hist[0].sum() * np.diff(primary_hist[1][:2]))
    max_pdf = np.max([pdf[s_range_mask].max() / (pdf.sum() * np.diff(s_range[:2])) for pdf in pdfs.values()])
    for thresh in thresholds:
        axs[0].axhline(thresh, color="k", linestyle="--", linewidth=1)
        axs[1].axhline(thresh, color="k", linestyle="--", linewidth=1)
    for _, rise_fit, decay_fit in mean_traces:
        if decay_fit:
            axs[0].plot(decay_fit.userkws["x"], decay_fit.best_fit, "k:")

    axs[1].set_xlim([0.5 * min_pdf, 2.0 * max_pdf])
    axs[1].legend()

    plt.close(fig)

    return fig, {
        "thresholds": thresholds,
        "decay_times": [fit.params["decay"].value for _, _, fit in mean_traces if fit],
        "decay_times_rel_err": [
            fit.params["decay"].stderr / fit.params["decay"].value for _, _, fit in mean_traces if fit if fit.params["decay"].stderr
        ],
        "signal_height_centers": density_peaks.tolist(),
        "signal_height_fwhms": peak_fwhms.tolist(),
        "counts_by_photon_number": counts_by_photon_number,
        "mean_photon_number": sum(i * n for i, n in enumerate(counts_by_photon_number)) / sum(counts_by_photon_number),
        "gauss_fit_means": gauss_means.tolist(),
        "gauss_fit_sigmas": gauss_sigmas.tolist(),
        "gauss_fit_weights": gauss_weights.tolist(),
        "SNR": snr.tolist(),
        "SNR01": snr[0] if len(snr) > 0 else np.nan,
    }


SignalHeightCalculators = {
    "signal_at_t": signal_at_t,
    "smoothed_signal_at_t": smoothed_signal_at_t,
    "signal_around_t": signal_around_t,
    "signal_max": signal_max,
}


def detector_timetraces(
    measurement_id: int,
    groupby: Union[List[str], None] = None,
    signal_height_calculators: List[str] = ["signal_at_t"],
    decay_fit_range: List[Union[None, float]] = [None, None],
    readout_resistance: Union[None, float] = None,
    num_bins: int = 100,
):
    """
    Extract FOMs from time traces on PNRDs.

    The max value of each trace is histogrammed to find thresholds between number levels and associated separation
    fidelities.  All traces within a level are averaged and the average is fit to find a decay time.

    Args:
        measurement_id:
        groupby (List[str]): Traces will be split into groups and analyzed separately based on this parameter.
        signal_height_calculators (List[function_names]): List of functions used to extract a signal height from a
            trace.  Current options are signal_at_t, signal_around_t, signal_max.
        decay_fit_range (float, float): min and max time in seconds specifying range over which to fit decay.  If None
            is used for the min, the peak will be used.
        readout_resistance (float): readout resistance including any series resistance added.  Used to calculate
            inductances from the decay times.
        num_bins (int): the number of bins and the KDE bandwidth are determined by taking the full signal range,
            dividing by this number, and rounding to the nearest multiple the the LSB.

    Returns:
        The Analysis output given the measurement id, split into each combination of optical
        attenuation and bias.

        The :code:`output` fields is specified as follows:

        :code:`output`: ::

            {
                "groupby",
                "df:thresholds": list,                     # determined thresholds to split photon numbers
                "df:decay_times": list,                    # time constant of exponential decay for each number splitting
                "df:decay_times_rel_err": list,            # relative uncertainty in decay times
                "df:signal_height_centers": list,          # center of distribution of signal heights for each number split from find_peaks
                "df:signal_height_fwhms": list,            # fwhm of distribution of signal heights for each number split from find_peaks
                "df:counts_by_photon_number": list,        # number of traces with signal height between thresholds
                "df:mean_photon_number": list,             # average photon number across all levels
                "df:inductances_nanowire": list,           # inductances calculated from the decay time of the signal
                "df:inductances_nanowire_rel_err": list,   # relative err in nanowire inductances
                "df:gauss_fit_means": list,                # the mean values in signal height of each peak, calculated from gauss fits
                "df:gauss_fit_sigmas": list,               # sigma for each peak from gauss fits
                "df:gauss_fit_weights": list,              # weight of each peak from gauss fits
                "SNR": list,                               # SNR of each peak $n$ to the $n-1$ peak
                "SNR01": list,                             # SNR of the first peak to the 0th peak
                "decay_time_median": float              # median value of decay times from fit
            }
    """
    measurement = models.db.session.get(models.Measurement, measurement_id)
    df = measurement_to_dataframe(measurement)
    metadata = extract_common_metadata(measurement)

    if decay_fit_range[1] is None:
        decay_fit_range[1] = np.inf
    if groupby is None:
        groupby = ["attenuation_dB", "optical_attenuation_dB", "voltage_source_V", "trigger_level"]
        groupby = [col for col in groupby if col in df.columns]

    outputs = []
    figs = {}

    signal_heights = {}
    mod_ax_fns = []
    for signal_height_calculator in signal_height_calculators:
        signal_heights_fn = SignalHeightCalculators[signal_height_calculator]
        sig_heights, fig_sig_heights, ax_mod_fn = signal_heights_fn(df, groupby)
        signal_heights[signal_heights_fn.__name__] = sig_heights
        mod_ax_fns.append(ax_mod_fn)
        if fig_sig_heights is not None:
            figs.update(fig_sig_heights)

    # define bandwidth and round to nearest step in voltage (signal size)
    lsb = df.ch1_voltage.drop_duplicates().sort_values().diff().min()
    bandwidth = np.ptp(df.ch1_voltage.to_numpy()) / num_bins
    bandwidth = max(1, bandwidth // lsb) * lsb

    for param_vals, df_sel in df.groupby(groupby):
        _fig, _foms = _analyze_n_traces(
            df_sel,
            {name: sig_heights.groupby(groupby).get_group(param_vals) for name, sig_heights in signal_heights.items()},
            (df.ch1_voltage.min(), df.ch1_voltage.max()),
            decay_fit_range,
            bandwidth=bandwidth,
            ax_mod_fns=mod_ax_fns,
        )
        _foms["mean_count_rate"] = _foms["mean_photon_number"] * (
            float(measurement.run.config.get("measurement_configuration", {}).get("laser_repetition_rate_MHz", np.nan)) * 1e6
        )
        _foms["inductances_nanowire"] = [
            readout_resistance * tau if readout_resistance is not None else np.nan for tau in _foms["decay_times"]
        ]
        _foms["inductances_nanowire_rel_err"] = _foms["decay_times_rel_err"]
        param_vals_ = [
            param_val if param_name != "voltage_source_V" else round(1e6 * df_sel.current_measure_A.mean(), 3)
            for param_name, param_val in zip(groupby, param_vals)
        ]
        rename_mapping = {
            "optical_attenuation_dB": "Atten (dB)",
            "attenuation_dB": "Atten (dB)",
            "voltage_source_V": "$I_{{bias}}$ ($\mu$A)",
            "trigger_level": "$V_{{thresh}}$ (V)",
        }
        groupby_ = [rename_mapping[name] if name in rename_mapping else name for name in groupby]
        params_label = "; ".join(
            [f"{param_name} = {param_val:.3f}" for param_name, param_val in sorted(zip(groupby_, param_vals_), key=lambda pair: pair[0])]
        )
        median_decay = np.nanmedian(_foms["decay_times"])
        mean_rr = EngFormatter("cps").format_data(_foms["mean_count_rate"]) if np.isfinite(_foms["mean_count_rate"]) else np.nan
        label = (
            f"{params_label}\nMean photon num = {_foms['mean_photon_number']}\n"
            f"Mean rep rate = {mean_rr}\n"
            f"$\\tau_{{mdn}}$ = {EngFormatter('s').format_data(median_decay) if np.isfinite(median_decay) else np.nan}"
        )
        _fig.axes[0].legend([_fig.axes[0].lines[1]], [label], loc="upper center")
        params = {param_name: float(param_val) for param_name, param_val in zip(groupby, param_vals)}
        figs[stringify(params)] = _fig
        outputs.append({**params, **_foms, **{"fig_name": stringify(params), "current_measure_A": df_sel.current_measure_A.mean()}})
        _foms = {}

    df_outputs = DataFrame(outputs)

    # find signal heights at t0 - 2 ns
    figs["baseline_ratio"] = signal_dist_at_t_minus(df, groupby, df_outputs)

    mdata_str = metadata_header_str(metadata, measurement_id)
    for fig in figs.values():
        title = fig.suptitle(mdata_str, fontfamily="monospace")
        title.set_fontsize(title.get_fontsize() * min(1, fig.get_window_extent().width / title.get_window_extent().width))

    mainfig = figs[stringify({param_name: float(np.percentile(df[param_name].unique(), 50, method="nearest")) for param_name in groupby})]

    df_outputs_dict = {"df": df_outputs.to_dict("list")}
    df_outputs_dict["groupby"] = groupby
    df_outputs_dict["decay_time_median"] = float(np.nanmedian(np.concatenate(df_outputs["decay_times"].values)))
    df_outputs_dict["SNR01_median"] = float(np.nanmedian(np.hstack(df_outputs["SNR01"].values)))

    return AnalysisFunctionOutput(
        output=df_outputs_dict,
        summary_plot=matplotlib_fig_to_png(mainfig, layout_engine=None),
        measurement_id=measurement_id,
        supplementary_plots=matplotlib_fig_dict_to_png_dict(figs, layout_engine=None),
        meta=metadata,
    )
