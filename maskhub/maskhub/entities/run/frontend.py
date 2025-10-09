"""
Endpoints related to working with Runs
"""

import hashlib
import json
from collections import defaultdict
from botocore.exceptions import ClientError
from flask import url_for, jsonify, redirect, render_template, request, flash, send_file
from flask_wtf import FlaskForm
from maskhub import minimap, models, cache, storage
from maskhub.analysis_functions import (
    get_maaf_measurement_table,
    trigger_manifest_configured_die_run_device_group_analysis_by_run_id,
)
from maskhub import joins
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.counting import delete_cached
from maskhub.entities import spec
from maskhub.analysis_functions import trigger_automatic_analysis_function_job
from maskhub.entities.run import runfile_parser
from maskhub.entities.run.marking import run_mark_bad, run_mark_por, run_unmark_flags
from maskhub.entities.run.forms import MergeRunsForm, ConfirmMergeRunsForm, get_quality_flag_form
from maskhub.entities.measurement.frontend import load_analysis_data
from maskhub.heuristics import trigger_run_heuristics_job
from sqlalchemy import update, delete, func, text
from sqlalchemy.orm import Load, joinedload


XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

QUALITY_FLAGS = dict(
    hw_degrading="HW Degrading",
    hw_malfunction="HW Malfunction",
    psiqtest_software="PsiQTest Software",
    operation="Operation",
    environmental="Environmental",
    other="Other",
)


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule("/runs/merge", view_func=runs_merge, methods=["GET", "POST"])
        bp.add_url_rule(
            "/runs/<int:run_id>/heuristics",
            endpoint="run_heuristics",
            view_func=trigger_run_heuristics_job,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/runs/<int:run_id>/minimap",
            endpoint="run_minimap",
            view_func=run_minimap,
        )
        bp.add_url_rule(
            "/runs/<int:run_id>/runfile",
            endpoint="run_runfile",
            view_func=run_runfile,
        )
        bp.add_url_rule(
            "/runs/<int:run_id>/retest_runfile",
            endpoint="retest_run_runfile",
            view_func=retest_run_runfile,
        )
        bp.add_url_rule(
            "/runs/<int:run_id>/maps",
            endpoint="run_maps",
            view_func=run_maps,
        )
        bp.add_url_rule(
            "/runs/<int:run_id>/wafermap_devices",
            endpoint="run_wafermap_devices",
            view_func=run_wafermap_devices,
        )
        bp.add_url_rule(
            "/runs/<int:run_id>/runfile_hash",
            endpoint="run_runfile_hash",
            view_func=run_runfile_hash,
        )
        bp.add_url_rule(
            "/runs/<int:run_id>/runfile_counts",
            endpoint="run_runfile_counts",
            view_func=run_runfile_counts,
        )
        bp.add_url_rule(
            "/runs/<int:run_id>/mark_por",
            endpoint="run_mark_por",
            view_func=run_mark_por,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/runs/<int:run_id>/mark_bad",
            endpoint="run_mark_bad",
            view_func=run_mark_bad,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/runs/<int:run_id>/unmark_flags",
            endpoint="run_unmark_flags",
            view_func=run_unmark_flags,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/runs/<int:run_id>/trigger_specs",
            endpoint="run_trigger_specs",
            view_func=trigger_specs,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/runs/<int:run_id>/change_cryo_status", endpoint="run_change_cryo_status", view_func=change_cryo_status, methods=["POST"]
        )
        bp.add_crud_class(RunCrud)


