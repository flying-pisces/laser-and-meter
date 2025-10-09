from datetime import datetime
import io
from flask import (
    flash,
    make_response,
    redirect,
    request,
    send_file,
    jsonify,
    url_for,
)
from maskhub import heuristics, models, storage
from maskhub.analysis_functions import load_maaf_measurement_table
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.entities.measurement.api.v2.schemas import Measurement
from maskhub.core import aws
from maskhub.core.frontend import cards, crud, ModelBlueprints, tabs
from maskhub.counting import delete_cached
from maskhub.entities.data_set.measurement_operations import add_measurements_to_dataset
from maskhub.entities.measurement.paths import get_download_filename
from maskhub.entities.measurement.process import MEASUREMENT_ASSOCIATIONS
from maskhub.entities.measurement.search_add_to_dataset import add_to_dataset_search_lookup

# from maskhub.entities.measurement.thumbnail import trigger_render_measurement_thumbnail
from maskhub.frontend import formats
from maskhub.measurement_plots import (
    MEASUREMENT_TYPES,
    get_measurement_plot,
)


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule(
            "/measurements/<int:measurement_id>/thumbnail",
            endpoint="measurement_thumbnail",
            view_func=measurement_thumbnail,
        )
        bp.add_url_rule(
            "/measurements/<int:measurement_id>/raw",
            endpoint="measurement_raw",
            view_func=measurement_raw,
        )
        bp.add_url_rule(
            "/measurements/<int:measurement_id>/download_csv",
            endpoint="measurement_download_csv",
            view_func=measurement_download_csv,
        )
        bp.add_url_rule(
            "/measurements/<int:measurement_id>/calculate_heuristics",
            endpoint="measurement_calculate_heuristics",
            view_func=measurement_calculate_heuristics,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/measurements/<int:measurement_id>/mark_por",
            endpoint="measurement_mark_por",
            view_func=measurement_mark_por,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/measurements/<int:measurement_id>/mark_not_por",
            endpoint="measurement_mark_not_por",
            view_func=measurement_mark_not_por,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/measurements/<int:measurement_id>/mark_bad",
            endpoint="measurement_mark_bad",
            view_func=measurement_mark_bad,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/measurements/<int:measurement_id>/mark_not_bad",
            endpoint="measurement_mark_not_bad",
            view_func=measurement_mark_not_bad,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/measurements/add_to_dataset_search_lookup",
            endpoint="measurements_add_to_dataset_search_lookup",
            view_func=add_to_dataset_search_lookup,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/measurements/add_to_dataset",
            endpoint="measurements_add_to_dataset",
            view_func=add_measurements_to_dataset_via_search,
            methods=["POST"],
        )
        bp.add_crud_class(MeasurementCrud)


class MeasurementPlotCard(cards.Card):
    name = "graph"
    template = "measurement/graph.html"
    has_endpoint = True

    def is_visible(self, obj, **kwargs):
        return formats.is_supported_type(obj.type)

    def get_template(self, is_async, is_empty):
        return "measurement/graph.html"

    def load(self, obj, **kwargs):
        measurement = models.Measurement.query.get_or_404(obj.id)

        if measurement.type in MEASUREMENT_TYPES:
            plotly_data = get_measurement_plot(
                measurement,
                format="json",
            )
        else:
            plotly_data = None

        return dict(plotly_data=plotly_data)


class MeasurementOverviewTab(tabs.OverviewTab):
    """Overview tab for measurements"""

    def get_cards(self):
        """Get all the cards"""
        yield cards.Card(template="measurement/is_bad.html", visibility_key="is_bad")
        yield cards.Card(template="measurement/actions.html", load=self.load)
        yield MeasurementPlotCard()
        yield cards.InfiniteScrollCard(models.Analysis)

    def load(self, obj, **kwargs):
        """Load data for overview tab"""
        size = obj.size or aws.get_size(obj.filename)

        duration = None
        if obj.test_meta and "test_run" in obj.test_meta:
            test_run = obj.test_meta["test_run"]
            if isinstance(test_run, dict):
                start = test_run.get("start_time")
                end = test_run.get("timestamp")
            else:
                start = None
                end = None
            if start and end:
                start = datetime.fromisoformat(start)
                end = datetime.fromisoformat(end)
                duration = end - start

        return dict(size=size, duration=duration)


