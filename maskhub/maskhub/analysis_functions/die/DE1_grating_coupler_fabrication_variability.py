from dataclasses import dataclass
import math
from typing import Optional

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import get_dataframe_from_measurement
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png,
)


def DE1_grating_coupler_fabrication_variability(
    die_id: int,
    run_id: Optional[int] = None,
    dataset_id: Optional[int] = None,
    measurement_ids: Optional[list[int]] = None,
    upper_distances_for_bins_um: list[float] = list(range(1000, 12000, 1000)),
    upper_limit_for_fit_um: float = 3000,
    upper_limit_for_histogram_um: float = 1500,
    nbins_for_histogram: int = 50,
) -> AnalysisFunctionOutput:
    """
    Extracts grating coupler fabrication variability for a die, given a Run ID,
    Dataset ID, or list of Measurement IDs for loopbacks on that die.

    The grating coupler fabrication variability is used to calculate the uncertainty in
    detection efficiency as measured using the DE1 method by the superconducting
    detectors group. The data needed consists of `Optimize Transmission over
    Polarization` measurements for many 1550 nm loopacks on the die. Each loopback
    should be measured several times to assess alignment variability and improve the
    transmission estimate for each loopback. Then, transmission differences between
    pairs of loopbacks are computed and binned by the distance between the loopbacks
    in the pair. Each transmission difference is assigned a weight based on the
    uncertainty in the transmission estimates for the loopbacks in the pair.
    Within each bin, weighted quantiles are computed for the one-sigma, two-sigma,
    and three-sigma transmission differences (comprising approximately 68%, 95%, and
    99.7% of the loopback pairs in the bin in the equal-weights case). These values
    are fit to lines (transmission difference vs. distance), and from these the
    extrapolations to 127 µm give us our one-sigma, two-sigma, and three-sigma
    estimates for uncertainty in efficiency due to grating coupler fabrication
    variability.

    To run this analysis, you should specify exactly one of `run_id`, `dataset_id`, or
    `measurement_ids`. Normally a single Run specifically designated for grating coupler
    fab variability characterization should be sufficient. If more than one run is needed
    due to some error in the designated run, then the runs can either be combined into
    one run, or the relevant measurements can be combined in a Dataset and the Dataset ID
    can be specified instead. Please use caution when including measurements from multiple
    runs, as the pair transmission differences used in the analysis are very sensitive to
    changes in alignment. The `measurement_ids` option is provided as a fallback in case
    neither a `run_id` nor a `dataset_id` is sufficient.

    Note that measurements marked as bad in the run or dataset will not be used.

    In some places I use 'transmission' in quotes because we are not using the true
    calibrated transmission; we are using the output power minus input monitor power
    if on an MXP station, or the output power if on a wafer prober.

    Args:
        die_id (int): Maskhub Die ID
        run_id (Optional[int]): Maskhub Run ID
        dataset_id (Optional[int]): Maskhub Dataset ID
        measurement_ids (Optional[list[int]]): List of Maskhub Measurement IDs
        upper_distances_for_bins_um (list[float]): Distances (µm) to be used as upper limits
                                                   for binning the weighted standard deviations
                                                   of transmission differences (the x-axis in
                                                   the main plot.)
        upper_limit_for_fit_um (float): Distance (µm) to be used as the upper limit for the
                                linear fit to the standard deviation of transmission
                                differences in bins.
        upper_limit_for_histogram_um (float): Distance (µm) cutoff for pairs of loopbacks
                                              shown in the histogram supplementary plot.
        nbins_for_histogram (int): Number of bins in the histogram supplementary plot.

    Returns:
        The Analysis output given the Die ID and either Run ID, Dataset ID, or list of
        Measurement IDs.

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                'die_name': str,                                                # Die name, e.g. 'Die_1_0'
                # One-sigma (quantile-based) efficiency uncertainty estimate (dB) from GC fab variability
                # extrapolation to 127 µm:
                'one_sigma_efficiency_uncertainty_from_GC_fab_variability_dB': float,
                # Two-sigma (quantile-based) efficiency uncertainty estimate (dB) from GC fab variability
                # extrapolation to 127 µm:
                'two_sigma_efficiency_uncertainty_from_GC_fab_variability_dB': float,
                # Three-sigma (quantile-based) efficiency uncertainty estimate (dB) from GC fab variability
                # extrapolation to 127 µm:
                'three_sigma_efficiency_uncertainty_from_GC_fab_variability_dB': float,
                # 80% (quantile-based) efficiency uncertainty estimate (dB) from GC fab variability
                # extrapolation to 127 µm:
                'eighty_percent_efficiency_uncertainty_from_GC_fab_variability_dB': float,
                # 90% (quantile-based) efficiency uncertainty estimate (dB) from GC fab variability
                # extrapolation to 127 µm:
                'ninety_percent_efficiency_uncertainty_from_GC_fab_variability_dB': float,
                'test_station_name': str,                                       # The name of the test station
                'measurement_ids': list[int],                                   # List of Maskhub Measurement IDs
                'device_name': list[str],                                       # List of device names
                'mean_dB': list[float],                                         # List of mean 'transmission' values
                                                                                # (dB) for these devices
                'stdev_dB': list[float],                                        # Standard deviation of transmission
                                                                                # values (dB)
                'num_measurements': list[int],                                  # Number of measurements per device
                'stderr_dB': list[float],                                       # Standard error of transmission
                                                                                # values (dB)
                'x_um': list[float],                                            # Device X position (µm) on the die
                'y_um': list[float],                                            # Device Y position (µm) on the die
            }

        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                'binned_distance_um': list[float],                           # Median distance (µm) between pairs of
                                                                             # loopbacks in each bin
                'num_loopback_pairs_in_bin': list[float],                    # Number of loopback pairs in each bin
                # One-sigma (quantile-based) transmission difference (dB) for pairs of loopbacks in bin:
                'one_sigma_quantile_transmission_difference_in_bin_dB': list[float],
                # Two-sigma (quantile-based) transmission difference (dB) for pairs of loopbacks in bin:
                'two_sigma_quantile_transmission_difference_in_bin_dB': list[float],
                # Three-sigma (quantile-based) transmission difference (dB) for pairs of loopbacks in bin:
                'three_sigma_quantile_transmission_difference_in_bin_dB': list[float],
            }
    """
    measurements = _get_measurements(
        die_id=die_id,
        run_id=run_id,
        dataset_id=dataset_id,
        measurement_ids=measurement_ids,
    )

    df_agg = _aggregate_measurements_by_device(measurements)

    df_pairs = _calculate_get_loopback_pair_results(df_agg)

    results = _calculate_diff_vs_binned_distance(df_pairs, upper_distances_for_bins_um)

    linear_fits = _fit_binned_results(results, upper_limit_for_fit_um)

    metadata = {}
    die_x = measurements["meta"].iloc[0]["test_run"]["die_x"]
    die_y = measurements["meta"].iloc[0]["test_run"]["die_y"]
    metadata["die_name"] = f"Die_{die_x}_{die_y}"
    for i, sigma_multiplier in enumerate(["one", "two", "three"]):
        metadata[
            f"{sigma_multiplier}_sigma_efficiency_uncertainty_from_GC_fab_variability_dB"
        ] = (linear_fits[i](127) / 2)
    for i, percentile in zip([3, 4], ["eighty", "ninety"]):
        metadata[
            f"{percentile}_percentile_efficiency_uncertainty_from_GC_fab_variability_dB"
        ] = (linear_fits[i](127) / 2)
    metadata["test_station_name"] = measurements["meta"].iloc[0]["test_run"][
        "tester_id"
    ]
    metadata["measurement_ids"] = measurements["measurement_id"].tolist()
    _add_statistics_to_metadata(metadata=metadata, df_agg=df_agg)

    params_for_plots = ParamsForPlots(
        upper_distances_for_bins_um=upper_distances_for_bins_um,
        upper_limit_for_fit_um=upper_limit_for_fit_um,
        linear_fits=linear_fits,
        upper_limit_for_histogram_um=upper_limit_for_histogram_um,
        nbins_for_histogram=nbins_for_histogram,
        die_name=metadata["die_name"],
    )
    mainfig, supp_figs = _generate_figures(
        results=results,
        measurements=measurements,
        df_agg=df_agg,
        df_pairs=df_pairs,
        params=params_for_plots,
    )

    return AnalysisFunctionOutput(
        output=results,
        summary_plot=matplotlib_fig_to_png(mainfig),
        meta=metadata,
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supp_figs),
        die_id=die_id,
    )