class RunOverviewTab(tabs.OverviewTab):
    """Overview tab for runs"""

    def get_cards(self):
        """Define all the cards which make up the tab"""
        yield cards.Card(
            "run/heartbeat_preview.html",
            self.load_last_heartbeat,
            visibility_key="heartbeats",
        )
        yield cards.Card("run/is_bad.html", visibility_key="is_bad")
        yield cards.Card("run/actions.html")
        yield cards.Card("run/test_quality_flag.html")
        yield cards.AsyncCard(
            "run/granular_measurement_tracking.html",
            self.load_die_measurement_counts,
            "measurement_tracking",
            visibility_key="expected_material_counts",
        )
        yield cards.AsyncCard("run/quality/summary.html", self.load_stats, "quality")
        yield cards.AsyncCard("run/maaf/summary.html", self.load_stats, "maaf")
        yield cards.Card(
            "run/wafer_summary.html",
            self.load_wafers,
            empty="data.wafers",
            empty_message="No wafers found for this run.",
        )
        yield cards.InfiniteScrollCard(models.Measurement, load_analysis_data)

    def load_wafers(self, obj):
        """Load the wafers"""
        return dict(wafers=get_wafers(obj))

    def load_stats(self, obj):
        """Load the quality summary"""
        return dict(stats=get_stats(obj))

    def load_die_measurement_counts(self, obj):
        material_count_mapping = {}
        if obj.expected_material_counts:
            expected_mapping = {f"{item[0]},{item[1]},{item[2]}": item[3] for item in obj.expected_material_counts}

            material_query = (
                models.Measurement.query.join(
                    models.measurement_associations, models.Measurement.id == models.measurement_associations.c.measurement_id
                )
                .join(models.Die, models.measurement_associations.c.die_id == models.Die.id)
                .outerjoin(models.Wafer, models.Die.wafer_id == models.Wafer.id)
                .join(models.Run, models.Measurement.run_id == models.Run.id)
                .filter(models.Run.id == obj.id)
                .with_entities(models.Wafer.name, models.Die.x, models.Die.y, func.count(models.Measurement.id).label("measurement_count"))
                .group_by(models.Wafer.name, models.Die.x, models.Die.y)
            )

            actual_mapping = {f"{mq.name},{mq.x},{mq.y}": mq.measurement_count for mq in material_query.all()}

            all_keys = set(expected_mapping) | set(actual_mapping)

            for key in all_keys:
                wafer, x, y = key.split(",")
                x, y = int(x), int(y)
                expected = expected_mapping.get(key, 0)
                actual = actual_mapping.get(key, 0)

                if wafer not in material_count_mapping:
                    material_count_mapping[wafer] = {"expected": 0, "actual": 0, "dies": {}}

                die_id = f"die({x},{y})"
                material_count_mapping[wafer]["dies"][die_id] = {"expected": expected, "actual": actual}

                material_count_mapping[wafer]["expected"] += expected
                material_count_mapping[wafer]["actual"] += actual

        return dict(material_count_mapping=material_count_mapping)

    def load_last_heartbeat(self, obj):
        """Load the latest heartbeat under the given run"""
        query = models.Heartbeat.query.filter(models.Heartbeat.run_id == obj.id)
        query = query.order_by(models.Heartbeat.id.desc())
        return dict(heartbeat=query.first())


class QualityTab(tabs.InfiniteScrollTab):
    name = "quality"
    title = "Quality"
    icon = "fas fa-clipboard-check"
    row_template = "run/quality/row.html"
    target_model = models.Measurement

    def apply_loading_strategies(self, query):
        """Generate the query for infinite scrolling"""
        return query.options(joinedload(models.Measurement.heuristic_results))

    def count(self, obj):
        """Don't show counts"""
        return None


class QualityFlagEditCard(cards.FormCard):
    name = "edit_quality_flags"
    card_title = "Test quality flags"

    def get_form(self, run):
        form_class = get_quality_flag_form(run, QUALITY_FLAGS)
        form = form_class()

        for k, v in QUALITY_FLAGS.items():
            flags = run.test_quality_flags
            # TODO: why are we using human-readable strings in the DB, when we have nice machine-readable keys?
            if flags and v in flags:
                getattr(form, k).data = True

        return form

    def action(self, run, form, **kwargs):
        """Form got submitted"""
        flags = QUALITY_FLAGS.items()
        values = [v for k, v in flags if getattr(form, k).data and k in request.form]
        run.test_quality_flags = ",".join(values) if values else None
        models.db.session.add(run)
        models.db.session.commit()
        flash(f"Updated quality flag(s) for {run.name} to {run.test_quality_flags}." if run.test_quality_flags else "Cleared flags")
        return redirect(url_for("frontend.run", run_id=run.id))


class RunEditTab(tabs.EditTab):
    def get_cards(self):
        """Render the cards"""
        yield cards.EditCard()
        yield QualityFlagEditCard()


class SettingsTab(tabs.Tab):
    name = "settings"
    title = "Settings"
    icon = "fas fa-wrench"

    def get_cards(self):
        """Render the cards"""
        yield cards.Card(template="run/configuration.html")
        yield cards.Card(template="run/calibration.html")


