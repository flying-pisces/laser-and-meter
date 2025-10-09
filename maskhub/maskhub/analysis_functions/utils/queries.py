from maskhub import models
import pandas as pd

from flask_sqlalchemy.model import Model
from flask_sqlalchemy.query import Query
from sqlalchemy import and_, or_, func, nullsfirst, select


def measurement_query(
    measurement_id: int = None,
    die_id: int = None,
    device_id: int = None,
    cell_id: int = None,
    cell_name: str = None,
    mask_id: int = None,
    mask_name: str = None,
    run_id: int = None,
    device_group_id: int = None,
    device_group_name: str = None,
    wafer_id: int = None,
    lot_id: int = None,
    subassembly_id: int = None,
    measurement_type: str = None,
) -> Query:
    if measurement_id:
        return models.Measurement.query.filter(models.Measurement.id == measurement_id)
    query = models.Measurement.query

    query = _join(
        query,
        models.Subassembly,
        models.Measurement.subassembly_id == models.Subassembly.id,
        [subassembly_id],
    )

    query = _join(
        query,
        models.Device,
        models.Measurement.device_id == models.Device.id,
        [
            device_id,
            cell_id,
            cell_name,
            mask_id,
            mask_name,
            device_group_id,
            device_group_name,
        ],
    )
    query = _join(
        query,
        models.Die,
        models.Measurement.die_id == models.Die.id,
        [die_id, wafer_id, lot_id],
    )
    query = _join(
        query,
        models.Cell,
        models.Device.cell_id == models.Cell.id,
        [cell_id, cell_name, mask_id, mask_name],
    )
    query = _join(
        query, models.Run, models.Measurement.run_id == models.Run.id, [run_id]
    )
    query = _join(
        query, models.Mask, models.Cell.mask_id == models.Mask.id, [mask_id, mask_name]
    )
    query = _join(
        query, models.Wafer, models.Die.wafer_id == models.Wafer.id, [lot_id, wafer_id]
    )
    query = _join(query, models.Lot, models.Wafer.lot_id == models.Lot.id, [lot_id])
    query = device_device_group_join(query, device_group_name, device_group_id)
    query = query.filter(models.Cell.id == cell_id) if cell_id else query
    query = query.filter(models.Cell.name == cell_name) if cell_name else query
    query = query.filter(models.Device.id == device_id) if device_id else query
    query = query.filter(models.Die.id == die_id) if die_id else query
    query = query.filter(models.Mask.id == mask_id) if mask_id else query
    query = query.filter(models.Mask.name == mask_name) if mask_name else query
    query = query.filter(models.Run.id == run_id) if run_id else query
    query = (
        query.filter(models.DeviceGroup.name == device_group_name)
        if device_group_name
        else query
    )
    query = (
        query.filter(models.DeviceGroup.id == device_group_id)
        if device_group_id
        else query
    )
    query = query.filter(models.Wafer.id == wafer_id) if wafer_id else query
    query = (
        query.filter(models.Measurement.type == measurement_type)
        if measurement_type
        else query
    )
    return query


def wafer_query(
    wafer_id: int = None, die_id: int = None, measurement_id: int = None
) -> Query:
    if wafer_id:
        return models.Wafer.query.filter(models.Wafer.id == wafer_id)
    query = models.Wafer.query.join(models.Die, models.Die.wafer_id == wafer_id).join(
        models.Measurement, models.Measurement.die_id == models.Die.id
    )
    query = query.filter(models.Die.id == die_id) if die_id else query
    query = (
        query.filter(models.Measurement.id == measurement_id)
        if measurement_id
        else query
    )

    return query


