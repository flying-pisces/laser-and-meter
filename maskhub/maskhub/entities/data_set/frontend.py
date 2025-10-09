import io
import pandas as pd
from botocore.errorfactory import ClientError
from flask import redirect, render_template, request, send_file, url_for
from functools import partial
from maskhub import (
    counting,
    jobs,
    models,
    storage,
)
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.data_set.drilldown.analysis import (
    analyze_data_form,
    get_batch_analysis_confirm_prompt,
    get_default_args_for_analysis_function,
    trigger_batch_analysis_drilldowns,
)
from maskhub.entities.data_set.drilldown.frontend import DrillDownTab
from maskhub.entities.data_set.drilldown.forms import (
    DieDataSetStatus,
    DieDataSetStatusForm,
    BulkDieDataSetStatusForm,
)
from maskhub.entities.data_set.drilldown.status import (
    get_die_status,
    set_die_status,
    set_bulk_die_status,
)
from maskhub.entities.data_set.drilldown.queries import get_drilldown_analyses
from maskhub.entities.data_set.forms import DataSetAddArbitraryForm, DataSetAddRunForm
from maskhub.entities.data_set.queries import (
    get_bad_measurements_for_dataset,
    get_devices_for_dataset,
    get_dies_for_dataset,
    get_dataset_measurements_for_object,
    get_dataset_measurements_query,
    get_failed_measurements_for_dataset,
    get_runs_for_dataset,
    get_wafer_testsite,
)
from maskhub.entities.data_set.utils import get_dataset_study_meta_key
from maskhub.entities.data_set.measurement_operations import (
    add_measurements_to_dataset,
    add_single_measurement_to_dataset,
    filter_measurements_for_dataset,
    mark_measurement_as_bad,
    mark_measurement_as_good,
    mark_measurement_da1_as_bad,
    mark_measurement_da1_as_good,
    remove_single_measurement_from_dataset,
    remove_measurements_from_dataset,
)
from maskhub.entities.data_set.utils import commit_and_clear_cache, flash_and_redirect
from maskhub.entities.run.extra_search_data import get_measurement_info
from maskhub.entities.testsite.utils import wafermap_to_coordinates
from maskhub.entities.test_request.configuration import get_test_request_status_enum

from maskhub.entities.measurement.frontend import load_analysis_data
from maskhub.entities.measurement.search import Search
from maskhub.core.search.constructor import QueryError
from sqlalchemy import cast, func, insert, select, Float
from sqlalchemy.orm import lazyload, load_only

from typing import Optional, Union
from urllib.parse import unquote
from maskhub.core.auth.startup import get_current_user


XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_crud_class(DataSetCrud)
        bp.add_url_rule(
            "/datasets/create_from_run",
            endpoint="dataset_create_from_run",
            view_func=create_dataset_from_run,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/datasets/<int:dataset_id>/remove_measurement",
            endpoint="dataset_remove_measurement",
            view_func=remove_single_measurement_from_dataset,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/datasets/<int:dataset_id>/add_measurement",
            endpoint="dataset_add_measurement",
            view_func=add_single_measurement_to_dataset,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/datasets/<int:dataset_id>/mark_measurement_as_bad",
            endpoint="dataset_mark_measurement_as_bad",
            view_func=mark_measurement_as_bad,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/datasets/<int:dataset_id>/mark_measurement_as_good",
            endpoint="dataset_mark_measurement_as_good",
            view_func=mark_measurement_as_good,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/datasets/<int:dataset_id>/mark_measurement_da1_as_bad",
            endpoint="dataset_mark_measurement_da1_as_bad",
            view_func=mark_measurement_da1_as_bad,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/datasets/<int:dataset_id>/mark_measurement_da1_as_good",
            endpoint="dataset_mark_measurement_da1_as_good",
            view_func=mark_measurement_da1_as_good,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/datasets/<int:dataset_id>/remove_object",
            endpoint="dataset_remove_object",
            view_func=partial(remove_or_filter_using_object, action="remove"),
            methods=["POST"],
        )
        bp.add_url_rule(
            "/datasets/<int:dataset_id>/filter_object",
            endpoint="dataset_filter_object",
            view_func=partial(remove_or_filter_using_object, action="filter"),
            methods=["POST"],
        )
        bp.add_url_rule(
            "/datasets/<int:dataset_id>/search_preview",
            endpoint="dataset_search_preview",
            view_func=search_preview,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/datasets/<int:dataset_id>/get_experiment_recipe",
            endpoint="dataset_get_experiment_recipe",
            view_func=get_experiment_recipe,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/datasets/<int:dataset_id>/post_experiment_recipe",
            endpoint="dataset_post_experiment_recipe",
            view_func=store_experiment_recipe,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/datasets/<int:dataset_id>/trigger_refresh_measurements",
            view_func=trigger_refresh_measurements,
            endpoint="dataset_trigger_refresh_measurements",
            methods=["POST"],
        )
        bp.add_url_rule(
            "/datasets/drilldown/<int:dataset_id>/<string:wafer_name>/<string:coordinates>",
            endpoint="get_dataset_drilldown",
            view_func=get_dataset_drilldown,
            methods=["GET", "POST"],
        )
        bp.add_url_rule(
            "/datasets/drilldown/analyze_data",
            endpoint="dataset_drilldown_analyze",
            view_func=analyze_data_form,
            methods=["GET", "POST"],
        )
        bp.add_url_rule(
            "/datasets/drilldown/set_die_status",
            endpoint="dataset_drilldown_set_die_status",
            view_func=set_die_status,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/datasets/drilldown/set_bulk_die_status",
            endpoint="dataset_drilldown_set_bulk_die_status",
            view_func=set_bulk_die_status,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/datasets/drilldown/get_analysis_default_args",
            view_func=get_default_args_for_analysis_function,
            endpoint="dataset_drilldown_get_analysis_default_args",
            methods=["GET"],
        )
        bp.add_url_rule(
            "/datasets/<int:dataset_id>/drilldown/batch_analysis_drilldown_prompt",
            view_func=get_batch_analysis_confirm_prompt,
            endpoint="get_batch_analysis_drilldown_prompt",
            methods=["GET"],
        )
        bp.add_url_rule(
            "/datasets/<int:dataset_id>/drilldown/trigger_batch_analysis",
            view_func=trigger_batch_analysis_drilldowns,
            endpoint="trigger_batch_analysis_drilldowns",
            methods=["POST"],
        )


class BadMeasurementCard(cards.AsyncCard):
    """Card to check for and remove bad measurements"""

    name = "bad_measurements"
    template = "data_set/bad_measurements.html"
    has_endpoint = True
    allow_post = True
    load_default = False

    def is_visible(self, dataset, count_bad_measurements, **kwargs):
        return count_bad_measurements > 0 and not dataset.allow_bad

    def post(self, dataset, *args, **kwargs):
        measurements = (
            models.Measurement.query.join(models.Measurement.data_sets)
            .options(load_only(models.Measurement.id))
            .enable_eagerloads(False)
            .filter(models.DataSet.id == dataset.id)
            .filter(models.Measurement.is_bad.is_(True))
            .all()
        )
        measurement_ids = [measurement.id for measurement in measurements]
        remove_measurements_from_dataset(dataset, measurement_ids)

        commit_and_clear_cache(dataset)

        return redirect(url_for("frontend.dataset", dataset_id=dataset.id))

    def load(self, dataset):
        bad_measurements = get_bad_measurements_for_dataset(dataset)
        count_bad_measurements = len(bad_measurements)

        return dict(
            has_bad_measurements=count_bad_measurements > 0,
            count_bad_measurements=count_bad_measurements,
        )


class FailedMeasurementCard(cards.AsyncCard):
    """Card to check for and remove failed measurements"""

    name = "failed_measurements"
    template = "data_set/failed_measurements.html"
    has_endpoint = True
    allow_post = True
    load_default = False

    def is_visible(self, dataset, count_failed_measurements, **kwargs):
        return count_failed_measurements > 0 and not dataset.allow_failed

    def post(self, dataset, *args, **kwargs):
        failed_measurements = get_failed_measurements_for_dataset(dataset)
        failed_measurement_ids = [measurement.id for measurement in failed_measurements]
        remove_measurements_from_dataset(dataset, failed_measurement_ids)

        commit_and_clear_cache(dataset)

        return redirect(url_for("frontend.dataset", dataset_id=dataset.id))

    def load(self, dataset):
        failed_measurements = get_failed_measurements_for_dataset(dataset)
        count_failed_measurements = len(failed_measurements)

        return dict(
            has_failures=count_failed_measurements > 0,
            count_failed_measurements=count_failed_measurements,
        )


