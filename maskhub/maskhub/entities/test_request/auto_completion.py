import logging
import json

from maskhub import models
from maskhub.core.auth.startup import get_current_user
from maskhub.core.upsert import upsert
from maskhub.core.associations import associate_dependents_to_reference_model
from maskhub.entities.data_set.measurement_operations import (
    add_measurements_to_dataset,
    remove_measurements_from_dataset,
    get_dataset_measurements_query,
)
from maskhub.core.cloud_jobs.tracking import _get_lambda_user_id

from typing import List, Dict, Tuple, Any, Mapping, Optional
from sqlalchemy.orm import joinedload
from sqlalchemy import text, func
import pandas as pd
from flask import has_request_context, request

logger = logging.getLogger(__name__)

DIE_DEVICE_HEURISTIC_THRESHOLD = 0.0


def _normalize_emc(emc) -> list[list[Any]]:
    """
    Normalize run.expected_material_counts into a list of 4-tuples/lists:
      [wafer_id, x, y, count]
    Accepts:
      - Python list-of-lists (preferred)
      - JSON string
      - list of dicts with keys similar to: wafer/wafer_id/wafer_name, x/die_x, y/die_y, count/measurement_count/n
    """
    if emc is None:
        return []
    if isinstance(emc, str):
        try:
            emc = json.loads(emc)
        except Exception:
            return []

    norm = []
    for row in emc:
        if isinstance(row, dict):
            wafer = row.get("wafer_id") or row.get("wafer") or row.get("wafer_name")
            x = row.get("x", row.get("die_x"))
            y = row.get("y", row.get("die_y"))
            cnt = row.get("count", row.get("measurement_count", row.get("n")))
            if wafer is None or x is None or y is None or cnt is None:
                continue
            norm.append([wafer, x, y, cnt])
        else:
            # assume list/tuple like [wafer, x, y, count]
            try:
                wafer, x, y, cnt = row[:4]
            except Exception:
                continue
            norm.append([wafer, x, y, cnt])
    return norm


def get_measured_materials(test_request: models.TestRequest) -> Dict[str, int]:
    per_run_count = func.count(models.Measurement.id)
    max_over = func.max(per_run_count).over(partition_by=[models.Wafer.name, models.Die.x, models.Die.y]).label("max_count")

    # gets the largest number of measurements in a given run for each wafer die.
    q = (
        models.db.session.query(
            models.Wafer.name.label("wafer"),
            models.Die.x.label("x"),
            models.Die.y.label("y"),
            max_over,
        )
        .select_from(models.Measurement)
        .join(models.Run, models.Measurement.run_id == models.Run.id)
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Wafer, models.Die.wafer_id == models.Wafer.id)
        .filter(models.Run.test_request_id == test_request.id)
        .group_by(models.Run.id, models.Wafer.name, models.Die.x, models.Die.y)
        .distinct(models.Wafer.name, models.Die.x, models.Die.y)
    )

    rows = q.all()
    return {f"{w}_{int(x)}_{int(y)}": int(max_cnt) for (w, x, y, max_cnt) in rows}


def get_required_materials(test_request: models.TestRequest) -> dict[str, int]:
    """
    Return a dict mapping "wafer_x_y": measurement_count from a given test request.
    Combines counts from:
      - run_request_materials: counts derived from associated runs
      - test_request_materials: materials from test_request.meta that use a placeholder for count

    If a material exisits in both run_request_materials count is prioritized
    """
    run_request_materials = get_run_materials(test_request)
    test_request_materials = get_test_request_materials(test_request)
    # Start with run_request_materials (these take priority)
    required_materials = dict(run_request_materials)

    # Add any keys from test_request_materials that aren't already in required_materials
    for key, count in test_request_materials.items():
        if key not in required_materials:
            logger.info(f"Adding material {key} to required materials not yet included from run defined materials")
            required_materials[key] = count
    return required_materials


