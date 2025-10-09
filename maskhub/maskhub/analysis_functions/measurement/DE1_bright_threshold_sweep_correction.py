from dataclasses import dataclass, field
import matplotlib.pyplot as plt
from matplotlib.ticker import AutoMinorLocator
import numpy as np
import pandas as pd

from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import (
    get_dataframe_from_measurement,
)
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png,
)
from maskhub.analysis_functions.utils.queries import (
    get_measurements_with_same_measurement_group_uuid,
)


def DE1_bright_threshold_sweep_correction(
    measurement_id: int,
) -> AnalysisFunctionOutput:
    """
    Given the Measurement ID of a `Counter Threshold Sweep with Laser On`
    measurement, i.e. a bright threshold sweep, gets this data and corrects
    its count rate at each threhsold value by subtracting noise counts
    obtained in the `Counter Threshold Sweep at Zero Bias` measurement
    with the same `measurement_group_uuid`.

    Args:
        measurement_id (int): Maskhub Measurement ID of a `Counter Threshold Sweep with Laser On`
                                measurement.

    Returns:
        The Analysis output given the Measurement ID.

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                'device_name': str,                     # The name of the device, i.e. cell, measured
                'measurement_group_uuid': str,          # The UUID of the measurement group
            }

        The output fields are all lists; each entry corresponds to one threshold value at which
        the count rate was measured under both conditions (zero-bias and laser on).
        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                'counter_voltage_threshold_V': list[float]                  # Counter threshold in V
                'mean_bright_count_rate_cps': list[float]                   # Mean count rate in the bright
                                                                            # threshold sweep
                'stdev_bright_count_rate_cps': list[float]                  # Standard deviation of the count
                                                                            # rate in the bright threshold
                                                                            # sweep
                'num_measurements_bright': list[int]                        # Number of measurements for this
                                                                            # threshold value in the bright
                                                                            # threshold sweep
                'stderr_bright_count_rate_cps': list[float]                 # Standard error of the count rate
                                                                            # in the bright threshold sweep
                'mean_noise_count_rate_cps': list[float]                    # Mean noise count rate (from the
                                                                            # zero-bias threshold sweep)
                'stdev_noise_count_rate_cps': list[float]                   # Standard deviation of the noise
                                                                            # count rate
                'num_measurements_zero_bias': list[float]                   # Number of measurements of the
                                                                            # noise count rate at this threshold
                                                                            # value
                'stderr_noise_count_rate_cps': list[float]                  # Standard error of the noise
                                                                            # count rate
                'mean_corrected_count_rate_cps': list[float]                # Mean corrected count rate,
                                                                            # i.e. mean count rate from the bright
                                                                            # sweep minus mean count rate from the
                                                                            # zero-bias sweep
                'stderr_corrected_count_rate_cps': list[float]              # Standard error of the corrected
                                                                            # count rate
                'fractional_stderr_corrected_count_rate_cps': list[float]   # Fractional standard error of the
                                                                            # corrected count rate
            }
    """
    data = DataForAnalysis(measurement_id)
    results = _calculate_corrected_threshold_sweep(data)
    metadata = _create_and_populate_metadata(data)

    mainfig, supp_figs = _generate_figures(
        results=results,
        metadata=metadata,
    )

    return AnalysisFunctionOutput(
        output=results.to_dict(orient="list"),
        summary_plot=matplotlib_fig_to_png(mainfig),
        meta=metadata,
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supp_figs),
        measurement_id=measurement_id,
    )