class DatasetWafersCard(cards.AsyncCard):
    """Displays wafers for the dataset"""

    template = ("data_set/wafers.html",)

    def load(self, dataset):
        """Load the wafers"""
        dies = get_dies_for_dataset(dataset)
        wafers = _get_wafers_for_dataset(dies)

        return dict(wafers=wafers)

    def is_visible(self, dataset, **kwargs):
        return True


class DeviceCheckCard(cards.AsyncCard):
    """Parses recipe to determine which devices have been measured successfully"""

    name = "device_checklist"
    title = "Device Tracker"
    template = "data_set/device_checklist.html"

    def load(self, dataset):
        mapping = _get_dataset_device_check_mapping(dataset)
        return dict(devices=mapping)

    def is_visible(self, dataset, **kwargs):
        return dataset.has_experiment_recipe


class InfiniteScrollMeasurementCard(cards.InfiniteScrollCard):
    def query(self, dataset: models.DataSet):
        return get_dataset_measurements_query(dataset.id, filter_by_study_meta_keys=True).distinct().order_by(self.target_model.id.desc())


class DataSetOverviewTab(tabs.OverviewTab):
    """Overview tab for datasets"""

    allow_post = True

    def get_cards(self):
        """Get all the cards"""
        yield cards.Card(template="data_set/actions.html")
        yield DatasetWafersCard()
        yield DatasetEmptyAddRunCard()
        yield DatasetEmptyAddArbitraryCard()
        yield DeviceCheckCard()
        yield BadMeasurementCard()
        yield FailedMeasurementCard()
        yield InfiniteScrollMeasurementCard(
            models.Measurement,
            load_analysis_data,
            row_template="data_set/measurement.html",
        )


class DataSetAddRunCard(cards.FormCard):
    form = DataSetAddRunForm
    name = "add_run"
    template = "data_set/add_run.html"

    def get_form(self, dataset):
        form = self.form(obj=dataset)

        # This should all get generalized and sublimated when we implement auto-dropdowns
        runs = get_runs_for_dataset(dataset)
        form.run.choices = [[r.id, f"#{r.id} - {r.name}"] for r in runs]
        return form

    def action(self, dataset, form, *args, **kwargs):
        run = models.Run.query.get_or_404(form.run.data)
        run_measurements = models.Measurement.query.join(models.Run).filter(models.Run.id == run.id).all()

        return add_measurements_to_dataset(run_measurements, dataset)


class DatasetEmptyAddRunCard(DataSetAddRunCard):
    def is_visible(self, dataset, **kwargs):
        return not counting.nonzero(dataset, models.Measurement)


class DataSetAddArbitraryCard(cards.FormCard):
    """Add measurements which match a search string to the dataset"""

    form = DataSetAddArbitraryForm
    name = "add_arbitrary"
    template = "data_set/add_arbitrary.html"

    def action(self, dataset, form, *args, **kwargs):
        query = str(request.form["search"])
        search_context = Search()
        args = dict(search=query)
        try:
            options = search_context.parse_options(False, **args)
        except Exception:
            return flash_and_redirect("Error parsing query", dataset.id, "danger")

        query_with_metadata = search_context.query_with_metadata(options)
        query = query_with_metadata["query"].options(lazyload("*")).options(load_only(models.Measurement.id))
        results = query.all()

        if not results:
            return flash_and_redirect(
                "No measurements were found using that search criteria.",
                dataset.id,
                "warning",
            )

        return add_measurements_to_dataset(results, dataset)


class DatasetEmptyAddArbitraryCard(DataSetAddArbitraryCard):
    def is_visible(self, dataset, **kwargs):
        return not counting.nonzero(dataset, models.Measurement)


