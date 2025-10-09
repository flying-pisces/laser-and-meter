import math
import re
from typing import Optional

from matplotlib import pyplot as plt
import pandas as pd

from maskhub import models
from maskhub.analysis_functions.measurement.utils import get_dataframe_from_measurement
from maskhub.analysis_functions.subassembly.utils import assert_measurements_of_correct_subassembly
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png,
)
from maskhub.analysis_functions.format import AnalysisFunctionOutput


def gmzi_electrical_and_thermal_initialization(
    subassembly_id: int,
    initialization_and_logging_measurement_id: int = None,
    poling_measurement_id: int = None,
    control_thermistor: Optional[int] = 1,
    initialization_time_minutes: float = 5.0,
    additional_logging_time_minutes: float = 30.0,
    setpoint_reached_temperature_diff_criterion_C: float = 0.1,
) -> AnalysisFunctionOutput:
    """
    Calculates useful metadata and makes plots for electrical and thermal initialization of
    a GMZI subassembly.

    Args:
        subassembly_id (int): Maskhub Subasssembly ID
        initialization_and_logging_measurement_id (int): Measurement ID for initialization and
            logging measurement
        poling_measurement_id (int): Measurement ID for pole-bias-burnin sequence
        control_thermistor (Optional[int]): Control thermistor
        initialization_time_minutes (float): Initialization time in minutes
        additional_logging_time_minutes (float): Additional logging time in minutes
        setpoint_reached_temperature_diff_criterion_C (float): Difference between temperature
            setpoint and measured temperature that qualifies as having reached the setpoint

    Returns:
        The Analysis output given the arguments.

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                'control_thermistor': Optional[int],                            # Control thermistor
                'temperature_setpoint_C': Optional[float],                      # Temperature setpoint (C)
                'setpoint_reached_temperature_diff_criterion_C': float,         # Criterion for reaching temperature setpoint
                'time_to_reach_temperature_setpoint_minutes': Optional[float],  # Time in minutes that it took to reach the
                                                                                    temperature setpoint
                'temperature_range_during_logging_C': dict,                     # Temperature range (C) for each thermistor
                                                                                    during additional logging
                'temperature_standard_deviation_during_logging_C': dict,        # Standard deviation of temperature (C) for each
                                                                                    thermistor during additional logging
                'max_current_draw_A': dict                                      # Max current draw (A) seen for each power supply
            }

        The output fields are all lists. It is essentially a concatenation of the data from initialization and poling, which
        is often useful for download and one-off analysis.

        :code:`output`: ::

            {
                'power_supply_{voltage_rail_value}_voltage_V': list[float],     # Measured power supply voltage (V). There is one
                                                                                    of these columns for each voltage rail.
                'power_supply_{voltage_rail_value}_current_A': list[float],     # Measured power supply current (A). There is one
                                                                                    of these columns for each voltage rail.
                'temperature_{thermistor}_C': list[float],                      # Measured temperature (C). There is one of these
                                                                                    columns for each thermistor.
                'timestamp': list[float],                                       # Timestamp (unixtime)
                'measurement_id': list[int],                                    # Measurement ID
                'time_since_start_minutes': list[float],                        # Time since start in minutes
                'phase_shifter': list[int],                                     # Phase shifter index
                'set_voltage_V': list[float],                                   # Set voltage (V) across phase shifter
                'probe_voltage_V': list[float],                                 # Measured voltage (V) across phase shifter
                'current_A': list[float]                                        # Measured phase shifter leakage current (A)
            }
    """
    assert_correct_measurement_types(initialization_and_logging_measurement_id, poling_measurement_id)
    assert_measurements_of_correct_subassembly(subassembly_id, [initialization_and_logging_measurement_id, poling_measurement_id])
    df_initialization_and_logging: pd.DataFrame
    df_initialization_and_logging, metadata_initialization_and_logging = get_dataframe_from_measurement(
        initialization_and_logging_measurement_id
    )  # type: ignore
    temperature_setpoint_C = metadata_initialization_and_logging["test_conditions"]["TestMethod"].get("temperature_setpoint_C")
    if temperature_setpoint_C is None:
        control_thermistor = None
    df_initialization_and_logging["measurement_id"] = initialization_and_logging_measurement_id
    thermistors = sorted(
        [
            int(re.findall(r"\d+", colname)[0])
            for colname in df_initialization_and_logging.columns
            if re.match(r"^temperature_\d+_C", colname)
        ]
    )
    power_supply_current_colnames = sorted(
        [colname for colname in df_initialization_and_logging.columns if re.match(r"^power_supply_\d+(\.\d+)?V_current_A", colname)],
        key=lambda x: -float(re.search(r"\d+(\.\d+)?", x).group(0)),  # type: ignore
    )
    df_poling: pd.DataFrame
    df_poling, _ = get_dataframe_from_measurement(poling_measurement_id)  # type: ignore
    df_poling["measurement_id"] = poling_measurement_id
    df_currents = pd.concat(
        [d[power_supply_current_colnames + ["timestamp"]].copy() for d in [df_initialization_and_logging, df_poling]], ignore_index=True
    )
    for df in [df_initialization_and_logging, df_poling, df_currents]:
        df["time_since_start_minutes"] = (df["timestamp"] - df["timestamp"].min()) / 60
    df_initialization = df_initialization_and_logging.query(f"time_since_start_minutes <= {initialization_time_minutes}").copy()
    df_additional_logging = df_initialization_and_logging.query(
        f"{initialization_time_minutes} < time_since_start_minutes <= {additional_logging_time_minutes}"
    ).copy()

    dataframes = {"initialization": df_initialization, "additional_logging": df_additional_logging, "currents": df_currents}
    metadata = _get_metadata(
        dataframes,
        thermistors,
        control_thermistor,
        temperature_setpoint_C,
        setpoint_reached_temperature_diff_criterion_C,
        power_supply_current_colnames,
    )
    mainfig = _generate_main_figure(
        df_initialization, thermistors, control_thermistor, temperature_setpoint_C, setpoint_reached_temperature_diff_criterion_C
    )
    supp_figs = _generate_supp_figs(dataframes, thermistors, power_supply_current_colnames)

    return AnalysisFunctionOutput(
        output=pd.concat([df_initialization_and_logging, df_poling], ignore_index=True).to_dict(orient="list"),
        subassembly_id=subassembly_id,
        meta=metadata,
        summary_plot=matplotlib_fig_to_png(mainfig),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supp_figs),
    )


