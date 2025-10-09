from dataclasses import dataclass, field
from typing import Optional
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.conversion import _dBm_to_mW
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


def DE3_detection_efficiency(
    measurement_id: int,
) -> AnalysisFunctionOutput:
    """
    Calculates the on-chip detection efficiency for a device that is measured using the DE3
    approach. The detection efficiency is only corrected for dark counts; no corrections
    for polarization mismatch, scattered light, or afterpulsing are done, and the uncertainty
    is not reported in this analysis.

    These devices have a reference loopback and a superconducting detector.
    The `DE3 Detection Efficiency` test method runs several measurements of different
    types that get uploaded to Maskhub as separate measurements. These are grouped
    via a `measurement_group_uuid` in the test_station_metadata. The input measurement_id on
    which this analysis is invoked should be a measurement that has either `CR vs Bias` or
    `CR vs Attenuation` in its name. This analysis also requires the measurement UUID group
    to have at least one measurment that has `Optimize Transmission` in its name.

    The results and metadata for `CR vs Bias` and `CR vs Attenuation` measurements have the
    same form, but the plots are different in order to show different slices of the
    efficiency results.

    Args:
        measurement_id (int): Maskhub Measurement ID

    Returns:
        The Analysis output given the Measurement ID.

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                'device_name': str,                           s# The name of the device, i.e. cell, measured
                'measurement_group_uuid': str,                # The UUID of the measurement group
                'measurement_type': str                       # The measurement type
                'coupler_1_calibration_dB': float,            # Coupler 1 calibration value in dB
                'coupler_2_calibration_dB': float,            # Coupler 2 calibration value in dB
                'wavelength_m': float,                        # Wavelength (m) of light used
                'Isw_A': Optional[float],                     # Switching current (A) of the device, if measured
                'bias_at_Isw_V': Optional[float],             # Bias voltage (V) at the switching current;
                                                              # value used to determine bias voltages for sweep
                'measurement_sequence': Optional[list[str]],  # List of measurements in chronological order
            }

        The output fields are all lists; each entry corresponds to one condition at which
        efficiency was measured. The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                'attenuation_dB': list[float],                  # Optical attenuation (dB)
                'voltage_source_V': list[float],                # Bias voltage (V) target
                'current_measure_A': list[float],               # Measured current (A) through detector
                'count_rate_measured_cps': list[float],         # Measured count rate (Hz)
                'dark_count_rate_measured_cps': list[float],    # Measured dark (or false) count rate (Hz)
                'corrected_count_rate_cps': list[float]         # Count rate minus dark count rate (Hz)
                'efficiency': list[float]                       # On-chip detection efficiency
            }
    """
    data = DataForAnalysis(measurement_id)
    results = _calculate_efficiency(data)
    metadata = _create_and_populate_metadata(data)

    is_bad = False
    if results.isnull().values.any():
        is_bad = True
        results.dropna(inplace=True)

    mainfig = _generate_main_figure(
        results=results,
        metadata=metadata,
    )
    supp_figs = (
        _generate_attenuation_sweep_supp_fig(results, metadata)
        if "CR vs Attenuation" in metadata["measurement_type"]
        else None
    )

    return AnalysisFunctionOutput(
        output=results.to_dict(orient="list"),
        summary_plot=matplotlib_fig_to_png(mainfig),
        meta=metadata,
        supplementary_plots=(
            matplotlib_fig_dict_to_png_dict(supp_figs) if supp_figs else None
        ),
        measurement_id=measurement_id,
        is_bad=is_bad,
    )