class DataSetAddTab(tabs.Tab):
    """Tab for adding data to a dataset"""

    title = "Add data"
    name = "add"
    icon = "fas fa-plus"
    allow_post = True

    def get_cards(self):
        """Get all the cards"""
        yield DataSetAddRunCard()
        yield DataSetAddArbitraryCard()


class DataSetCrud(crud.Crud):
    model = models.DataSet
    extra_buttons = "data_set/object_buttons.html"

    def get_tabs(self):
        row_template = "data_set/preview_with_remove.html"

        yield DataSetOverviewTab()
        yield DataSetAddTab()
        yield DrillDownTab()
        yield tabs.InfiniteScrollTab(models.Lot, row_template=row_template, extra_data=self.load_extra_data)
        yield tabs.InfiniteScrollTab(models.Wafer, row_template=row_template, extra_data=self.load_extra_data)
        yield tabs.InfiniteScrollTab(models.Die, row_template=row_template)
        yield tabs.InfiniteScrollTab(models.Run, row_template=row_template, extra_data=get_measurement_info)
        yield tabs.InfiniteScrollTab(models.Device, row_template=row_template)
        yield tabs.InfiniteScrollTab(models.Subassembly, row_template=row_template)
        yield tabs.InfiniteScrollTab(models.Analysis)
        yield tabs.InfiniteScrollTab(models.SpecLimitResult)
        yield tabs.InfiniteScrollTab(models.TestRequest, extra_data=get_test_request_status_enum, row_template="test_request/preview.html")
        yield tabs.EditTab()
        yield tabs.DeleteTab()

    def load_extra_data(self, obj, rows):
        form_mapping = dict()
        for row in rows:
            form_mapping[row.id] = BulkDieDataSetStatusForm(parent_model=row.model_name, parent_model_id=row.id, dataset_id=obj.id)
        return dict(form_mapping=form_mapping)


def _count_search_results(search_construct: dict, search_context: Search) -> int:
    query_with_metadata = search_context.query_with_metadata(search_construct)
    query = query_with_metadata["query"].limit(1000)
    count_q = query.statement.with_only_columns(func.count(search_context.model.id.distinct())).order_by(None)

    return models.db.session.execute(count_q).scalar()


def _preview_search_items(search_construct: dict, search_context: Search) -> list:
    query_with_metadata = search_context.query_with_metadata(search_construct)

    return query_with_metadata["query"].limit(100).all()


def search_preview(dataset_id):
    """Previews the result of a search-based addition"""
    dataset = models.DataSet.query.get_or_404(dataset_id)
    search_string = str(request.form["search"])
    form = DataSetAddArbitraryForm()
    if not search_string:
        return "Enter a search string to preview the measurements which will be added"

    search_context = Search()
    try:
        options = search_context.parse_options(False, search=search_string)
        count = _count_search_results(options, search_context)
        items = _preview_search_items(options, search_context)
    except QueryError as e:
        return str(e)
    return render_template(
        "data_set/search_preview.html",
        obj=dataset,
        count=count,
        items=items,
        form=form,
        search_string=search_string,
    )


def create_dataset_from_run():
    run_id = int(request.args.get("run_id"))
    run = models.Run.query.get_or_404(run_id)
    description = f"Created from [{run.name}](/runs/{run_id})"
    if run.description:
        description += f" ({run.description})"
    dataset = models.DataSet(
        name=f"DS-{run.name}",
        description=description,
        project=run.project,
        owner=get_current_user(),
    )
    models.db.session.add(dataset)
    models.db.session.flush()

    insert_measurement_rows = [
        {
            "data_set_id": dataset.id,
            "measurement_id": measurement.id,
            "die_id": measurement.die_id,
        }
        for measurement in run.measurements
    ]
    insert_measurement_statement = insert(models.measurement_dataset_association).values(insert_measurement_rows)

    models.db.session.add(dataset)
    models.db.session.execute(insert_measurement_statement)
    commit_and_clear_cache(dataset)

    return redirect(url_for("frontend.dataset", dataset_id=dataset.id))


