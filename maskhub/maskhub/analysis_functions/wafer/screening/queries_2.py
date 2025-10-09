from typing import Sequence, Union, Tuple

import pandas as pd
from sqlalchemy import or_
from sqlalchemy.orm import Query

from maskhub import models
from maskhub.entities.testsite.utils import wafermap_to_coordinates

# --------------------------------------------------------------------------- #
# Types
# --------------------------------------------------------------------------- #
AnalysisRow = Tuple[
    int,            # run_id
    int, int,       # die.x, die.y
    str,            # circuit_name OR cell_name [device name]
    str,            # device_group
    Union[float, str, bool, int],  # value column
    ...             # optional parameter columns
]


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
    *,
    wafer_id: int,
    run_ids: Sequence[int],
    names: Sequence[str],
    analyses: Sequence[str],
    value: str,
    parameters: Sequence[str] | None = None,
) -> list[AnalysisRow]:
    """
    Fetch latest (non-POR, non-bad) analyses for the specified wafer.

    The query is executed immediately; the returned value is a list of
    tuples suitable for direct iteration or DataFrame construction.

    Parameters
    ----------
    wafer_id
        ID of the wafer to inspect.
    run_ids
        Run IDs to include (IN filter). Must be non-empty.
    names
        Cell or DeviceGroup names to filter by; ignored when
        `analyses == ["circuit_loss"]`.
    analyses
        Analysis function names to include (IN filter). Must be non-empty.
    value
        JSON key in `Analysis.output` whose scalar value becomes the
        sixth column in the result set.
    parameters
        Optional extra JSON keys (also taken from `Analysis.output`)
        to append as additional columns.

    Returns
    -------
    list[AnalysisRow]
    """
    if not run_ids:
        raise ValueError("'run_ids' cannot be empty")
    if not analyses:
        raise ValueError("'analyses' cannot be empty")

    parameters = list(parameters or [])

    # ------------------------------------------------------------------ #
    # Base query shared by both paths
    # ------------------------------------------------------------------ #
    query: Query = (
        models.Wafer.query
        .join(models.Die)
        .join(models.Measurement)
        .join(models.Run)
        .join(models.Device)
        .join(models.Cell)
        .join(models.device_device_group_association)
        .join(models.DeviceGroup)
        .filter(models.Analysis.function_name.in_(analyses))
        .filter(models.Run.id.in_(run_ids))
        .filter(models.Analysis.is_bad.is_(False))
        .filter(models.Analysis.is_por.is_(False))
        .filter(models.Analysis.is_latest.is_(True))
        .filter(models.Wafer.id == wafer_id)
    )

    # ------------------------------------------------------------------ #
    # Path-specific join to Analysis
    # ------------------------------------------------------------------ #
    if analyses == ["circuit_loss"]:
        # direct FK path
        query = query.join(
            models.Analysis, models.Analysis.die_id == models.Die.id
        )
        extra_cols = (models.Analysis.output["circuit_name"],)
    else:
        # through measurement–analysis association
        m2a = models.measurement_analysis_association
        query = (
            query.join(m2a)
            .join(models.Analysis, m2a.c.analysis_id == models.Analysis.id)
            .filter(
                or_(
                    models.Cell.name.in_(names),
                    models.DeviceGroup.name.in_(names),
                )
            )
        )
        extra_cols = (models.Cell.name,)

    # ------------------------------------------------------------------ #
    # Final projection
    # ------------------------------------------------------------------ #
    dynamic_json_cols = [models.Analysis.output[value]]
    dynamic_json_cols += [models.Analysis.output[p] for p in parameters]

    query = query.with_entities(
        models.Run.id,
        models.Die.x,
        models.Die.y,
        # TODO: why extra_cols become device name should not device name has
        # explicit device name?
        *extra_cols,
        models.DeviceGroup.name,
        *dynamic_json_cols,
    )

    # Execute immediately and return the rows
    return query.all()


def wafer_analysis_aggregation(
    wafer_id,
    run_ids,
    device_info,
    parameter_keys=None
):
    # TODO: why device_info name should be a list?
    if not isinstance(device_info["name"], list):
        names = [device_info["name"]]
    else:
        names = device_info["name"]
    analysis_meta = get_wafer_analyses(
        wafer_id=wafer_id,
        run_ids=run_ids,
        names=names,
        # TODO: why analyses should be a list here?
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
