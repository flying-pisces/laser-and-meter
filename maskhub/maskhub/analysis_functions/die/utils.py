from maskhub import models
from maskhub.analysis_functions.measurement.utils import measurement_to_dataset
from maskhub.analysis_functions.utils.queries import (
    die_query,
    device_query,
    measurement_query,
)
from maskhub.analysis_functions.utils.analysis_keys import get_analysis_keys
from typing import Optional
import pandas as pd
import matplotlib.pyplot as plt


import xarray as xr


def get_devices_and_check_die(
    die_id: int,
    cell_names: list[str] = [],
    device_group: str = "",
    mask_name: str = None,
):
    """Get devices for cell names and device group if measurements belong to die with die_id.

    Args:
        die_id: Die ID.
        cell_names: List of cell names. Defaults to [].
        device_group: Device group name. Defaults to "".
        mask_name: Mask name (in case there are duplicates). Defaults to None.

    Raises:
        ValueError: If neither or both :code:`cell_names` and :code:`device_group` is empty.
        ValueError: If the die is not in the list of valid dies for cell name or device group.

    Returns:
        The list of devices for cell names or device group.
    """
    die = die_query(die_id).first()
    # if cell_names and device_group:
    #     raise ValueError(
    #         "At least one of cell_names or device_group params must be None."
    #     )
    if cell_names:
        for cell_name in cell_names:
            valid_dies = die_query(cell_name=cell_name).all()
            if die not in valid_dies:
                raise ValueError(
                    f"{die} is invalid for cell name {cell_name} with valid dies {valid_dies}."
                )
        return [
            device_query(
                cell_name=d, mask_name=mask_name, device_group_name=device_group
            ).one_or_none()
            for d in cell_names
        ]
    elif device_group:
        valid_dies = die_query(device_group_name=device_group).all()
        if die not in valid_dies:
            raise ValueError(
                f"{die} is invalid for device group {device_group} with valid dies {valid_dies}."
            )
        return device_query(device_group_name=device_group, mask_name=mask_name).all()
    else:
        raise ValueError(
            "At most one of cell_names or device_group params must be None."
        )


def die_data_and_models(
    die_id: int,
    cell_names: list[str] = [],
    device_group: str = "",
    mask_name: str = None,
    run_id: int = None,
    variable_name: str = "n_elements",
    measurement_type: str = "Spectrum",
) -> tuple[xr.Dataset, models.Die, list[models.Measurement], list[models.Device]]:
    """Get all the necessary info (data and models) from a die for e.g. a cutback analysis.

    Args:
        die_id: Die ID.
        cell_names: List of cell names. Defaults to [].
        device_group: Device group name. Defaults to "".
        mask_name: Mask name (in case there are duplicates). Defaults to None.
        run_id: Run ID (in case there are duplicates). Defaults to None.
        variable_name: Variable name to extract from analysis keys. Defaults to 'n_elements'.

    Returns:
        Tuple of data array, die, measurement list and device list.
    """
    devices = get_devices_and_check_die(die_id, cell_names, device_group, mask_name)

    measurements = [
        measurement_query(
            die_id=die_id,
            device_id=device.id,
            run_id=run_id,
            mask_name=mask_name,
            measurement_type=measurement_type,
        )
        .order_by(models.Measurement.timestamp.desc())
        .first()
        for device in devices
    ]

    good_measurement_devices = [
        d for d, m in zip(devices, measurements) if m is not None and m.is_bad is False
    ]
    good_measurements = [m for m in measurements if m is not None and m.is_bad is False]

    query_details = (
        f"die_id={die_id}, "
        f"run_id={run_id}, "
        f"mask_name={mask_name}, "
        f"measurement_type={measurement_type}"
    )

    if len(good_measurements) < 2:
        raise _InsufficientMeasurements(
            f"Found {len(good_measurements)} good measurement(s) for the query. "
            f"Query details: {query_details}."
        )

    measurement_data = [
        measurement_to_dataset(measurement) for measurement in good_measurements
    ]

    variable = [
        get_analysis_keys(device)[variable_name] for device in good_measurement_devices
    ]

    dataset = (
        xr.concat(measurement_data, variable_name)
        .assign_coords({variable_name: variable})
        .sortby(variable_name)
    )

    return (
        dataset,
        die_query(die_id).one_or_none(),
        good_measurements,
        good_measurement_devices,
    )


