from dataclasses import dataclass
import math
from typing import Optional, TypedDict

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import (
    measurement_to_dataframe,
)
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png,
)


ANALYSIS_FIELDS = [
    "V_max_V",
    "V_min_V",
    "V_open_V",
    "DC_V_pi_V",
    "V_close_V",
    "modulation",
    "chirp_per_V2",
    "phase_offset_rad",
    "voltage_offset_V",
    "V_bias_standard_V",
    "phase_shift_rad_per_V",
    "transmission_offset_W",
    "transmission_amplitude_W",
]


class PhaseShifterFitCoefficients(TypedDict):
    transmission_amplitude_W: float
    voltage_offset_V: float
    transmission_offset_W: float
    phase_shift_rad_per_V: float
    chirp_per_V2: float


@dataclass
class KeyParameters:
    subassembly_name: str
    num_iterations: int
    V_min_V: float
    V_max_V: float
    V_bias_standard_V: float


def gmzi_dc_bruteforce_calibration(measurement_id: int) -> AnalysisFunctionOutput:
    """
    Calculates useful metadata and makes plots for DC bruteforce calibration of
    a GMZI subassembly.

    Args:
        measurement_id (int): Maskhub Measurement ID

    Returns:
        The Analysis output given the Measurement ID.

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                'V_min_V': float,                                    # Min voltage (V) in Optical IVs
                'V_max_V': float,                                    # Max voltage (V) in Optical IVs
                'V_bias_standard_V': float,                          # Standard bias voltage (V) at which DC Vpi is calculated
                'min_DC_Vpi_V': float,                               # Min DC Vpi (V) over all phase shifters in final iteration
                'max_DC_Vpi_V': float,                               # Max DC Vpi (V) over all phase shifters in final iteration
                'min_modulation_depth': float,                       # Min modulation depth over all phase shifters in final iteration
                'max_leakage_current_A': Optional[float],            # Max leakage current (A) over all phase shifters in final iteration,
                                                                        if currents were measured in this run
                'max_probe_minus_set_voltage_V': Optional[float],    # Max difference between measured voltage and set voltage (V) over
                                                                        all phase shifters in final iteration, if voltages were measured
                                                                        in this run
            }

        The output fields are all lists. It is essentially a concatenation of all the Phase Shifter Optical IV measurement data,
        with some useful metadata fields included.

        :code:`output`: ::

            {
                'iteration': list[int],                             # Iteration number in bruteforce calibration
                'phase_shifter': list[int],                         # Phase shifter index
                'set_voltage_V': list[float],                       # Bias set voltage (V)
                'probe_voltage_V': list[float],                     # Measured bias voltage (V)
                'current_A': list[float],                           # Leakage current (A)
                'output_power_W': list[float],                      # Optical output power (W)
                'parent_measurement_id': list[int],                 # Measurement ID of GMZI DC Bruteforce Calibration measurement
                'measurement_id': list[int],                        # Measurement ID of Phase Shifter Optical IV measurement
                'V_max_V': list[float],                             # Max voltage (V) in Optical IVs
                'V_min_V': list[float],                             # Min voltage (V) in Optical IVs
                'V_open_V': list[float],                            # V_open (V) from fit
                'DC_V_pi_V': list[float],                           # DC Vpi (V) from fit
                'V_close_V': list[float],                           # V_close (V) from fit
                'modulation': list[float],                          # Modulation depth from fit
                'chirp_per_V2': list[float],                        # Chirp (1 / V^2) from fit
                'phase_offset_rad': list[float],                    # Phase offset (rad) from fit
                'voltage_offset_V': list[float],                    # Voltage offset (V) from fit
                'V_bias_standard_V': list[float],                   # Standard bias voltage (V) at which DC Vpi is calculated
                'phase_shift_rad_per_V': list[float],               # Phase shift (rad / V) from fit
                'transmission_offset_W': list[float],               # Transmission offset (W) from fit
                'transmission_amplitude_W': list[float],            # Transmission amplitude (W) from fit
                'predicted_output_power_W': list[float],            # Predicted optical output power (W) from fit
                'output_power_prediction_error_W': list[float],     # Prediction error for optical output power (W)
                'fractional_RMSE': list[float],                     # Fractional root-mean-square error for predicted output power
            }
    """
    measurement_type = (
        models.Measurement.query.with_entities(models.Measurement.type).filter(models.Measurement.id == measurement_id).first()[0]  # type: ignore
    )
    assert measurement_type == "GMZI DC Bruteforce Calibration", "Measurement type must be `GMZI DC Bruteforce Calibration`"

    measurements = _get_measurements(measurement_id)
    phase_shifter_fits = measurements[["iteration", "phase_shifter", "coeffs"]].copy().set_index(["iteration", "phase_shifter"])
    data = _get_data(measurements, phase_shifter_fits)

    subassembly_name: str = measurements["subassembly_name"].iloc[0]
    measurements.drop(columns=["test_meta", "subassembly_name", "coeffs"], inplace=True)
    measurements.sort_values(by="measurement_id", inplace=True)
    V_min_V = measurements["V_min_V"].iloc[0]
    V_max_V = measurements["V_max_V"].iloc[0]
    V_bias_standard_V = measurements["V_bias_standard_V"].iloc[0]
    num_iterations = int(measurements["iteration"].max()) + 1
    key_parameters = KeyParameters(subassembly_name, num_iterations, V_min_V, V_max_V, V_bias_standard_V)
    metadata = _get_metadata(measurements, data, key_parameters)
    mainfig = _generate_main_figure(data, key_parameters)
    supp_figs = _generate_supp_figs(data, phase_shifter_fits, key_parameters)

    return AnalysisFunctionOutput(
        output=data.to_dict(orient="list"),
        summary_plot=matplotlib_fig_to_png(mainfig),
        meta=metadata,
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supp_figs),
        measurement_id=measurement_id,
    )