class RunFileTab(tabs.Tab):
    name = "runfile_tab"
    title = "Runfile"
    icon = "fas fa-scroll"

    def get_cards(self):
        """Render the cards"""
        yield cards.Card(template="run/runfile_runs.html", empty="obj.has_runfile")
        yield cards.Card(template="run/runfile_material.html", empty="obj.has_runfile")
        yield cards.Card(template="run/runfile_default_test_settings.html", empty="obj.has_runfile")
        yield cards.Card(template="run/runfile_devices.html", empty="obj.has_runfile")

    def load(self, obj, **kwargs):
        """Load the runfile in a nice renderable format"""
        if not obj.has_runfile:
            return dict()
        workbook = runfile_parser.parse_runfile(storage.get_run_file(obj))
        material = runfile_parser.get_material(workbook)
        objects = runfile_parser.get_objects(material)
        runs = list(runfile_parser.get_runs(workbook))
        default_test_settings = runfile_parser.get_default_test_settings(workbook)
        devices = list(runfile_parser.get_devices(workbook, mask=objects["mask"]))
        run_summary = {r.get("name"): r for r in runfile_parser.get_run_summary(runs, objects, devices)}
        return dict(
            runfile=workbook,
            material=material,
            run_summary=run_summary,
            devices=devices,
            objects=objects,
            default_test_settings=default_test_settings,
        )

    def is_visible(self, obj):
        """Don't show the tab at all if the runfile is absent"""
        return obj.has_runfile


class RunCrud(crud.Crud):
    """
    CRUD for runs, handles marking runs as bad and wafermaps
    """

    model = models.Run
    toggle_cascade = "measurements"
    button_template = "run/buttons.html"

    def get_tabs(self):
        """Define all"""
        yield RunOverviewTab()
        yield tabs.InfiniteScrollTab(models.Wafer)
        yield tabs.InfiniteScrollTab(models.Cell)
        yield tabs.InfiniteScrollTab(models.Subassembly, row_template="subassembly/preview.html")
        yield tabs.InfiniteScrollTab(models.OpticalPath, row_template="optical_path/preview.html")
        yield tabs.InfiniteScrollTab(models.Analysis)
        yield SettingsTab()
        yield tabs.InfiniteScrollTab(models.SpecLimitResult)
        yield RunFileTab()
        yield QualityTab()
        yield RunEditTab()
        yield tabs.DeleteTab()


def run_runfile(run_id):
    """Download a test run file"""
    run = models.Run.query.get_or_404(run_id)
    return send_file(
        storage.get_run_file(run),
        as_attachment=True,
        download_name=f"run-{run.id}.xlsx",
        mimetype=XLSX_MIME,
    )


def retest_run_runfile(run_id):
    """Download a test run file"""
    run = models.Run.query.get_or_404(run_id)
    return send_file(
        runfile_parser.create_retest_runfile(run_id, storage.get_run_file(run).getvalue()),
        as_attachment=True,
        download_name=f"retest-run-{run.id}.xlsx",
        mimetype=XLSX_MIME,
    )


def run_minimap(run_id):
    """Generates a minimap of a run as SVG"""
    scale = int(request.args.get("scale", 80))
    query = models.Device.query
    query = query.join(models.Device.measurements)
    query = query.join(models.Measurement.run)
    query = query.filter(models.Run.id == run_id)
    query = query.options(Load(models.Device).load_only(models.Device.id))
    device_ids = [device.id for device in query.all()]
    response = minimap.render_device_minimap(device_ids, scale)
    response.headers["Cache-Control"] = "max-age=604800"
    return response


def run_maps(run_id):
    """Render a whole bunch of maps for a run"""
    obj = models.Run.query.get_or_404(run_id)
    return render_template("run/maps.html", data=get_wafers(obj))


def runs_merge():
    """Merge multiple runs together"""
    prompt_form = MergeRunsForm()
    confirm_form = ConfirmMergeRunsForm()
    merge_path = "/runs/merge"
    if request.method == "POST":
        if request.form.get("submit") and prompt_form.validate_on_submit():
            return handle_run_merge_prompt_form(prompt_form, confirm_form, merge_path)
        elif confirm_form.validate_on_submit():
            return handle_run_merge_confirm_form(prompt_form, confirm_form, merge_path)
    else:
        return render_template("run/merge_prompt.html", form=prompt_form)


def get_stats(obj):
    """Retrieve heuristic statistics for a run"""
    heuristic_results = (
        models.HeuristicResult.query.join(models.Heuristic)
        .join(models.Measurement)
        .join(models.Run)
        .filter(models.Run.id == obj.id)
        .with_entities(
            models.HeuristicResult.success,
            models.HeuristicResult.exception,
            models.HeuristicResult.measurement_id,
        )
        .all()
    )
    data = defaultdict(list)
    for result in heuristic_results:
        data[result.measurement_id].append(result)

    success = {k: all(i.success for i in v) for k, v in data.items()}
    failure = {k: any(i.success is False for i in v) and all(i.exception is None for i in v) for k, v in data.items()}
    exception = {k: any(i.exception is not None for i in v) for k, v in data.items()}

    query = models.Measurement.query.join(models.Run)
    query = query.filter(models.Run.id == obj.id)
    query = query.with_entities(models.Measurement.id)
    measurements = query.all()
    maaf_table = get_maaf_measurement_table(measurements)

    stats = {}
    stats["heuristic_results"] = data
    stats["pass"] = len([x for x in success.values() if x])
    stats["fail"] = len([x for x in failure.values() if x])
    stats["error"] = len([x for x in exception.values() if x])
    stats["evaluated"] = stats["pass"] + stats["fail"] + stats["error"]
    stats["total"] = len(measurements)
    stats["maaf"] = len(maaf_table) if maaf_table else 0
    return stats