@dataclass
class DataForAnalysis:
    """
    Dataclass for convenience that organizes the measurement data from this
    measurement group for analysis.
    """

    CR_sweep_measurement_id: int
    measurement_type: str = field(init=False)
    measurement_group_measurement_types: dict = field(init=False)
    CR_sweep_data: pd.DataFrame = field(init=False)
    CR_sweep_meta: dict = field(init=False)
    coupler_1_calibration_dB: float = field(init=False)
    coupler_2_calibration_dB: float = field(init=False)
    wavelength_m: float = field(init=False)
    device_name: str = field(init=False)
    measurement_group_uuid: str = field(init=False)
    measurement_sequence: Optional[list[str]] = field(init=False)
    Isw_A: Optional[float] = field(init=False)
    bias_at_Isw_V: Optional[float] = field(init=False)
    loopback_data: pd.DataFrame = field(init=False)

    def __post_init__(self):
        # Get a dict mapping measurement_id to measurement_type for each measurement with the same
        # measurement_group_uuid as the measurement with id CR_sweep_measurement_id
        self.measurement_group_measurement_types = dict(
            get_measurements_with_same_measurement_group_uuid(
                self.CR_sweep_measurement_id
            ).all()
        )
        self.measurement_type = self.measurement_group_measurement_types[
            self.CR_sweep_measurement_id
        ]
        self._assert_required_measurements_exist()
        self.CR_sweep_data, self.CR_sweep_meta = self._get_CR_data_and_meta()
        self.coupler_1_calibration_dB, self.coupler_2_calibration_dB = (
            self._get_coupler_calibs_dB()
        )
        self.wavelength_m = self._get_wavelength_m()
        self.device_name = self.CR_sweep_meta["test_run"]["device_id"]
        self.measurement_group_uuid = self.CR_sweep_meta["test_station_metadata"][
            "measurement_group_uuid"
        ]
        self.measurement_sequence = self.CR_sweep_meta["test_station_metadata"].get(
            "measurement_sequence"
        )
        self.Isw_A = self._get_switching_current()
        self.bias_at_Isw_V = self._get_bias_voltage_at_switching_current()
        self.loopback_data = self._get_loopback_measurement_data()

    def _assert_required_measurements_exist(self):
        if (
            "CR vs Bias" not in self.measurement_type
            and "CR vs Attenuation" not in self.measurement_type
        ):
            raise ValueError(
                "This analysis function should only be called for a measurement that has "
                "`CR vs Bias` or `CR vs Attenuation` in the name."
            )
        loopback_m_ids = [
            k
            for k in self.measurement_group_measurement_types
            if "Optimize Transmission" in self.measurement_group_measurement_types[k]
        ]
        if len(loopback_m_ids) == 0:
            raise ValueError(
                "No Optimize Transmission measurements were found in this measurement group."
            )

    def _get_CR_data_and_meta(self) -> tuple[pd.DataFrame, dict]:
        """
        Get the measurement data and metadata for the measurement with id CR_sweep_measurement_id.
        """
        return get_dataframe_from_measurement(self.CR_sweep_measurement_id)

    def _get_coupler_calibs_dB(self) -> list[float]:
        """
        Gets a given coupler's calibration value from the sweep's metadata. If the sweep
        is an attenuation sweep, it will try to get the value from that sweep's metadata;
        if this fails, it will download the bias sweep metadata and get it from that.
        """
        coupler_calibs_dB = []
        bias_sweep_meta = None
        for coupler in [1, 2]:
            calib = self._try_to_get_coupler_calib_dB(self.CR_sweep_meta, coupler)
            if calib is not None:
                coupler_calibs_dB.append(calib)
            else:
                # If this is an attenuation sweep but the above returned None, fall back on the
                # bias sweep from the same measurement group
                sweep_measurement_type = self.measurement_group_measurement_types[
                    self.CR_sweep_measurement_id
                ]
                if "CR vs Attenuation" in sweep_measurement_type:
                    if bias_sweep_meta is None:
                        bias_sweep_meta = (
                            self._get_bias_sweep_meta()
                        )  # avoid downloading this twice
                    calib = self._try_to_get_coupler_calib_dB(bias_sweep_meta, coupler)
                    if calib is not None:
                        coupler_calibs_dB.append(calib)
                    else:
                        raise ValueError(
                            f"'Neither `coupler_{coupler}_calibration_dB` nor `coupler_{coupler}_calib_dB` "
                            f"is in the test_station_metadata."
                        )
        return coupler_calibs_dB

    def _try_to_get_coupler_calib_dB(
        self, sweep_meta: dict, coupler: int
    ) -> Optional[float]:
        test_station_metadata: dict = sweep_meta["test_station_metadata"]
        for potential_key in [
            f"coupler_{coupler}_calibration_dB",
            f"coupler_{coupler}_calib_dB",
        ]:
            if test_station_metadata.get(potential_key) is not None:
                return test_station_metadata.get(potential_key)

    def _get_bias_sweep_meta(self) -> dict:
        """
        Gets the bias sweep's metadata, and raises an error if it does not exist.
        Note this is method is only invoked if the Analysis function is called
        on an attenuation sweep measurement and the coupler calibration values
        are not in the metadata for that sweep.
        """
        bias_sweep_m_ids = [
            k
            for k in self.measurement_group_measurement_types
            if "CR vs Bias" in self.measurement_group_measurement_types[k]
        ]
        if len(bias_sweep_m_ids) == 0:
            raise ValueError(
                "There are no bias sweep measurements, so this does not work as a fallback "
                "to get the coupler calibration value."
            )
        return get_dataframe_from_measurement(bias_sweep_m_ids[0])[1]

    def _get_wavelength_m(self) -> float:
        """
        Gets the wavelength used from the sweep's metadata. We expect to use 1550 nm for the
        foreseeable future, so if a different wavelength is found, then raise an error.
        """
        wavelength_m = self.CR_sweep_meta["test_conditions"]["TestMethod"][
            "wavelength_m"
        ]
        if np.abs(wavelength_m - 1550e-9) / (1550e-9) > 1e-7:
            raise ValueError("Wavelength for bias sweep was not 1550 nm.")
        return wavelength_m

    def _get_switching_current(self) -> Optional[float]:
        """
        Gets the switching current from the sweep measurement's metadata.
        """
        test_station_metadata = self.CR_sweep_meta["test_station_metadata"]
        return test_station_metadata.get("switching_current_A")

    def _get_bias_voltage_at_switching_current(self) -> Optional[float]:
        """
        Gets the bias voltage at the switching current from the sweep measurement's metadata.
        """
        test_station_metadata = self.CR_sweep_meta["test_station_metadata"]
        if "bias_voltage_V_at_switching_current" in test_station_metadata:
            return test_station_metadata["bias_voltage_V_at_switching_current"]
        return test_station_metadata.get("bias_voltage_at_switching_current")

    def _get_loopback_measurement_data(self) -> pd.DataFrame:
        """
        Gets the measurement data that for measurements with "Optimize Transmission"
        in the name, then concatenates and returns this data.
        """
        loopback_m_ids = [
            k
            for k in self.measurement_group_measurement_types
            if "Optimize Transmission" in self.measurement_group_measurement_types[k]
        ]
        combined_loopback_measurement_data = pd.concat(
            [get_dataframe_from_measurement(m_id)[0] for m_id in loopback_m_ids]
        )
        return combined_loopback_measurement_data