def _get_measurements(
    die_id: int,
    run_id: Optional[int],
    dataset_id: Optional[int],
    measurement_ids: Optional[list[int]],
) -> pd.DataFrame:
    """
    Given a Die ID and one of either a Run ID, a Dataset ID, or a list of Measurement IDs,
    returns a DataFrame containing the measurements (one per row). Each row has a
    'data' column with the measurement data, a 'meta' column with the test_station_metadata,
    and a few more columns used in the subsequent analysis.
    """
    if len([e for e in [run_id, dataset_id, measurement_ids] if e is not None]) > 1:
        raise ValueError(
            "Only one of `run_id`, `dataset_id`, or `measurement_ids` should be specified."
        )
    if run_id is not None:
        measurements = _get_measurement_ids_for_run(die_id=die_id, run_id=run_id)
    elif dataset_id is not None:
        measurements = _get_measurement_ids_for_dataset(
            die_id=die_id, dataset_id=dataset_id
        )
    elif measurement_ids is not None:
        _assert_die_and_measurement_type_are_correct(
            measurement_ids=measurement_ids, die_id=die_id
        )
        measurements = pd.DataFrame({"measurement_id": measurement_ids})
    else:
        raise ValueError(
            "Exactly one of `run_id`, `dataset_id`, or `measurement_ids` should be specified."
        )
    measurements[["data", "meta"]] = measurements["measurement_id"].apply(
        lambda x: pd.Series(get_dataframe_from_measurement(int(x)))
    )
    _assert_only_one_test_station(measurements)
    transmission_colname = _get_transmission_column_name(measurements["data"].iloc[0])
    measurements["power_difference_dB"] = measurements["data"].apply(
        lambda d: d[d["sweep_type"] == 2][transmission_colname].mean()
    )
    measurements["device_name"] = measurements["meta"].apply(
        lambda m: m["test_run"]["device_id"]
    )
    measurements["alignment_number"] = measurements.groupby("device_name")[
        "measurement_id"
    ].rank(method="first", ascending=True)
    return measurements