def _get_measurements(measurement_id: int) -> pd.DataFrame:
    query = (
        models.Measurement.query.with_entities(
            models.Measurement.id.label("measurement_id"),  # type: ignore
            models.Measurement.test_meta.label("test_meta"),
            models.Measurement.subassembly_id,
        )
        .filter(models.Measurement.type == "Phase Shifter Optical IV")
        .filter(models.Measurement.test_meta["parent_measurement_id"].as_integer() == measurement_id)
    )
    measurements = pd.DataFrame(query.all())
    subassembly_ids = measurements["subassembly_id"].unique()
    assert len(subassembly_ids) == 1, f"The child measurements of measurement {measurement_id} should be on exactly one subassembly"
    query = (
        models.Subassembly.query.with_entities(models.Subassembly.name).filter(models.Subassembly.id == int(subassembly_ids[0]))  # type: ignore
    )
    subassembly_name = query.first()[0]  # type: ignore
    measurements["subassembly_name"] = subassembly_name
    measurement_objs = models.Measurement.query.filter(models.Measurement.id.in_([int(m) for m in measurements["measurement_id"]]))  # type: ignore
    m_id_to_Measurement: dict[int, models.Measurement] = {m.id: m for m in measurement_objs}
    measurements["data"] = measurements["measurement_id"].apply(
        lambda x: measurement_to_dataframe(m_id_to_Measurement[x])  # type: ignore
    )
    measurements["parent_measurement_id"] = measurements["test_meta"].apply(lambda row: row["parent_measurement_id"])
    measurements["phase_shifter"] = measurements["test_meta"].apply(lambda row: row["test_station_metadata"]["phase_shifter"])
    measurements["iteration"] = measurements["test_meta"].apply(lambda row: row["test_station_metadata"]["iteration"])
    for field in ANALYSIS_FIELDS:
        measurements[field] = measurements["test_meta"].apply(lambda row: row["test_station_metadata"]["analysis_result"][field])
    measurements["modulation"] = abs(measurements["modulation"])
    measurements["coeffs"] = measurements.apply(
        lambda row: PhaseShifterFitCoefficients(
            transmission_amplitude_W=row["transmission_amplitude_W"],
            voltage_offset_V=row["voltage_offset_V"],
            transmission_offset_W=row["transmission_offset_W"],
            phase_shift_rad_per_V=row["phase_shift_rad_per_V"],
            chirp_per_V2=row["chirp_per_V2"],
        ),
        axis=1,
    )
    return measurements


def _get_data(measurements: pd.DataFrame, phase_shifter_fits: pd.DataFrame) -> pd.DataFrame:
    df_list = []
    for _, row in measurements.iterrows():
        df = row["data"]
        df["parent_measurement_id"] = row["parent_measurement_id"]
        df["measurement_id"] = row["measurement_id"]
        df["phase_shifter"] = row["phase_shifter"]
        df["iteration"] = row["iteration"]
        for field in ANALYSIS_FIELDS:
            df[field] = row[field]
        df_list.append(df)

    data = pd.concat(df_list, ignore_index=True)
    data["predicted_output_power_W"] = data.apply(
        lambda row: chirped_cosine_from_fit_coefficients(
            row["set_voltage_V"],
            phase_shifter_fits.loc[(row["iteration"], row["phase_shifter"]), "coeffs"],  # type: ignore
        ),
        axis=1,
    )
    data["output_power_prediction_error_W"] = data["output_power_W"] - data["predicted_output_power_W"]
    data.sort_values(by=["measurement_id", "iteration", "set_voltage_V"], inplace=True, ignore_index=True)
    return data