def get_run_materials(test_request: models.TestRequest):
    # construct a dict of wafer_diex_diey: measurement count
    run_request_materials: dict[str, int] = {}
    for run in test_request.runs:
        emc = _normalize_emc(getattr(run, "expected_material_counts", None))
        for wafer, x, y, cnt in emc:
            try:
                wafer_s = str(wafer).strip()
                x_i = int(x)
                y_i = int(y)
                cnt_i = int(cnt)
            except Exception:
                continue  # skip malformed rows

            key = f"{wafer_s}_{x_i}_{y_i}"
            # Keep the largest count if seen multiple times
            prev = run_request_materials.get(key)
            if prev is None or cnt_i > prev:
                run_request_materials[key] = cnt_i

    return run_request_materials


def get_test_request_materials(test_request: models.TestRequest):
    materials = {}

    material_details = test_request.meta["form_data"]["material_details"]

    wafer_ids = [w.strip() for w in material_details["wafer_id"].split(",") if w.strip()]

    die_selection = json.loads(material_details["die_selection"])
    for die in die_selection.get("value", []):
        if die.get("selected"):
            x = int(die["x"])
            y = int(die["y"])
            for wafer in wafer_ids:
                key = f"{wafer}_{x}_{y}"
                # using a placeholder value for test request materials
                materials[key] = 1

    return materials


def compare_material_counts(tested_materials: Dict[str, int], required_materials: Dict[str, int]) -> bool:
    missing_materials: Dict[str, int] = {}
    if required_materials:
        for key, req_cnt in required_materials.items():
            tested_cnt = int(tested_materials.get(key, 0))
            if tested_cnt < int(req_cnt):
                missing_materials[key] = int(req_cnt) - tested_cnt

    logger.debug(f"found tested material counts {tested_materials}")
    logger.debug(f"found requried material counts {required_materials}")
    logger.info(f"missing counts {missing_materials}")

    return len(missing_materials) == 0


def validate_expected_material_counts(test_request: models.TestRequest, unique_materials_measured):
    """
    helper funciton to validate that the materials in the test_request
    have been measured at least once
    """
    tested_materials = get_measured_materials(test_request)
    required_materials = get_required_materials(test_request)
    return compare_material_counts(tested_materials, required_materials)


def get_all_measurements_of_test_request(
    test_request: models.TestRequest,
) -> List[models.Measurement]:
    """
    Return all Measurements belonging to the given TestRequest,
    eager-loading their HeuristicResult
    """
    if not test_request or not getattr(test_request, "id", None):
        raise ValueError("A persisted TestRequest instance is required")

    q = (
        models.Measurement.query.join(models.Run, models.Measurement.run_id == models.Run.id)
        .filter(models.Run.test_request_id == test_request.id)
        .options(joinedload(models.Measurement.heuristic_results))
        .order_by(models.Measurement.timestamp.asc(), models.Measurement.id.asc())
    )
    return q.all()


def get_measurements_and_heuristics_for_test_request(
    test_request: models.TestRequest,
) -> Tuple[List[models.Measurement], Dict[int, List[models.HeuristicResult]]]:
    """
    Convenience wrapper that also returns a {measurement_id: [HeuristicResult, ...]} map.
    Heuristic results are already eager-loaded by the query above.
    """
    measurements = get_all_measurements_of_test_request(test_request)
    heuristics_by_measurement: Dict[int, List[models.HeuristicResult]] = {m.id: list(m.heuristic_results) for m in measurements}
    return measurements, heuristics_by_measurement