def _calculate_efficiency(data: DataForAnalysis) -> pd.DataFrame:
    """
    Calculates the on-chip detection efficiency (in the DE3 approach) using the
    count rate sweep (either bias voltage or attenuation can be swept), loopback
    polarization sweep, coupler calibration values, and wavelength.
    """
    calibrated_reference_loopback_transmission_dB = (
        _get_calibrated_loopback_power_difference_dB(data.loopback_data)
        - data.coupler_1_calibration_dB
    )

    df_CR_sweep_bright = data.CR_sweep_data[
        data.CR_sweep_data["attenuation_dB"] != 9999
    ]
    df_CR_sweep_dark = data.CR_sweep_data[data.CR_sweep_data["attenuation_dB"] == 9999]

    input_monitor_power_colname = _get_calibrated_input_monitor_power_column_name(
        df_CR_sweep_bright
    )

    df_CR_sweep_bright_grouped = (
        df_CR_sweep_bright.groupby("condition_number")
        .agg(
            voltage_source_V=("voltage_source_V", "first"),
            current_measure_A=("current_measure_A", "first"),
            attenuation_dB=("attenuation_dB", "first"),
            calibrated_input_monitor_power_dBm=(input_monitor_power_colname, "mean"),
            count_rate_measured_cps=("count_rate_measured_cps", "mean"),
        )
    )
    df_CR_sweep_bright_grouped.set_index("voltage_source_V", inplace=True, drop=True)
    df_CR_sweep_bright_grouped["dark_count_rate_measured_cps"] = (
        df_CR_sweep_dark.groupby("voltage_source_V")["count_rate_measured_cps"].mean()
    )
    df_CR_sweep_bright_grouped["corrected_count_rate_cps"] = (
        df_CR_sweep_bright_grouped["count_rate_measured_cps"]
        - df_CR_sweep_bright_grouped["dark_count_rate_measured_cps"]
    )

    # We drop rows for which the calibrated input monitor power is NaN; if the power meter
    # range is -70 dBm, then this happens. We choose not to calculate the efficiency if the
    # input monitor power is in this range, since this range has higher uncertainty.
    df_CR_sweep_bright_grouped.dropna(
        subset=["calibrated_input_monitor_power_dBm"], inplace=True
    )
    df_CR_sweep_bright_grouped.reset_index(inplace=True)

    df_CR_sweep_bright_grouped["P_wg_mW"] = _dBm_to_mW(
        df_CR_sweep_bright_grouped["calibrated_input_monitor_power_dBm"]
        + data.coupler_2_calibration_dB
        + 0.5 * calibrated_reference_loopback_transmission_dB
    ) / 2
    E_photon_mJ = 1e3 * 6.62607015e-34 * 299_792_458 / data.wavelength_m
    df_CR_sweep_bright_grouped["photons_in_per_second"] = (
        df_CR_sweep_bright_grouped["P_wg_mW"] / E_photon_mJ
    )
    df_CR_sweep_bright_grouped["efficiency"] = (
        df_CR_sweep_bright_grouped["corrected_count_rate_cps"]
        / df_CR_sweep_bright_grouped["photons_in_per_second"]
    )

    results = df_CR_sweep_bright_grouped[
        [
            "attenuation_dB",
            "voltage_source_V",
            "current_measure_A",
            "count_rate_measured_cps",
            "dark_count_rate_measured_cps",
            "corrected_count_rate_cps",
            "efficiency",
        ]
    ].copy()
    return results


