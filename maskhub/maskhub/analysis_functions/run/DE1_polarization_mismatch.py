from collections import Counter
from enum import Enum
from itertools import product
import re
from typing import Iterable

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import get_dataframe_from_measurement
from maskhub.analysis_functions.utils.conversion import _mW_to_dBm
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png,
)


def DE1_polarization_mismatch(run_id: int) -> AnalysisFunctionOutput:
    """
    Extracts polarization mismatch FOMs for all DE1 devices in the run.

    These devices have a reference loopback and a superconducting detector.
    Given a device, this analysis expects exactly two measurements on that
    device: one `Optimize Transmission over Polarization` and one `Optimize
    Count Rate over Polarization`. These should be done using the same FAU
    channel as input; the former measurement uses the loopback and the latter
    uses the detector. To get one polarization mismatch FOM, the Mueller fit
    for the loopback is used to esimate the difference in dB between the
    loopback transmission using the optimal (Mueller) SOP for the loopback
    and the loopback transmission using the optimal SOP for the detector.
    This is called "power_correction_dB" since it gives a correction to the
    loopback transmission used in efficiency calculation from using the
    optimal SOP for the detector instead of the optimal SOP for the loopback
    (the latter is what is actually used during efficiency measurement).
    "counts_correction_dB" is defined similarly, with the
    role of the detector and loopback switched.

    This function checks that there's exactly one measurement of each type
    for each device in the run, and that only one FAU channel was used for
    all measurements in the run.

    Args:
        run_id (int): Maskhub Run ID

    Returns:
        The Analysis output given the Run ID.

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                'measurement_ids': list[int],      # Measurement IDs for non-bad measurements in the run
                'mask_id': int,                    # Mask ID
                'lot_id': int,                     # Lot ID
                'wafer_id': str,                   # Wafer ID
                'die_name': str,                   # Die name
                'fau_channel_input': int           # FAU channel used to send light into the loopback and detector
            }

        The output fields are all lists where the nth element
        of each list corresponds to the nth device n the
        "device_name" list. The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                'device_name': list[str],                            # Device, i.e. cell, name
                'counts_correction_dB': list[float],                 # Correction (dB) to the count rate (as a power)
                                                                     # when the optimal SOP for the loopback is used
                'power_correction_dB': list[float],                  # Correction (dB) to the loopback transmission
                                                                     # when the optimal SOP for the detector is used
                'detector_mueller_sop': list[float],                 # Mueller SOP for the detector
                'loopback_mueller_sop': list[float],                 # Mueller SOP for the loopback
                'angle_between_sop_values_degrees': list[float]      # Unsigned angle (degrees) between the Mueller
                                                                     # SOPs for the detector and loopback
            }
    """
    measurement_query = (
        models.Measurement.query.with_entities(
            models.Die.name.label("die_name"),
            models.Measurement.id.label("measurement_id"),
            models.Measurement.test_meta["test_run"]["device_id"].label("device_name"),
            models.Measurement.type.label("measurement_type"),
            models.Measurement.test_meta["test_station_metadata"]["mueller_sop"].label(
                "mueller_sop"
            ),
            models.Measurement.test_meta["test_station_metadata"][
                "first_row_of_mueller_matrix"
            ].label("first_row_of_mueller_matrix"),
            models.Measurement.test_meta,
        )
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .filter(models.Measurement.run_id == run_id)
        .filter(models.Measurement.type.in_([e.value for e in PolarizationSweepName]))
        .filter(models.Measurement.is_bad.is_(False))
    )
    measurements = measurement_query.all()
    data = pd.DataFrame(measurements)
    data["measurement_data"] = data["measurement_id"].apply(
        lambda x: get_dataframe_from_measurement(x)[0]  # type: ignore
    )
    _assert_one_die_only(data)
    _assert_correct_num_measurements(data)
    fau_channel_input = _get_fau_channel_input(data=data)
    metadata = {}
    metadata["measurement_ids"] = [int(i) for i in data["measurement_id"]]
    for k in ["mask_id", "lot_id", "wafer_id"]:
        metadata[k] = data.iloc[0]["test_meta"]["test_run"][k]
    metadata["die_name"] = data.iloc[0]["die_name"]
    metadata["fau_channel_input"] = fau_channel_input

    results = {
        "device_name": [],
        "counts_correction_dB": [],
        "power_correction_dB": [],
        "detector_mueller_sop": [],
        "loopback_mueller_sop": [],
        "angle_between_sop_values_degrees": [],
    }

    for device_name in sorted(data["device_name"].unique()):
        loopback_row = data[
            (data["device_name"] == device_name)
            & (data["measurement_type"] == PolarizationSweepName.loopback.value)
        ].iloc[0]
        detector_row = data[
            (data["device_name"] == device_name)
            & (data["measurement_type"] == PolarizationSweepName.detector.value)
        ].iloc[0]
        FOMs = _get_FOMs_dB(
            optimal_sop_loopback=loopback_row["mueller_sop"],
            optimal_sop_detector=detector_row["mueller_sop"],
            first_row_of_mueller_matrix_loopback=loopback_row[
                "first_row_of_mueller_matrix"
            ],
            first_row_of_mueller_matrix_detector=detector_row[
                "first_row_of_mueller_matrix"
            ],
        )
        detector_mueller_sop = detector_row["mueller_sop"]
        loopback_mueller_sop = loopback_row["mueller_sop"]
        angle_between_sop_values_degrees = (
            _unsigned_angle_between_cartestian_vectors_degrees(
                detector_mueller_sop, loopback_mueller_sop
            )
        )
        results["device_name"].append(device_name)
        results["counts_correction_dB"].append(FOMs["counts_correction_dB"])
        results["power_correction_dB"].append(FOMs["power_correction_dB"])
        results["detector_mueller_sop"].append(detector_mueller_sop)
        results["loopback_mueller_sop"].append(loopback_mueller_sop)
        results["angle_between_sop_values_degrees"].append(
            angle_between_sop_values_degrees
        )

    mainfig, supp_figs = _generate_figures(data, results, run_id)
    return AnalysisFunctionOutput(
        output=results,
        summary_plot=matplotlib_fig_to_png(mainfig),
        meta=metadata,
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supp_figs),
        run_id=run_id,
    )


