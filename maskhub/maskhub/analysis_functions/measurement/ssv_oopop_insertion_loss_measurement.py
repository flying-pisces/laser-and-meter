import numpy as np
from collections import defaultdict
import pandas as pd
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import (
     measurement_to_dataframe,
)
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png
)
import matplotlib.pyplot as plt

def _generate_main_figure_measurement(results: dict):
    mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("input port")
    ax.set_ylabel("insertion loss (dB)")
    ax.set_title(f"Insertion Loss for Input Port {results['input_port']}")

    ax.scatter(results["input_port"], results["loss_dB"])
    ax.set_xticklabels([results["input_port"]], rotation=45, ha='right')

    ax.grid(which="minor", axis="y", linestyle="--")
    ax.grid(which="major", axis="both", linestyle="-")
    plt.show()

    return mainfig

def get_insertion_loss_from_oopop_measurement(
        measurement_id: int,
) -> AnalysisFunctionOutput:
    """
    Get insertion loss for the given input / output port configuration on an OOPOP measurement.

    Args:
        measurement_id (int): Measurement ID to run this function.

    Returns:
        The Analysis output given the measurement id.

        The :code:`output` fields is specified as follows:

        :code:`output`: ::

            {
                'loss_dB': (float) loss in dB
            }
    """
    measurement = models.Measurement.query.get(measurement_id)
    run = models.db.session.get(models.Run, measurement.run_id)
    calibration = run.calibration
    results_dict = defaultdict(list)
    try:
        d = {k: v for k, v in calibration["optical_loss_dB"].items() if k != "calibration_meta"}
    except KeyError as e:
        raise KeyError(f"{e} is not in the calibration data. This test stand may not be have the" "" \
        "necessary reference measurement for the analysis.")
    ref_dict = {}
    for connector_name in d.keys():
        for i in range(len(d[connector_name]["in"])):
            ref_dict[f"{connector_name}.{i + 1}"] = {"in": d[connector_name]["in"][i], "out": d[connector_name]["out"][i]}
    test_stand_reference_laser_power_dBm = calibration["optical_loss_dB"]["calibration_meta"]["laser_power_dBm"]
    test_stand_reference_wavelength_m = calibration["optical_loss_dB"]["calibration_meta"]["wavelength_m"]
    df = measurement_to_dataframe(measurement=measurement)
    meas = ({
        "measurement_id":measurement.id,
        "data": df,
        "device_input_port": measurement.test_meta["test_conditions"]["TestMethod"]["device_input_port"],
        "device_output_ports":measurement.test_meta["test_conditions"]["TestMethod"]["device_output_ports"],
        "optical_map": measurement.test_meta["test_conditions"]["OpticalMap"],
        "laser_power_dBm": measurement.test_meta["test_conditions"]["TestMethod"]["laser_power_dBm"],
        "wavelength_m": measurement.test_meta["test_conditions"]["TestMethod"]["wavelength_m"],
        "device_name": measurement.test_meta["test_conditions"]["TestMethod"]["device_name"],
        "port_group_name": measurement.test_meta["test_conditions"]["TestMethod"]["port_group_name"]
    })

    if test_stand_reference_laser_power_dBm != meas["laser_power_dBm"]:
        print(f"WARNING: for measurement {meas['measurement_id']}, the measurement laser_power_dBm is not the same as "
            "the test stand reference laser_power_dBm.")
    if test_stand_reference_wavelength_m != meas["wavelength_m"]:
        print(f"WARNING: for measurement {meas['measurement_id']}, the measurement wavelength_m is "
              "not the same as the test stand reference wavelength_m.")
    df = meas["data"]

    # Filter to just `sweep_type == 2` (optimal SOP) and `device_output_port != 'sum'`.
    df_selected = df.query("sweep_type == 2 and device_output_port != 'sum'")[["device_output_port", "output_power_dBm"]]
    # For each row, find the loss result if there were no test stand loss.
    df_selected["uncorrected_loss_dB"] = meas["laser_power_dBm"] - df_selected["output_power_dBm"]
    # Use the `OpticalMap` to find the MPO input and output ports that correspond to the subassembly input
    # and output ports for the measurement.
    try:
        device_port_to_MPO_port = {v: k for k, v in meas["optical_map"].items()}
    except AttributeError as e:
        raise AttributeError(f"{e}. The measurement metadata may be missing the optical map configuration.")
    df_selected["MPO_input_port"] = device_port_to_MPO_port[meas["device_input_port"]]
    df_selected["MPO_output_port"] = df_selected["device_output_port"].apply(lambda x: device_port_to_MPO_port[x])
    # Use the test stand reference loss calibration to find the test stand loss for each row; that is, for each
    # subassembly input --> output path.
    try:
        df_selected["input_port_test_stand_loss_dB"] = df_selected["MPO_input_port"].apply(lambda x: ref_dict[x]["in"])
        df_selected["output_port_test_stand_loss_dB"] = df_selected["MPO_output_port"].apply(lambda x: ref_dict[x]["out"])
    except KeyError as e:
        raise KeyError(f"Missing MPO port in test stand calibration: {e}")

    # Find the total test stand loss for the path.
    df_selected["test_stand_loss_dB"] = df_selected["input_port_test_stand_loss_dB"] + df_selected["output_port_test_stand_loss_dB"]
    # For each row, find the insertion loss for that path.
    df_selected["loss_dB"] = df_selected["uncorrected_loss_dB"] - df_selected["test_stand_loss_dB"]
    # Convert this to transmission, and take the mean over all rows that have the same device output port.
    df_selected["transmission_fraction"] = 10 ** (-df_selected["loss_dB"] / 10)
    df_agg = df_selected.groupby("device_output_port").agg({"transmission_fraction": "mean"}).reset_index()
    # Find the total transmission (through all output ports), and convert it to a loss as a positive number
    # in dB. Append the results to the fields of `results_dict`, which we'll make into a dataframe at the end.
    results_dict["measurement_id"].append(meas["measurement_id"])
    results_dict["input_port"].append(meas["device_input_port"])
    results_dict["device_name"].append(meas["device_name"])
    results_dict["port_group_name"].append(meas["port_group_name"])
    results_dict["output_ports"].append(meas["device_output_ports"])
    total_transmission_fraction = df_agg["transmission_fraction"].sum()
    final_loss_dB = -10 * np.log10(total_transmission_fraction)
    results_dict["loss_dB"].append(final_loss_dB)

    results = pd.DataFrame(results_dict)
    return AnalysisFunctionOutput(
        output={"loss_dB":results.to_dict()["loss_dB"]},
        summary_plot= matplotlib_fig_to_png(
            _generate_main_figure_measurement(
                results=results.loc[0],
                )
            ),
        measurement_id=meas["measurement_id"]
        )