def _get_calibrated_loopback_power_difference_dB(
    pol_sweeps_loopback: pd.DataFrame,
) -> float:
    """ "
    Given the data from the Optimize Transmission over Polarization measurements on
    the loopback, returns the median calibrated loopback power difference at the
    Mueller SOP.
    """
    mueller_data = pol_sweeps_loopback[pol_sweeps_loopback["sweep_type"] == 2].copy()
    if len(mueller_data) == 0:
        raise ValueError(
            "There is no transmission data at the Mueller SOP (`sweep_type == 2`)."
        )
    colname = _get_calibrated_power_diff_column_name(pol_sweeps_loopback)
    mueller_power_diffs = mueller_data[colname]
    mueller_power_diffs.dropna(inplace=True)
    if len(mueller_power_diffs) == 0:
        raise ValueError(f"All of the `{colname}` values at the Mueller SOP are NaN.")
    return mueller_power_diffs.median()


def _get_calibrated_power_diff_column_name(pol_sweeps_loopback: pd.DataFrame) -> str:
    if (
        "calibrated_output_power_minus_input_monitor_power_dB"
        in pol_sweeps_loopback.columns
    ):
        return "calibrated_output_power_minus_input_monitor_power_dB"
    elif "calibrated_output_minus_input_power_dB" in pol_sweeps_loopback.columns:
        return "calibrated_output_minus_input_power_dB"
    else:
        raise ValueError(
            "`calibrated_output_power_minus_input_monitor_power_dB` not present "
            "as a column in the Optimize Transmission measurements."
        )


def _get_calibrated_input_monitor_power_column_name(
    df_CR_sweep_bright: pd.DataFrame,
) -> str:
    if "calibrated_input_monitor_power_dBm" in df_CR_sweep_bright.columns:
        return "calibrated_input_monitor_power_dBm"
    elif "calibrated_power_dBm" in df_CR_sweep_bright.columns:
        return "calibrated_power_dBm"
    else:
        raise ValueError(
            "calibrated_input_monitor_power_dBm` not present as a column in the "
            "sweep measurement."
        )


def _create_and_populate_metadata(data: DataForAnalysis):
    metadata = {}
    for key in [
        "device_name",
        "measurement_group_uuid",
        "measurement_type",
        "coupler_1_calibration_dB",
        "coupler_2_calibration_dB",
        "wavelength_m",
        "Isw_A",
        "bias_at_Isw_V",
    ]:
        metadata[key] = getattr(data, key)
    return metadata


