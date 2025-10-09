from typing import Optional

from matplotlib import pyplot as plt
import numpy as np
import pandas as pd

from maskhub import models
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.subassembly.utils import assert_measurements_of_correct_subassembly
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png,
)
from maskhub.analysis_functions.format import AnalysisFunctionOutput


MUELLER_SOP_SWEEP_NUMBER = 2
MEASUREMENT_TYPE_NAME = "Optimize Output Power over Polarization"
COLUMNS_TO_CHECK = ["wavelength_m", "laser_power_dBm", "optical_attenuation_dB"]


def referenced_insertion_loss(
    subassembly_id: int,
    dut_run_id: Optional[int] = None,
    reference_run_id: Optional[int] = None,
    dut_measurement_ids: Optional[list[int]] = None,
    reference_measurement_ids: Optional[list[int]] = None,
    is_passive: bool = True,
    power_meter_type: Optional[str] = None,
    subgrid_sizes_1d: Optional[list[int]] = None,
) -> AnalysisFunctionOutput:
    """
    Calculates the insertion loss of a subassembly (e.g. a MUX32 subassembly)
    by taking taking the optical output power values from a DUT run and subtracting
    the corresponding optical output power values from a test stand reference run.

    Note that exactly one of (dut_run_id, dut_measurement_ids) should be specified,
    and similarly for (reference_run_id, reference_measurement_ids).

    Args:
        subassembly_id (int): Maskhub Subasssembly ID
        dut_run_id (Optional[int]): Run ID for the DUT measurements
        reference_run_id (Optional[int]): Run ID for the test stand reference measurements
        dut_measurement_ids (Optional[list[int]]): List of DUT measurement IDs
        reference_measurement_ids (Optional[list[int]]): List of test stand reference
                            measurement IDs
        is_passive (bool): Whether the DUT measurment was passive (it is considered
                           'active' if the boards were powered on). Defaults to `True`.
        power_meter_type (Optional[str]): The type of optical power meter used. Typically
                                          left unspecified, in which case its value will
                                          instead be pulled from the test metadata. Defaults
                                          to `None`. If specified, must be 'Keysight' or
                                          'Quantifi'.
        subgrid_sizes_1d (Optional[list[int]]): Side lengths of subgrids of interest

    Returns:
        The Analysis output given the Measurement ID.

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                'median_insertion_loss_dB': float,                                              # Median insertion loss across input ports
                                                                                                    (dB)
                'mean_insertion_loss_dB': float,                                                # Mean insertion loss (dB), calculated as
                                                                                                    the arithmetic mean of the port losses
                                                                                                    in dB
                'stdev_insertion_loss_dB': float,                                               # Standard deviation of insertion loss
                                                                                                    (dB), calculated using the dB values
                                                                                                    (i.e. not converting to linear units
                                                                                                    first)
                'max_insertion_loss_dB': float,                                                 # Max value of insertion loss (dB)
                'power_meter_type': str,                                                        # Optical power meter type used
                'wavelength_m': float,                                                          # Wavelength used (m)
                'laser_power_dBm': float,                                                       # Laser power used (dBm)
                'optical_attenuation_dB': Optional[float],                                      # Optical attenuation used (dB)
                '{subgrid_length_1d}_port_group_{i}_insertion_loss_dB': Optional[list[float]],  # Insertion losses (dB) for port group `i`
                                                                                                    of size `subgrid_length_1d`
                '{subgrid_length_1d}_port_group_{i}_min_insertion_loss_dB': float,              # Min insertion loss (dB) for this port
                                                                                                    group
                '{subgrid_length_1d}_port_group_{i}_max_insertion_loss_dB': float,              # Max insertion loss (dB) for this port
                                                                                                    group
                '{subgrid_length_1d}_port_group_{i}_mean_insertion_loss_dB': float,             # Mean insertion loss (dB) for this port
                                                                                                    group
                '{subgrid_length_1d}_port_group_{i}_median_insertion_loss_dB': float,           # Median insertion loss (dB) for this port
                                                                                                    group
                '{subgrid_length_1d}_port_group_{i}_stdev_insertion_loss_dB': float,            # Standard deviation of insertion loss (dB)
                                                                                                    for this port group
            }

        The output fields are all lists; each row represents either a DUT or a test stand reference measurement
        using a single input port. The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                'device_input_port': list[int],               # Device input port
                'measurement_id': list[float],                # DUT Measurement ID
                'output_power_dBm': list[float],              # DUT output power (dBm)
                'measurement_id_reference': list[float],      # Reference Measurement ID
                'output_power_dBm_reference': list[float],    # Reference output power (dBm)
                'insertion_loss_dB': list[float]              # Insertion loss (dB)
            }
    """
    DUT_IL = get_optimize_pol_run_dataframe(dut_run_id, dut_measurement_ids)
    reference_IL = get_optimize_pol_run_dataframe(reference_run_id, reference_measurement_ids)
    power_meter_type = _get_power_meter_type(DUT_IL, reference_IL, power_meter_type)
    test_settings = _do_sanity_checks(DUT_IL, reference_IL, subassembly_id)
    results = DUT_IL.set_index("device_input_port").join(reference_IL.set_index("device_input_port"), rsuffix="_reference").reset_index()
    results["insertion_loss_dB"] = results["output_power_dBm_reference"] - results["output_power_dBm"]

    metadata = _get_metadata(results, power_meter_type, test_settings, subgrid_sizes_1d)
    results.drop(columns=["teststation_id", "teststation_id_reference"], inplace=True)

    subassembly_name = _get_subassembly_name(subassembly_id)
    mainfig = _generate_main_figure(results, subassembly_name, is_passive)
    supp_figs = _generate_supp_figs(results, subassembly_name, is_passive)

    return AnalysisFunctionOutput(
        output=results.to_dict(orient="list"),
        subassembly_id=subassembly_id,
        meta=metadata,
        summary_plot=matplotlib_fig_to_png(mainfig),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supp_figs),
    )