def _assert_one_die_only(data: pd.DataFrame) -> None:
    wafers = data["test_meta"].apply(lambda x: x["test_run"]["wafer_id"]).unique()
    if len(wafers) != 1 or len(data["die_name"].unique()) != 1:
        raise ValueError(
            "Polarization sweeps for more than one die are present in this run; polarization "
            "sweeps for polarization FOM runs should be limited to one die."
        )


def _assert_correct_num_measurements(data: pd.DataFrame) -> None:
    """
    Checks that for each device in the run, there is exactly one
    measurement of type 'Optimize Transmission over Polarization'
    and one of type 'Optimize Count Rate over Polarization'. If
    this is not true, then an exception is raised and the device
    names for which it fails are printed. Note that measurements
    marked as bad are not included in this check.
    """
    actual_counter = Counter(
        product(
            data["device_name"].unique(),
            [
                PolarizationSweepName.loopback.value,
                PolarizationSweepName.detector.value,
            ],
        )
    )
    expected_counter = Counter(zip(data["device_name"], data["measurement_type"]))
    sub_counter = actual_counter - expected_counter
    sub_counter = (
        sub_counter if sub_counter else expected_counter - actual_counter  # type: ignore
    )  # hack since Counter never gives negative values
    if sub_counter:
        raise ValueError(
            f"Each device in this run should have exactly one `Optimize Transmission over Polarization` "
            f"measurement and one `Optimize Count Rate over Polarization` measurement that are not marked "
            f"as bad. Please check devices: {sorted(list(set(t[0] for t in sub_counter)))}"
        )


class PolarizationSweepName(Enum):
    loopback = "Optimize Transmission over Polarization"
    detector = "Optimize Count Rate over Polarization"