def _get_metadata(measurements: pd.DataFrame, data: pd.DataFrame, kp: KeyParameters) -> dict:
    metadata = {}
    metadata["V_min_V"] = kp.V_min_V
    metadata["V_max_V"] = kp.V_max_V
    metadata["V_bias_standard_V"] = kp.V_bias_standard_V
    final_iteration = measurements.query(f"iteration == {kp.num_iterations - 1}")
    metadata["min_DC_Vpi_V"] = final_iteration["DC_V_pi_V"].min()
    metadata["max_DC_Vpi_V"] = final_iteration["DC_V_pi_V"].max()
    metadata["min_modulation_depth"] = final_iteration["modulation"].min()
    if "current_A" in data.columns:
        final_iteration_data = data.query(f"iteration == {kp.num_iterations - 1}")
        metadata["max_leakage_current_A"] = final_iteration_data["current_A"].max()
        metadata["max_probe_minus_set_voltage_V"] = max(
            abs(final_iteration_data["probe_voltage_V"] - final_iteration_data["set_voltage_V"])
        )
    else:
        metadata["max_leakage_current_A"] = None
        metadata["max_probe_minus_set_voltage_V"] = None
    for k in metadata:
        if isinstance(metadata[k], np.float64):  # type: ignore
            metadata[k] = float(metadata[k])

    return metadata


def _generate_main_figure(data: pd.DataFrame, kp: KeyParameters):
    mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
    df_selected = data.query(f"iteration == {kp.num_iterations - 1}")
    ax.plot(df_selected["phase_shifter"], df_selected["DC_V_pi_V"], "bo", label="Data")
    ax.set_xlabel("Phase Shifter")
    ax.set_ylabel("DC Vpi (V)")
    ax.set_title(f"{kp.subassembly_name} DC Vpi")
    plt.close()
    return mainfig


