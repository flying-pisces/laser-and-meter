import platform

import pandas as pd
import numpy as np

import matplotlib
from matplotlib import pyplot as plt

from maskhub import models
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png

if platform.system().lower() == "darwin":
    matplotlib.use("macosx")
else:
    matplotlib.use("Agg")


def _get_raw_data(measurement_id):
    measurement = models.Measurement.query.get(measurement_id)
    df_raw = measurement_to_dataframe(measurement)
    df_raw["measurement_id"] = measurement_id
    return df_raw, measurement.test_meta


def _get_cell_metadata(device_id: str, mask_id: int):
    """
    device dimension metadata

    Args:
        device_id:
        mask_id:

    Returns:
        cell metadata
    """
    cell = models.Cell.query.join(models.Mask).filter(models.Mask.id == mask_id).filter(models.Cell.name == device_id).one()
    return cell.meta


def _calculate_rms_error(y: np.array, y_predicted: np.array, N: int):
    return np.sqrt((1 / N) * np.sum((y - y_predicted) ** 2))


def _process_angle_data(data: pd.DataFrame):
    analysis_dict = {}

    data_angle_final_subset = pd.DataFrame(
        data.groupby(["measured_angle_deg", "fiber_position_x_m", "fiber_position_y_m"])[
            "calibrated_output_power_minus_input_monitor_power_dB"
        ].mean()
    ).reset_index()
    x = data_angle_final_subset["measured_angle_deg"]
    y = data_angle_final_subset["calibrated_output_power_minus_input_monitor_power_dB"]
    z = np.polyfit(x, y, 2)
    p = np.poly1d(z)

    angle_opt = round(-p[1] / (2 * p[2]), 3).astype(float)

    opt_angle_index = (data_angle_final_subset["measured_angle_deg"] - angle_opt).abs().idxmin()
    FAU_x_opt_um = round(data_angle_final_subset["fiber_position_x_m"][opt_angle_index] * 1e6, 2)
    FAU_y_opt_um = round(data_angle_final_subset["fiber_position_y_m"][opt_angle_index] * 1e6, 2)

    analysis_dict["measured_angle"] = x
    analysis_dict["fit_angle"] = np.linspace(min(x), max(x), 100)

    analysis_dict["measured_transmission"] = y
    analysis_dict["fit_transmission"] = p(analysis_dict["fit_angle"])

    analysis_dict["angle_optimal"] = angle_opt
    analysis_dict["FAU_x_opt_um"] = FAU_x_opt_um
    analysis_dict["FAU_y_opt_um"] = FAU_y_opt_um

    analysis_dict["rms_error"] = _calculate_rms_error(y, p(x), len(y))

    return analysis_dict


def _plot_figure(data_dict: dict):
    angle_optimal = data_dict["angle_optimal"]
    measured_angle = data_dict["measured_angle"]
    measured_transmission = data_dict["measured_transmission"]
    fit_angle = data_dict["fit_angle"]
    fit_transmission = data_dict["fit_transmission"]

    fig = plt.figure(figsize=(6.4, 4.8))

    plt.plot(fit_angle, fit_transmission, "-")
    plt.scatter(measured_angle, measured_transmission)
    plt.axvline(x=angle_optimal, color="red", ls="--", label=f"Opt. Angle = {angle_optimal} deg")
    plt.title("FAU angle vs Transmission Fit")
    plt.legend(loc="best")
    plt.xlim([min(measured_angle) - 0.25, max(measured_angle) + 0.25])
    plt.ylabel("GC Transmission (dB)")
    plt.xlabel("FAU Yaw Angle (degrees)")
    plt.close()

    return fig


def analyze_angle_scan(measurement_id: int):
    """
    Performs a simple quadratic fit to the transmission as a function of FAU angle (yaw).

    Args:
        measurement_id: Measurement ID.

    Returns:
        The Analysis output given the measurement id. The important quantities are the
        optimal angle for the FAU, and the (x,y) coordinates for that optimal angle
        where the FAU is aligned to the DUT.

        The :code:`meta` and :code:`output` fields are specified as follows:

        :code:`meta`: ::

            {
                'rms_error': float # Root Mean Square Error of fit
            }

        :code:`output`: ::

            {
                'angle_optimal': float, # Optimal FAU angle
                'FAU_x_opt_um': float, # FAU x at Optimal FAU angle
                'FAU_y_opt_um': float, # FAU y at Optimal FAU angle
            }
    """

    df_angle, metadata = _get_raw_data(measurement_id)

    analysis_dict = _process_angle_data(df_angle)

    mainfig = _plot_figure(analysis_dict)

    output_dict = {
        "angle_optimal": analysis_dict["angle_optimal"],
        "FAU_x_opt_um": analysis_dict["FAU_x_opt_um"],
        "FAU_y_opt_um": analysis_dict["FAU_y_opt_um"],
    }

    meta_dict = {"rms_error": analysis_dict["rms_error"]}

    return AnalysisFunctionOutput(
        output=output_dict, summary_plot=matplotlib_fig_to_png(mainfig), measurement_id=measurement_id, meta=meta_dict
    )