def remove_or_filter_using_object(dataset_id: int, action: str):
    obj_id = int(request.args.get("obj_id"))
    model_name = str(request.args.get("model_name"))
    dataset = models.DataSet.query.get_or_404(dataset_id)
    related_model = models.lookup(model_name)

    result_measurements = get_dataset_measurements_for_object(dataset_id, related_model, obj_id)

    if action == "remove":
        remove_measurements_from_dataset(dataset, result_measurements)
    elif action == "filter":
        filter_measurements_for_dataset(dataset, result_measurements)

    commit_and_clear_cache(dataset)

    return redirect(url_for(f"frontend.dataset_{model_name}s", dataset_id=dataset.id))


def get_experiment_recipe(dataset_id: int):
    dataset = models.DataSet.query.get_or_404(dataset_id)

    return send_file(
        storage.get_dataset_experiment_recipe_file(dataset),
        as_attachment=True,
        download_name=f"dataset-{dataset.id}.xlsx",
        mimetype=XLSX_MIME,
    )


def store_experiment_recipe(dataset_id: int):
    dataset = models.DataSet.query.get_or_404(dataset_id)

    storage.store_dataset_experiment_recipe_file(dataset, request.files["experiment_recipe"])
    dataset.has_experiment_recipe = True
    models.db.session.add(dataset)
    models.db.session.commit()

    return redirect(url_for("frontend.dataset", dataset_id=dataset_id))


def trigger_refresh_measurements(dataset_id: int):
    dataset = models.DataSet.query.get(dataset_id)
    if not dataset.study_meta:
        if request.referrer:
            return flash_and_redirect("No study meta defined - nothing to refresh dataset.", dataset_id, "warning")
        else:
            return None

    device_groups = get_dataset_study_meta_key(dataset, "device_group_name")
    device_ids = get_dataset_study_meta_key(dataset, "device_ids")
    measurement_types = get_dataset_study_meta_key(dataset, "measurement_type_name")
    temperatures = get_dataset_study_meta_key(dataset, "temperatures")
    stations = get_dataset_study_meta_key(dataset, "stations")
    run_ids = get_dataset_study_meta_key(dataset, "run_ids")
    is_por = get_dataset_study_meta_key(dataset, "is_por")

    message_body = dict(
        dataset_id=dataset.id,
        device_groups=device_groups,
        device_ids=device_ids,
        measurement_types=measurement_types,
        temperatures=temperatures,
        stations=stations,
        run_ids=run_ids,
        is_por=is_por,
        job_type=models.CloudJobType.storage.value,
        target_model=models.DataSet.model_name,
    )

    job_id = jobs.enqueue_or_trigger(
        refresh_dataset_measurements,
        name=f"Triggered refresh measurements on dataset {dataset.id}",
        message_body=message_body,
    )
    if job_id:
        cloud_jobs_url = url_for("frontend.cloudjob", cloudjob_id=job_id)
        return flash_and_redirect(
            f'Successfully triggered refresh measurement job: <a href="{cloud_jobs_url}" target="_blank">{job_id}.</a>',
            dataset_id,
            "success",
        )
    else:
        return flash_and_redirect(
            f"Successfully triggered refresh measurement job: {job_id}.",
            dataset_id,
            "success",
        )