def get_optimize_pol_run_dataframe(run_id: Optional[int], measurement_ids: Optional[list[int]]) -> pd.DataFrame:
    if (run_id is None and measurement_ids is None) or (run_id is not None and measurement_ids is not None):
        raise ValueError("Either the run_id of list of measurement_ids should be specified (not both).")
    query = models.Measurement.query.with_entities(
        models.Measurement.id.label("measurement_id"),  # type: ignore
        models.Measurement.test_meta.label("test_meta"),
        models.Measurement.teststation_id,
    )
    if run_id is not None:
        query = (
            query.filter(models.Measurement.run_id == run_id)
            .filter(models.Measurement.is_bad.is_(False))
            .filter(models.Measurement.type == MEASUREMENT_TYPE_NAME)
        )
    elif measurement_ids is not None:
        query = query.filter(models.Measurement.id.in_(measurement_ids))  # type: ignore
    measurements = pd.DataFrame(query.all())
    measurements["data"] = measurements["measurement_id"].apply(
        lambda x: measurement_to_dataframe(models.Measurement.query.get(x))  # type: ignore
    )
    measurements["device_input_port"] = measurements["test_meta"].apply(
        lambda row: int(row["test_station_metadata"]["device_input_port"].split("_")[1])
    )
    measurements["output_power_dBm"] = measurements["data"].apply(
        lambda x: float(x.query(f"sweep_type == {MUELLER_SOP_SWEEP_NUMBER} and device_output_port == 'sum'")["output_power_dBm"].mean())
    )
    measurements["power_meter_type"] = measurements["test_meta"].apply(
        lambda row: row["test_station_metadata"].get("power_meter_identifier")
    )
    for colname in COLUMNS_TO_CHECK:
        measurements[colname] = measurements["test_meta"].apply(
            lambda row: row["test_station_metadata"][colname]
            if colname in row["test_station_metadata"]
            else row["test_conditions"]["TestMethod"][colname]
        )
    measurements.sort_values(by="device_input_port", inplace=True)
    measurements.reset_index(inplace=True, drop=True)
    return measurements[
        ["measurement_id", "device_input_port", "output_power_dBm", "power_meter_type", "teststation_id"] + COLUMNS_TO_CHECK
    ]


def _do_sanity_checks(DUT_IL: pd.DataFrame, reference_IL: pd.DataFrame, subassembly_id: int) -> dict:
    for colname in ["teststation_id"] + COLUMNS_TO_CHECK:
        DUT_values = set(DUT_IL[colname])
        reference_values = set(reference_IL[colname])
        assert len(DUT_values) == 1, f"DUT measurements have more than one value of {colname}"
        assert len(reference_values) == 1, f"Reference measurements have more than one value of {colname}"
        assert DUT_values == reference_values, f"DUT and Reference {colname} do not match"
    assert sorted(list(DUT_IL["device_input_port"])) == sorted(list(reference_IL["device_input_port"])), (
        "DUT and Reference device_input_port values do not match."
    )
    assert_measurements_of_correct_subassembly(subassembly_id, list(DUT_IL["measurement_id"]))
    test_settings = dict()
    for colname in COLUMNS_TO_CHECK + ["teststation_id"]:
        DUT_values = set(DUT_IL[colname])
        reference_values = set(reference_IL[colname])
        assert len(DUT_values) == 1, f"DUT measurements have more than one value of {colname}"
        assert len(reference_values) == 1, f"Reference measurements have more than one value of {colname}"
        assert DUT_values == reference_values, f"DUT and Reference {colname} do not match"
        test_settings[colname] = float(DUT_IL.at[0, colname]) if DUT_IL.at[0, colname] is not None else None

    for df in DUT_IL, reference_IL:
        df.drop(
            columns=["power_meter_type"] + COLUMNS_TO_CHECK,
            inplace=True,
        )
    return test_settings