def heuristic_check(
    top_measurements: List[Mapping],
    heuristic_threshold: float = DIE_DEVICE_HEURISTIC_THRESHOLD,
) -> Tuple[bool, Dict[str, Dict[str, Any]]]:
    top_measurement_df = pd.DataFrame(top_measurements)

    # grouping by die_id device_id and aggregating all heuristics related to each measurement
    measurements_heuristics_df = (
        top_measurement_df.groupby(["die_id", "device_id", "measurement_id"], dropna=False)
        .agg(passed_measurement_count=("heuristic_pass_rate", "mean"))
        .reset_index()
    )
    logger.info("Heuristic check for devices: %s", measurements_heuristics_df["passed_measurement_count"].to_json(orient="records"))
    # calculate the measurement's total pass
    measurements_heuristics_df["measurement_pass"] = measurements_heuristics_df["passed_measurement_count"] == 1.0

    measurement_count = len(measurements_heuristics_df)
    passed_measurement_count = int(measurements_heuristics_df["measurement_pass"].sum())
    measuremnt_pass_rate = passed_measurement_count / measurement_count
    logger.info(f"measurement pass rate: {measuremnt_pass_rate}")

    # return True if percent of passed measurements meets heuristic_threshold
    return measuremnt_pass_rate >= heuristic_threshold


def get_top_test_request_measurements(test_request: models.TestRequest) -> List[Mapping]:
    """
    One row per (die_id, device_id) (top by heuristic sort) including die/wafer info.
    """
    if not test_request or not getattr(test_request, "id", None):
        raise ValueError("A persisted TestRequest instance is required")

    SQL = text("""
        SELECT DISTINCT ON (m.die_id, m.device_id)
            m.id AS measurement_id,
            m.die_id,
            m.device_id,
            m.type,
            COALESCE(SUM(CASE WHEN hr.success IS TRUE OR exception IS NOT NULL THEN 1 ELSE 0 END)::float
                    / NULLIF(COUNT(hr.id),0), 0.0) AS heuristic_pass_rate,
            COUNT(hr.id) AS heuristic_total,
            SUM(CASE WHEN hr.success IS TRUE OR exception IS NOT NULL THEN 1 ELSE 0 END) AS heuristic_pass_count,
            m.timestamp,
            d.x AS die_x,
            d.y AS die_y,
            w.name AS wafer_name
        FROM measurement AS m
        JOIN run AS r
        ON r.id = m.run_id
        LEFT JOIN heuristic_result AS hr
        ON hr.measurement_id = m.id
        JOIN die AS d
        ON d.id = m.die_id
        JOIN wafer AS w
        ON w.id = d.wafer_id
        WHERE r.test_request_id = :tr_id
        GROUP BY
        m.id, m.die_id, m.device_id, m.type,
        d.x, d.y, w.name
        ORDER BY
        m.die_id, m.device_id,
        heuristic_pass_rate DESC, heuristic_pass_count DESC, m.timestamp DESC;
        """)
    return models.db.session.execute(SQL, {"tr_id": test_request.id}).mappings().all()


def publish_dataset(test_request: models.TestRequest, name: str, measurement_list: Optional[list] = None) -> list[models.Measurement]:
    project_id = test_request.mask.project_id
    if has_request_context() and request.referrer:
        owner_id = get_current_user().id
    else:
        owner_id = _get_lambda_user_id()
    dataset = upsert(
        models.DataSet,
        {"name": name, "project_id": project_id, "owner_id": owner_id},
        "name",
        "project_id",
    )

    association_rows = [{"dependent_model": models.TestRequest, "dependent_ids": [test_request.id]}]
    associate_dependents_to_reference_model(dataset, association_rows)

    try:
        if measurement_list is None:
            top_measurement_rows = get_top_test_request_measurements(test_request)  # returns list of mappings
            if top_measurement_rows:
                measurement_list = [row["measurement_id"] for row in top_measurement_rows if "measurement_id" in row]
            else:
                logger.warning(f"No top measurements found for test_request:{test_request.id}")
                measurement_list = []

        existing_measurements = [
            measurement.id for measurement in get_dataset_measurements_query(dataset.id, filter_by_study_meta_keys=False).all()
        ]
        remove_measurements_from_dataset(dataset, set(existing_measurements))
        add_measurements_to_dataset(measurement_list, dataset, api=True)
        models.db.session.commit()
    except Exception:
        logger.exception(f"Failed to automatically promote top measurements for test_request:{test_request.id}")
