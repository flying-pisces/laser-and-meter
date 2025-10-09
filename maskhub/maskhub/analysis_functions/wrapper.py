"""
Provides toolkit for simple conversion from analysis output to data model.
"""

import io
import json
import simplejson
from flask import current_app, has_request_context, request
from maskhub import counting, models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.hash import hash_input, hash_output
from maskhub.analysis_functions.run import optpkg_PCL_extraction
from maskhub.analysis_functions.utils.conversion import make_key_safe
from maskhub.analysis_functions.validators import validate_analysis
from maskhub.core.configs import VERSION
from maskhub.core.associations import associate_references_to_dependent_model
from maskhub.entities.analysis.decoder import NaNEncoder
from maskhub.entities.analysis.mes import push_chip_ranking_data_to_mes
from maskhub.entities.subassembly.psifau_binning import push_pcl_extraction_bins_to_mes
from maskhub.storage import store_analysis_file
from psycopg2.errors import ReadOnlySqlTransaction
from sqlalchemy import cast, insert, func, update, Integer
from sqlalchemy.exc import InternalError
from typing import Optional


def validate_analysis_function_result(result: AnalysisFunctionOutput):
    try:
        validate_and_commit_analysis(result)
    except InternalError as e:
        if isinstance(e.orig, ReadOnlySqlTransaction):
            models.db.session.rollback()
        else:
            raise


def validate_and_commit_analysis(result: AnalysisFunctionOutput, parameters: dict = {}, function_name: str = "") -> models.Analysis:
    result = result._asdict()

    if result.get("output", {}):
        result["output"] = json.loads(simplejson.dumps(result["output"], ignore_nan=True, cls=NaNEncoder))

    if result.get("meta", {}):
        result["meta"] = json.loads(simplejson.dumps(result["meta"], ignore_nan=True, cls=NaNEncoder))

    validate_analysis(result)

    summary_plot = result.pop("summary_plot")
    supplementary_plots = result.pop("supplementary_plots", {})

    if "report_contents" in result:
        report_contents = result.pop("report_contents", None)

    result["input_hash"] = hash_input(function_name, parameters)
    result["result_hash"] = hash_output(
        result["output"],
        result.get("meta"),
        supplementary_plots,
        summary_plot,
    )

    is_flagged = False
    if result.get("meta", {}).get("execution_flags", []):
        is_flagged = True

    if has_request_context():
        version = request.form.get("version") or str(VERSION)
        software_name = request.form.get("software_name") or "maskhub"
        is_api_submission = bool(request.form.get("function_name"))
    else:
        version = str(VERSION)
        software_name = "maskhub"
        is_api_submission = False

    analysis = models.Analysis(
        **result,
        function_name=function_name,
        summary_plot="",
        software_name=software_name,
        version=version,
        parameters=parameters,
        is_flagged=is_flagged,
        is_api_submission=is_api_submission,
    )

    if analysis.measurement_id:
        measurements = [analysis.measurement_id]
    elif analysis.wafer_id:
        _attempt_to_link_subdie_to_wafer_function(analysis)
    elif (analysis.subassembly_id or analysis.dataset_id or analysis.attachment_id) and not analysis.meta.get("measurement_ids"):
        # In absence of measurement ids in function output, do not riase an error as some subassembly..
        # ..based analysis might be high-level or meta analysis (July 2024 DSE-48)
        measurements = []
    else:
        measurements = list(set(analysis.meta.get("measurement_ids", [])))
        if not measurements and "analysis_ids" not in analysis.meta:
            raise ValueError("Could not find measurements to associate to analysis.")

    models.db.session.add(analysis)
    models.db.session.flush()

    _store_processed_data(analysis, result, report_contents)

    analysis.summary_plot = _get_summary_plot_file_path(analysis, summary_plot)

    if supplementary_plots:
        analysis.supplementary_plots = _get_supplementary_plots_file_mapping(analysis, supplementary_plots)

    models.db.session.add(analysis)
    models.db.session.commit()

    if analysis.subdie_id:
        push_chip_ranking_data_to_mes(analysis)

    if analysis.wafer_id:
        pass
    else:
        _add_measurements_to_analysis(measurements, analysis)

    reference_analyses = list(set(analysis.meta.get("analysis_ids", [])))
    association_rows = [{"reference_model": models.Analysis, "reference_ids": reference_analyses}]
    if reference_analyses:
        associate_references_to_dependent_model(analysis, association_rows)

    outdated_analyses_ids = _find_outdated_analyses(analysis)
    if outdated_analyses_ids:
        _mark_non_latest_analysis(outdated_analyses_ids)

    models.db.session.commit()
    counting.delete_cached(None, None, models.Analysis)

    if analysis.function_name == optpkg_PCL_extraction.__name__:
        try:
            push_pcl_extraction_bins_to_mes(analysis)
        except Exception:
            pass

    return analysis


