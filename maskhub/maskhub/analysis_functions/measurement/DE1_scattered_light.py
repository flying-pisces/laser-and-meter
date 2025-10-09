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


def DE1_scattered_light(
    measurement_id: int,
) -> AnalysisFunctionOutput:
    """
    Estimates the fraction of detector counts that are due to scattered light in the DE1
    efficiency measurement workflow. See the `DE1_detection_efficiency` analysis function
    for more details on the DE1 setup.

    The scattered light check measurement is a CR vs attenuation sweep, but the light is
    incident on the referenceloopback's top grating coupler instead of the detector path's
    grating coupler. Given this measurement as input, this analysis function calculates
    the count rate registered by the detector divided by the count rate of photons incident
    on the grating coupler. This can be thought of as the system detection efficiency,
    where the starting point is taken to be light coming out of the FAU toward the grating
    coupler.

    The same fraction is also calculated for the regular attenuation sweep measurement
    (for which the light is incident on the detector path's grating coupler). The ratio
    of these system detection efficiencies is our estimate of the fraction of counts that
    are due to scattered light.

    Calculates the on-chip detection efficiency for a device that is measured using the DE1
    approach. The detection efficiency is reported in its uncorrected form: no corrections
    for dark counts, polarization mismatch, scattered light, or afterpulsing are done, and
    the uncertainty is not reported in this analysis.

    Args:
        measurement_id (int): Maskhub Measurement ID

    Returns:
        The Analysis output given the Measurement ID.

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                'device_name': str,                             # The name of the device, i.e. cell, measured
                'measurement_group_uuid': str,                  # The UUID of the measurement group
                'measurement_type': str                         # The measurement type
                'coupler_1_calibration_dB': float,              # Coupler 1 calibration value in dB
                'coupler_2_calibration_dB': float,              # Coupler 2 calibration value in dB
                'fraction_of_counts_due_to_scattered_light'     # The fraction of counts seen by the detector that
                                                                # are deemed to be due to scattered light from the
                                                                # results in aggregate
            }

        The output fields are all lists; each entry corresponds to one condition at which
        system detection efficiency was measured. The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                'grating_coupler_path': list[str]                             # The optical element to which this
                                                                              # grating coupler leads ('detector'
                                                                              # or 'loopback')
                'attenuation_dB': list[float],                                # Optical attenuation (dB) set on the
                                                                              # VOA along this optical path
                'voltage_source_V': list[float],                              # Bias voltage (V) target
                'current_measure_A': list[float],                             # Measured current (A) through detector
                'calibrated_input_power_dBm': list[float]                     # Calibrated input power (dBm), i.e.
                                                                              # power that exits FAU fiber toward
                                                                              # grating coupler
                'count_rate_measured_cps': list[float],                       # Measured count rate (Hz)
                'dark_count_rate_measured_cps': list[float],                  # Measured dark (or false) count
                                                                              # rate (Hz)
                '# Photons detected / # Photons incident on GC': list[float]  # The count rate of photons detected
                                                                              # divided by the count rate of photons
                                                                              # incident on the grating coupler
            }
    """
    data = DataForAnalysis(measurement_id)
    metadata = _create_and_populate_metadata(data)

    loopback_GC_results = _calculate_system_detection_efficiency(
        CR_sweep=data.CR_sweep_data,
        coupler_calibration_dB=data.coupler_1_calibration_dB,
        wavelength_m=data.wavelength_m,
    )
    loopback_GC_results["grating_coupler_path"] = "loopback"
    detector_GC_results = _calculate_system_detection_efficiency(
        CR_sweep=data.regular_attenuation_sweep_data,
        coupler_calibration_dB=data.coupler_2_calibration_dB,
        wavelength_m=data.wavelength_m,
    )
    detector_GC_results["grating_coupler_path"] = "detector"
    results = pd.concat([loopback_GC_results, detector_GC_results], ignore_index=True)
    _add_scattered_light_results_to_metadata(metadata, results)

    is_bad = False
    if results.isnull().values.any():
        is_bad = True
        results.dropna(inplace=True)

    mainfig = _generate_main_figure(
        results=results,
        metadata=metadata,
    )
    supp_figs = _generate_supp_fig(results)
    return AnalysisFunctionOutput(
        output=results.to_dict(orient="list"),
        summary_plot=matplotlib_fig_to_png(mainfig),
        meta=metadata,
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supp_figs),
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
    regular_attenuation_sweep_data: pd.DataFrame = field(init=False)
    coupler_1_calibration_dB: float = field(init=False)
    coupler_2_calibration_dB: float = field(init=False)
    wavelength_m: float = field(init=False)
    device_name: str = field(init=False)
    measurement_group_uuid: str = field(init=False)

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
        self.regular_attenuation_sweep_data = self._get_regular_attenuation_sweep_data()
        self.coupler_1_calibration_dB, self.coupler_2_calibration_dB = (
            self._get_coupler_calibs_dB()
        )
        self.wavelength_m = self._get_wavelength_m()
        self.device_name = self.CR_sweep_meta["test_run"]["device_id"]
        self.measurement_group_uuid = self.CR_sweep_meta["test_station_metadata"][
            "measurement_group_uuid"
        ]

    def _assert_required_measurements_exist(self):
        if "Scattered Light" not in self.measurement_type:
            raise ValueError(
                "This analysis function should only be called for a measurement that has "
                "`Scattered Light` in the name."
            )
        attenuation_sweep_m_ids = [
            k
            for k in self.measurement_group_measurement_types
            if "CR vs Attenuation" in self.measurement_group_measurement_types[k]
        ]
        if len(attenuation_sweep_m_ids) != 1:
            raise ValueError("The number of CR vs Attenuation measurements should be not 1.")

    def _get_CR_data_and_meta(self) -> tuple[pd.DataFrame, dict]:
        """
        Get the measurement data and metadata for the measurement with id CR_sweep_measurement_id.
        """
        return get_dataframe_from_measurement(self.CR_sweep_measurement_id)

    def _get_regular_attenuation_sweep_data(self) -> pd.DataFrame:
        """
        Returns the regular attenuation sweep data. (In the regular attenuation sweep,
        the light is incident on the detector path's grating coupler.)
        """
        m_id = [
            k
            for k in self.measurement_group_measurement_types
            if "CR vs Attenuation" in self.measurement_group_measurement_types[k]
        ][0]
        return get_dataframe_from_measurement(m_id)[0]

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