def _generate_supp_figs(data: pd.DataFrame, phase_shifter_fits: pd.DataFrame, kp: KeyParameters) -> dict:
    supp_figs = {}

    phase_shifters = data["phase_shifter"].unique().tolist()
    if isinstance(phase_shifters[0], int):
        phase_shifters = sorted(phase_shifters)
    nrows, ncols = math.ceil(len(phase_shifters) / 4), 4
    fig_height = 4.8 * math.ceil(nrows / 2)
    plot_voltages = np.linspace(kp.V_min_V, kp.V_max_V, 1000)

    for iteration in range(kp.num_iterations):
        fig, axs = plt.subplots(nrows, ncols, figsize=(12.8, fig_height))
        axs = np.atleast_2d(axs)
        legend_shown = False
        for i, ps in enumerate(phase_shifters):
            ax = axs[i // 4, i % 4]
            query = (f"phase_shifter == '{ps}' " if isinstance(ps, str) else f"phase_shifter == {ps} ") + f"and iteration == {iteration}"
            ps_data = data.query(query)
            if len(ps_data) > 0:
                # Don't throw an error if there's no data for this phase shifter; just show an empty plot
                ax.plot(
                    plot_voltages,
                    [
                        chirped_cosine_from_fit_coefficients(v, phase_shifter_fits.loc[(iteration, ps), "coeffs"])  # type: ignore
                        for v in plot_voltages
                    ],
                    "r--",
                    label="Fit",
                )
                ax.plot(ps_data["set_voltage_V"], ps_data["output_power_W"], "bo", markersize=3, label="Data")
                if not legend_shown:
                    ax.legend()
                    legend_shown = True
            ax.set_title(f"Phase shifter {ps}")
            ax.set_xlabel("Set voltage (V)")
            ax.set_ylabel("Optical power out (W)")
        fig.suptitle(f"Iteration {iteration} / {kp.num_iterations - 1}", fontsize="xx-large")
        plt.close()
        supp_figs[f"optical_iv_iteration_{iteration}"] = fig

    supp_figs["DC_Vpi"] = plot_vs_phase_shifter("DC_V_pi_V", "DC Vpi (V)", data, kp.num_iterations, f"{kp.subassembly_name} DC Vpi")
    supp_figs["V_open"] = plot_vs_phase_shifter("V_open_V", "V_open (V)", data, kp.num_iterations, f"{kp.subassembly_name} V_open")
    supp_figs["modulation_depth"] = plot_vs_phase_shifter(
        "modulation", "Modulation depth", data, kp.num_iterations, f"{kp.subassembly_name} modulation depth"
    )
    supp_figs["phase_shift"] = plot_vs_phase_shifter(
        "phase_shift_rad_per_V", "Phase shift (rad / V)", data, kp.num_iterations, f"{kp.subassembly_name} phase shift"
    )
    supp_figs["chirp"] = plot_vs_phase_shifter("chirp_per_V2", r"Chirp (V$^{-2}$)", data, kp.num_iterations, f"{kp.subassembly_name} chirp")

    df_RMSE = data.groupby(["iteration", "phase_shifter"]).apply(
        lambda g: np.sqrt(np.mean(g["output_power_prediction_error_W"] ** 2)) / np.mean(g["output_power_W"])
    )
    data.set_index(["iteration", "phase_shifter"], inplace=True)
    data["fractional_RMSE"] = df_RMSE
    data.reset_index(inplace=True)
    df_RMSE = df_RMSE.reset_index(name="fractional_RMSE")
    supp_figs["fit_errors"] = plot_vs_phase_shifter(
        "fractional_RMSE", "Fractional RMSE of fit", df_RMSE, kp.num_iterations, f"{kp.subassembly_name} fit fractional RMSE"
    )

    if "current_A" in ps_data.columns:
        fig, axs = plt.subplots(nrows, ncols, figsize=(12.8, fig_height))
        axs = np.atleast_2d(axs)
        legend_shown = False
        for i, ps in enumerate(phase_shifters):
            for iteration in range(kp.num_iterations):
                ax = axs[i // 4, i % 4]
                query = (
                    f"phase_shifter == '{ps}' " if isinstance(ps, str) else f"phase_shifter == {ps} "
                ) + f"and iteration == {iteration}"
                ps_data = data.query(query)
                if len(ps_data) > 0:
                    ax.plot(ps_data["set_voltage_V"], ps_data["current_A"], "o", markersize=3, label=iteration)
                ax.set_title(f"Phase shifter {ps}")
                ax.set_xlabel("Set voltage (V)")
                ax.set_ylabel("Leakage current (A)")
            if not legend_shown and len(ps_data) > 0:
                ax.legend(title="Iteration")
                legend_shown = True
        plt.close()
        supp_figs["leakage_currents"] = fig

        fig, axs = plt.subplots(nrows, ncols, figsize=(12.8, fig_height))
        axs = np.atleast_2d(axs)
        legend_shown = False
        for i, ps in enumerate(phase_shifters):
            for iteration in range(kp.num_iterations):
                ax = axs[i // 4, i % 4]
                query = (
                    f"phase_shifter == '{ps}' " if isinstance(ps, str) else f"phase_shifter == {ps} "
                ) + f"and iteration == {iteration}"
                ps_data = data.query(query)
                if len(ps_data) > 0:
                    ax.plot(ps_data["set_voltage_V"], ps_data["probe_voltage_V"], "o", markersize=3, label=iteration)
                ax.set_title(f"Phase shifter {ps}")
                ax.set_xlabel("Set voltage (V)")
                ax.set_ylabel("Probe voltage (V)")
            if not legend_shown and len(ps_data) > 0:
                ax.legend(title="Iteration")
                legend_shown = True
        plt.close()
        supp_figs["probe_voltages"] = fig

    return supp_figs


def plot_vs_phase_shifter(quantity: str, ylabel: str, data: pd.DataFrame, num_iterations: int, title: Optional[str] = None):
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    for iteration in range(num_iterations):
        df_selected = data.query(f"iteration == {iteration}")
        ax.plot(df_selected["phase_shifter"], df_selected[quantity], "o", markersize=3, label=iteration)
    ax.set_xlabel("Phase Shifter")
    ax.set_ylabel(ylabel)
    ax.legend(title="Iteration")
    if title:
        ax.set_title(title)
    plt.close()
    return fig


def _chirped_cosine(v, A, v0, P0, Delta, c):
    return P0 + (A - P0) * np.cos(Delta * (v - v0) + c * v**2)


def chirped_cosine_from_fit_coefficients(voltage_V: float, coeffs: PhaseShifterFitCoefficients):
    return float(
        _chirped_cosine(
            voltage_V,
            coeffs["transmission_amplitude_W"],
            coeffs["voltage_offset_V"],
            coeffs["transmission_offset_W"],
            coeffs["phase_shift_rad_per_V"],
            coeffs["chirp_per_V2"],
        )
    )