def die_query(
    die_id: int = None,
    measurement_id: int = None,
    device_id: int = None,
    cell_id: int = None,
    cell_name: str = None,
    device_group_id: int = None,
    device_group_name: str = None,
    mask_id: int = None,
    mask_name: str = None,
    wafer_id: int = None,
    lot_id: int = None,
    run_id: int = None,
) -> Query:
    if die_id:
        return models.Die.query.filter(models.Die.id == die_id)
    query = models.Die.query
    query = _join(
        query,
        models.Measurement,
        models.Die.id == models.Measurement.die_id,
        [
            measurement_id,
            run_id,
            device_id,
            cell_id,
            cell_name,
            mask_id,
            mask_name,
            device_group_id,
            device_group_name,
        ],
    )
    query = _join(
        query,
        models.Device,
        models.Measurement.device_id == models.Device.id,
        [
            device_id,
            cell_id,
            cell_name,
            mask_id,
            mask_name,
            device_group_id,
            device_group_name,
        ],
    )
    query = _join(
        query,
        models.Cell,
        models.Device.cell_id == models.Cell.id,
        [cell_id, cell_name, mask_id, mask_name],
    )
    query = _join(
        query, models.Run, models.Measurement.run_id == models.Run.id, [run_id]
    )
    query = _join(
        query, models.Mask, models.Cell.mask_id == models.Mask.id, [mask_id, mask_name]
    )
    query = _join(
        query, models.Wafer, models.Die.wafer_id == models.Wafer.id, [lot_id, wafer_id]
    )
    query = _join(query, models.Lot, models.Wafer.lot_id == models.Lot.id, [lot_id])
    query = device_device_group_join(query, device_group_name, device_group_id)
    query = query.filter(models.Die.id == measurement_id) if measurement_id else query
    query = query.filter(models.Cell.id == cell_id) if cell_id else query
    query = query.filter(models.Cell.name == cell_name) if cell_name else query
    query = query.filter(models.Mask.id == mask_id) if mask_id else query
    query = query.filter(models.Mask.name == mask_name) if mask_name else query
    query = (
        query.filter(models.DeviceGroup.name == device_group_name)
        if device_group_name
        else query
    )
    query = (
        query.filter(models.DeviceGroup.id == device_group_id)
        if device_group_id
        else query
    )
    query = query.filter(models.Wafer.id == wafer_id) if wafer_id else query
    query = query.filter(models.Run.id == run_id) if wafer_id else query
    query = query.filter(models.Lot.id == lot_id) if wafer_id else query
    return query


def device_query(
    device_id: int = None,
    measurement_id: int = None,
    cell_name: str = None,
    device_group_id: int = None,
    device_group_name: str = None,
    mask_id: int = None,
    mask_name: str = None,
    wafer_id: int = None,
    lot_id: int = None,
    run_id: int = None,
    cell_id: int = None,
) -> Query:
    if device_id:
        return models.Device.query.filter(models.Device.id == device_id)
    query = models.Device.query
    query = _join(
        query,
        models.Measurement,
        models.Device.id == models.Measurement.device_id,
        [measurement_id, run_id],
    )
    query = _join(
        query,
        models.Cell,
        models.Device.cell_id == models.Cell.id,
        [cell_id, cell_name, mask_id, mask_name],
    )
    query = _join(
        query, models.Run, models.Measurement.run_id == models.Run.id, [run_id]
    )
    query = _join(
        query, models.Mask, models.Cell.mask_id == models.Mask.id, [mask_id, mask_name]
    )
    query = _join(
        query, models.Wafer, models.Die.wafer_id == models.Wafer.id, [lot_id, wafer_id]
    )
    query = _join(query, models.Lot, models.Wafer.lot_id == models.Lot.id, [lot_id])
    query = device_device_group_join(query, device_group_name, device_group_id)
    query = (
        query.filter(models.Measurement.id == measurement_id)
        if measurement_id
        else query
    )
    query = query.filter(models.Cell.id == cell_id) if cell_id else query
    query = query.filter(models.Cell.name == cell_name) if cell_name else query
    query = query.filter(models.Mask.id == mask_id) if mask_id else query
    query = query.filter(models.Mask.name == mask_name) if mask_name else query
    query = (
        query.filter(models.DeviceGroup.name == device_group_name)
        if device_group_name
        else query
    )
    query = (
        query.filter(models.DeviceGroup.id == device_group_id)
        if device_group_id
        else query
    )
    query = query.filter(models.Wafer.id == wafer_id) if wafer_id else query
    query = query.filter(models.Run.id == run_id) if wafer_id else query
    query = query.filter(models.Lot.id == lot_id) if wafer_id else query
    return query


def device_group_query(
    device_group_id: int = None,
    mask_id: int = None,
    mask_name: int = None,
    device_group_name: str = None,
    device_id: int = None,
) -> Query:
    if mask_id:
        mask = models.Mask.query.filter(models.Mask.id == mask_id).one_or_none()
    elif mask_name:
        mask = models.Mask.query.filter(models.Mask.name == mask_name).one_or_none()
    else:
        mask = None
    if device_group_id:
        return models.DeviceGroup.query.filter(models.DeviceGroup.id == device_group_id)
    elif device_group_name:
        query = models.DeviceGroup.query
        query = query.filter(models.DeviceGroup.name == device_group_name)
        query = query.filter(models.DeviceGroup.mask == mask) if mask else query
        return query
    elif device_id:
        query = models.DeviceGroup.query
        query = query.filter(
            models.DeviceGroup.devices.any(models.Device.id == device_id)
        )
        return query
    else:
        return None


