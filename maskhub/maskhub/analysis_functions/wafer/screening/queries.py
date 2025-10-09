import pandas as pd
from maskhub import models
from maskhub.entities.testsite.utils import wafermap_to_coordinates
from sqlalchemy import or_


def get_wafer_testsite_dies(wafer_id: int) -> list:
    wafer_mask = (
        models.Mask.query.join(models.Cell)
        .join(models.Device)
        .join(models.Measurement)
        .join(models.Die)
        .join(models.Wafer)
        .filter(models.Wafer.id == wafer_id)
        .distinct()
        .first()
    )
    if wafer_mask is None:
        return None
    else:
        testsite = wafer_mask.testsite
        return wafermap_to_coordinates(testsite)


def get_measurement_analysis_details(
    wafer_id: int,
    names: list[str],
    analysis_function_name: str,
    run_ids: list[int]
):
    device_level_measurements = (
        models.Die.query.join(models.Wafer)
        .join(models.Measurement)
        .join(models.Device)
        .join(models.Cell)
        .join(models.Run)
        .filter(models.Wafer.id == wafer_id)
        .filter(models.Run.id.in_(run_ids))
        .filter(models.Cell.name.in_(names))
        .with_entities(models.Die.x, models.Die.y)
        .distinct()
        .all()
    )

    die_level_measurements = (
        models.Die.query.join(models.Wafer)
        .join(models.Measurement)
        .join(models.Device)
        .join(models.Cell)
        .join(models.Run)
        .filter(models.Wafer.id == wafer_id)
        .filter(models.Run.id.in_(run_ids))
        .filter(models.DeviceGroup.name.in_(names))
        .with_entities(models.Die.x, models.Die.y)
        .distinct()
        .all()
    )

    device_level_analyses = (
        models.Die.query.join(models.Wafer)
        .join(models.Measurement)
        .join(models.Device)
        .join(models.Cell)
        .join(models.Run)
        .join(
            models.measurement_analysis_association,
            models.measurement_analysis_association.c.measurement_id == models.Measurement.id
        )
        .join(
            models.Analysis,
            models.measurement_analysis_association.c.analysis_id == models.Analysis.id
        )
        .filter(models.Wafer.id == wafer_id)
        .filter(models.Analysis.function_name == analysis_function_name)
        .filter(models.Run.id.in_(run_ids))
        .filter(models.Cell.name.in_(names))
        .with_entities(models.Die.x, models.Die.y)
        .distinct()
        .all()
    )

    die_level_analyses = (
        models.Die.query.join(models.Wafer)
        .join(models.Measurement)
        .join(models.Device)
        .join(models.Cell)
        .join(models.Run)
        .join(models.Analysis, models.Die.id == models.Analysis.die_id)
        .filter(models.Wafer.id == wafer_id)
        .filter(models.Analysis.function_name == analysis_function_name)
        .filter(models.Run.id.in_(run_ids))
        .filter(models.DeviceGroup.name.in_(names))
        .with_entities(models.Die.x, models.Die.y)
        .distinct()
        .all()
    )

    measurement_dies = set(device_level_measurements + die_level_measurements)
    analyses_dies = set(device_level_analyses + die_level_analyses)

    all_dies = get_wafer_testsite_dies(wafer_id)
    all_dies_df = pd.DataFrame(all_dies, columns=["x", "y"])
    if not measurement_dies:
        measurement_dies_df = pd.DataFrame(
            columns=["x", "y", "has_measurement"]
        )
    else:
        measurement_dies_df = pd.DataFrame(measurement_dies)
        measurement_dies_df["has_measurement"] = True

    if not analyses_dies:
        analyses_dies_df = pd.DataFrame(columns=["x", "y", "has_analysis"])
    else:
        analyses_dies_df = pd.DataFrame(analyses_dies)
        analyses_dies_df["has_analysis"] = True

    measurement_with_all_df = all_dies_df.merge(
        measurement_dies_df, how="outer")
    measurement_with_all_df["has_measurement"] = (
        measurement_with_all_df.has_measurement.fillna(False)
    )
    df_has_data = measurement_with_all_df.merge(analyses_dies_df, how="outer")
    df_has_data["has_analysis"] = df_has_data.has_analysis.fillna(False)

    # temp fix for circuit loss function
    if analysis_function_name == "circuit_loss":
        df_has_data["has_measurement"] = True
        df_has_data["has_analysis"] = True
    return df_has_data