def _get_power_meter_type(DUT_IL: pd.DataFrame, reference_IL: pd.DataFrame, power_meter_type: Optional[str]) -> str:
    if power_meter_type is not None:
        if power_meter_type not in ["Quantifi", "Keysight"]:
            raise ValueError("Currently only Quantifi and Keysight optical power meters are supported.")
        return power_meter_type
    DUT_measurement_power_meter_type = _get_power_meter_type_from_dataframe(DUT_IL)
    reference_measurement_power_meter_type = _get_power_meter_type_from_dataframe(reference_IL)
    if DUT_measurement_power_meter_type != reference_measurement_power_meter_type:
        raise ValueError("DUT and reference measurement used different power meter types.")
    return DUT_measurement_power_meter_type


def _get_power_meter_type_from_dataframe(df: pd.DataFrame) -> str:
    power_meter_identifier = df.at[0, "power_meter_type"]
    if "Quantifi" in power_meter_identifier:
        return "Quantifi"
    elif "Keysight" in power_meter_identifier:
        return "Keysight"
    else:
        raise ValueError("Currently only Quantifi and Keysight optical power meters are supported.")


def _get_metadata(results: pd.DataFrame, power_meter_type: str, test_settings: dict, subgrid_sizes_1d: Optional[list[int]]) -> dict:
    metadata = {
        "median_insertion_loss_dB": float(results["insertion_loss_dB"].median()),
        "mean_insertion_loss_dB": float(results["insertion_loss_dB"].mean()),
        "stdev_insertion_loss_dB": float(results["insertion_loss_dB"].std()),
        "max_insertion_loss_dB": float(results["insertion_loss_dB"].max()),
        "power_meter_type": power_meter_type,
        "teststation_name": _get_teststation_name(int(test_settings["teststation_id"])),
    }
    metadata.update(test_settings)
    metadata.pop("teststation_id")
    output = results.copy()
    dimension = len(results["device_input_port"].unique())
    if subgrid_sizes_1d is not None:
        for size in subgrid_sizes_1d:
            colname = f"{size}_port_group_index"
            output[colname] = output["device_input_port"] // size
            for port_group_index in range(dimension // size):
                metadata[f"{size}_port_group_{port_group_index}_insertion_loss_dB"] = (
                    output[output[colname] == port_group_index].sort_values(by="device_input_port")["insertion_loss_dB"].tolist()
                )
                values = metadata[f"{size}_port_group_{port_group_index}_insertion_loss_dB"]
                metadata[f"{size}_port_group_{port_group_index}_min_insertion_loss_dB"] = float(np.min(values))
                metadata[f"{size}_port_group_{port_group_index}_max_insertion_loss_dB"] = float(np.max(values))
                metadata[f"{size}_port_group_{port_group_index}_mean_insertion_loss_dB"] = float(np.mean(values))
                metadata[f"{size}_port_group_{port_group_index}_median_insertion_loss_dB"] = float(np.median(values))
                metadata[f"{size}_port_group_{port_group_index}_stdev_insertion_loss_dB"] = float(np.std(values))
    return metadata


def _get_subassembly_name(subassembly_id: int) -> str:
    query = (
        models.Subassembly.query.with_entities(
            models.Subassembly.name,
        ).filter(models.Subassembly.id == subassembly_id)  # type: ignore
    )
    return query.first()[0]  # type: ignore


def _get_teststation_name(teststation_id: int) -> str:
    query = (
        models.TestStation.query.with_entities(
            models.TestStation.name,
        ).filter(models.TestStation.id == teststation_id)  # type: ignore
    )
    return query.first()[0]  # type: ignore


def _generate_main_figure(results: pd.DataFrame, subassembly_name: str, is_passive: bool):
    mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.plot(results["device_input_port"], results["insertion_loss_dB"], "o")
    ax.set_xlabel("Device input port")
    ax.set_ylabel("Insertion loss (dB)")
    ax.set_title(f"{subassembly_name} {'passive' if is_passive else 'active'} insertion loss")
    return mainfig


def _generate_supp_figs(results: pd.DataFrame, subassembly_name: str, is_passive: bool) -> dict:
    supp_fig, axs = plt.subplots(ncols=2, figsize=(12.8, 4.8))
    axs[0].plot(results["device_input_port"], results["output_power_dBm"], "o")
    axs[0].set_title(f"{subassembly_name} output power ({'passive' if is_passive else 'active'})")
    axs[0].set_ylabel(f"{subassembly_name} output power (dBm)")
    axs[1].plot(results["device_input_port"], results["output_power_dBm_reference"], "o")
    axs[1].set_title("Test stand reference output power")
    axs[1].set_ylabel("Test stand reference output power (dBm)")
    for ax in axs:
        ax.set_xlabel("Device input port")
    plt.close()
    return {"output_powers": supp_fig}