def assert_correct_measurement_types(initialization_and_logging_measurement_id: int, poling_measurement_id: int):
    query = models.Measurement.query.with_entities(
        models.Measurement.id,  # type: ignore
        models.Measurement.type,
    ).filter(models.Measurement.id.in_([initialization_and_logging_measurement_id, poling_measurement_id]))  # type: ignore
    table = pd.DataFrame(query.all()).set_index("id")
    assert table.at[initialization_and_logging_measurement_id, "type"] == "GMZI Electrical and Thermal Initialization", (
        f"Measurement with id = {initialization_and_logging_measurement_id} is not of type GMZI Electrical and Thermal Initialization"
    )
    assert table.at[poling_measurement_id, "type"] == "GMZI Pole and Bias", (
        f"Measurement with id = {poling_measurement_id} is not of type GMZI Pole and Bias"
    )


def _get_metadata(
    dataframes: dict[str, pd.DataFrame],
    thermistors: list[int],
    control_thermistor: Optional[int],
    temperature_setpoint_C: Optional[float],
    setpoint_reached_temperature_diff_criterion_C: float,
    power_supply_current_colnames: list[str],
) -> dict:
    metadata = {}
    df_initialization = dataframes["initialization"]
    df_additional_logging = dataframes["additional_logging"]
    df_currents = dataframes["currents"]
    metadata["control_thermistor"] = control_thermistor
    metadata["temperature_setpoint_C"] = temperature_setpoint_C
    metadata["setpoint_reached_temperature_diff_criterion_C"] = setpoint_reached_temperature_diff_criterion_C
    metadata["time_to_reach_temperature_setpoint_minutes"] = (
        float(
            df_initialization[
                df_initialization[f"temperature_{control_thermistor}_C"]
                >= temperature_setpoint_C - setpoint_reached_temperature_diff_criterion_C
            ]["time_since_start_minutes"].min()
        )
        if temperature_setpoint_C is not None
        else None
    )
    metadata["temperature_range_during_logging_C"] = {}
    metadata["temperature_standard_deviation_during_logging_C"] = {}
    if len(df_additional_logging) > 0:
        for thermistor in thermistors:
            metadata["temperature_range_during_logging_C"][f"thermistor_{thermistor}"] = float(
                df_additional_logging[f"temperature_{thermistor}_C"].max() - df_additional_logging[f"temperature_{thermistor}_C"].min()
            )
            metadata["temperature_standard_deviation_during_logging_C"][f"thermistor_{thermistor}"] = float(
                df_additional_logging[f"temperature_{thermistor}_C"].std()
            )
    metadata["max_current_draw_A"] = {}
    for colname in power_supply_current_colnames:
        metadata["max_current_draw_A"][re.findall(r".*(?=_current_A)", colname)[0]] = float(df_currents[colname].max())
    return metadata


