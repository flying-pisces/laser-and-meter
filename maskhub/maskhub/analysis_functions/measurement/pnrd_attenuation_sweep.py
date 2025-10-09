from itertools import zip_longest
from typing import Iterable

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from lmfit.models import Model
from matplotlib.ticker import EngFormatter
from scipy import constants
from scipy.spatial import ConvexHull
from scipy.spatial.qhull import QhullError

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import (
    extract_common_metadata,
    measurement_to_dataframe,
    metadata_header_str,
)
from maskhub.analysis_functions.utils.detector_statistics import (
    binomial_matrix,
    counting_matrix,
    one_plus_count_vector,
    poisson_state_matrix,
)
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png,
)


def _find_atten_at_rate(df, target_rates):
    atten_with_max_cr = df.loc[df.pcr.idxmax()].attenuation_dB
    # only look at data with a higher attenuation than the max count rate to avoid points where the device has latched
    df_ = df[df.attenuation_dB >= atten_with_max_cr].sort_values("attenuation_dB")
    crossing_idx = np.argmax(df_.pcr.values < np.array(target_rates)[:, np.newaxis], axis=1)
    df_crossings = [df_.iloc[idx_set] for idx_set in crossing_idx[:, np.newaxis] + np.array([0, -1])]
    attens = [
        np.flip(np.interp(target_rate, df_crossing.pcr, df_crossing.attenuation_dB))
        for target_rate, df_crossing in zip(target_rates, df_crossings)
    ]
    for i, rate in enumerate(target_rates):
        if np.all(df.pcr < rate) or np.all(df.pcr > rate):
            attens[i] = np.nan
    return attens


def _generate_decay_fit_figs(results, laser_rep_rate):
    suppfigs = {}
    for row in results:
        if row["fit"] is not None:
            fig, ax = plt.subplots(figsize=(6.4, 4.8), tight_layout=True)
            ax.set_yscale("log")
            ax.set_xlabel("Attenuation (dB)")
            ax.set_ylabel("Relative deviation: (PCR - fit) / PCR")
            df = row["df"]
            df["best_fit"] = laser_rep_rate * np.exp(row["fit"].eval(avg_photon_number=df.avg_photon_number))
            df = df[df.attenuation_dB < 9999].sort_values("attenuation_dB")
            deviation = df.pcr - df.best_fit
            ax.plot(df.attenuation_dB, np.where(deviation < 0, np.nan, deviation / df.pcr), label=f"{row['groupby_key']} +")
            ax.plot(df.attenuation_dB, np.where(-deviation < 0, np.nan, -deviation / df.pcr), label=f"{row['groupby_key']} -")
            fig_name = f"fits_{'_'.join([str(x) for x in row['groupby_key']]).replace('.', 'p')}" if row["groupby_key"] else "fits"
            suppfigs[fig_name] = fig
            row["fig_name"] = fig_name
            ax.legend()
            plt.close(fig)
        else:
            row["fig_name"] = None
    return suppfigs