def _get_fau_channel_input(data: pd.DataFrame) -> int:
    """
    Determines the FAU channel used to send light into the
    loopbacks and detectors for this run. If there is
    more than one channel used for this purpose in the run,
    then an error is raised.
    """
    data["fau_channel_input"] = data["test_meta"].apply(
        lambda d: [
            v
            for k, v in d["test_conditions"]["TestMethod"].items()
            if re.match("fau_channel_.*_input", k)
        ][0]
    )
    if len(data["fau_channel_input"].unique()) != 1:
        raise ValueError(
            "The same FAU channel should be used for all measurements in this run (that are not marked as bad)."
        )
    return int(data.iloc[0]["fau_channel_input"])


def _get_FOMs_dB(
    optimal_sop_loopback: list[float],
    optimal_sop_detector: list[float],
    first_row_of_mueller_matrix_loopback: list[float],
    first_row_of_mueller_matrix_detector: list[float],
):
    """
    Gets two values of polarization mismatch for a device: Treating the
    optimal (Mueller) SOP for the loopback as TE and the detector as the
    target, and treating the optimal SOP for the detector as TE and the
    loopback as the target. Depending on the PDL mismatch between the
    loopback and detector, these values can be significantly different.
    """
    results = {}
    results["counts_correction_dB"] = _transmission_difference_from_SOP_difference(
        sop_defining_TE=optimal_sop_loopback,
        optimal_sop_for_target=optimal_sop_detector,
        first_row_of_mueller_matrix_for_target=first_row_of_mueller_matrix_detector,
    )
    results["power_correction_dB"] = _transmission_difference_from_SOP_difference(
        sop_defining_TE=optimal_sop_detector,
        optimal_sop_for_target=optimal_sop_loopback,
        first_row_of_mueller_matrix_for_target=first_row_of_mueller_matrix_loopback,
    )
    return results


def _transmission_difference_from_SOP_difference(
    sop_defining_TE: list[float],
    optimal_sop_for_target: list[float],
    first_row_of_mueller_matrix_for_target: list[float],
) -> float:
    """
    Given an optimal SOP for an element (detector or loopback) that we
    take as defining the TE state, the optimal SOP for the target element
    (the other element), and the first row of the Mueller matrix for
    the target element, estimates the transmission difference between
    two SOPs on the target using the Mueller fit.
    """
    S_in_defining_TE = np.array([1.0, *sop_defining_TE])
    optimal_S_in_for_target = np.array([1.0, *optimal_sop_for_target])
    return _mW_to_dBm(
        optimal_S_in_for_target @ np.array(first_row_of_mueller_matrix_for_target)
    ) - _mW_to_dBm(S_in_defining_TE @ np.array(first_row_of_mueller_matrix_for_target))


def _unsigned_angle_between_cartestian_vectors_degrees(
    vector_1: Iterable[float], vector_2: Iterable[float]
) -> float:
    return (180 / np.pi) * abs(
        np.arccos(
            np.array(vector_1)
            @ np.array(vector_2)
            / (np.linalg.norm(np.array(vector_1) * np.linalg.norm(np.array(vector_2))))
        )
    )  # type: ignore


def _generate_figures(data: pd.DataFrame, results: dict, run_id: int):
    mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("Device")
    ax.set_ylabel("Correction (dB)")
    ax.set_title(f"Run {run_id}")
    ax.scatter(
        results["device_name"],
        results["counts_correction_dB"],
        label="Correction for counts",
    )
    ax.scatter(
        results["device_name"],
        results["power_correction_dB"],
        label="Correction for power",
    )
    ax.legend()
    plt.close()

    supp_figs = {}
    transmission_column_name = _get_transmission_column_name(data)
    for device_name in sorted(data["device_name"].unique()):
        supp_figs[device_name] = _generate_pol_sweep_pair_plot(
            data=data,
            device_name=device_name,
            transmission_column_name=transmission_column_name,
        )
    return mainfig, supp_figs