def refresh_dataset_measurements(
    dataset_id: int,
    device_groups: list[str],
    device_ids: list[str],
    measurement_types: list[str],
    temperatures: list[float],
    run_ids: list[int],
    stations: list[str],
    is_por: list[bool],
    job_id=None,
):
    jobs.set_progress(0, "Finding completed drilldowns.", job_id)
    dataset = models.DataSet.query.get(dataset_id)

    exempt_values = [
        DieDataSetStatus.raw_data_completed.value,
        DieDataSetStatus.analysis_completed_non_por.value,
        DieDataSetStatus.analysis_completed_por.value,
    ]
    query = (
        select(models.measurement_dataset_association.c.die_id)
        .where(models.measurement_dataset_association.c.data_set_id == dataset_id)
        .where(models.measurement_dataset_association.c.status.in_(exempt_values))
        .distinct()
    )
    result = models.db.session.execute(query)
    die_ids = [row[0] for row in result.fetchall()]

    jobs.set_progress(25, "Removing measurements from non-completed drilldowns.", job_id)
    dataset_measurements = (
        models.Measurement.query.join(models.DataSet.measurements)
        .filter(models.DataSet.id == dataset_id)
        .filter(models.Measurement.die_id.not_in(die_ids))
        .enable_eagerloads(False)
        .with_entities(models.Measurement.id)
        .all()
    )
    remove_measurements_from_dataset(dataset, [m[0] for m in dataset_measurements])

    jobs.set_progress(50, "Collecting mask measurements for non-completed drilldowns.", job_id)
    measurements = []
    mask_ids = get_dataset_study_meta_key(dataset, "mask_ids")

    if dataset.study:
        mask_ids_to_filter = [dataset.study.mask.id]
    elif mask_ids:
        mask_ids_to_filter = mask_ids
    else:
        mask_ids_to_filter = [mask.id for mask in models.Mask.query.join(models.Project).filter(models.Project.id == dataset.project_id)]

    query = (
        models.Measurement.query.join(models.Device)
        .join(models.Cell)
        .join(models.Mask)
        .join(models.Die)
        .join(models.Wafer)
        .filter(models.Die.id.not_in(die_ids))
        .filter(models.Mask.id.in_(mask_ids_to_filter))
    )
    if device_groups:
        query = (
            query.join(models.device_device_group_association).join(models.DeviceGroup).filter(models.DeviceGroup.name.in_(device_groups))
        )
    if device_ids:
        query = query.filter(models.Cell.name.in_(device_ids))
    if measurement_types:
        query = query.filter(models.Measurement.type.in_(measurement_types))

    if temperatures:
        query = query.filter(models.Measurement.test_meta["test_run"]["temperature_k"] != "null")
        query = query.filter(cast(models.Measurement.test_meta["test_run"]["temperature_k"], Float).in_(temperatures))

    if stations:
        query = query.join(models.TestStation, models.Measurement.teststation_id == models.TestStation.id).filter(
            models.TestStation.name.in_(stations)
        )

    if run_ids:
        query = query.join(models.Run, models.Measurement.run_id == models.Run.id).filter(models.Run.id.in_(run_ids))
    if is_por == [True]:
        query = query.filter(models.Measurement.is_por.is_(True))

    measurements = query.with_entities(models.Measurement.id, models.Measurement.die_id).all()

    jobs.set_progress(75, "Adding measurements from non-completed drilldowns.", job_id)
    insert_rows = [
        {
            "data_set_id": dataset.id,
            "measurement_id": measurement[0],
            "die_id": measurement[1],
        }
        for measurement in measurements
    ]
    if insert_rows:
        insert_statement = insert(models.measurement_dataset_association).values(insert_rows)
        models.db.session.execute(insert_statement)
        commit_and_clear_cache(dataset)

    jobs.set_progress(100, "Done", job_id)


def get_dataset_drilldown(dataset_id: int, wafer_name: str, coordinates: str):
    dataset = models.DataSet.query.get_or_404(dataset_id)
    die_x, die_y = [int(c) for c in unquote(coordinates).split(",")]

    measurements = (
        get_dataset_measurements_query(dataset.id, filter_by_study_meta_keys=True)
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Wafer)
        .filter(models.DataSet.id == dataset_id)
        .filter(models.Wafer.name == wafer_name)
        .filter(models.Die.x == die_x)
        .filter(models.Die.y == die_y)
        .enable_eagerloads(False)
        .all()
    )

    measurement_ids = [measurement.id for measurement in measurements]

    maskhub_analysis = (
        models.Analysis.query.filter(models.Analysis.measurement_id.in_(measurement_ids))
        .filter(models.Analysis.is_bad.is_(False))
        .filter(models.Analysis.is_latest.is_(True))
        .enable_eagerloads(False)
        .all()
    )
    maaf_table = [a.measurement_id for a in maskhub_analysis]

    analysis_dict = {}

    for analysis in maskhub_analysis:
        analysis_dict.setdefault(analysis.measurement_id, []).append(analysis)

    measurement_analysis_mapping = {
        measurement: {
            "maaf": analysis_dict.get(measurement.id, []),
        }
        for measurement in measurements
    }

    mapping = _get_dataset_device_check_mapping(dataset, wafer_name, die_x, die_y)
    die_status_form = DieDataSetStatusForm(
        dataset_id=dataset_id,
        wafer_name=wafer_name,
        coordinates=coordinates,
        status=get_die_status(dataset_id, wafer_name, die_x, die_y),
    )

    analyses = get_drilldown_analyses(dataset_id, wafer_name, die_x, die_y)

    return render_template(
        "data_set/drilldown/overview.html",
        measurements=measurement_analysis_mapping,
        dataset_id=dataset,
        devices=mapping,
        maaf_table=maaf_table,
        die_status_form=die_status_form,
        analyses=analyses,
    )