def _mark_non_latest_analysis(analyses_ids: list[models.Analysis]):
    query = update(models.Analysis).values(is_latest=False).where(models.Analysis.id.in_(analyses_ids))
    models.db.session.execute(query)


def _add_measurements_to_analysis(measurements: list[models.Measurement], analysis: models.Analysis):
    insert_rows = [{"analysis_id": analysis.id, "measurement_id": measurement_id} for measurement_id in measurements]
    insert_statement = insert(models.measurement_analysis_association).values(insert_rows)
    models.db.session.execute(insert_statement)


def _attempt_to_link_subdie_to_wafer_function(analysis: models.Analysis) -> None:
    subdie_name = analysis.parameters.get("subdie_name")
    subdie = _get_subdie_for_wafer_id_via_measurements(analysis.wafer_id, subdie_name) or _get_subdie_for_wafer_id_via_project(
        analysis.wafer_id, subdie_name
    )
    if subdie:
        analysis.subdie_id = subdie.id
    else:
        current_app.logger.warning(f"Could not find subdie for given wafer, subdie combination: {analysis.wafer_id}, {subdie_name}.")


def _get_subdie_for_wafer_id_via_measurements(wafer_id: int, subdie_name: str):
    if subdie_name:
        subdie = (
            models.Subdie.query.join(models.Mask, models.Subdie.mask_id == models.Mask.id)
            .join(models.Cell, models.Mask.id == models.Cell.mask_id)
            .join(models.Device, models.Cell.id == models.Device.cell_id)
            .join(models.Measurement, models.Device.id == models.Measurement.device_id)
            .join(models.Die, models.Die.id == models.Measurement.die_id)
            .join(models.Wafer, models.Wafer.id == models.Die.wafer_id)
            .filter(models.Wafer.id == wafer_id)
            .filter(func.replace(models.Subdie.name, "\u200b", "") == subdie_name)
            .order_by(models.Mask.timestamp.desc())
        ).first()
        return subdie


def _get_subdie_for_wafer_id_via_project(wafer_id: int, subdie_name: str):
    if subdie_name:
        subdie = (
            models.Subdie.query.join(models.Mask)
            .join(models.Project)
            .join(models.Lot)
            .join(models.Wafer)
            .filter(models.Wafer.id == wafer_id)
            .filter(func.replace(models.Subdie.name, "\u200b", "") == subdie_name)
            .order_by(models.Mask.timestamp.desc())
        ).first()
        return subdie


def _store_processed_data(analysis: models.Analysis, result: dict, report_contents: io.BytesIO = None) -> None:
    if report_contents:
        report_contents.seek(0)
        store_analysis_file(analysis, "report_contents.xlsx", report_contents)
        analysis.has_report = True

    processed_data = io.BytesIO(json.dumps(result).encode("utf-8"))
    store_analysis_file(analysis, "analysis.json", processed_data)


def _get_summary_plot_file_path(analysis: models.Analysis, thumbnail: io.BytesIO) -> str:
    store_analysis_file(analysis, "summary.png", thumbnail)

    return "summary.png"


def _get_supplementary_plots_file_mapping(analysis: models.Analysis, plots: dict) -> dict:
    supplementary_plots = {}
    for key in plots:
        safe_key = make_key_safe(key)
        key_path = f"supplementary_plots/{safe_key}.png"
        store_analysis_file(analysis, key_path, plots[key])
        supplementary_plots[safe_key] = key_path

    return supplementary_plots


