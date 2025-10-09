import numpy as np
import matplotlib.pyplot as plt
from collections import defaultdict
import pandas as pd
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import (
    measurement_to_dataframe,
)
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png, matplotlib_fig_dict_to_png_dict


def get_loss_dB_from_single_OOPOP_measurement(meas: dict, filter: str, ref_dict: dict) -> float:
    """
    Given a measurement and a filter (i.e. query) for the data, get the (calibrated) transmission fraction
    for each row.
    """
    df = meas["data"]
    # Filter to just `sweep_type == 2` (optimal SOP) and `device_output_port != 'sum'`.
    df_selected = df.query(filter)[["device_output_port", "output_power_dBm"]].copy()
    # For each row, find the loss result if there were no test stand loss.
    df_selected["uncorrected_loss_dB"] = meas["laser_power_dBm"] - df_selected["output_power_dBm"]
    # Use the `OpticalMap` to find the MPO input and output ports that correspond to the subassembly input
    # and output ports for the measurement.
    device_port_to_MPO_port = {v: k for k, v in meas["optical_map"].items()}
    df_selected["MPO_input_port"] = device_port_to_MPO_port[meas["device_input_port"]]
    df_selected["MPO_output_port"] = df_selected["device_output_port"].apply(lambda x: device_port_to_MPO_port[x])
    # Use the test stand reference loss calibration to find the test stand loss for each row; that is, for each
    # subassembly input --> output path.
    df_selected["input_port_test_stand_loss_dB"] = df_selected["MPO_input_port"].apply(lambda x: ref_dict[x]["in"])
    df_selected["output_port_test_stand_loss_dB"] = df_selected["MPO_output_port"].apply(lambda x: ref_dict[x]["out"])
    # Find the total test stand loss for the path.
    df_selected["test_stand_loss_dB"] = df_selected["input_port_test_stand_loss_dB"] + df_selected["output_port_test_stand_loss_dB"]
    # For each row, find the insertion loss for that path.
    df_selected["loss_dB"] = df_selected["uncorrected_loss_dB"] - df_selected["test_stand_loss_dB"]
    # Convert this to transmission, and take the mean over all rows that have the same device output port.
    df_selected["transmission_fraction"] = 10 ** (-df_selected["loss_dB"] / 10)
    df_agg = df_selected.groupby("device_output_port").agg({"transmission_fraction": "mean"}).reset_index()
    total_transmission_fraction_best_SOP = df_agg["transmission_fraction"].sum()
    loss_dB = -10 * np.log10(total_transmission_fraction_best_SOP)
    return float(loss_dB)


def _generate_main_figure_run(results: pd.DataFrame):
    if results["device_name"].notnull().all():
        results_sorted = results.sort_values(by="device_name").reset_index(drop=True)
        mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
        ax.set_xlabel("device name")
        ax.set_ylabel("insertion loss (dB)")
        ax.set_title("Calibrated insertion loss")
        ax.scatter(results_sorted["device_name"], results_sorted["loss_dB"])
        ax.set_xticklabels(results_sorted["device_name"], rotation=45, ha="right")
        ax.grid(which="minor", axis="y", linestyle="--")
        ax.grid(which="major", axis="both", linestyle="-")
        plt.show()
    else:
        results_sorted = results.sort_values(by="input_port").reset_index(drop=True)
        mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
        ax.set_xlabel("Input port")
        ax.set_ylabel("Insertion loss (dB)")
        ax.set_title("Calibrated insertion loss")
        ax.scatter(results_sorted["input_port"], results_sorted["loss_dB"])
        ax.set_xticklabels(results_sorted["input_port"], rotation=45, ha="right")
        ax.grid(which="minor", axis="y", linestyle="--")
        ax.grid(which="major", axis="both", linestyle="-")
        plt.show()
    return mainfig


def _generate_supp_figure_run_loss_per_port_group(results: pd.DataFrame) -> dict:
    supp_figs = {}
    for port_group in results["port_group"].unique():
        df_selected = results[results["port_group"] == port_group]
        supp_fig, ax = plt.subplots(figsize=(6.4, 4.8))
        ax.set_xlabel("Input port")
        ax.set_ylabel("Insertion loss (dB)")
        ax.set_title(f"Insertion losses for port group {port_group}")
        ax.scatter(df_selected["input_port"], df_selected["loss_dB"])
        ax.set_xticklabels(df_selected["input_port"], rotation=45, ha="right")
        ax.grid(which="minor", axis="y", linestyle="--")
        ax.grid(which="major", axis="both", linestyle="-")
        supp_figs[port_group] = supp_fig
    return supp_figs