def analysis_query(
    analysis_id: int = None,
    function_name: str = None,
    trigger_model: str = "measurement",
    device_id: int = None,
    cell_id: int = None,
    cell_name: str = None,
    device_group_id: int = None,
    device_group_name: str = None,
    mask_id: int = None,
    mask_name: str = None,
    run_id: int = None,
    wafer_id: int = None,
    lot_id: int = None,
    die_id: int = None,
) -> Query:
    query = models.Analysis.query
    if analysis_id:
        return query.filter(models.Analysis.id == analysis_id)
    if trigger_model not in ["measurement", "die"]:
        raise NotImplementedError(
            "This query util only works for measurement and die functions."
        )
    query = query.join(models.Measurement) if trigger_model == "measurement" else query
    query = (
        query.join(models.Die).join(
            models.Measurement, models.Measurement.die_id == models.Die.id
        )
        if trigger_model == "die"
        else query.join(models.Die, models.Measurement.die_id == models.Die.id)
    )
    query = _join(
        query,
        models.Device,
        models.Measurement.device_id == models.Device.id,
        [
            device_id,
            cell_id,
            cell_name,
            mask_id,
            mask_name,
            die_id,
            device_group_id,
            device_group_name,
        ],
    )
    query = _join(
        query,
        models.Cell,
        models.Device.cell_id == models.Cell.id,
        [cell_id, cell_name, mask_id, mask_name],
    )
    query = _join(
        query, models.Run, models.Measurement.run_id == models.Run.id, [run_id]
    )
    query = _join(
        query, models.Mask, models.Cell.mask_id == models.Mask.id, [mask_id, mask_name]
    )
    query = _join(
        query,
        models.Wafer,
        models.Die.wafer_id == models.Wafer.id,
        [die_id, lot_id, wafer_id],
    )
    query = _join(query, models.Lot, models.Wafer.lot_id == models.Lot.id, [lot_id])
    query = device_device_group_join(query, device_group_name, device_group_id)
    query = query.filter(models.Cell.id == cell_id) if cell_id else query
    query = query.filter(models.Cell.name == cell_name) if cell_name else query
    query = query.filter(models.Mask.id == mask_id) if mask_id else query
    query = query.filter(models.Mask.name == mask_name) if mask_name else query
    query = query.filter(models.Die.id == die_id) if die_id else query
    query = (
        query.filter(models.DeviceGroup.name == device_group_name)
        if device_group_name
        else query
    )
    query = (
        query.filter(models.DeviceGroup.id == device_group_id)
        if device_group_id
        else query
    )
    query = query.filter(models.Device.id == device_id) if device_id else query
    query = (
        query.filter(models.Analysis.function_name == function_name)
        if function_name
        else query
    )
    query = query.filter(models.Run.id == run_id) if run_id else query
    query = query.filter(models.Wafer.id == wafer_id) if wafer_id else query
    query = query.filter(models.Lot.id == lot_id) if lot_id else query
    return query


def get_good_latest_analyses_for_measurement_ids(
    measurement_ids: list[int],
) -> Query:
    return (
        models.Analysis.query.join(
            models.measurement_analysis_association,
            models.Analysis.id == models.measurement_analysis_association.c.analysis_id,
        )  # noqa
        .filter(
            models.measurement_analysis_association.c.measurement_id.in_(
                measurement_ids
            )
        )
        .filter(models.Analysis.is_bad.is_(False))
        .filter(
            or_(models.Analysis.is_latest.is_(True), models.Analysis.is_por.is_(True))
        )
        .with_entities(models.Analysis.id)
        .distinct()
    )


def get_good_latest_analyses_ids_for_measurement_ids(
    measurement_ids: list[int],
) -> Query:
    return (
        models.Analysis.query.join(
            models.measurement_analysis_association,
            models.Analysis.id == models.measurement_analysis_association.c.analysis_id,
        )  # noqa
        .filter(
            models.measurement_analysis_association.c.measurement_id.in_(
                measurement_ids
            )
        )
        .filter(models.Analysis.is_bad.is_(False))
        .filter(models.Analysis.is_latest.is_(True))
        .with_entities(models.Analysis.id)
        .distinct()
    )