def _generate_polygon_fig(df, results, other_groupby=None):
    """
    If there are multiple unique biases in the measurement, produce a map
    with a polygon indicating the regime of linearity.
    """

    # Figure layout parameters
    right_side_offset = 0.760

    # Get global data information
    all_dfs = [row["df"] for row in results]
    full_df = pd.concat(all_dfs)
    all_crs = full_df["count_rate_measured_cps"].to_numpy()
    min_finite_cr = np.min(all_crs[np.nonzero(all_crs)])
    max_finite_cr = np.max(all_crs)

    # Define low saturation color scheme
    low_sat_colors = ["#7D96AB", "#A1A1A1", "#9983A3", "#A4A877", "#C28A8A"]

    # Create figure
    fig, axs = plt.subplots(2, 1, sharex="all", height_ratios=[10, 1], figsize=(6.4, 4.8), squeeze=False)
    axsf = axs.flatten()
    fig.subplots_adjust(hspace=0, right=right_side_offset, top=0.85)

    for i, [groupby_key, df_sel] in enumerate(df.groupby(["attenuation_dB"])):
        # Get the group dataframe
        df_sel = df_sel.sort_values("voltage_source_V")

        # Plot current
        axsf[0].plot(
            df_sel["current_measure_A"], df_sel["count_rate_measured_cps"], ".", color=low_sat_colors[i % 5], label=f"{groupby_key[0]} dB"
        )
        axsf[1].plot(df_sel["current_measure_A"], df_sel["count_rate_measured_cps"], ".", color=low_sat_colors[i % 5])

    # Next, step through the results list and encircle points determined to be in the linear regime
    linear_points = np.empty([2, 0])
    for row in results:
        df_sel = row["df"]
        df_sel = df_sel.sort_values("voltage_source_V")
        if None not in row["linear_range_cr"]:
            row_cr_linmin, row_cr_linmax = row["linear_range_cr"]
            df_sel = df_sel.loc[(df_sel["count_rate_measured_cps"] >= row_cr_linmin)]
            df_sel = df_sel.loc[(df_sel["count_rate_measured_cps"] <= row_cr_linmax)]
            linear_points = np.hstack([linear_points, [df_sel["current_measure_A"], df_sel["count_rate_measured_cps"]]])
            axsf[0].plot(
                df_sel["current_measure_A"],
                df_sel["count_rate_measured_cps"],
                "o",
                color="#00C400",
                markersize=10,
                alpha=0.50,
                markeredgecolor="k",
            )
            axsf[1].plot(
                df_sel["current_measure_A"],
                df_sel["count_rate_measured_cps"],
                ".",
                color="#00C400",
                markersize=20,
                alpha=0.25,
                markeredgecolor="none",
            )

    # Plot the bounding polygon of linear points
    if linear_points.shape[1] > 0:
        max_linear_cr = np.max(linear_points[1])
        linear_points[1] = np.clip(linear_points[1], 1e-2 * min_finite_cr, np.inf)
        linear_points[1] = np.log10(linear_points[1])
        try:
            hull = ConvexHull(linear_points.T)
            fill_xcoords = linear_points.T[hull.vertices, 0]
            fill_ycoords = 10 ** linear_points.T[hull.vertices, 1]
            fill_label = f"Linear regime\n(Max CR: {EngFormatter('Hz', places=1).format_data(max_linear_cr)})"
            axsf[0].fill(fill_xcoords, fill_ycoords, color="#00C400", edgecolor="k", alpha=0.5, zorder=10, label=fill_label)
        except QhullError:
            # For certain collections of data points, the convex hull cannot be drawn.
            # In this case, let green circles will suffice and a dummy fill is drawn in order
            # to add a legend entry indicating the linear regime.
            fill_label = f"Linear regime\n(Max CR: {EngFormatter('Hz', places=1).format_data(max_linear_cr)})"
            axsf[0].fill(np.nan, np.nan, color="#00C400", edgecolor="k", alpha=0.5, zorder=10, label=fill_label)

    # Adjust plot axes
    axsf[0].set_yscale("log")
    axsf[0].set_ylim([1, 5 * max_finite_cr])
    axsf[0].grid()
    axsf[1].grid()
    axsf[1].set_ylim([-0.3, 1])
    axsf[1].set_yticks([0])
    axsf[1].xaxis.set_major_formatter(EngFormatter("A"))
    axsf[1].xaxis.set_major_locator(plt.MaxNLocator(5))
    axsf[1].set_xlabel("$I_{bias}$")
    axsf[0].set_ylabel("PCR (CPS)")

    # Legend with re-ordering, so that "Linear regime" entry is on top
    legend = fig.legend()
    handles, labels = axsf[0].get_legend_handles_labels()
    ordered_list = list(range(len(handles)))
    reordered_list = [ordered_list[-1]] + ordered_list[:-1]
    legend.remove()
    fig.legend(
        [handles[idx] for idx in reordered_list],
        [labels[idx] for idx in reordered_list],
        bbox_to_anchor=(right_side_offset + 0.010, 0.85),
        borderaxespad=0,
        prop={"size": "x-small"},
        loc="upper left",
    )

    # Indicate groupby key, or "All data", as applicable
    if other_groupby is None:
        axs[0, 0].text(0.00, 1.02, "Group: All data", size="small", transform=axs[0, 0].transAxes)
    else:
        groupby_key, other_groupby_cols, ngroups = other_groupby
        other_groupby_strs = []
        for key, col in zip(groupby_key, other_groupby_cols):
            other_groupby_strs.append(f"{col} = {key}")
        if ngroups > 1:
            other_groupby_str = "Group: " + ", ".join(other_groupby_strs)
        else:
            other_groupby_str = f"All data ({', '.join(other_groupby_strs)})"
        axs[0, 0].text(0.00, 1.02, other_groupby_str, size="small", transform=axs[0, 0].transAxes)

    plt.close(fig)
    return fig