def _get_measurement_ids_for_run(die_id: int, run_id: int) -> pd.DataFrame:
    """
    Given a Die ID and a Run ID, gets a DataFrame containing the Measurement IDs.
    """
    query = (
        models.Measurement.query.with_entities(
            models.Measurement.id.label("measurement_id"),
        )
        .filter(models.Measurement.die_id == die_id)
        .filter(models.Measurement.run_id == run_id)
        .filter(
            models.Measurement.type == "Optimize Transmission over Polarization"
        )
        .filter(models.Measurement.is_bad.is_(False))
    )
    return pd.DataFrame(query.all())


def _get_measurement_ids_for_dataset(die_id: int, dataset_id: int) -> pd.DataFrame:
    """
    Given a Die ID and a Dataset ID, gets a DataFrame containing the Measurement IDs.
    """
    query = (
        models.Measurement.query.with_entities(
            models.Measurement.id.label("measurement_id"),
        )
        .join(
            models.measurement_dataset_association,
            models.Measurement.id
            == models.measurement_dataset_association.c.measurement_id,
        )
        .filter(models.Measurement.die_id == die_id)
        .filter(models.measurement_dataset_association.c.data_set_id == dataset_id)
        .filter(
            models.Measurement.type == "Optimize Transmission over Polarization"
        )
        .filter(models.Measurement.is_bad.is_(False))
    )
    return pd.DataFrame(query.all())