def measurement_title(name: str, measurement: models.Measurement):
    cell_name = measurement.device.cell.name
    mask_name = measurement.device.cell.mask.name
    return (
        f"{name}\n{cell_name}\n"
        f"Mask: {mask_name} Wafer: {measurement.die.wafer.name} Die: {(measurement.die.x, measurement.die.y)} Run: {measurement.run_id}"  # noqa
    )


def die_title(
    name: str,
    die: models.Die,
    devices: list[models.Device],
    device_group: str = "",
    run_id: int = None,
):
    mask_name = devices[0].cell.mask.name
    device_group_name = devices[0].cell.name if not device_group else device_group
    return f"{name}\n{device_group_name}\nMask: {mask_name} Wafer: {die.wafer.name} Die: {(die.x, die.y)} Run: {run_id}"


def _join(query: Query, model: Model, condition: bool, relevant_fields: list[int]):
    avoid_join = sum([f is not None for f in relevant_fields]) == 0
    return query.join(model, condition) if not avoid_join else query


def device_device_group_join(query, device_group_name: str, device_group_id: int):
    if device_group_id or device_group_name:
        return query.join(
            models.device_device_group_association,
            models.Device.id == models.device_device_group_association.c.device_id,
        ).join(
            models.DeviceGroup,
            models.DeviceGroup.id
            == models.device_device_group_association.c.device_group_id,
        )
    else:
        return query


def get_measurements_with_same_measurement_group_uuid(measurement_id: int):
    """
    Given a measurement_id for a measurement that is part of a set of measurements that are grouped
    by a `measurement_group_uuid` uuid4 value, return a query that finds the `measurement_id`
    and `measurement_type` for each measurement in this group.
    """
    # Find the measurement_group_uuid and device_id first.
    # Filtering by only the measurement_group_uuid in the main
    # query makes it too slow.
    pre_query = models.Measurement.query.with_entities(
        models.Measurement.test_meta["test_station_metadata"][
            "measurement_group_uuid"
        ].label("measurement_group_uuid"),
        models.Measurement.device_id,
    ).filter(models.Measurement.id == measurement_id)
    measurement_group_uuid, device_id = pre_query.one_or_none()
    if measurement_group_uuid is None:
        raise ValueError(
            "measurement_group_uuid not present in the test_station_metadata. A UUID is required for this analysis."
        )
    measurement_query = (
        models.Measurement.query.with_entities(
            models.Measurement.id.label("measurement_id"),
            models.Measurement.type.label("measurement_type"),
        )
        .filter(models.Measurement.device_id == device_id)
        .filter(
            models.Measurement.test_meta["test_station_metadata"][
                "measurement_group_uuid"
            ].as_string()
            == measurement_group_uuid
        )
    )
    return measurement_query


def get_latest_por_analyses_for_subdie_id(subdie_id: int):
    latest_por_per_wafer_id_subquery = (
        models.Analysis.query.join(
            models.Subdie, models.Analysis.subdie_id == models.Subdie.id
        )
        .filter(models.Subdie.id == subdie_id)
        .filter(models.Analysis.is_bad.is_(False))
        .filter(models.Analysis.is_por.is_(True))
        .with_entities(
            models.Analysis.wafer_id.label("wafer_id"),
            func.max(models.Analysis.id).label("analysis_id"),
        )
        .group_by(models.Analysis.wafer_id)
        .subquery()
    )

    query = query = (
        models.Analysis.query.join(
            models.Subdie, models.Analysis.subdie_id == models.Subdie.id
        )
        .outerjoin(
            latest_por_per_wafer_id_subquery,
            models.Analysis.id == latest_por_per_wafer_id_subquery.c.analysis_id,
        )
        .filter(models.Subdie.id == subdie_id)
        .filter(models.Analysis.is_bad.is_(False))
        .filter(
            or_(
                latest_por_per_wafer_id_subquery.c.analysis_id.isnot(None),
                and_(
                    models.Analysis.is_latest.is_(True),
                    models.Analysis.is_por.is_(False),
                    models.Analysis.wafer_id.not_in(
                        select(latest_por_per_wafer_id_subquery.c.wafer_id)
                    ),
                ),
            )
        )
        .order_by(
            models.Analysis.timestamp.desc(),
        )
        .distinct()
    )
    return query