def _generate_supp_figure_run_total_power_by_input_port(df_sum_for_each_input: pd.DataFrame) -> dict:
    supp_fig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("Input port")
    ax.set_ylabel("Total optical output power (dBm)")
    ax.set_title("Total optical output power by input port")
    ax.scatter(df_sum_for_each_input["input_port"], df_sum_for_each_input["mean_output_power_dBm"])
    ax.set_xticklabels(df_sum_for_each_input["input_port"], rotation=45, ha="right")
    ax.grid(which="minor", axis="y", linestyle="--")
    ax.grid(which="major", axis="both", linestyle="-")
    return {"total_power_by_output_port": supp_fig}


def _generate_supp_figure_run_mean_power_by_output_port(df_mean_for_each_output: pd.DataFrame) -> dict:
    supp_fig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("Output port")
    ax.set_ylabel("Mean optical power (dBm) over all inputs")
    ax.set_title("Mean optical power by output port")
    ax.scatter(df_mean_for_each_output["device_output_port"], df_mean_for_each_output["mean_output_power_dBm"])
    ax.set_xticklabels(df_mean_for_each_output["device_output_port"], rotation=45, ha="right")
    ax.grid(which="minor", axis="y", linestyle="--")
    ax.grid(which="major", axis="both", linestyle="-")
    return {"mean_power_by_output_port": supp_fig}


def _generate_supp_figure_run_pdl(results: pd.DataFrame) -> dict:
    supp_fig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("Input port")
    ax.set_ylabel("PDL (dB)")
    ax.set_title("Polarization-dependent loss by input port")
    ax.scatter(results["input_port"], results["PDL_dB"])
    ax.set_xticklabels(results["input_port"], rotation=45, ha="right")
    ax.grid(which="minor", axis="y", linestyle="--")
    ax.grid(which="major", axis="both", linestyle="-")
    return {"PDL": supp_fig}


def _generate_supp_figures_mean_max_by_port_group(df_agg_port_group: pd.DataFrame) -> dict:
    supp_figs = {}
    for s in ["mean", "max"]:
        label = s[0].upper() + s[1:]
        supp_fig, ax = plt.subplots(figsize=(6.4, 4.8))
        ax.set_xlabel("Port group")
        ax.set_ylabel(f"{label} insertion loss (dB)")
        ax.set_title(f"{label} insertion loss by port group")
        ax.scatter(df_agg_port_group["port_group"], df_agg_port_group[f"{s}_loss_dB"])
        ax.set_xticklabels(df_agg_port_group["port_group"], rotation=45, ha="right")
        ax.grid(which="minor", axis="y", linestyle="--")
        ax.grid(which="major", axis="both", linestyle="-")
        supp_figs[f"{s}_insertion_loss_by_port_group"] = supp_fig
    return supp_figs


def _generate_transmission_matrix_supp_fig(transmission_matrix: pd.DataFrame) -> dict:
    data = transmission_matrix.values
    x_labels = transmission_matrix.columns.tolist()
    y_labels = transmission_matrix.index.tolist()

    supp_fig, ax = plt.subplots(figsize=(len(x_labels), len(y_labels)))
    cax = ax.imshow(data, aspect="auto", cmap="viridis")
    cbar = supp_fig.colorbar(cax)
    cbar.set_label("Output power (dBm)", fontsize=16)
    ax.set_xticks(np.arange(len(x_labels)))
    ax.set_yticks(np.arange(len(y_labels)))
    ax.set_xticklabels(x_labels)
    ax.set_yticklabels(y_labels)
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right", rotation_mode="anchor")

    # Annotate each cell with the numeric value
    for i in range(len(y_labels)):
        for j in range(len(x_labels)):
            value = data[i, j]
            if not np.isnan(value):  # Only annotate non-NaN cells
                ax.text(j, i, f"{value:.1f}", ha="center", va="center", color="r")

    ax.set_title("Transmission matrix", fontsize=20)
    ax.set_xlabel("Output port", fontsize=16)
    ax.set_ylabel("(Input port, Measurement ID)", fontsize=16)
    return {"transmission_matrix": supp_fig}


################################################################################