def get_wafers(obj):
    """Retrieve information about wafers for a run"""
    query = models.Die.query
    query = query.join(models.Measurement, models.Measurement.die_id == models.Die.id)
    query = query.filter(models.Measurement.run_id == obj.id)
    query = query.options(joinedload(models.Die.wafer))
    dies = query.all()

    wafers = set(die.wafer for die in dies)
    wafers = sorted(wafers, key=lambda x: x.id)
    data = {wafer: [str(die.id) for die in dies if die.wafer_id == wafer.id] for wafer in wafers}
    return {k: ",".join(v) for k, v in data.items()}


def get_cells(obj):
    """Retrieve information about cells for a run"""
    query = models.Cell.query
    query = query.join(models.Device, models.Device.cell_id == models.Cell.id)
    query = query.join(models.Measurement, models.Measurement.device_id == models.Device.id)
    query = query.filter(models.Measurement.run_id == obj.id)
    return query.all()


def handle_run_merge_prompt_form(prompt_form: FlaskForm, confirm_form: FlaskForm, merge_path: str):
    source_runs = [int(i) for i in prompt_form.source.data.split(",")]
    if prompt_form.target.data in tuple(source_runs):
        flash("Target run cannot be specified in source run(s)", category="error")
        return redirect(merge_path)

    all_runs = source_runs + [prompt_form.target.data]
    runs_in_table = models.Run.query.filter(models.Run.id.in_(all_runs)).all()
    if len(runs_in_table) != len(set(all_runs)):
        flash(
            f"Only found these runs in the database: {(runs_in_table)}",
            category="error",
        )
        return redirect(merge_path)

    masks_count = get_run_masks_count(all_runs)
    if masks_count > 1:
        flash("All runs must belong to the same mask", category="error")
        return redirect(merge_path)

    source_measurements = get_run_measurements(tuple(source_runs))
    confirm_form.source_measurements.data = source_measurements
    inputs = dict(
        source=prompt_form.source.data,
        target=prompt_form.target.data,
        source_measurements=source_measurements,
    )
    return render_template("run/merge_confirm.html", form=confirm_form, **inputs)


def handle_run_merge_confirm_form(prompt_form, confirm_form: FlaskForm, merge_path: str):
    if confirm_form.cancel.data:
        return redirect(merge_path)
    elif confirm_form.confirm.data:
        target_run = confirm_form.target.data
        measurement_ids = eval(str(confirm_form.source_measurements.data))
        source_runs = list(map(int, confirm_form.source.data.split(",")))

        analysis_ids = get_die_run_device_group_maaf_analyses_ids_to_delete(source_runs + [target_run])
        update_measurement_run_vals(target_run, measurement_ids)
        update_run_merge_target(source_runs, target_run)
        if analysis_ids:
            query = delete(models.Analysis).where(models.Analysis.id.in_(analysis_ids))
            models.db.session.execute(query)
            models.db.session.commit()

        for run in source_runs + [target_run]:
            delete_cached(models.Run, run, None)

        trigger_manifest_configured_die_run_device_group_analysis_by_run_id(target_run)
        flash(
            "Succesfully merged runs and triggered configured analysis!",
            category="success",
        )
        return redirect(merge_path)
    return render_template("run/merge_prompt.html", form=prompt_form)


def get_run_measurements(runs: tuple[int]):
    query = models.Measurement.query
    measurements = query.filter(models.Measurement.run_id.in_(runs)).with_entities(models.Measurement.id)
    return [m.id for m in measurements]


def get_run_masks_count(runs: list[int]):
    query = (
        models.Measurement.query.filter(models.Measurement.run_id.in_(runs))
        .join(models.Device, models.Measurement.device_id == models.Device.id)
        .join(models.Cell, models.Device.cell_id == models.Cell.id)
        .with_entities(models.Cell.mask_id)
    )
    return query.distinct().count()


def update_measurement_run_vals(target_run: int, measurement_ids: list[int]):
    query = models.Measurement().query
    measurements = query.filter(models.Measurement.id.in_(tuple(measurement_ids)))
    measurements.update(values={"run_id": target_run})