def _assert_die_and_measurement_type_are_correct(
    measurement_ids: list[int], die_id: int
) -> None:
    """
    Given a list of Measurement IDs and a Die ID, checks that the measurements
    all use the correct die and measurement type.
    """
    query = models.Measurement.query.with_entities(
        models.Measurement.id.label("measurement_id"),
        models.Measurement.die_id,
        models.Measurement.type,
    ).filter(models.Measurement.id.in_(measurement_ids))
    df = pd.DataFrame(query.all())
    dies = df["die_id"].unique()
    measurement_types = df["type"].unique()

    if len(dies) != 1:
        raise ValueError(
            "There should be exactly one die in this run. Please "
            "check the Measurement IDs you provided."
        )
    if dies[0] != die_id:
        raise ValueError(
            f"At least one of the measurements provided is not from the die with "
            f"ID {die_id}. Please check the Measurement IDs you provided."
        )
    if len(measurement_types) != 1:
        raise ValueError(
            "There should be exactly one measurement type used. Please "
            "check the Measurement IDs you provided."
        )
    if measurement_types[0] != "Optimize Transmission over Polarization":
        raise ValueError(
            "The measurements provided are not of the type "
            "`Optimize Transmission over Polarization`."
            "Please check the Measurement IDs you provided."
        )


def _assert_only_one_test_station(measurements: pd.DataFrame):
    """
    Checks that only one test station is used for all measurements. Used as a guard against
    inclusion of spurious data if a Dataset ID or list of Measurement IDs is used instead
    of a Run ID.
    """
    if (
        len(measurements["meta"].apply(lambda x: x["test_run"]["tester_id"]).unique())
        > 1
    ):
        raise ValueError(
            "Exactly one test station should be used for all measurements "
            "in this analysis."
        )


def _get_transmission_column_name(pol_sweep_data: pd.DataFrame) -> str:
    """
    Determines the transmission column name used in the loopback data.
    This could be needed since if we're using an uncalibrated power meter,
    the calibrated transmission column with have NaNs. Also, some older
    measurements for which we still want to do this analysis use the
    `transmission_dB` name instead.
    """
    for colname in [
        "calibrated_output_power_minus_input_monitor_power_dB",
        "output_power_minus_input_monitor_power_dB",
        "transmission_dB",
        "optical_device_output_power_dBm",
        "optical_power_dBm",
    ]:
        if _column_exists_and_not_all_NaN(data=pol_sweep_data, colname=colname):
            return colname
    else:
        raise ValueError(
            "Loopback transmission column name must be 'calibrated_output_power_minus_input_monitor_power_dB', "
            "'output_power_minus_input_monitor_power_dB', 'transmission_dB', 'optical_device_output_power_dBm', "
            "or 'optical_power_dBm', and this column must not have all NaN values."
        )


def _column_exists_and_not_all_NaN(data: pd.DataFrame, colname: str) -> bool:
    return colname in data.columns and not all(data[colname].isnull().values)


def _aggregate_measurements_by_device(measurements: pd.DataFrame) -> pd.DataFrame:
    """
    Given the `measurements` dataframe, groups by device and finds the statistics
    we need for subsequent analysis.
    """
    df_agg = measurements.groupby("device_name").agg(
        meta=("meta", "first"),
        mean_dB=("power_difference_dB", "mean"),
        stdev_dB=("power_difference_dB", "std"),
        num_measurements=("power_difference_dB", "count"),
    )
    df_agg.reset_index(inplace=True)
    df_agg["stderr_dB"] = df_agg["stdev_dB"] / np.sqrt(df_agg["num_measurements"])
    df_agg["x_um"] = 1e6 * df_agg["meta"].apply(
        lambda x: x["test_run"]["device_mask_x_m"]
    )
    df_agg["y_um"] = 1e6 * df_agg["meta"].apply(
        lambda x: x["test_run"]["device_mask_y_m"]
    )
    return df_agg