class RawDataCard(cards.Card):
    """Renders links to examine the raw data"""

    template = "measurement/raw_view.html"

    def is_visible(self, obj, **kwargs):
        if obj.size:
            return obj.size < 5 * 1024 * 1024
        return obj.size

    def load(self, obj, **kwargs):
        """Load the tabulated data"""
        obj = models.Measurement.query.get_or_404(obj.id)
        table_data = get_measurement_plot(obj, format="table")

        if table_data is None:
            return dict()

        table_data = table_data[:100]
        return dict(table_data=table_data)


class RawDataTab(tabs.Tab):
    """Taw data tab tab"""

    name = "raw_view"
    title = "Raw data"
    icon = "fas fa-carrot"

    def get_cards(self):
        """All the cards"""
        yield cards.Card(template="measurement/storage.html")
        yield RawDataCard()


class MeasurementReferenceTab(tabs.InfiniteScrollTab):
    title = "Reference Measurements"
    name = "Reference Measurements"
    endpoint = "measurement_reference_tab"
    dependent_model = models.Measurement
    target_model = models.Measurement

    def count(self, measurement: models.Measurement):
        return get_reference_measurements_query(measurement).count()

    def get_cards(self):
        yield MeasurementReferenceCard(target_model=self.target_model)


class MeasurementDependentTab(tabs.InfiniteScrollTab):
    title = "Dependent Measurements"
    name = "Dependent Measurements"
    endpoint = "measurement_dependent_tab"
    dependent_model = models.Measurement
    target_model = models.Measurement

    def count(self, measurement: models.Measurement):
        return get_dependent_measurements_query(measurement).count()

    def get_cards(self):
        yield MeasurementDependentCard(target_model=self.target_model)


class MeasurementReferenceCard(cards.InfiniteScrollCard):
    target_model = models.Measurement
    row_template = "measurement/preview.html"
    title = "Reference Measurements"
    model_name_overwrite = "reference measurements"

    def query(self, measurement: models.Measurement):
        return get_reference_measurements_query(measurement)


class MeasurementDependentCard(cards.InfiniteScrollCard):
    target_model = models.Measurement
    row_template = "measurement/preview.html"
    title = "Dependent Measurements"
    model_name_overwrite = "dependent measurements"

    def query(self, measurement: models.Measurement):
        return get_dependent_measurements_query(measurement)


def get_reference_measurements_query(measurement: models.Measurement):
    query = (
        models.Measurement.query.join(
            models.measurement_associations, models.measurement_associations.c.reference_measurement_id == models.Measurement.id
        ).filter(models.measurement_associations.c.measurement_id == measurement.id)  # noqa  # noqa
    )
    return query


def get_dependent_measurements_query(measurement: models.Measurement):
    query = (
        models.Measurement.query.join(
            models.measurement_associations, models.measurement_associations.c.measurement_id == models.Measurement.id
        ).filter(models.measurement_associations.c.reference_measurement_id == measurement.id)  # noqa  # noqa
    )
    return query


class MeasurementCrud(crud.Crud):
    """CRUD model for a measurement"""

    model = models.Measurement
    button_template = "measurement/buttons.html"
    downloadable = False

    def name(self, obj):
        """Renders the name - TODO, prolly dump this behavior"""
        name = obj.type
        if obj.subassembly:
            name += f" of {obj.subassembly.container_name} on {obj.subassembly.subassembly_request.name}"
        else:
            if obj.device:
                name += f" of {obj.device.cell.name}"
            if obj.die:
                name += f" on {obj.die.wafer.name} ({obj.die.x}, {obj.die.y})"
        return name

    def get_tabs(self):
        """Create extra tabs"""
        yield MeasurementOverviewTab()
        yield tabs.BasicTab("metadata", "Metadata", icon="fas fa-tags")
        yield tabs.BasicTab("quality", "Quality", icon="fas fa-clipboard-list")
        yield RawDataTab()
        yield tabs.InfiniteScrollTab(models.Analysis)
        yield tabs.InfiniteScrollTab(models.SpecLimitResult)
        for model, name in MEASUREMENT_ASSOCIATIONS:
            if model != models.Measurement:
                if model != models.OpticalPath:
                    yield tabs.InfiniteScrollTab(target_model=model)
                else:
                    yield tabs.InfiniteScrollTab(target_model=model, row_template="optical_path/preview.html")
        yield MeasurementReferenceTab(target_model=models.Measurement)
        yield MeasurementDependentTab(target_model=models.Measurement)
        yield tabs.DeleteTab()