def die_meta(die: models.Die):
    return {
        "wafer_name": die.wafer.name,
        "die_x": die.x,
        "die_y": die.y,
    }


def get_die_run_device_group_good_measurements(
    die_id: int, run_id: Optional[int] = None, device_group_name: Optional[str] = ""
) -> list[models.Measurement]:
    """
    Given a die ID and optional run ID and/or device group name, returns all relevant measurements not marked as bad.
    """
    query = (
        models.Measurement.query.join(models.Die)
        .join(models.Device)
        .join(models.device_device_group_association)
        .join(models.DeviceGroup)
        .filter(models.Die.id == die_id)
        .filter(models.Measurement.is_bad.is_(False))
    )
    if run_id:
        query = query.filter(models.Measurement.run_id == run_id)
    if device_group_name:
        query = query.filter(models.DeviceGroup.name == device_group_name)

    measurements = query.all()

    if not measurements:
        raise LookupError(
            f"Could not find any good measurements for the given run and device group name: {run_id}, {device_group_name}."  # noqa
        )

    return measurements


def _get_heuristic_list_status(results):
    if None in results:
        return "Undefined"
    else:
        total = sum(results)
        if total == len(results):
            return "Success"
        return "Failed"


def _get_drilldown_heuristics(dataset_id, die_x, die_y, wafer_name):
    heuristic_records = (
        models.Device.query.join(models.Cell, models.Device.cell_id == models.Cell.id)
        .join(models.Measurement, models.Device.id == models.Measurement.device_id)
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Wafer, models.Die.wafer_id == models.Wafer.id)
        .join(
            models.measurement_dataset_association,
            models.Measurement.id
            == models.measurement_dataset_association.c.measurement_id,
        )  # noqa
        .join(
            models.DataSet,
            models.measurement_dataset_association.c.data_set_id == models.DataSet.id,
        )
        .join(
            models.HeuristicResult,
            models.Measurement.id == models.HeuristicResult.measurement_id,
            isouter=True,
        )
        .filter(models.DataSet.id == dataset_id)
        .filter(models.Die.x == die_x)
        .filter(models.Die.y == die_y)
        .filter(models.Wafer.name == wafer_name)
        .with_entities(
            models.Cell.name, models.Measurement.id, models.HeuristicResult.success
        )
        .all()
    )
    if not heuristic_records:
        raise LookupError(
            "Could not find any devices in the drilldown to measure yield."
        )

    col_list = ["device_id", "measurement_id", "heuristic_success"]
    records_df = pd.DataFrame(heuristic_records, columns=col_list)

    aggregated_df = (
        records_df.groupby(col_list[:-1]).agg({"heuristic_success": list}).reset_index()
    )
    aggregated_df["heuristic_pass_fail_report"] = aggregated_df.apply(
        lambda x: _get_heuristic_list_status(x.heuristic_success), axis=1
    )

    final_df = aggregated_df.drop(columns="heuristic_success").drop_duplicates()

    return final_df


def _get_yield_fig(df):
    # Define all possible categories
    categories = ["Success", "Failed", "Undefined"]

    # Count occurrences and reindex to include all categories
    count_df = (
        df.groupby(["device_id", "heuristic_pass_fail_report"])
        .size()
        .unstack(fill_value=0)
    )
    count_df = count_df.reindex(columns=categories, fill_value=0)

    # Calculate yield
    unique_success = df[df["heuristic_pass_fail_report"] == "Success"][
        "device_id"
    ].nunique()
    total_unique_devices = df["device_id"].nunique()
    yield_value = (
        (unique_success / total_unique_devices) * 100 if total_unique_devices > 0 else 0
    )

    # Plotting
    fig, ax = plt.subplots(figsize=(20, 10))

    # Colors for each pass_fail_report
    colors = {"Success": "green", "Failed": "red", "Undefined": "black"}

    # Plot each category as a separate bar
    for report, color in colors.items():
        ax.bar(count_df.index, count_df[report], label=report, color=color)

    ax.set_xlabel("Device ID")
    ax.set_ylabel("Count")
    ax.set_title(f"Yield: {yield_value:.2f}%", fontweight="bold")
    ax.set_xticklabels(count_df.index, rotation=90)
    ax.legend(loc="upper left", bbox_to_anchor=(1, 1))

    return fig


class _InsufficientMeasurements(Exception):
    pass