def get_die_run_device_group_maaf_analyses_ids_to_delete(run_ids: list[str]):
    analyses = (
        models.Analysis.query.join(models.Die, models.Analysis.die_id == models.Die.id)
        .join(models.Measurement, models.Die.id == models.Measurement.die_id)
        .join(models.Run, models.Measurement.run_id == models.Run.id)
        .filter(models.Run.id.in_(run_ids))
        .filter(models.Analysis.parameters["run_id"] != "null")
        .filter(models.Analysis.parameters["device_group_id"] != "null")
        .with_entities(models.Analysis.id)
        .all()
    )
    analysis_ids = list({analysis.id for analysis in analyses})
    return analysis_ids


def update_run_merge_target(source_runs: list[str], target_run: int):
    query = models.Run().query
    runs = query.filter(models.Run.id.in_(source_runs))
    runs.update(values={"target_merge_run": target_run})
    models.db.session.commit()


@cache.cache.memoize()
def get_runfile_hash(run):
    """Used to quickly identify which runs use the same runfile hash"""
    try:
        rf = storage.get_run_file(run)
    except ClientError:
        return None
    return hashlib.md5(rf.read()).hexdigest()


def run_runfile_hash(run_id: int):
    run = models.Run.query.get_or_404(run_id)
    runfile_hash = get_runfile_hash(run)
    return render_template("run/runfile_hash.html", run=run, runfile_hash=runfile_hash)


def run_runfile_counts(run_id: int):
    try:
        run = models.Run.query.get_or_404(run_id)
        if not run.has_runfile:
            return dict()
        workbook = runfile_parser.parse_runfile(storage.get_run_file(run))
        material = runfile_parser.get_material(workbook)
        objects = runfile_parser.get_objects(material)
        runs = list(runfile_parser.get_runs(workbook))
        devices = list(runfile_parser.get_devices(workbook, mask=objects["mask"]))
        run_summary = runfile_parser.get_run_summary(runs, objects, devices)
        net_total = sum([run["device_count"] * run["die_count"] for run in run_summary])
        return render_template("run/runfile_counts.html", run=run, net_total=net_total)
    except Exception as e:
        return render_template("run/runfile_parse_error.html", exception=e)


def run_wafermap_devices(run_id: int):
    query = models.Device.query
    query = query.join(models.Measurement)
    query = query.join(models.Cell)
    query = query.options(joinedload(models.Device.cell).load_only(models.Cell.id, models.Cell.name))
    query = query.filter(models.Measurement.run_id == run_id)
    query = query.order_by(models.Measurement.timestamp.desc())
    devices = [{"id": device.id, "name": f"{device.cell.name} (#{device.id})"} for device in query.all()]
    return jsonify(devices)


def trigger_specs(run_id: int):
    analyses = joins.query(models.Analysis, models.Run).filter(models.Run.id == run_id).distinct().order_by(models.Analysis.id.desc()).all()
    flash(f"Triggering spec limit grading on run #{run_id}", category="success")
    spec.trigger_bulk_evaluate_specs_job(analyses)
    return redirect(url_for("frontend.run", run_id=run_id))


def change_cryo_status(run_id: int):
    run = models.Run.query.get_or_404(run_id)
    cryo_status_measurements = (
        models.Measurement.query.join(models.Run)
        .filter(models.Run.id == run_id)
        .filter(models.Measurement.test_meta["test_conditions"]["TestMethod"]["cryo_status"] != "null")
        .with_entities(models.Measurement.id)
        .all()
    )

    if cryo_status_measurements:
        cryo_status = request.form.get("cryo_status")
        stmt = (
            update(models.Measurement)
            .where(models.Measurement.id.in_([m.id for m in cryo_status_measurements]))
            .values(
                test_meta=func.jsonb_set(
                    models.Measurement.test_meta,
                    "{test_conditions,TestMethod,cryo_status}",
                    text(f"'{json.dumps(cryo_status)}'"),  # <- now valid JSON
                    True,
                )
            )
        )
        models.db.session.execute(stmt)
        models.db.session.commit()
        analyses = [(a.function_name, a.parameters) for a in run.analysis if a.is_latest]
        for function, parameters in analyses:
            trigger_automatic_analysis_function_job(models.Run.model_name, run_id, function, json.dumps(parameters))
        flash(f"Updated {len(cryo_status_measurements)} measurements' cryo status and re-trigger analyses.")
    else:
        flash("Did not find any measurements with cryo status.", category="warning")
    return redirect(url_for("frontend.run", run_id=run_id))