def measurement_thumbnail(measurement_id):
    """Generates a simplified plot of the data"""
    image = storage.get_measurement_thumbnail(measurement_id)
    if not image:
        # measurement = models.Measurement.query.get_or_404(measurement_id)
        # trigger_render_measurement_thumbnail(measurement)
        data = {"message": "Measurement thumbnail is still being processed."}
        return make_response(jsonify(data), 202)
    response = send_file(image, mimetype="image/png")
    response.headers.set("Content-Type", "image/png")
    response.headers["Cache-Control"] = "max-age=604800"
    return response


def measurement_raw(measurement_id):
    """Get the raw data for the measurement"""
    measurement = models.Measurement.query.get_or_404(measurement_id)

    data_file = storage.get_measurement_file_data(measurement.filename)
    filename = get_download_filename(measurement)

    return send_file(data_file, as_attachment=True, download_name=filename, mimetype="octet-stream")


def measurement_download_csv(measurement_id: int):
    measurement_df = measurement_to_dataframe(measurement_id)
    if measurement_df is None:
        flash(
            "Measurement format not supported for plotting and/or analysis - could not download as csv file.",
            category="warning",
        )
        return redirect(request.referrer)
    return send_file(
        io.BytesIO(measurement_df.to_csv(index=False).encode()),
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"measurement_{measurement_id}.csv",
    )


def measurement_metadata(measurement_id):
    """Get the JSON representation of the measurement"""
    measurement = models.Measurement.query.get_or_404(measurement_id)
    return jsonify(Measurement().dump(measurement))


def measurement_calculate_heuristics(measurement_id: int):
    job_id = heuristics.trigger_measurement_heuristics_job(measurement_id)
    flash(f"Successfully triggered heuristics for measurement #{measurement_id}. Job ID #{job_id}.")
    return redirect(url_for("frontend.measurement", measurement_id=measurement_id))


def load_analysis_data(obj, rows: list[models.Measurement]) -> dict[str, list[int]]:
    return {**load_maaf_measurement_table(obj, rows)}


def measurement_mark_por(measurement_id):
    measurement = models.Measurement.query.get_or_404(measurement_id)

    measurement.is_por = True
    models.db.session.add(measurement)
    models.db.session.commit()
    delete_cached(models.Run, measurement.run_id, None)

    if request.referrer:
        flash(f"Set the measurements #{measurement_id} as por.")
        return redirect(url_for("frontend.measurement", measurement_id=measurement_id))


def measurement_mark_not_por(measurement_id):
    measurement = models.Measurement.query.get_or_404(measurement_id)

    measurement.is_por = False
    models.db.session.add(measurement)
    models.db.session.commit()
    delete_cached(models.Run, measurement.run_id, None)

    if request.referrer:
        flash(f"Set the measurement #{measurement_id} as not por.")
        return redirect(url_for("frontend.measurement", measurement_id=measurement_id))


def measurement_mark_bad(measurement_id):
    measurement = models.Measurement.query.get_or_404(measurement_id)

    measurement.is_bad = True
    models.db.session.add(measurement)
    models.db.session.commit()
    delete_cached(models.Run, measurement.run_id, None)

    if request.referrer:
        flash(f"Set the measurement #{measurement_id} as bad.")
        return redirect(url_for("frontend.measurement", measurement_id=measurement_id))


def measurement_mark_not_bad(measurement_id):
    measurement = models.Measurement.query.get_or_404(measurement_id)

    measurement.is_bad = False
    models.db.session.add(measurement)
    models.db.session.commit()
    delete_cached(models.Run, measurement.run_id, None)

    if request.referrer:
        flash(f"Set the measurement #{measurement_id} as not bad.")
        return redirect(url_for("frontend.measurement", measurement_id=measurement_id))


def add_measurements_to_dataset_via_search():
    form = request.form
    dataset = models.DataSet.query.get_or_404(int(form.get("dataset")))
    measurement_ids = form.get("measurement_ids").split(",")
    measurements = models.Measurement.query.filter(models.Measurement.id.in_(measurement_ids)).all()
    add_measurements_to_dataset(measurements, dataset)
    return redirect(url_for("frontend.measurement_search"))