def _calculate_system_detection_efficiency(
    CR_sweep: pd.DataFrame,
    coupler_calibration_dB: float,
    wavelength_m: float,
) -> pd.DataFrame:
    """
    At each measurement condition, calculates the ratio of counts seen by
    the detector to photons incident on the grating coupler for the optical
    path that includes the coupler with value `coupler_calibration_dB`.
    """
    df_sweep_bright = CR_sweep[CR_sweep["attenuation_dB"] != 9999]
    df_sweep_dark = CR_sweep[CR_sweep["attenuation_dB"] == 9999]

    df_sweep_bright_grouped = (
        df_sweep_bright.groupby("condition_number")
        .agg(
            {
                "voltage_source_V": "first",
                "current_measure_A": "first",
                "attenuation_dB": "first",
                "calibrated_power_dBm": "mean",
                "count_rate_measured_cps": "mean",
            }
        )
        .rename(
            columns={
                "calibrated_power_dBm": "calibrated_input_monitor_power_dBm",
            }
        )
    )
    df_sweep_bright_grouped.set_index("voltage_source_V", inplace=True, drop=True)
    df_sweep_bright_grouped["dark_count_rate_measured_cps"] = df_sweep_dark.groupby(
        "voltage_source_V"
    )["count_rate_measured_cps"].mean()

    # We drop rows for which the calibrated input monitor power is NaN; if the power meter
    # range is -70 dBm, then this happens. We choose not to calculate the efficiency if the
    # input monitor power is in this range, since this range has higher uncertainty.
    df_sweep_bright_grouped.dropna(
        subset=["calibrated_input_monitor_power_dBm"], inplace=True
    )
    df_sweep_bright_grouped.reset_index(inplace=True)

    df_sweep_bright_grouped["calibrated_input_power_dBm"] = (
        df_sweep_bright_grouped["calibrated_input_monitor_power_dBm"]
        + coupler_calibration_dB
    )
    df_sweep_bright_grouped["P_into_GC_mW"] = _dBm_to_mW(
        df_sweep_bright_grouped["calibrated_input_power_dBm"]
    )
    E_photon_mJ = 1e3 * 6.62607015e-34 * 299_792_458 / wavelength_m
    df_sweep_bright_grouped["photons_in_per_second"] = (
        df_sweep_bright_grouped["P_into_GC_mW"] / E_photon_mJ
    )
    df_sweep_bright_grouped["# Photons detected / # Photons incident on GC"] = (
        df_sweep_bright_grouped["count_rate_measured_cps"]
        / df_sweep_bright_grouped["photons_in_per_second"]
    )

    results = df_sweep_bright_grouped[
        [
            "attenuation_dB",
            "voltage_source_V",
            "current_measure_A",
            "calibrated_input_power_dBm",
            "count_rate_measured_cps",
            "dark_count_rate_measured_cps",
            "# Photons detected / # Photons incident on GC",
        ]
    ].copy()
    return results