def get_latest_por_analyses_for_subassembly_id(subassembly_id: int):
    run_analyses = (
        models.Analysis.query.join(models.Run, models.Analysis.run_id == models.Run.id)
        .join(models.Measurement, models.Run.id == models.Measurement.run_id)
        .join(
            models.Subassembly,
            models.Measurement.subassembly_id == models.Subassembly.id,
        )
        .filter(models.Subassembly.id == subassembly_id)
        .filter(models.Analysis.is_bad.is_(False))
        .filter(
            or_(models.Analysis.is_latest.is_(True), models.Analysis.is_por.is_(True))
        )
        .distinct()
    )

    measurement_analyses = (
        models.Analysis.query.join(
            models.Subassembly, models.Analysis.subassembly_id == models.Subassembly.id
        )
        .filter(models.Subassembly.id == subassembly_id)
        .filter(models.Analysis.is_bad.is_(False))
        .filter(
            or_(models.Analysis.is_latest.is_(True), models.Analysis.is_por.is_(True))
        )
        .distinct()
    )
    return run_analyses.union(measurement_analyses).order_by(
        nullsfirst(models.Analysis.measurement_id), models.Analysis.id.desc()
    )


def _get_da1_analyses(
    die_id: int,
    dataset_id: int,
    function_name: str = "",
    run_ids: list = [],
    device_group_names: list = [],
) -> list[models.Analysis]:
    query = (
        models.Analysis.query.join(
            models.measurement_analysis_association,
            models.Analysis.id == models.measurement_analysis_association.c.analysis_id,
        )
        .join(
            models.Measurement,
            models.measurement_analysis_association.c.measurement_id
            == models.Measurement.id,
        )
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Device, models.Measurement.device_id == models.Device.id)
        .join(
            models.device_device_group_association,
            models.Device.id == models.device_device_group_association.c.device_id,
        )
        .join(
            models.DeviceGroup,
            models.device_device_group_association.c.device_group_id
            == models.DeviceGroup.id,
        )
        .join(
            models.measurement_dataset_association,
            models.Measurement.id
            == models.measurement_dataset_association.c.measurement_id,
        )
        .join(
            models.DataSet,
            models.measurement_dataset_association.c.data_set_id == models.DataSet.id,
        )
        .filter(models.Analysis.is_bad.is_(False))
        .filter(models.Analysis.is_latest.is_(True))
        .filter(models.Die.id == die_id)
        .filter(models.DataSet.id == dataset_id)
    )

    if not run_ids == []:
        query = query.join(
            models.Run, models.Measurement.run_id == models.Run.id
        ).filter(models.Run.id.in_(run_ids))

    if function_name:
        query = query.filter(models.Analysis.function_name == function_name)

    if device_group_names:
        query = query.filter(models.DeviceGroup.name.in_(device_group_names))

    return query.all()


def get_da1_analysis_details(
    analyses: list[models.Analysis], cell_meta_keys: list[str], run_ids: list[int]
) -> pd.DataFrame:
    analysis_ids = [analysis.id for analysis in analyses]

    query = (
        models.Analysis.query.join(
            models.measurement_analysis_association,
            models.Analysis.id == models.measurement_analysis_association.c.analysis_id,
        )
        .join(
            models.Measurement,
            models.measurement_analysis_association.c.measurement_id
            == models.Measurement.id,
        )
        .join(models.Device, models.Measurement.device_id == models.Device.id)
        .join(
            models.device_device_group_association,
            models.Device.id == models.device_device_group_association.c.device_id,
        )
        .join(
            models.DeviceGroup,
            models.device_device_group_association.c.device_group_id
            == models.DeviceGroup.id,
        )
        .join(models.Cell, models.Device.cell_id == models.Cell.id)
        .join(models.Mask, models.Cell.mask_id == models.Mask.id)
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Wafer, models.Die.wafer_id == models.Wafer.id)
        .join(models.Lot, models.Wafer.lot_id == models.Lot.id)
        .filter(models.Analysis.id.in_(analysis_ids))
    )

    data_model_columns = [
        models.Mask.id.label("mask_id"),
        models.Measurement.id.label("measurement_id"),
        models.Measurement.type.label("measurement_type_name"),
        models.Die.id.label("die_id"),
        models.Die.x.label("die_x"),
        models.Die.y.label("die_y"),
        models.Wafer.name.label("wafer_id"),
        models.Lot.name.label("lot_id"),
        models.Cell.name.label("device_id"),
        models.DeviceGroup.name.label("device_group_id"),
    ]

    if not run_ids == []:
        query = query.join(
            models.Run, models.Measurement.run_id == models.Run.id
        ).filter(models.Run.id.in_(run_ids))
        data_model_columns = data_model_columns + [models.Run.id.label("run_id")]

    temperature_meta = [
        models.Measurement.test_meta["test_run"]["temperature_k"].label("temperature_k")
    ]

    timestamp_meta = [
        models.Measurement.test_meta["test_run"]["run_timestamp"].label("run_timestamp")
    ]

    device_metadata = []
    for key in cell_meta_keys:
        device_metadata.append(models.Cell.meta[key].label(key))

    query_columns = (
        data_model_columns + temperature_meta + device_metadata + timestamp_meta
    )

    query = query.with_entities(*query_columns).all()

    return pd.DataFrame(query)