def get_wafer_analyses(
    wafer_id: int,
    run_ids: list[int],
    names: list[str],
    analyses: list,
    value: str,
    parameters=False
):
    if analyses[0] == "circuit_loss":
        analysis_meta = (
            models.Wafer.query.join(models.Die)
            .join(models.Measurement)
            .join(models.Run)
            .join(models.Device)
            .join(models.Cell)
            .join(models.device_device_group_association)
            .join(models.DeviceGroup)
            .join(models.Analysis, models.Analysis.die_id == models.Die.id)
            .filter(models.Analysis.function_name.in_(analyses))
            .filter(models.Run.id.in_(run_ids))
            .filter(models.Analysis.is_bad.is_(False))
            # change to true when we have flag mark functionality
            .filter(models.Analysis.is_por.is_(False))
            .filter(models.Analysis.is_latest.is_(True))
            .filter(models.Wafer.id == wafer_id)
            .with_entities(
                models.Run.id,
                models.Die.x,
                models.Die.y,
                models.Analysis.output["circuit_name"],
                models.DeviceGroup.name,
                models.Analysis.output[value],
                *(models.Analysis.output[parameter] for parameter in parameters) if parameters is not None else (),
            )
        )
    else:
        analysis_meta = (
            models.Wafer.query.join(models.Die)
            .join(models.Measurement)
            .join(models.Run)
            .join(models.Device)
            .join(models.Cell)
            .join(models.device_device_group_association)
            .join(models.DeviceGroup)
            .join(models.measurement_analysis_association)
            .join(
                models.Analysis,
                models.measurement_analysis_association.c.analysis_id == models.Analysis.id
            )
            .filter(models.Analysis.function_name.in_(analyses))
            .filter(models.Run.id.in_(run_ids))
            .filter(models.Analysis.is_bad.is_(False))
            # change to true when we have flag mark functionality
            .filter(models.Analysis.is_por.is_(False))
            .filter(models.Analysis.is_latest.is_(True))
            .filter(
                or_(
                    models.Cell.name.in_(names),
                    models.DeviceGroup.name.in_(names)
                )
            )
            .filter(models.Wafer.id == wafer_id)
            .with_entities(
                models.Run.id,
                models.Die.x,
                models.Die.y,
                models.Cell.name,
                models.DeviceGroup.name,
                models.Analysis.output[value],
                *(models.Analysis.output[parameter] for parameter in parameters) if parameters is not None else (),
            )
        )
    return analysis_meta.all()


def wafer_analysis_aggregation(
    wafer_id,
    run_ids,
    device_info,
    parameter_keys=None
):
    if not isinstance(device_info["name"], list):
        names = [device_info["name"]]
    else:
        names = device_info["name"]
    analysis_meta = get_wafer_analyses(
        wafer_id=wafer_id,
        run_ids=run_ids,
        names=names,
        analyses=[device_info["analysis"]],
        value=device_info["value"],
        parameters=parameter_keys,
    )
    if not analysis_meta:
        raise LookupError("Could not find any analysis matching the criteria.")
    query_df = pd.DataFrame(
        analysis_meta,
        columns=[
            "run_id",
            "die_x",
            "die_y",
            "device_name",
            "device_group_name",
            device_info["value"]
        ]
        + (parameter_keys if parameter_keys is not None else []),
    )
    return query_df