def _add_scattered_light_results_to_metadata(
    metadata: dict, results: pd.DataFrame
) -> None:
    """
    Determines the median of the nonzero count rates for the two attenuation
    sweeps, and takes the ratio of these (with the scattered light check result
    in the numerator). We take this result as our correction for scattered light
    in our DE1 detection efficiency calculation.
    Note that this function mutates `metadata`.
    """
    loopback_counts = results.query(
        "grating_coupler_path == 'loopback' & count_rate_measured_cps > 0"
    )["# Photons detected / # Photons incident on GC"]
    detector_counts = results.query(
        "grating_coupler_path == 'detector' & count_rate_measured_cps > 0"
    )["# Photons detected / # Photons incident on GC"]
    metadata["fraction_of_counts_due_to_scattered_light"] = (
        loopback_counts.median() / detector_counts.median()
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
    ]:
        metadata[key] = getattr(data, key)
    return metadata


def _generate_main_figure(results: pd.DataFrame, metadata: dict):
    d = {
        0: results[results["grating_coupler_path"] == "loopback"],
        1: results[results["grating_coupler_path"] == "detector"],
    }
    mainfig, ax = plt.subplots(figsize=(12.8, 4.8), ncols=2)
    for i in [0, 1]:
        label = "loopback" if i == 0 else "detector"
        ax[i].set_xlabel(f"VOA attenuation setting (dB) on {label} path")
        ax[i].set_ylabel("# Photons detected / # Photons incident on GC")
        ax[i].set_title(
            f"Device {metadata['device_name']}: Light incident on {label} GC"
        )
        bias_values = set(d[i]["voltage_source_V"])
        for bias_V in bias_values:
            ax[i].scatter(
                d[i][d[i]["voltage_source_V"] == bias_V]["attenuation_dB"],
                d[i][d[i]["voltage_source_V"] == bias_V][
                    "# Photons detected / # Photons incident on GC"
                ],
                label=f"{bias_V} V" if len(bias_values) > 1 else None,
            )
        if len(bias_values) > 1:
            ax[i].legend(loc="upper left")
        ax[i].grid(which="both", axis="both")
    plt.close()
    return mainfig


def _generate_supp_fig(results: pd.DataFrame) -> dict:
    supp_fig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("Optical power incident on GC (dBm)")
    ax.set_ylabel("Count rate (cps)")
    ax.plot(
        results[
            (results["grating_coupler_path"] == "loopback")
            & (results["count_rate_measured_cps"] > 0)
        ]["calibrated_input_power_dBm"],
        results[
            (results["grating_coupler_path"] == "loopback")
            & (results["count_rate_measured_cps"] > 0)
        ]["count_rate_measured_cps"],
        label="Loopback GC",
        marker="o",
        linestyle="--",
    )
    ax.plot(
        results[
            (results["grating_coupler_path"] == "detector")
            & (results["count_rate_measured_cps"] > 0)
        ]["calibrated_input_power_dBm"],
        results[
            (results["grating_coupler_path"] == "detector")
            & (results["count_rate_measured_cps"] > 0)
        ]["count_rate_measured_cps"],
        label="Detector GC",
        marker="o",
        linestyle="--",
    )
    ax.set_yscale("log")
    ax.grid(which="both", axis="both")
    xmin, xmax = ax.get_xlim()
    ax.set_xticks(np.arange((xmin // 5 + 1) * 5, (xmax // 5 + 1) * 5, 5), minor=True)
    ax.legend(loc="lower right", title="Light incident on:")
    plt.close()
    return {"Attenuation sweep comparison": supp_fig}