def _calculate_get_loopback_pair_results(df_agg: pd.DataFrame) -> pd.DataFrame:
    """
    Given the dataframe with per-device aggregated results, finds all pairs
    of devices and determines the transmission differences.
    """
    df_sub = df_agg[["device_name", "x_um", "y_um", "mean_dB", "stderr_dB"]]
    df_pairs = df_sub.join(
        df_sub,
        how="cross",  # type: ignore
        lsuffix="_device_1",
        rsuffix="_device_2",
    ).query("device_name_device_1 != device_name_device_2")
    df_pairs["distance_um"] = np.sqrt(
        (df_pairs["x_um_device_1"] - df_pairs["x_um_device_2"]) ** 2
        + (df_pairs["y_um_device_1"] - df_pairs["y_um_device_2"]) ** 2
    )
    df_pairs["transmission_difference_dB"] = (
        df_pairs["mean_dB_device_1"] - df_pairs["mean_dB_device_2"]
    )
    df_pairs["stderr_transmission_difference_dB"] = np.sqrt(
        df_pairs["stderr_dB_device_1"] ** 2 + df_pairs["stderr_dB_device_2"] ** 2
    )
    df_pairs["weight"] = 1 / df_pairs["stderr_transmission_difference_dB"] ** 2
    return df_pairs


def _calculate_diff_vs_binned_distance(
    df_pairs: pd.DataFrame, upper_distances_for_bins_um: list[float]
) -> dict[str, list[float]]:
    """
    Given a dataframe with the pair transmission differences, weights, and
    the desired upper distance limits for binning, determines the one-sigma,
    two-sigma, and three-sigma quantiles in each bin.
    """
    results = {
        "binned_distance_um": [],
        "num_loopback_pairs_in_bin": [],
        "one_sigma_quantile_transmission_difference_in_bin_dB": [],
        "two_sigma_quantile_transmission_difference_in_bin_dB": [],
        "three_sigma_quantile_transmission_difference_in_bin_dB": [],
        "eighty_percent_quantile_transmission_difference_in_bin_dB": [],
        "ninety_percent_quantile_transmission_difference_in_bin_dB": [],
    }
    prev_dist_um = 0
    for dist_um in upper_distances_for_bins_um:
        pairs = df_pairs[
            (df_pairs["distance_um"] > prev_dist_um)
            & (df_pairs["distance_um"] <= dist_um)
        ]
        num_observations = len(pairs)
        sigma_confidence_interval_widths = [
            math.erf(i / math.sqrt(2)) for i in range(1, 4)
        ]
        transmission_quantiles = _calculate_weighted_quantiles(
            pairs=pairs,
            confidence_interval_widths=sigma_confidence_interval_widths + [0.8, 0.9],
        )
        results["binned_distance_um"].append(pairs["distance_um"].median())
        results["num_loopback_pairs_in_bin"].append(num_observations)
        results["one_sigma_quantile_transmission_difference_in_bin_dB"].append(
            transmission_quantiles[0]
        )
        results["two_sigma_quantile_transmission_difference_in_bin_dB"].append(
            transmission_quantiles[1]
        )
        results["three_sigma_quantile_transmission_difference_in_bin_dB"].append(
            transmission_quantiles[2]
        )
        results["eighty_percent_quantile_transmission_difference_in_bin_dB"].append(
            transmission_quantiles[3]
        )
        results["ninety_percent_quantile_transmission_difference_in_bin_dB"].append(
            transmission_quantiles[4]
        )
        prev_dist_um = dist_um
    return results