def _generate_pol_sweep_pair_plot(
    data: pd.DataFrame, device_name: str, transmission_column_name: str
):
    loopback_row = data[
        (data["device_name"] == device_name)
        & (data["measurement_type"] == PolarizationSweepName.loopback.value)
    ].iloc[0]
    detector_row = data[
        (data["device_name"] == device_name)
        & (data["measurement_type"] == PolarizationSweepName.detector.value)
    ].iloc[0]
    loopback_data = loopback_row["measurement_data"]
    detector_data = detector_row["measurement_data"]
    loopback_mueller_sop = loopback_row["mueller_sop"]
    detector_mueller_sop = detector_row["mueller_sop"]
    best_psi_loopback, best_chi_loopback = _calculate_poincare_angles(
        *loopback_mueller_sop
    )
    best_psi_detector, best_chi_detector = _calculate_poincare_angles(
        *detector_mueller_sop
    )
    device_plot, ax = plt.subplots(figsize=(12.8, 4.8), ncols=2)
    sc0 = ax[0].scatter(
        loopback_data["psi_measured"],
        loopback_data["chi_measured"],
        c=loopback_data[transmission_column_name],
        cmap="plasma",
    )
    ax[0].scatter(best_psi_loopback, best_chi_loopback, marker="x", color="blue")
    ax[0].scatter(best_psi_detector, best_chi_detector, marker="x", color="red")
    ax[0].set_title(f"{device_name} Loopback polarization sweep")
    plt.colorbar(sc0, label="Loopback transmission (dB)")
    sc1 = ax[1].scatter(
        detector_data["psi_measured"],
        detector_data["chi_measured"],
        c=detector_data["corrected_count_rate_cps"],
        cmap="plasma",
    )
    ax[1].scatter(
        best_psi_detector,
        best_chi_detector,
        marker="x",
        color="red",
        label="Detector optimum",
    )
    ax[1].scatter(
        best_psi_loopback,
        best_chi_loopback,
        marker="x",
        color="blue",
        label="Loopback optimum",
    )
    ax[1].set_title(f"{device_name} Detector polarization sweep")
    ax[1].legend()
    plt.colorbar(sc1, label="Corrected count rate (Hz)")
    for i in range(2):
        ax[i].set_xlabel("Psi (rad)")
        ax[i].set_ylabel("Chi (rad)")
    plt.close()
    return device_plot


def _calculate_poincare_angles(s1: float, s2: float, s3: float) -> tuple[float, float]:
    """
    Given SOP (State of Polarization) s1, s2, s3, converts to Poincare angles
    psi, chi in radians.
    """
    psi = 0.5 * (np.arctan2(s2, s1) % (2 * np.pi))
    chi = 0.5 * np.arctan(s3 / np.sqrt(s1**2 + s2**2))
    return psi, chi


def _get_transmission_column_name(data: pd.DataFrame) -> str:
    """
    Determines the transmission column name used in the loopback data.
    This could be needed since if we're using an uncalibrated power meter,
    the calibrated transmission column with have NaNs. Also, some older
    measurements for which we still want to do this analysis use the
    `transmission_dB` name instead.

    Note that since each run is specified by one test run file,
    it should be safe to assume that this column name is the same
    for all measurements in the run.
    """
    loopback_measurement = data[
        data["measurement_type"] == PolarizationSweepName.loopback.value
    ].iloc[0]["measurement_data"]
    if (
        "calibrated_output_power_minus_input_monitor_power_dB"
        in loopback_measurement.columns
        and not data[
            "calibrated_output_power_minus_input_monitor_power_dB"
        ].isnull.all()
    ):
        return "calibrated_output_power_minus_input_monitor_power_dB"
    elif "output_power_minus_input_monitor_power_dB" in loopback_measurement.columns:
        return "output_power_minus_input_monitor_power_dB"
    elif "transmission_dB" in loopback_measurement.columns:
        return "transmission_dB"
    else:
        raise ValueError(
            "Loopback transmission column name must be 'calibrated_output_power_minus_input_monitor_power_dB', "
            "'output_power_minus_input_monitor_power_dB', or 'transmission_dB'."
        )