def keep_latest_measurement(df):
    """
    For each unique group of 'wafer_id', 'die', 'device_group_id', 'temperature_k', and 'device_id',
    print the 'measurement_id' for each group and keep only the row with the latest 'run_timestamp'.

    Parameters:
    - df (pd.DataFrame): The input dataframe containing the data.

    Returns:
    - pd.DataFrame: A dataframe with only the latest 'run_timestamp' row for each unique group.
    """

    # Define the grouping columns
    group_by_columns = [
        "wafer_id",
        "die",
        "device_group_id",
        "temperature_k",
        "device_id",
    ]

    # Group by the columns and process each group
    # for name, group in df.groupby(group_by_columns):
    # print(f"\nGroup: {dict(zip(group_by_columns, name))}")
    # print("Measurement IDs for this group:")
    # print(group[["measurement_id", "run_timestamp"]].drop_duplicates())

    # Get the measurement with the latest timestamp
    # latest_row = group.loc[group["run_timestamp"].idxmax()]

    # print(
    #     f"\nKeeping the latest measurement for this group (Measurement ID: {latest_row['measurement_id']}):"
    # )
    # print(latest_row[["measurement_id", "run_timestamp"]])
    # print("=" * 50)  # Just a separator for clarity

    # Now keep only the latest measurement for each group
    df_latest = df.loc[df.groupby(group_by_columns)["run_timestamp"].idxmax()]

    return df_latest


def get_da1_data(
    die_id,
    dataset_id,
    function_name,
    cell_meta_keys,
    keep_only_latest_meas=True,
    run_ids=[],
    device_group_names=[],
):
    analyses = _get_da1_analyses(
        die_id, dataset_id, function_name, run_ids, device_group_names
    )

    df_list = []
    for analysis in analyses:
        if any(isinstance(val, list) for val in analysis.output.values()):
            # Case 1: Expand lists into multiple rows
            # Create a DataFrame directly from the dictionary, expanding lists as rows
            df_analysis = pd.DataFrame(analysis.output)
        else:
            # Case 2: Single-row data
            # Create a DataFrame with a single row using index=[0]
            df_analysis = pd.DataFrame(analysis.output, index=[0])
        measurement_id = analysis.measurement_id
        df_analysis["measurement_id"] = measurement_id
        df_list.append(df_analysis)

    # Filter out DataFrames that are empty or have all-NA columns
    filtered_df_list = [
        df.dropna(axis=1, how="all")
        for df in df_list
        if not df.empty and df.dropna(how="all").shape[1] > 0
    ]

    if filtered_df_list:
        # Concatenate the filtered DataFrames
        da1_output_df = pd.concat(filtered_df_list, axis=0, ignore_index=True)
    else:
        # If no valid DataFrames, raise an error
        raise ValueError(f"Empty DataFrame for die_id: {die_id}")

    da1_analysis_details_df = get_da1_analysis_details(
        analyses, cell_meta_keys, run_ids
    )

    if not da1_analysis_details_df.empty:
        da1_analysis_details_df["die"] = list(
            zip(da1_analysis_details_df["die_x"], da1_analysis_details_df["die_y"])
        )

    if not da1_output_df.empty:
        # Merge the analysis data with the details DataFrame
        da1_data_df = da1_output_df.merge(
            da1_analysis_details_df,
            on="measurement_id",
            how="left",
            suffixes=("_drop", ""),
        )

        if keep_only_latest_meas:
            # Now keep only the latest measurements
            da1_data_df = keep_latest_measurement(da1_data_df)

        else:
            # print("Keeping all Measurements")
            da1_data_df

    return da1_data_df, analyses