def _find_outdated_analyses(
    analysis: models.Analysis,
) -> Optional[list[models.Analysis]]:
    query = models.Analysis.query.filter(models.Analysis.function_name == analysis.function_name)

    if analysis.measurement_id:
        outdated_measurement_analyses = (
            query.filter(models.Analysis.id != analysis.id)
            .filter(models.Analysis.is_latest.is_(True))
            .filter(models.Analysis.measurement_id == analysis.measurement_id)
            .with_entities(models.Analysis.id)
            .all()
        )
        return [analysis.id for analysis in outdated_measurement_analyses]

    if analysis.die_id and analysis.parameters.get("run_id") and analysis.parameters.get("device_group_id"):
        outdated_die_run_device_group_analyses = (
            query.filter(models.Analysis.id != analysis.id)
            .filter(models.Analysis.is_latest.is_(True))
            .filter(models.Analysis.die_id == analysis.die_id)
            .filter(cast(models.Analysis.parameters["run_id"], Integer) == analysis.parameters.get("run_id"))
            .filter(models.Analysis.parameters["device_group_id"].astext == analysis.parameters.get("device_group_id"))
            .with_entities(models.Analysis.id)
            .all()
        )
        return [analysis.id for analysis in outdated_die_run_device_group_analyses]

    if analysis.die_id and analysis.parameters.get("dataset_id"):
        outdated_die_dataset_analyses_query = (
            query.filter(models.Analysis.die_id == analysis.die_id)
            .filter(models.Analysis.id != analysis.id)
            .filter(models.Analysis.is_latest.is_(True))
            .filter(cast(models.Analysis.parameters["dataset_id"], Integer) == analysis.parameters.get("dataset_id"))
        )
        if analysis.parameters.get("device_id"):
            outdated_die_dataset_analyses_query = outdated_die_dataset_analyses_query.filter(
                cast(models.Analysis.parameters["device_id"], Integer) == analysis.parameters.get("device_id")
            )
        outdated_die_dataset_analyses = outdated_die_dataset_analyses_query.with_entities(models.Analysis.id).all()

        return [analysis.id for analysis in outdated_die_dataset_analyses]

    if analysis.die_id and analysis.parameters.get("num_ports_in") and analysis.parameters.get("num_ports_out"):
        outdated_die_dataset_analyses = (
            query.filter(models.Analysis.die_id == analysis.die_id)
            .filter(models.Analysis.id != analysis.id)
            .filter(models.Analysis.is_latest.is_(True))
            .filter(cast(models.Analysis.parameters["num_ports_in"], Integer) == analysis.parameters.get("num_ports_in"))
            .filter(cast(models.Analysis.parameters["num_ports_out"], Integer) == analysis.parameters.get("num_ports_out"))
            .with_entities(models.Analysis.id)
            .all()
        )
        return [analysis.id for analysis in outdated_die_dataset_analyses]

    if analysis.die_id and analysis.parameters.get("circuit_id"):
        outdated_wafer_analyses = (
            query.filter(models.Analysis.die_id == analysis.die_id)
            .filter(models.Analysis.id != analysis.id)
            .filter(models.Analysis.is_latest.is_(True))
            .filter(cast(models.Analysis.parameters["circuit_id"], Integer) == analysis.parameters.get("circuit_id"))
            .with_entities(models.Analysis.id)
            .all()
        )
        return [analysis.id for analysis in outdated_wafer_analyses]

    if analysis.wafer_id and analysis.parameters.get("subdie_name"):
        outdated_wafer_analyses = (
            query.filter(models.Analysis.wafer_id == analysis.wafer_id)
            .filter(models.Analysis.id != analysis.id)
            .filter(models.Analysis.is_latest.is_(True))
            .filter(models.Analysis.parameters["subdie_name"].astext == analysis.parameters.get("subdie_name"))
            .with_entities(models.Analysis.id)
            .all()
        )
        return [analysis.id for analysis in outdated_wafer_analyses]

    if analysis.subassembly_id:
        outdated_subassembly_analyses = (
            query.filter(models.Analysis.subassembly_id == analysis.subassembly_id)
            .filter(models.Analysis.id != analysis.id)
            .filter(models.Analysis.is_latest.is_(True))
            .with_entities(models.Analysis.id)
            .all()
        )
        return [analysis.id for analysis in outdated_subassembly_analyses]

    if analysis.run_id:
        outdated_run_analyses = (
            query.filter(models.Analysis.run_id == analysis.run_id)
            .filter(models.Analysis.id != analysis.id)
            .filter(models.Analysis.is_latest.is_(True))
            .with_entities(models.Analysis.id)
            .all()
        )
        return [analysis.id for analysis in outdated_run_analyses]

    if analysis.dataset_id:
        outdated_dataset_analyses = (
            query.filter(models.Analysis.dataset_id == analysis.dataset_id)
            .filter(models.Analysis.id != analysis.id)
            .filter(models.Analysis.is_latest.is_(True))
            .with_entities(models.Analysis.id)
            .all()
        )
        return [analysis.id for analysis in outdated_dataset_analyses]

    if analysis.device_id:
        outdated_device_analyses = (
            query.filter(models.Analysis.device_id == analysis.device_id)
            .filter(models.Analysis.id != analysis.id)
            .filter(models.Analysis.is_latest.is_(True))
            .with_entities(models.Analysis.id)
            .all()
        )
        return [analysis.id for analysis in outdated_device_analyses]

    if analysis.device_group_id and analysis.parameters.get("run_id") and analysis.parameters.get("die_id"):
        outdated_device_group_analyses = (
            query.filter(models.Analysis.device_group_id == analysis.device_group_id)
            .filter(models.Analysis.id != analysis.id)
            .filter(models.Analysis.is_latest.is_(True))
            .filter(cast(models.Analysis.parameters["run_id"], Integer) == analysis.parameters.get("run_id"))
            .filter(cast(models.Analysis.parameters["die_id"], Integer) == analysis.parameters.get("die_id"))
            .with_entities(models.Analysis.id)
            .all()
        )
        return [analysis.id for analysis in outdated_device_group_analyses]

    if analysis.attachment_id:
        outdated_attachment_analyses = (
            query.filter(models.Analysis.attachment_id == analysis.attachment_id)
            .filter(models.Analysis.id != analysis.id)
            .filter(models.Analysis.is_latest.is_(True))
            .with_entities(models.Analysis.id)
            .all()
        )
        return [analysis.id for analysis in outdated_attachment_analyses]