def _calculate_weighted_quantiles(
    pairs: pd.DataFrame, confidence_interval_widths: list[float]
) -> np.ndarray:
    """
    Takes a DataFrame `pairs` that has `transmission_difference_dB` and
    `weight` columns, as well as the desired confidence interval widths,
    and calculates the weighted quantiles based on those widths.

    The core logic here is copied from the implementation of
    `DescrStatsW.quantile._quanitle` in statsmodels/stats/weightstats.
    """
    probs = np.asarray([0.5 + 0.5 * c for c in confidence_interval_widths])

    # Aggregate over ties
    df = pairs[["transmission_difference_dB", "weight"]].copy()
    df_grouped = df.groupby("transmission_difference_dB").agg("sum")
    weights = df_grouped.values[:, 0]
    values = np.asarray(df_grouped.index)

    # Essentially: Find CDF of transmission_difference_dB from weights, then for
    # each p in probs, find the first transmission_difference_dB value at which
    # the cumulative probability exceeds p.
    cumulative_weights = np.cumsum(weights)
    weights_total = cumulative_weights[-1]
    targets = probs * weights_total
    ii = np.searchsorted(cumulative_weights, targets)

    result = values[ii]

    # Exact hits
    jj = np.flatnonzero(np.abs(targets - cumulative_weights[ii]) < 1e-10)
    jj = jj[ii[jj] < len(cumulative_weights) - 1]
    result[jj] = (values[ii[jj]] + values[ii[jj] + 1]) / 2

    return result


def _fit_binned_results(
    results: dict[str, list[float]],
    upper_limit_for_fit_um: float,
) -> tuple[np.poly1d, ...]:
    """
    Fits the binned results to lines.
    """
    df = pd.DataFrame(results)
    filtered = df[df["binned_distance_um"] <= upper_limit_for_fit_um]
    fits = []
    for sigma_multiplier in ["one", "two", "three"]:
        coeffs = np.polyfit(
            filtered["binned_distance_um"],
            filtered[
                f"{sigma_multiplier}_sigma_quantile_transmission_difference_in_bin_dB"
            ],
            deg=1,
        )
        fits.append(np.poly1d(coeffs))
    for percentile in ["eighty", "ninety"]:
        coeffs = np.polyfit(
            filtered["binned_distance_um"],
            filtered[
                f"{percentile}_percent_quantile_transmission_difference_in_bin_dB"
            ],
            deg=1,
        )
        fits.append(np.poly1d(coeffs))
    return tuple(fits)


@dataclass
class ParamsForPlots:
    """
    Used to hold some parameters for plotting, so that we don't have to pass
    them explicitly as arguments to a bunch of functions but still get the
    benefits of type checking.
    """

    upper_distances_for_bins_um: list
    upper_limit_for_fit_um: float
    linear_fits: tuple[np.poly1d, ...]
    upper_limit_for_histogram_um: float
    nbins_for_histogram: int
    die_name: str


def _generate_figures(
    results: dict,
    measurements: pd.DataFrame,
    df_agg: pd.DataFrame,
    df_pairs: pd.DataFrame,
    params: ParamsForPlots,
):
    mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("Median distance (µm) between loopbacks in pairs within bin")
    ax.set_ylabel("Weighted quantile of pair transmission difference (dB) in bin")
    for i, sigma_multiplier in enumerate(["one", "two", "three"]):
        ax.scatter(
            results["binned_distance_um"],
            results[
                f"{sigma_multiplier}_sigma_quantile_transmission_difference_in_bin_dB"
            ],
        )
        r = np.linspace(0, params.upper_limit_for_fit_um)
        ax.plot(
            r,
            params.linear_fits[i](r),
            "--",
            label=rf"{i+1}$\sigma$ quantiles; y = "
            + str(params.linear_fits[i]).strip(),
        )
    ax.set_ylim(bottom=0)
    ax.locator_params(nbins=10)
    ax.grid(which="both", axis="both")
    ax.legend(prop={"size": 8})
    ax.set_title(f"{params.die_name} Results")
    plt.close()

    supp_figs = {}
    supp_figs["Mean transmission"] = _mean_transmission_figure(df_agg, params)
    supp_figs["Stdev transmission"] = _stdev_transmission_figure(df_agg, params)
    supp_figs["Stderr transmission"] = _stderr_transmission_figure(df_agg, params)
    supp_figs["Pair histogram"] = _pair_difference_histogram(df_pairs, params)
    supp_figs["Transmission versus alignment number"] = _alignment_number_figure(
        measurements, params
    )
    return mainfig, supp_figs