def _contiguous_segments(array):
    """
    Adapted from: https://gist.github.com/alimanfoo/c5977e87111abe8127453b21204c1065
    Finds contiguous segments in `array`.
    """

    # Initialize an array `segment_starts` to be populated with True if
    # that point in `array` is the start of a contiguous segment, False
    # otherwise. Initialized as all points True.
    segment_starts = np.full(len(array), True)

    # Populate `segment_starts` by comparing neighboring values
    segment_starts[1:] = np.not_equal(array[:-1], array[1:])

    # Store indices of segment starts
    segment_starts_idx = np.nonzero(segment_starts)[0]

    # Determine the values within segments by using `segment_starts` as a mask
    segment_values = array[segment_starts]

    # Determine segment lengths by taking differences between
    # adjacent starting indices. Append the `array` length at
    # the end to handle length of the last segment.
    segment_lengths = np.diff(np.append(segment_starts_idx, len(array)))

    # Note that all output arrays should be the same length,
    # corresponding to the number of contiguous segments in `array`.
    return segment_starts_idx, segment_values, segment_lengths


def _moving_average(array, window_length=3, sides="both"):
    """
    Computes a non-weighted moving average of array.
    Will always return an array of the same length as the input array.
    """

    # Handle disallowed cases
    if sides not in ["left", "right", "both"]:
        raise ValueError("sides must be 'left', 'right', or 'both'")
    elif window_length > len(array):
        raise ValueError("window_length larger than lengh of array is not supported")
    elif (window_length == 0) or (window_length == 1):
        return array
    elif (window_length % 2 == 0) and (sides == "both"):
        raise ValueError("For moving average with sides 'both', window_length should be an odd number")

    # Define moving average window and compute convolution
    window = np.full(window_length, 1 / window_length)
    convolution = np.convolve(array, window, mode="valid")

    # Handle edge cases
    edge_values = []
    if sides == "left":
        for i in range(1, window_length):
            edge_values.append(np.mean(array[:i]))
        edge_values = np.array(edge_values)
        moving_average_array = np.concatenate([edge_values, convolution])
    elif sides == "right":
        for i in range(1, window_length):
            edge_values.append(np.mean(array[-i:]))
        edge_values = np.array(edge_values)
        edge_values = edge_values[::-1]
        moving_average_array = np.concatenate([convolution, edge_values])
    elif sides == "both":
        for i in range(window_length - 1, window_length // 2, -1):
            convolution = np.concatenate([[np.mean(array[:i])], convolution, [np.mean(array[-i:])]])
        moving_average_array = convolution

    return moving_average_array


def _find_leftright_slopes(array_x, array_y, window_length=3):
    """
    Computes the left- and right-looking slopes for.
    Left-looking (right-looking) slope means the slope of y(x), taking into account only
    the point itself and points to the left (right), i.e., more negative (positive) values of x.
    """

    # Sort arrays for agnosticity with respect to data order
    array_x_sorted_idxs = array_x.argsort()
    array_x = array_x[array_x_sorted_idxs]
    array_y = array_y[array_x_sorted_idxs]

    # Compute slopes with single-sided smoothing
    # Note on `append=np.nan`. This analysis function assigns a slope to each datapoint. In the current implementation,
    # the smoothing is done separately from the slope computation. This means using `append=np.nan` (`prepend=np.nan`)
    # will assign a slope to a given point describing the change going to one step larger (smaller) attenuation. In
    # a previous version, the `prepend` choice was made, which meant that zero counts at small attenuations resulted
    # in a infinity values since log(0) = -\infty. Changing this to `append`, this will instead affect the last data
    # point before too dark to count, which seems like a better choice. Overall, an entirely different approach may
    # be better, such as fitting to a funciton that describes CR(power).
    slope_looking_left = np.diff(_moving_average(array_y, window_length=window_length, sides="left"), append=np.nan)
    slope_looking_left /= np.diff(array_x, append=np.nan)
    slope_looking_right = np.diff(_moving_average(array_y, window_length=window_length, sides="right"), append=np.nan)
    slope_looking_right /= np.diff(array_x, append=np.nan)

    leftright_slopes = [slope_looking_left, slope_looking_right]
    return leftright_slopes


def _determine_linear_range(array_x, array_y, leftright_slopes, linear_range_tolerance=0.025):
    """
    Finds the "linear range" of array_y as a function of array_x. In this context,
    linear range means a region of datapoints where the slope of log10(y(x)) is approximately
    -0.1. This condition comes from the context of array_x being Attenuation in dB, and
    array_y as PCR, normally plotted on a log scale.

    Args:
        array_x: array of independent axis values
        array_y: array of dependent axis values. log10 will be taken of these data.
        linear_range_tolerance: tolerance for linearity. A given slope is considered linear if
                                falls within -0.1 \pm linear_range_tolerance
        window_length: Size of the smoothing window

    Returns:
        If a linear range is identified, returns a list [start, end] corresponding to this range,
        in the units of `array_x`. If no linear range is found, returns [None, None].

    """

    # Sort arrays for agnosticity with respect to data order
    array_x_sorted_idxs = array_x.argsort()
    array_x = array_x[array_x_sorted_idxs]
    array_y = array_y[array_x_sorted_idxs]

    # Unpack slope arrays
    slope_looking_left, slope_looking_right = leftright_slopes

    # For each slope array, find the longest contiguous segment that fulfills
    # the linearity condition
    longest_linear_segments = [None] * 2
    for i, slope in enumerate([slope_looking_left, slope_looking_right]):
        # Determine which values in `slope` fulfills the linearity criterion
        slope_linear_mask = (slope > -0.1 - linear_range_tolerance) & (slope < -0.1 + linear_range_tolerance)

        # Get segment start indices and lengths for segments that fulfill the linearity condition
        linear_segments = [
            arr[_contiguous_segments(slope_linear_mask)[1]] for arr in [_contiguous_segments(slope_linear_mask)[i] for i in [0, 2]]
        ]

        if len(linear_segments[0]) != 0:
            # This `if` case corresponds to at least one data point satisfying the linearity criterion
            # Find longest linear segment
            longest_linear_segment_start_idx = linear_segments[0][np.argmax(linear_segments[1])]
            longest_linear_segment_length = np.max(linear_segments[1])
            longest_linear_segments[i] = [longest_linear_segment_start_idx, longest_linear_segment_length]
        else:
            return [[None, None], [None, None]]

    # Check that there is an intersection between the longest linear segments
    longest_linear_segments_idxs = [list(range(side[0], side[0] + side[1])) for side in longest_linear_segments]

    # If intersection is finite, return min and max of union
    intersection = [x for x in longest_linear_segments_idxs[0] if x in longest_linear_segments_idxs[1]]
    if len(intersection) > 0:
        union = sum(longest_linear_segments_idxs, [])
        linear_range = [float(i) for i in [array_x[np.min(union)], array_x[np.max(union)]]]
        linear_range_cr = [float(i) for i in [array_y[np.min(union)], array_y[np.max(union)]]]
        linear_range_cr.sort()  # Sort the CR values, since they are reported as min, max (not start, end)
        return [linear_range, linear_range_cr]
    else:
        return [[None, None], [None, None]]


def _generate_mainfig(results, target_rates, linear_range_tolerance, laser_rep_rate=1):
    fig, ax = plt.subplots(figsize=(6.4, 4.8), tight_layout=True)
    ax.set_yscale("log")
    ax.set_xlabel("Attenuation (dB)")
    ax.set_ylabel("PCR (CPS)")

    df = results["df"]
    df = df[df.attenuation_dB < 9999].sort_values("attenuation_dB")
    leftright_slopes = results["leftright_slopes"]
    linear_range = results["linear_range"]
    linear_range_cr = results["linear_range_cr"]
    ax.scatter([df.attenuation_dB.max() + 1], [results["dark_count_rate"]], c="k", ec="C0", marker="<")
    ax.scatter(
        df.attenuation_dB,
        df.pcr,
        c="C0",
        label=", ".join([str(float(x)) if type(x) is np.float64 else str(x) for x in results["groupby_key"]]),
    )
    if results["fit"]:
        best_fit = laser_rep_rate * np.exp(results["fit"].eval(avg_photon_number=df.avg_photon_number))
        ax.plot(df.attenuation_dB, best_fit, color="k")
    if None not in linear_range:
        # Prepare span label
        lr_label = f"Linear range: {linear_range[0]:.0f}$\leftrightarrow${linear_range[1]:.0f} dB"
        linear_cr_str = [EngFormatter("Hz", places=0).format_data(i) for i in linear_range_cr]
        lr_label += f", {linear_cr_str[0]}$\leftrightarrow${linear_cr_str[1]}"
        # Draw a vertical span indicating the linear range
        ax.axvspan(*linear_range, color="C0", alpha=0.35, zorder=-1, label=lr_label)

    else:
        # This case corresponds to no data points fulfilling linearity condition
        # Draw a dummy vertical span, in order to report "Linear range: Not found" in plot legend.
        lr_label = "Linear range: Not found"
        ax.axvspan(np.nan, np.nan, color="C0", zorder=-1, label=lr_label)

    # Slope labels with dynamic density
    label_density_modulo = round(0.075 * len(df))
    label_density_modulo = 1 if (label_density_modulo == 0) else label_density_modulo
    for i in range(0, len(leftright_slopes[0]), label_density_modulo):
        ax.text(
            df.attenuation_dB.values[i],
            df.pcr.values[i],
            f"{leftright_slopes[0][i]:.2f}\n{leftright_slopes[1][i]:.2f}",
            ha="left",
            va="bottom",
            fontsize=8,
        )

    for atten, rate in zip(results["attenuations"], target_rates):
        ax.plot([0, atten], 2 * [rate], "r--")
        ax.plot(2 * [atten], [-np.inf, rate], "r--")

    ax.scatter([], [], c="k", marker="<", label="DCR")
    ax.scatter([], [], alpha=0, label=f"Linear range tolerance: -0.1 $\pm$ {linear_range_tolerance}")
    attens = results["df"].attenuation_dB.values
    attens = attens[attens < 9999]
    ax.set_xlim([attens.min(), attens.max() + 5])
    plt.close(fig)
    return fig, ax


def _fit_fn(avg_photon_number, efficiency, dcr):
    input_state = poisson_state_matrix(lambda_=avg_photon_number)
    counts = dcr + one_plus_count_vector() @ counting_matrix(nanowire_count=10) @ binomial_matrix(efficiency) @ input_state
    return np.log(counts)


def _analyze_atten_sweep(df, laser_rep_rate=1e8):
    model = Model(_fit_fn)
    params = model.make_params(dcr={"value": df.pcr.min() / laser_rep_rate, "min": 0}, efficiency={"value": 0.9, "min": 0, "max": 1})
    try:
        n_ph = df.avg_photon_number.values
        log_counts = np.log(1 / laser_rep_rate + df.pcr.values / laser_rep_rate)
        fit = model.fit(log_counts[np.isfinite(n_ph)], avg_photon_number=n_ph[np.isfinite(n_ph)], params=params)  # , max_nfev=0)
    except (ValueError, TypeError) as e:
        print(f"Fit failed: {e}")
        # fit = None
        fit = model.fit(log_counts[np.isfinite(n_ph)], avg_photon_number=n_ph[np.isfinite(n_ph)], params=params, max_nfev=0)
    return fit


def _calibrate_power(df, rep_rate=np.nan):
    # if rep rate not included, round the max value to the nearest power of 10
    if ~np.isfinite(rep_rate):
        rep_rate = 10 ** np.round(np.log10(df.count_rate_measured_cps.max()))

    # normalize halfway through sweep
    # normalization_index = len(df.count_rate_measured_cps.values) // 2
    normalization_index = df.count_rate_measured_cps[df.attenuation_dB == df.attenuation_dB.quantile(0.5, interpolation="nearest")].idxmax()

    if "calibrated_power_dBm" in df and np.any(np.isfinite(df["calibrated_power_dBm"].values)):
        power_watts = 10 ** (df.calibrated_power_dBm / 10) / 1000
    else:
        power_watts = 10 ** (df.optical_power_dBm / 10) / 1000
    photon_energy = constants.Planck * constants.speed_of_light / df.wavelength_m
    lambda_ = power_watts / rep_rate / photon_energy

    # normalize power (lambda)
    cps = df.count_rate_measured_cps / rep_rate
    lambda_ = lambda_ * (cps / lambda_).loc[normalization_index]
    df["avg_photon_number"] = lambda_
    return rep_rate


def pnrd_attenuation_sweep(
    measurement_id: int,
    target_rates: Iterable[float] = [500e6, 10e6, 1e5],
    groupby=None,
    linear_range_tolerance=0.025,
    linear_range_smooth_window=3,
) -> AnalysisFunctionOutput:
    """
    Extract FOMs from attenuation sweep measurements on PNRDs, including attenuations for target rates.

    Attenuations are found for each target rate by interpolating between the first set of points (in order of
    increasing attenuation) that cross the target rate.  The data is also fit to a linear + exponential decay.  If no
    bounds on the data are provided, a lower bound is selected at 10X the rate of the dark count rate.  A simple linear
    fit is used to educate guesses for the full fit.  If a target rate is not spanned by the data, nan is returned for
    the given attenuation.

    Furthermore, the analysis determines the linear range of CR as a function of attenuation. Here, the linear range
    is defined as data points for which the slope of log10(CR) as a function of attenuation (in dB) falls within
    the interval -0.1 \\pm linear_range_tolerance. More precisely, both left-side and right-side slopes are calculated,
    by taking the dy/dx where dy is a 3-point moving average of log10(CR) including a given point and points only to its
    left and right, respecively. If there is a finite intersection of the longest continuously linear segments of the
    left-side and right-side slopes, the linear range is taken as the union of these two segments.

    If the measurement contains multiple unique bias setpoints, a "polygon figure" is produced. This visualization
    plots CR vs current bias, and indicates with green circles and a green polygon which area of data have been
    identified as linear, in the sense of CR vs attenuation, as described above.

    Args:
        measurement_id:
        target_rates (List[float]): Count rates for which to find an appropriate attenuation.
        groupby (List[str] or None): If the data should be split before running analysis, include groupby strings here.
        linear_range_tolerance (float): specifies how close to -0.1 a slope has to be, to be considered in the
                                        linear range (-0.1 \\pm linear_range_tolerance)
        linear_range_smooth_window (int): Number of points to include in in moving average filter, used in linearity
                                          analysis

    Returns:
        The Analysis output given the measurement id.

        The :code:`output` fields is specified as follows:

        :code:`output`: ::

            {
                "attenuations": List[float],     # attenuations at which to achieve the target count rates
                "fit_range": [float, float],     # range of attenuations over which fitting was executed
                "fit_slope": float,              # slope of the linear part of the fit
                "fit_slope_rel_err": float,      # relative error of slope
                "fit_intercept": float,          # intercept of linear part of the fit
                "fit_intercept_rel_err": float,  # relative error of intercept
                "fit_amplitude": float,          # amplitude of exponential part of fit
                "fit_amplitude_rel_err": float,  # relative error of amplitude
                "fit_decay": float,              # decay constant for exponential part of fit
                "fit_decay_rel_err": float,      # relative error of decay
                "linear_range_start": float,     # start point (in dB) of linear range (nan if no linear range found)
                "linear_range_end": float,       # end point (in dB) of linear range (nan if no linear range found)
                "linear_range_min_cr": float,    # the min CR (in Hz) classified as linear
                "linear_range_max_cr": float,    # the max CR (in Hz) classified as linear
                "max_cr_in_msmt": float,         # Largest CR observed in measurement
                "max_cr_in_msmt_lin": Optional[float],       # Largest CR observed in measurement, within linear regime.
                                                             # `None` if no linear regime.
                "linear_range_bias_span_A": Optional[float], # Peak-to-peak of bias setpoints subset where linear regime
                                                             # was found. `None` if measurement does not sweep bias.
            }

    Owner:
        Chris Wilen (cwilen@psiquantum.com)
    """
    measurement = models.db.session.get(models.Measurement, measurement_id)
    df = measurement_to_dataframe(measurement)
    df["pcr"] = df.count_rate_measured_cps
    df["pcr_err"] = np.sqrt(df.count_rate_measured_cps)
    metadata = extract_common_metadata(measurement)
    laser_rep_rate = float(measurement.run.config.get("measurement_configuration", {}).get("laser_repetition_rate_MHz", np.nan)) * 1e6
    laser_rep_rate = _calibrate_power(df, rep_rate=laser_rep_rate)

    # Handle groupbys. The default groupby columns for this analysis is `voltage_source_V` and
    # `trigger_level`. If no groupby is specified by argument, groupby is set to the intersection
    # of the default list and columns in target measurement.
    groupby_ = list(set(df.columns) & {"voltage_source_V", "trigger_level", "scope_trigger_level_V", "counter_voltage_threshold_V"})
    if groupby is None and len(groupby_) > 0:
        groupby = groupby_
    groups = df.groupby(groupby) if groupby else [(None, df)]

    results = []
    for groupby_key, df_sel in groups:
        # `dcr` is Dark Count Rate, which (for each group) here is taken as the measured CPS at the largest
        # setpoint of attenuation
        dcr = df_sel[df_sel.attenuation_dB == df_sel.attenuation_dB.max()].count_rate_measured_cps.values[0]
        df_ = df_sel[df_sel.attenuation_dB < 9999]
        fit = _analyze_atten_sweep(df_sel, laser_rep_rate)

        # Perform linearity analysis
        leftright_slopes = _find_leftright_slopes(
            df_["attenuation_dB"].values, np.log10(df_["count_rate_measured_cps"].values), window_length=linear_range_smooth_window
        )
        linear_range, linear_range_cr = _determine_linear_range(
            df_["attenuation_dB"].values,
            df_["count_rate_measured_cps"].values,
            leftright_slopes,
            linear_range_tolerance=linear_range_tolerance,
        )

        results.append(
            {
                "groupby_key": groupby_key,
                "df": df_sel,
                "dark_count_rate": dcr,
                "attenuations": _find_atten_at_rate(df_, target_rates),
                "fit": fit,
                "leftright_slopes": leftright_slopes,
                "linear_range": linear_range,
                "linear_range_cr": linear_range_cr,
            }
        )

    # Produce decay fit figures
    decay_fit_figs = _generate_decay_fit_figs(results, laser_rep_rate)

    foms = [
        {
            **({key: val for key, val in zip(groupby, row["groupby_key"])} if groupby else {}),
            "attenuation_for_rates": row["attenuations"],
            "linear_range_start": row["linear_range"][0],
            "linear_range_end": row["linear_range"][1],
            "linear_range_min_cr": row["linear_range_cr"][0],
            "linear_range_max_cr": row["linear_range_cr"][1],
            "fig_name": row["fig_name"],
        }
        for row in results
    ]

    # Iterate over the foms and add fit results where applicable
    for row, fom_row in zip(results, foms):
        if row["fit"] is not None:
            for name, param in row["fit"].params.items():
                fom_row[f"fit_{name}"] = param.value
                if param.stderr is not None:
                    fom_row[f"fit_{name}_rel_err"] = param.stderr / param.value
                else:
                    fom_row[f"fit_{name}_rel_err"] = None

    # Produce polygon figure(s) if measurement is taken at multiple voltage bias values.
    polygon_figs = dict()
    if "voltage_source_V" in groupby and df.groupby("voltage_source_V").ngroups > 1:
        other_groupby_cols = [x for x in groupby if x != "voltage_source_V"]
        if other_groupby_cols:
            ngroups = df.groupby(other_groupby_cols).ngroups
            vi = groupby.index("voltage_source_V")  # The index of voltage_source_V in the groupby list
            for i, [groupby_key, df_sel] in enumerate(df.groupby(other_groupby_cols)):
                results_for_group = [row for row in results if ((row["groupby_key"][:vi] + row["groupby_key"][vi + 1 :]) == groupby_key)]
                polygon_figs[f"polygon_fig_{i + 1}"] = _generate_polygon_fig(
                    df_sel, results_for_group, [groupby_key, other_groupby_cols, ngroups]
                )
        else:
            polygon_figs["polygon_fig"] = _generate_polygon_fig(df, results)

    # If `voltage_source_V` is in groupby, refer to those groups by their average mesaured bias current,
    # rather than the `voltage_source_V` setpoint.
    legend_title = groupby[:] if groupby else []
    if "voltage_source_V" not in legend_title:
        legend_title.append("voltage_source_V")
    for row, fom in zip(results, foms):
        i_bias = row["df"].current_measure_A.mean()
        row["groupby_key"] = tuple(
            value if name != "voltage_source_V" else round(1e6 * i_bias, 3)
            for name, value in zip_longest(legend_title, row["groupby_key"] or [])
        )
        fom["current_measure_A"] = i_bias

    # For the figure legend, improve readability of the raw column names
    rename_mapping = {
        "optical_attenuation_dB": "Atten (dB)",
        "attenuation_dB": "Atten (dB)",
        "voltage_source_V": "$I_{{bias}}$ ($\\mu$A)",
        "trigger_level": "$V_{{thresh}}$ (V)",
    }
    legend_title = [rename_mapping[name] if name in rename_mapping else name for name in legend_title]

    # Generate figures
    split_atten_figs = {}
    if len(results) == 1:
        mainfig, ax = _generate_mainfig(results[0], target_rates, linear_range_tolerance, laser_rep_rate)
        ax.legend(title=", ".join(legend_title))
    else:
        # Generate all single-group mainfigs as supplementary figs
        for i, row in enumerate(results):
            suppfig, ax = _generate_mainfig(row, target_rates, linear_range_tolerance, laser_rep_rate)
            ax.legend(title=", ".join(legend_title))
            split_atten_figs[f"atten_fig{i + 1}"] = suppfig

        # If there is at least one polygon fig, use the first as multi-group summary plot
        if polygon_figs:
            mainfig = next(iter(polygon_figs.values()))
        else:
            # Otherwise, use the first single-group figure
            mainfig = next(iter(split_atten_figs.values()))

    # Add standard header to all figures
    mdata_str = metadata_header_str(metadata, measurement_id)
    for fig in [mainfig] + list(decay_fit_figs.values()) + list(polygon_figs.values()) + list(split_atten_figs.values()):
        title = fig.suptitle(mdata_str, fontfamily="monospace")
        fontsize = title.get_fontsize() * min(1, fig.get_window_extent().width / title.get_window_extent().width)
        title.set_fontsize(fontsize)

    # Compute additional, measurement-level FOMs. Start with max overall CR in measurement
    max_cr_in_msmt = df["count_rate_measured_cps"].max()

    # Max CR in linear regime
    linear_range_max_cr_all = [x["linear_range_max_cr"] for x in foms]
    max_cr_in_msmt_lin = max((x for x in linear_range_max_cr_all if x is not None), default=None)

    # If measurement is sweeping bias, add extra single-value FOM as output
    if "voltage_source_V" in groupby and len(df["voltage_source_V"].unique()) > 1:
        # Span of bias where linearity was found
        bias_groupby_index = groupby.index("voltage_source_V")
        v_bias_with_linearity = []
        i_bias_with_linearity = []
        for row, fom_row in zip(results, foms):
            if fom_row["linear_range_max_cr"] is not None:
                v_bias_with_linearity.append(row["groupby_key"][bias_groupby_index])
                i_bias_with_linearity.append(fom_row["current_measure_A"])
        linear_range_bias_span_A = np.ptp(i_bias_with_linearity) if i_bias_with_linearity else None
    else:
        linear_range_bias_span_A = None

    # Make dataframe of FOMs for output formatting, and add single-value outputs
    df_outputs = {"df": pd.DataFrame(foms).to_dict("list")}
    df_outputs["groupby"] = groupby
    df_outputs["max_cr_in_msmt"] = None if max_cr_in_msmt is None else float(max_cr_in_msmt)
    df_outputs["max_cr_in_msmt_lin"] = None if max_cr_in_msmt_lin is None else float(max_cr_in_msmt_lin)
    df_outputs["linear_range_bias_span_A"] = None if linear_range_bias_span_A is None else float(linear_range_bias_span_A)

    return AnalysisFunctionOutput(
        output=df_outputs,
        summary_plot=matplotlib_fig_to_png(mainfig, layout_engine=None),
        measurement_id=measurement_id,
        supplementary_plots=matplotlib_fig_dict_to_png_dict(polygon_figs | split_atten_figs | decay_fit_figs, layout_engine=None),
        meta=metadata,
    )