@dataclass
class DataForAnalysis:
    """
    Dataclass for convenience that organizes the measurement data and key metadata
    from this measurement group for analysis.
    """

    bright_threshold_sweep_measurement_id: int
    zero_bias_threshold_sweep_measurement_id: int = field(init=False)
    bright_threshold_sweep_data: pd.DataFrame = field(init=False)
    zero_bias_threshold_sweep_data: pd.DataFrame = field(init=False)
    device_name: str = field(init=False)
    measurement_group_uuid: str = field(init=False)

    def __post_init__(self):
        # Get a dict mapping measurement_id to measurement_type for each measurement with the same
        # measurement_group_uuid as the measurement with id `bright_threshold_sweep_measurement_id`
        self.measurement_group_measurement_types = dict(
            get_measurements_with_same_measurement_group_uuid(
                self.bright_threshold_sweep_measurement_id
            ).all()
        )
        self._assert_required_measurements_exist()
        self.zero_bias_threshold_sweep_measurement_id = (
            self._get_zero_bias_sweep_measurement_id()
        )
        self.bright_threshold_sweep_data, meta = get_dataframe_from_measurement(
            self.bright_threshold_sweep_measurement_id
        )
        self.zero_bias_threshold_sweep_data = get_dataframe_from_measurement(
            self.zero_bias_threshold_sweep_measurement_id
        )[0]
        self.device_name = meta["test_run"]["device_id"]
        self.measurement_group_uuid = meta["test_station_metadata"][
            "measurement_group_uuid"
        ]

    def _assert_required_measurements_exist(self):
        for mtype_name in [
            "Counter Threshold Sweep with Laser On",
            "Counter Threshold Sweep at Zero Bias",
        ]:
            if mtype_name not in self.measurement_group_measurement_types.values():
                raise ValueError(
                    f"No `{mtype_name}` measurement found in this measurement group."
                )

    def _get_zero_bias_sweep_measurement_id(self) -> int:
        m_types = self.measurement_group_measurement_types
        return [
            m_id
            for m_id in m_types
            if m_types[m_id] == "Counter Threshold Sweep at Zero Bias"
        ][0]


def _calculate_corrected_threshold_sweep(data: DataForAnalysis) -> pd.DataFrame:
    """
    Uses the zero-bias threshold sweep result, which gives the noise count rate
    at each threshold value, to correct the counter threshold sweep that was done
    with the laser on (and at the optimal SOP and an approximately single-photon
    attenuation).
    """
    df_zero_bias_grouped = data.zero_bias_threshold_sweep_data.groupby(
        "counter_voltage_threshold_V"
    ).agg(
        mean_noise_count_rate_cps=("count_rate_measured_cps", "mean"),
        stdev_noise_count_rate_cps=("count_rate_measured_cps", "std"),
        num_measurements_zero_bias=("count_rate_measured_cps", "count"),
    )
    df_bright_grouped = data.bright_threshold_sweep_data.groupby(
        "counter_voltage_threshold_V"
    ).agg(
        mean_bright_count_rate_cps=("count_rate_measured_cps", "mean"),
        stdev_bright_count_rate_cps=("count_rate_measured_cps", "std"),
        num_measurements_bright=("count_rate_measured_cps", "count"),
    )
    df_zero_bias_grouped["stderr_noise_count_rate_cps"] = df_zero_bias_grouped[
        "stdev_noise_count_rate_cps"
    ] / np.sqrt(df_zero_bias_grouped["num_measurements_zero_bias"])
    df_bright_grouped["stderr_bright_count_rate_cps"] = df_bright_grouped[
        "stdev_bright_count_rate_cps"
    ] / np.sqrt(df_bright_grouped["num_measurements_bright"])

    # Use an inner join so that we only keep threshold values that were
    # measured in both the bright and zero-bias sweep
    df = df_bright_grouped.join(df_zero_bias_grouped, how="inner")
    df.reset_index(inplace=True)
    df.loc[
        df["num_measurements_zero_bias"] == 1,
        [
            "stdev_noise_count_rate_cps",
            "stderr_noise_count_rate_cps",
        ],
    ] = pd.NA
    df.loc[
        df["num_measurements_bright"] == 1,
        [
            "stdev_bright_count_rate_cps",
            "stderr_bright_count_rate_cps",
        ],
    ] = pd.NA

    df["mean_corrected_count_rate_cps"] = (
        df["mean_bright_count_rate_cps"] - df["mean_noise_count_rate_cps"]
    )
    df["stderr_corrected_count_rate_cps"] = np.sqrt(
        df["stderr_bright_count_rate_cps"] ** 2 + df["stderr_noise_count_rate_cps"] ** 2
    )
    df["fractional_stderr_corrected_count_rate_cps"] = (
        df["stderr_corrected_count_rate_cps"] / df["mean_corrected_count_rate_cps"]
    )

    return df