def _generate_main_figure(
    df_initialization: pd.DataFrame,
    thermistors: list[int],
    control_thermistor: Optional[int],
    temperature_setpoint_C: Optional[float],
    setpoint_reached_temperature_diff_criterion_C: float,
):
    mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
    if control_thermistor is not None and temperature_setpoint_C is not None:
        ax.axhline(temperature_setpoint_C, color="red", ls="-")
        for bound in [
            temperature_setpoint_C - setpoint_reached_temperature_diff_criterion_C,
            temperature_setpoint_C + setpoint_reached_temperature_diff_criterion_C,
        ]:
            ax.axhline(bound, color="green", ls="--")
    thermistor_to_plot = thermistors[0] if control_thermistor is None else control_thermistor
    ax.plot(df_initialization["time_since_start_minutes"], df_initialization[f"temperature_{thermistor_to_plot}_C"], "bo", markersize=2)
    ax.set_xlabel("Time elapsed since start (minutes)")
    ax.set_ylabel(f"Thermistor {thermistor_to_plot} temperature (°C)")
    ax.set_title("Thermal initialization")
    plt.close()
    return mainfig


def _generate_supp_figs(dataframes: dict[str, pd.DataFrame], thermistors: list[int], power_supply_current_colnames: list[str]) -> dict:
    supp_figs = {}
    df_initialization = dataframes["initialization"]
    df_additional_logging = dataframes["additional_logging"]
    df_currents = dataframes["currents"]

    ncols = 3
    nrows = math.ceil(len(power_supply_current_colnames) / ncols)
    fig, axs = plt.subplots(nrows, ncols, figsize=(6.4 * ncols, 4.8 * nrows))
    for i, colname in enumerate(power_supply_current_colnames):
        ax = axs[i // ncols, i % ncols] if nrows > 1 else axs[i]
        ax.plot(df_currents["time_since_start_minutes"], df_currents[colname], "o", markersize=2)
        ax.set_xlabel("Time elapsed since start (minutes)")
        voltage_V = float(re.findall(r"(?<=power_supply_)[\d\.]*", colname)[0])
        ax.set_ylabel(f"{voltage_V} V power supply current (A)")
    fig.suptitle("Power supplies' current draws")
    plt.tight_layout()
    plt.close()
    supp_figs["currents_initialization_and_logging"] = fig

    ncols = 2
    nrows = math.ceil(len(thermistors) / ncols)
    fig, ax = plt.subplots(figsize=(6.4, 4.8))
    for i, thermistor in enumerate(thermistors):
        ax.plot(
            df_initialization["time_since_start_minutes"],
            df_initialization[f"temperature_{thermistor}_C"],
            "o",
            markersize=2,
            label=thermistor,
        )
        ax.set_xlabel("Time elapsed since start (minutes)")
        ax.set_ylabel("Temperature reading (°C)")
    plt.legend(title="Thermistor")
    plt.title("Temperatures during initialization")
    plt.close()
    supp_figs["temperatures_initial_combined"] = fig

    if len(df_additional_logging) > 0:
        fig, ax = plt.subplots(figsize=(6.4, 4.8))
        for i, thermistor in enumerate(thermistors):
            ax.plot(
                df_additional_logging["time_since_start_minutes"],
                df_additional_logging[f"temperature_{thermistor}_C"],
                "o",
                markersize=2,
                label=thermistor,
            )
            ax.set_xlabel("Time elapsed since start (minutes)")
            ax.set_ylabel("Temperature reading (°C)")
        plt.legend(title="Thermistor")
        plt.title("Temperatures during additional logging")
        plt.close()
        supp_figs["temperatures_additional_logging_combined"] = fig

    ncols = 2
    nrows = math.ceil(len(thermistors) / ncols)
    fig, axs = plt.subplots(nrows, ncols, figsize=(6.4 * ncols, 4.8 * nrows))
    for i, thermistor in enumerate(thermistors):
        ax = axs[i // ncols, i % ncols] if nrows > 1 else axs[i]
        ax.plot(df_initialization["time_since_start_minutes"], df_initialization[f"temperature_{thermistor}_C"], "o", markersize=2)
        ax.set_xlabel("Time elapsed since start (minutes)")
        ax.set_ylabel(f"Thermistor {thermistor} temperature (°C)")
    fig.suptitle("Temperatures during initialization")
    plt.tight_layout()
    plt.close()
    supp_figs["temperatures_initial_split"] = fig

    if len(df_additional_logging) > 0:
        nrows = math.ceil(len(thermistors) / 2)
        fig, axs = plt.subplots(nrows, ncols, figsize=(6.4 * ncols, 4.8 * nrows))
        for i, thermistor in enumerate(thermistors):
            ax = axs[i // ncols, i % ncols] if nrows > 1 else axs[i]
            ax.plot(
                df_additional_logging["time_since_start_minutes"], df_additional_logging[f"temperature_{thermistor}_C"], "o", markersize=2
            )
            ax.set_xlabel("Time elapsed since start (minutes)")
            ax.set_ylabel(f"Thermistor {thermistor} temperature (°C)")
        fig.suptitle("Temperatures during additional logging")
        plt.tight_layout()
        plt.close()
        supp_figs["temperatures_additional_logging_split"] = fig

    return supp_figs