def _mean_transmission_figure(df_agg: pd.DataFrame, params: ParamsForPlots):
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    sc = ax.scatter(df_agg["x_um"], df_agg["y_um"], c=df_agg["mean_dB"], cmap="plasma")
    plt.colorbar(sc, label="Mean 'transmission' (dB)")
    ax.set_title(f"{params.die_name} Mean over all alignments")
    ax.invert_xaxis()
    ax.invert_yaxis()
    ax.set_xlabel("X (µm)")
    ax.set_ylabel("Y (µm)")
    plt.close()
    return fig


def _stdev_transmission_figure(df_agg: pd.DataFrame, params: ParamsForPlots):
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    sc = ax.scatter(df_agg["x_um"], df_agg["y_um"], c=df_agg["stdev_dB"], cmap="plasma")
    plt.colorbar(sc, label="Standard deviation of transmission (dB)")
    ax.set_title(f"{params.die_name} Standard deviation over all alignments")
    ax.invert_xaxis()
    ax.invert_yaxis()
    ax.set_xlabel("X (µm)")
    ax.set_ylabel("Y (µm)")
    plt.close()
    return fig


def _stderr_transmission_figure(df_agg: pd.DataFrame, params: ParamsForPlots):
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    sc = ax.scatter(
        df_agg["x_um"], df_agg["y_um"], c=df_agg["stderr_dB"], cmap="plasma"
    )
    plt.colorbar(sc, label="Standard error of transmission (dB)")
    ax.set_title(f"{params.die_name} Standard error over all alignments")
    ax.invert_xaxis()
    ax.invert_yaxis()
    ax.set_xlabel("X (µm)")
    ax.set_ylabel("Y (µm)")
    plt.close()
    return fig


def _pair_difference_histogram(df_pairs: pd.DataFrame, params: ParamsForPlots):
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    data = df_pairs[df_pairs["distance_um"] < params.upper_limit_for_histogram_um][
        "transmission_difference_dB"
    ]
    ax.hist(
        data,
        bins=params.nbins_for_histogram,
        histtype="bar",
        ec="black",
        color="darkseagreen",
    )
    ax.set_title(
        f"{params.die_name} Loopback pair transmission difference "
        f"(distance < {params.upper_limit_for_histogram_um} µm)"
    )
    ax.set_xlabel("Transmission difference (dB)")
    ax.set_ylabel("Number of loopback pairs")
    plt.close()
    return fig


def _alignment_number_figure(measurements: pd.DataFrame, params: ParamsForPlots):
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    grouped = measurements.groupby("alignment_number")["power_difference_dB"].mean()
    ax.scatter(
        grouped.index,
        grouped.values,
    )
    ax.set_title(f"{params.die_name} Transmission versus alignment number")
    ax.set_xlabel("Alignment number")
    ax.set_ylabel("Mean 'transmission' (dB) for all devices")
    plt.close()
    return fig


def _add_statistics_to_metadata(metadata: dict, df_agg: pd.DataFrame) -> None:
    """
    Adds some statistics to the metadata. Note that this function mutates the
    input `metadata`.
    """
    for colname in [
        "device_name",
        "mean_dB",
        "stdev_dB",
        "num_measurements",
        "stderr_dB",
        "x_um",
        "y_um",
    ]:
        metadata[colname] = df_agg[colname].tolist()