def _generate_main_figure(results: pd.DataFrame, metadata: dict):
    if "CR vs Bias" in metadata["measurement_type"]:
        return _generate_bias_sweep_figure(results, metadata)
    elif "CR vs Attenuation" in metadata["measurement_type"]:
        return _generate_attenuation_sweep_figure(results, metadata)
    else:
        raise ValueError(
            "Measurement type name should contain `CR vs Bias` or `CR vs Attenuation`."
        )


def _generate_bias_sweep_figure(results: pd.DataFrame, metadata: dict):
    mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("Current (A)")
    ax.set_ylabel("Efficiency")
    ax.set_title(f"Device {metadata['device_name']}")
    attenuation_values = set(results["attenuation_dB"]) - {9999}
    for attenuation_dB in attenuation_values:
        ax.scatter(
            results[results["attenuation_dB"] == attenuation_dB]["current_measure_A"],
            results[results["attenuation_dB"] == attenuation_dB]["efficiency"],
            label=f"{attenuation_dB} dB" if len(attenuation_values) > 1 else None,
        )
    set_ylims_and_yticks(ax)
    if metadata["Isw_A"] is not None:
        ax.vlines(
            x=0.8 * metadata["Isw_A"],
            ymin=0,
            ymax=1,
            linestyles="dotted",
            label="80% $I_{sw}$",
            color="orange",
        )
        ax.vlines(
            x=0.9 * metadata["Isw_A"],
            ymin=0,
            ymax=1,
            linestyles="dashed",
            label="90% $I_{sw}$",
            color="orange",
        )
        ax.legend(loc="upper left")
    ax.grid(which="minor", axis="y", linestyle="--")
    ax.grid(which="major", axis="both", linestyle="-")
    plt.close()
    return mainfig


def _generate_attenuation_sweep_figure(results: pd.DataFrame, metadata: dict):
    mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("Optical attenuation (dB)")
    ax.set_ylabel("Efficiency")
    ax.set_title(f"Device {metadata['device_name']}")
    bias_values = set(results["voltage_source_V"])
    for bias_V in bias_values:
        ax.scatter(
            results[results["voltage_source_V"] == bias_V]["attenuation_dB"],
            results[results["voltage_source_V"] == bias_V]["efficiency"],
            label=f"{bias_V} V" if len(bias_values) > 1 else None,
        )
    set_ylims_and_yticks(ax)
    ax.grid(which="both", axis="both")
    if len(bias_values) > 1:
        ax.legend(loc="upper left")
    plt.close()
    return mainfig


def _generate_attenuation_sweep_supp_fig(results: pd.DataFrame, metadata: dict) -> dict:
    supp_fig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("Count rate (cps)")
    ax.set_ylabel("Efficiency")
    ax.set_title(f"Device {metadata['device_name']}")
    bias_values = set(results["voltage_source_V"])
    for bias_V in bias_values:
        ax.scatter(
            results[results["voltage_source_V"] == bias_V]["count_rate_measured_cps"],
            results[results["voltage_source_V"] == bias_V]["efficiency"],
            label=f"{bias_V} V" if len(bias_values) > 1 else None,
        )
    ax.set_xscale("log")
    set_ylims_and_yticks(ax)
    ax.grid(which="both", axis="both")
    if len(bias_values) > 1:
        ax.legend(loc="upper left")
    plt.close()
    return {"Efficiency vs Count Rate": supp_fig}


def set_ylims_and_yticks(ax):
    """
    Efficiency should in principle be bounded between 0 and 1, though sometimes
    it is calculated to be slightly above 1 due to measurement uncertainty.
    We don't want to set the axis limits explicitly to (0, 1), since if the
    efficiencies are in a narrow band we'd like to see small trends in the plot.
    However, sometimes there are calculated efficiency values near the switching
    current that are well outside the reasonable range due to high dark counts,
    and so we allow autoranging only as large as (-0.1, 1.2).
    """
    ymin, ymax = ax.get_ylim()
    if ymin < -0.1:
        ymin = 0
    if ymax > 1.2:
        ymax = 1.2
    ax.set_ylim(ymin, ymax)
    ax.set_yticks(np.arange((ymin // 0.1 + 1) * 0.1, (ymax // 0.1 + 1) * 0.1, 0.1))
    ax.set_yticks(
        np.arange((ymin // 0.05 + 1) * 0.05, (ymax // 0.05 + 1) * 0.05, 0.05),
        minor=True,
    )