def get_insertion_loss_from_oopop_run(run_id: int) -> AnalysisFunctionOutput:
    """
    Given a run with Optimize Output Power over Polarization measurements done at a calibrated test
    stand, calculates the insertion loss for each measured input port.

    Args:
        run_id (int): Maskhub Measurement run ID

    Returns:
        The Analysis output given the Measurement ID.

        The required :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                run_id (int): Maskhub Measurement run ID
            }

        :code:`output`: ::

            {
                "measurement_id": int,
                "data": dataframe,
                "device_input_port": str,
                "port_group": str,
                "optical_map": dict,
                "laser_power_dBm": float,
                "wavelength_m": float,
            }
    """

    run = models.db.session.get(models.Run, run_id)
    run_metadata = {}
    run_metadata["run_id"] = run_id
    run_metadata["PDL"] = {}
    if run is None:
        raise ValueError(f"Run #{run_id} does not exist. Cannot continue.")

    m_ids = []
    for measurement in run.measurements:
        if measurement.test_meta["test_run"]["test_method_class_name"] != "OptimizeOutputPowerOverPolarization":
            continue
        if measurement.test_meta["test_conditions"]["TestMethod"].get("use_for_insertion_loss") is False:
            continue
        m_ids.append(measurement.id)
    run_metadata["measurement_ids"] = m_ids

    # calibration for test stand
    calibration = run.calibration
    try:
        d = {k: v for k, v in calibration["optical_loss_dB"].items() if k != "calibration_meta"}
    except KeyError as e:
        raise KeyError(
            f"{e} is not in the calibration data.This test stand may not be have the necessary reference measurement for the analysis."
        )
    ref_dict = {}
    for connector_name in d.keys():
        for i in range(len(d[connector_name]["in"])):
            ref_dict[f"{connector_name}.{i + 1}"] = {"in": d[connector_name]["in"][i], "out": d[connector_name]["out"][i]}
    test_stand_reference_laser_power_dBm = calibration["optical_loss_dB"]["calibration_meta"]["laser_power_dBm"]
    test_stand_reference_wavelength_m = calibration["optical_loss_dB"]["calibration_meta"]["wavelength_m"]

    # Optimize Output Power over Polarization (OOPOP) measurements
    oopop_measurements = []
    for measurement in run.measurements:
        if measurement.test_meta["test_run"]["test_method_class_name"] != "OptimizeOutputPowerOverPolarization":
            continue
        df = measurement_to_dataframe(measurement=measurement)
        oopop_measurements.append(
            {
                "measurement_id": measurement.id,
                "data": df,
                "device_input_port": measurement.test_meta["test_conditions"]["TestMethod"]["device_input_port"],
                "device_output_ports": measurement.test_meta["test_conditions"]["TestMethod"]["device_output_ports"],
                "optical_map": measurement.test_meta["test_conditions"]["OpticalMap"],
                "laser_power_dBm": measurement.test_meta["test_conditions"]["TestMethod"]["laser_power_dBm"],
                "wavelength_m": measurement.test_meta["test_conditions"]["TestMethod"]["wavelength_m"],
                "device_name": measurement.test_meta["test_conditions"]["TestMethod"]["device_name"],
                "port_group_name": measurement.test_meta["test_conditions"]["TestMethod"]["port_group_name"],
            }
        )
    oopop_measurements = sorted(oopop_measurements, key=lambda measurement: measurement["measurement_id"])

    # Get the insertion loss results
    results_dict = defaultdict(list)
    all_data_list = []
    for meas in oopop_measurements:
        if test_stand_reference_laser_power_dBm != meas["laser_power_dBm"]:
            print(
                f"WARNING: for measurement {meas['measurement_id']}, the measurement laser_power_dBm is not "
                "the same as the test stand reference laser_power_dBm."
            )
        if test_stand_reference_wavelength_m != meas["wavelength_m"]:
            print(
                f"WARNING: for measurement {meas['measurement_id']}, the measurement wavelength_m is not the "
                "same as the test stand reference wavelength_m."
            )
        loss_dB_best_SOP = get_loss_dB_from_single_OOPOP_measurement(meas, "sweep_type == 2 and device_output_port != 'sum'", ref_dict)
        loss_dB_worst_SOP = get_loss_dB_from_single_OOPOP_measurement(meas, "sweep_type == 3 and device_output_port != 'sum'", ref_dict)
        results_dict["measurement_id"].append(meas["measurement_id"])
        results_dict["input_port"].append(meas["device_input_port"])
        results_dict["port_group"].append(meas["port_group_name"])
        results_dict["device_name"].append(meas["device_name"])
        results_dict["loss_dB"].append(loss_dB_best_SOP)
        results_dict["transmission_fraction"].append(10 ** (-loss_dB_best_SOP / 10))
        df = meas["data"]
        df["input_port"] = meas["device_input_port"]
        df["measurement_id"] = meas["measurement_id"]
        all_data_list.append(df)
        pdl_dB = loss_dB_worst_SOP - loss_dB_best_SOP
        results_dict["PDL_dB"].append(pdl_dB)
        run_metadata["PDL"][meas["measurement_id"]] = {
            "input_port": meas["device_input_port"],
            "output_ports": [p for p in meas["data"]["device_output_port"].unique() if p != "sum"],
            "PDL_dB": pdl_dB,
        }

    results = pd.DataFrame(results_dict)

    df_all = pd.concat(all_data_list, ignore_index=True)

    # Get the (linear) mean and max loss by port group
    results["transmission_fraction"] = results["loss_dB"].apply(lambda x: 10 ** (-x / 10))
    df_agg_port_group = (
        results.groupby("port_group")
        .agg(mean_transmission_fraction=("transmission_fraction", "mean"), min_transmission_fraction=("transmission_fraction", "min"))
        .reset_index()
    )
    df_agg_port_group["mean_loss_dB"] = df_agg_port_group["mean_transmission_fraction"].apply(lambda x: -10 * np.log10(x))
    df_agg_port_group["max_loss_dB"] = df_agg_port_group["min_transmission_fraction"].apply(lambda x: -10 * np.log10(x))
    run_metadata["loss_by_port_group"] = {}
    for _, row in df_agg_port_group.iterrows():
        run_metadata["loss_by_port_group"][row["port_group"]] = {"mean_loss_dB": row["mean_loss_dB"], "max_loss_dB": row["max_loss_dB"]}

    # Get the sum of all output powers for each input port at the optimal SOPs
    df_filtered = df_all.query("sweep_type == 2 and device_output_port == 'sum'").copy()
    df_filtered["output_power_mW"] = df_filtered["output_power_dBm"].apply(lambda p: 10 ** (p / 10))
    df_sum_for_each_input = df_filtered.groupby("input_port").agg({"output_power_mW": "mean"}).reset_index()
    df_sum_for_each_input["mean_output_power_dBm"] = df_sum_for_each_input["output_power_mW"].apply(lambda p: 10 * np.log10(p))
    run_metadata["total_power_dBm_by_input_port"] = pd.Series(
        df_sum_for_each_input["mean_output_power_dBm"].values, index=df_sum_for_each_input["input_port"]
    ).to_dict()

    # Get the mean power for each output port at the optimal SOPs (makes it obvious if there's a bad output port)
    df_filtered = df_all.query("sweep_type == 2 and device_output_port != 'sum'").copy()
    df_filtered["output_power_mW"] = df_filtered["output_power_dBm"].apply(lambda p: 10 ** (p / 10))
    df_mean_for_each_output = df_filtered.groupby("device_output_port").agg({"output_power_mW": "mean"}).reset_index()
    df_mean_for_each_output["mean_output_power_dBm"] = df_mean_for_each_output["output_power_mW"].apply(lambda p: 10 * np.log10(p))
    run_metadata["mean_power_dBm_by_output_port"] = pd.Series(
        df_mean_for_each_output["mean_output_power_dBm"].values, index=df_mean_for_each_output["device_output_port"]
    ).to_dict()

    # Get the transmission matrix
    df_for_transmission_matrix = df_all.query("sweep_type == 2").copy()
    transmission_matrix = pd.pivot_table(
        df_for_transmission_matrix, index=["input_port", "measurement_id"], columns="device_output_port", values="output_power_dBm"
    ).astype("float")

    # create all the supplementary plots
    loss_per_port_group_plots = _generate_supp_figure_run_loss_per_port_group(results)
    total_output_port_by_input_plots = _generate_supp_figure_run_total_power_by_input_port(df_sum_for_each_input)
    output_power_avg_per_input_port_plots = _generate_supp_figure_run_mean_power_by_output_port(df_mean_for_each_output)
    pdl_plot = _generate_supp_figure_run_pdl(results)
    mean_max_by_port_group_plots = _generate_supp_figures_mean_max_by_port_group(df_agg_port_group)
    transmission_matrix_plot = _generate_transmission_matrix_supp_fig(transmission_matrix)
    supp_plots = {
        **mean_max_by_port_group_plots,
        **loss_per_port_group_plots,
        **transmission_matrix_plot,
        **total_output_port_by_input_plots,
        **output_power_avg_per_input_port_plots,
        **pdl_plot,
    }

    return AnalysisFunctionOutput(
        output=results.to_dict(),
        meta=run_metadata,
        summary_plot=matplotlib_fig_to_png(_generate_main_figure_run(results=results)),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supp_plots),
        run_id=run_id,
    )