def _get_dataset_device_check_mapping(dataset: models.DataSet, wafer_name=None, die_x=None, die_y=None) -> Optional[dict]:
    devices = _get_recipe_devices(dataset)
    dataset_devices = get_devices_for_dataset(dataset.id, wafer_name, die_x, die_y)
    measured_devices = list({d[0] for d in dataset_devices})

    mapping = {}

    if devices:
        failed_devices = list({d[0] for d in dataset_devices if d[2] is False})
        success_devices = list({d[0] for d in dataset_devices if d[2] is True})
        good_devices = list({d[0] for d in dataset_devices if d[1] is False})
        analyzed_devices = list({d[0] for d in dataset_devices if d[3] is True})
        analyzed_good_devices = list({d[0] for d in dataset_devices if d[4] is False})

        for device in devices:
            is_measured = device in measured_devices
            is_failed = device in failed_devices
            is_success = device in success_devices and device not in failed_devices
            is_good = device in good_devices
            is_analyzed = device in analyzed_devices
            is_good_analyzed = device in analyzed_good_devices

            mapping[device] = (
                is_measured,
                is_failed,
                is_success,
                is_good,
                is_analyzed,
                is_good_analyzed,
            )

    return mapping


def _get_recipe_devices(dataset: models.DataSet) -> Union[list[str], None]:
    try:
        recipe = storage.get_dataset_experiment_recipe_file(dataset)
        measurement_sheet = pd.read_excel(io.BytesIO(recipe.read()), sheet_name="Measurements", header=0, keep_default_na=True)

        device_groups = get_dataset_study_meta_key(dataset, "device_group_name")
        measurement_types = get_dataset_study_meta_key(dataset, "measurement_type_name")
        if measurement_types:
            try:
                measurement_sheet = measurement_sheet[measurement_sheet.measurement_type_name.isin(measurement_types)]
            except AttributeError:
                pass

        if device_groups:
            try:
                measurement_sheet = measurement_sheet[measurement_sheet.device_group_name.isin(device_groups)]
            except AttributeError:
                pass

        device_ids = measurement_sheet["device_id"].dropna()

        return device_ids.apply(_sanitize).to_list()

    except (ClientError, FileNotFoundError, ValueError):
        return None


def _sanitize(y: str) -> str:
    return str(y).encode("ascii", "ignore").decode().strip()


def _get_wafers_for_dataset(dies: list) -> dict:
    wafer_ids = list(set(die.wafer_id for die in dies))
    testsites = [get_wafer_testsite(wafer_id=wid) for wid in wafer_ids]

    wafers = [[d for d in dies if d.wafer_id == wafer_id] for wafer_id in wafer_ids]

    wafermaps = [_wafermap_simple(wafer, testsite=testsite) for wafer, testsite in zip(wafers, testsites)]

    return {w["wafer"]: ",".join(str(d.id) for d in w["dies"].values() if d) for w in wafermaps}


def _wafermap_simple(wafer, testsite=None):
    dies = {(die.x, die.y): die for die in wafer}
    random_die = next(iter(dies.values()))

    if testsite:
        for x, y in wafermap_to_coordinates(testsite):
            if (x, y) not in dies:
                dies[(x, y)] = None

    min_x = min(x for x, _ in dies.keys())
    max_x = max(x for x, _ in dies.keys())
    min_y = min(y for _, y in dies.keys())
    max_y = max(y for _, y in dies.keys())

    return dict(
        dies=dies,
        min_x=min_x,
        max_x=max_x,
        min_y=min_y,
        max_y=max_y,
        wafer=random_die.wafer,
    )