def _create_and_populate_metadata(data: DataForAnalysis):
    metadata = {}
    for key in [
        "device_name",
        "measurement_group_uuid",
    ]:
        metadata[key] = getattr(data, key)
    return metadata


def _generate_figures(results: pd.DataFrame, metadata: dict):
    mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("Counter threshold (V)")
    ax.set_ylabel("Corrected count rate (CPS)")
    ax.set_title(f"Device {metadata['device_name']}")
    ax.scatter(
        results["counter_voltage_threshold_V"],
        results["mean_corrected_count_rate_cps"],
        s=8,
    )
    set_xticks(ax)
    set_ylims_and_yticks(ax)
    plt.close()

    supp_figs = {}
    supp_figs["Zero-bias threshold sweep"] = _generate_noise_counts_supp_fig(
        results, metadata
    )
    supp_figs["Bright threshold sweep"] = _generate_bright_counts_supp_fig(
        results, metadata
    )
    supp_figs["Fractional uncertainty"] = _generate_fractional_stderr_supp_fig(
        results, metadata
    )

    return mainfig, supp_figs


def _generate_noise_counts_supp_fig(results: pd.DataFrame, metadata: dict):
    mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("Counter threshold (V)")
    ax.set_ylabel("Noise count rate (CPS)")
    ax.set_title(f"Zero-bias threshold sweep: Device {metadata['device_name']}")
    max_threshold_with_nonzero_counts = results[
        results["mean_noise_count_rate_cps"] > 0
    ]["counter_voltage_threshold_V"].max()
    results_filtered = results[
        results["counter_voltage_threshold_V"] <= max_threshold_with_nonzero_counts
    ]
    ax.scatter(
        results_filtered["counter_voltage_threshold_V"],
        results_filtered["mean_noise_count_rate_cps"],
        s=8,
    )
    set_xticks(ax)
    set_ylims_and_yticks(ax)
    plt.close()
    return mainfig


def _generate_fractional_stderr_supp_fig(results: pd.DataFrame, metadata: dict):
    mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("Counter threshold (V)")
    ax.set_ylabel("Fractional uncertainty of corrected count rate")
    ax.set_title(f"Corrected count rate uncertainty: Device {metadata['device_name']}")
    max_threshold_with_nonzero_counts = results[
        results["mean_corrected_count_rate_cps"] > 0
    ]["counter_voltage_threshold_V"].max()
    results_filtered = results[
        results["counter_voltage_threshold_V"] <= max_threshold_with_nonzero_counts
    ]
    ax.scatter(
        results_filtered["counter_voltage_threshold_V"],
        results_filtered["fractional_stderr_corrected_count_rate_cps"],
        s=8,
    )
    set_xticks(ax)
    set_ylims_and_yticks(ax)
    plt.close()
    return mainfig


def _generate_bright_counts_supp_fig(results: pd.DataFrame, metadata: dict):
    mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("Counter threshold (V)")
    ax.set_ylabel("Total count rate (CPS)")
    ax.set_title(f"Bright threshold sweep: Device {metadata['device_name']}")
    max_threshold_with_nonzero_counts = results[
        results["mean_bright_count_rate_cps"] > 0
    ]["counter_voltage_threshold_V"].max()
    results_filtered = results[
        results["counter_voltage_threshold_V"] <= max_threshold_with_nonzero_counts
    ]
    ax.scatter(
        results_filtered["counter_voltage_threshold_V"],
        results_filtered["mean_bright_count_rate_cps"],
        s=8,
    )
    set_xticks(ax)
    set_ylims_and_yticks(ax)
    plt.close()
    return mainfig


def set_xticks(ax):
    ax.xaxis.set_minor_locator(AutoMinorLocator(5))
    ax.grid(which="minor", axis="x", linestyle="--")
    ax.grid(which="major", axis="x", linestyle="-")


def set_ylims_and_yticks(ax):
    ymin, ymax = ax.get_ylim()
    if ymin < 0:
        ymin = -ymax / 20
    ax.set_ylim(bottom=ymin)
    ax.yaxis.set_minor_locator(AutoMinorLocator(5))
    ax.grid(which="minor", axis="y", linestyle="--")
    ax.grid(which="major", axis="y", linestyle="-")
