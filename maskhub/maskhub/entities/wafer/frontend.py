import pandas as pd
import sqlalchemy
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy import nullsfirst, case
from werkzeug.datastructures import MultiDict
from flask import flash, render_template, request, send_file, redirect
from flask_wtf import FlaskForm
from maskhub import links, minimap, models, joins
from maskhub import wafermap
from maskhub.core import qrlabel
from maskhub.core.associations import (
    associate_references_to_dependent_model,
    get_object_ids_to_link,
)
from maskhub.mes.queries import execute_mes_query, container_all_details_query
from maskhub.wafermap import form as wafermap_form
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.measurement.frontend import load_analysis_data
from maskhub.entities.test_request.configuration import is_npi
from maskhub.entities.wafer.forms import WaferForm
from maskhub.analysis_functions.utils.queries import (
    get_good_latest_analyses_for_measurement_ids,
)
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from typing import Optional
import io


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule(
            "/wafers/<int:wafer_id>/minimap",
            endpoint="wafer_minimap",
            view_func=wafer_minimap,
        )
        bp.add_url_rule(
            "/runfile/minimap",
            endpoint="runfile_minimap",
            view_func=runfile_minimap,
        )
        bp.add_url_rule(
            "/wafers/<int:wafer_id>/qrlabel",
            endpoint="wafer_qrlabel",
            view_func=wafer_qrlabel,
        )
        bp.add_url_rule(
            "/wafers/meta",
            endpoint="wafer_metadata_upload",
            view_func=wafer_metadata_upload,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/wafers/<int:wafer_id>/heuristic_report",
            endpoint="wafer_heuristic_report",
            view_func=get_heuristic_result_report,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/wafers/<int:wafer_id>/wafermap_form",
            endpoint="wafermap_form",
            view_func=wafermap_form_view,
        )
        bp.add_url_rule(
            "/wafers/expandable/<field_name>",
            endpoint="wafers_expand_fieldlist",
            view_func=_show_expandable_list,
            methods=["GET"],
        )
        bp.add_crud_class(WaferCrud)


class WaferCrud(crud.Crud):
    """CRUD for wafers"""

    model = models.Wafer
    form = WaferForm
    extra_buttons = "wafer/buttons.html"
    downloadable = False

    def get_tabs(self):
        """Generates all the tabs"""
        yield WaferOverviewTab()
        yield tabs.InfiniteScrollTab(models.Die)
        yield TestTrackingTab()
        yield tabs.InfiniteScrollTab(models.Analysis)
        yield tabs.InfiniteScrollTab(models.SpecLimitResult)
        yield ScreeningTab()
        yield tabs.InfiniteScrollTab(models.Measurement, load_analysis_data)
        yield WafersReferenceTab(target_model=models.Wafer)
        yield WafersDependentTab(target_model=models.Wafer)
        yield tabs.EditTab(form=self.form)
        yield tabs.DeleteTab()

    def new(self):
        form = self._get_model_form()
        if request.method == "POST" and form.validate():
            obj = self.model()
            for key, val in form.data.items():
                if hasattr(obj, key):
                    setattr(obj, key, val)
            models.db.session.add(obj)
            try:
                models.db.session.flush()
                association_rows = [{"reference_model": models.Wafer, "reference_ids": get_object_ids_to_link(models.Wafer)}]
                associate_references_to_dependent_model(obj, association_rows)
                models.db.session.commit()
                return redirect(self.url("overview", obj.id))
            except (LookupError, sqlalchemy.exc.IntegrityError) as e:
                models.db.session.rollback()
                flash(f"Error creating {self.model_name}")
                flash(str(e))
                return render_template(self.new_template, form=form, crud=self)
        return self.render_form_template_with_hidden_fields(form=form)

    def edit(self, obj, form, *args, **kwargs):
        try:
            for key, val in form.data.items():
                if hasattr(obj, key) and val and val != getattr(obj, key):
                    setattr(obj, key, val)
            models.db.session.add(obj)

            if [key for key in request.form.keys() if key.startswith("reference_wafer_id")]:
                models.db.session.flush()
                association_rows = [{"reference_model": models.Wafer, "reference_ids": get_object_ids_to_link(models.Wafer)}]
                associate_references_to_dependent_model(obj, association_rows)

            models.db.session.commit()
            flash(f"Updated {obj.model_name}: {obj.name}")
            return redirect(self.url("overview", obj.id))
        except (LookupError, sqlalchemy.exc.IntegrityError) as e:
            models.db.session.rollback()
            flash(f"Error creating {self.model_name}")
            flash(str(e))
            return redirect(request.referrer)

    def _get_model_form(self) -> FlaskForm:
        model_form_items = {
            key: value for key, value in request.form.items() if not (key.startswith("wafer_id-") and (key.endswith("-wafer_id")))
        }
        model_form = self.form
        return model_form(**model_form_items)


class WaferOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        """Get all the cards"""
        yield cards.Card(template="wafer/actions.html", load=self.find_mask)
        yield cards.Card(template="test_request/display_mes_carriers.html", load=self.display_mes_details)
        yield cards.Card(template="wafer/metadata.html")
        yield WafermapCard()

    def find_mask(self, obj, **kwargs):
        """Find distinct Masks related to this wafer by measurements"""
        q = (
            joins.query(models.Mask)
            .join(models.Cell, models.Mask.id == models.Cell.mask_id)
            .join(models.Device, models.Device.cell_id == models.Cell.id)
            .join(models.Measurement, models.Measurement.device_id == models.Device.id)
            .join(models.Die, models.Die.id == models.Measurement.die_id)
            .filter(models.Die.wafer_id == obj.id)
            .distinct()
        )
        masks = q.all()
        return {"masks": masks}

    def display_mes_details(self, wafer: models.Wafer):
        wafer = models.Wafer.query.get_or_404(wafer.id)
        wafer_ids = [wafer.name]
        container_id_carrier_dic = _get_wafer_all_details_from_mes(wafer_ids, container_all_details_query())
        non_carrier_containers = [wid for wid in wafer_ids if wid not in container_id_carrier_dic] if container_id_carrier_dic else []

        return dict(
            container_details_dic=container_id_carrier_dic,
            non_carrier_containers=non_carrier_containers,
            unique_container_ids=wafer_ids,
        )


class WafermapCard(cards.Card):
    name = "wafermap"
    template = ("wafer/wafermap/wafermap.html",)
    empty_spec = "data.wafermap"
    empty_message = "Could not render wafermap."
    has_endpoint = True

    def load(self, obj):
        form = wafermap_form.get_form(obj)
        wafermap_data = wafermap.wafermap(obj, form)
        return dict(form=form, **wafermap_data, die_template="object_with_images.html")


class AnalysesScrollCard(cards.InfiniteScrollCard):
    def query(self, wafer):
        measurement_ids = [
            m.id
            for m in (
                models.Measurement.query.join(models.Die)
                .join(models.Wafer)
                .filter(models.Wafer.id == wafer.id)
                .with_entities(models.Measurement.id)
                .all()
            )
        ]
        return get_good_latest_analyses_for_measurement_ids(measurement_ids).order_by(
            nullsfirst(models.Analysis.measurement_id), models.Analysis.id.desc()
        )


class ScreeningScrollCard(cards.InfiniteScrollCard):
    def query(self, wafer):
        analyses = (
            models.Analysis.query.join(models.Wafer, models.Analysis.wafer_id == wafer.id)
            .filter(models.Analysis.is_bad.is_(False))
            .filter(models.Analysis.is_latest.is_(True))
            .distinct()
        )
        return analyses


class ScreeningTab(tabs.InfiniteScrollTab):
    name = "Screening Analyses"
    title = "Screening Analyses"
    target_model = models.Analysis
    icon = "fas fa-check-square"

    def get_cards(self):
        yield ScreeningScrollCard(target_model=self.target_model)

    def count(self, wafer):
        return (
            models.Analysis.query.join(models.Wafer, models.Analysis.wafer_id == wafer.id)
            .filter(models.Analysis.is_bad.is_(False))
            .filter(models.Analysis.is_latest.is_(True))
            .with_entities(models.Analysis.id)
            .distinct()
            .count()
        )


class WafersReferenceTab(tabs.InfiniteScrollTab):
    title = "Reference Wafers"
    name = "Reference Wafers"
    endpoint = "wafer_reference_tab"
    dependent_model = models.Wafer
    target_model = models.Wafer

    def count(self, wafer: models.Wafer):
        return len(wafer.reference_wafers)

    def get_cards(self):
        yield WafersReferenceCard(target_model=self.target_model)


class WafersDependentTab(tabs.InfiniteScrollTab):
    title = "Dependent Wafers"
    name = "Dependent Wafers"
    endpoint = "wafer_dependent_tab"
    dependent_model = models.Wafer
    target_model = models.Wafer

    def count(self, wafer: models.Wafer):
        return len(wafer.dependent_wafers)

    def get_cards(self):
        yield WafersDependentCard(target_model=self.target_model)


class WafersReferenceCard(cards.InfiniteScrollCard):
    target_model = models.Wafer
    row_template = "wafer/preview.html"
    title = "Reference Wafers"
    model_name_overwrite = "reference wafers"

    def query(self, wafer: models.Wafer):
        query = models.Wafer.query.join(
            models.wafer_wafer_association,
            models.wafer_wafer_association.c.reference_wafer_id == models.Wafer.id,
        ).filter(models.wafer_wafer_association.c.dependent_wafer_id == wafer.id)
        return query


class WafersDependentCard(cards.InfiniteScrollCard):
    target_model = models.Wafer
    row_template = "wafer/preview.html"
    title = "Dependent Wafers"
    model_name_overwrite = "dependent wafers"

    def query(self, wafer: models.Wafer):
        query = models.Wafer.query.join(
            models.wafer_wafer_association,
            models.wafer_wafer_association.c.dependent_wafer_id == models.Wafer.id,
        ).filter(models.wafer_wafer_association.c.reference_wafer_id == wafer.id)
        return query


class TestTrackingTab(tabs.InfiniteScrollTab):
    title = "Wafer Test Requests"
    target_model = models.TestRequest

    def count(self, wafer: models.Wafer):
        return get_test_requests_for_wafer_query(wafer).count()

    def get_cards(self):
        yield TestRequestsCard(self.target_model, row_template="test_request/preview.html", extra_data=get_test_request_status_enum)


class TestRequestsCard(cards.InfiniteScrollCard):
    def query(self, wafer):
        return get_test_requests_for_wafer_query(wafer)


def get_test_request_status_enum(self, testrequests):
    return dict(
        test_request_status_enum=TestRequestStatus,
        npi_requests={testrequest.id: is_npi(testrequest) for testrequest in testrequests},
    )


def get_test_requests_for_wafer_query(wafer):
    status_order = [
        TestRequestStatus.testing_in_progress.name,
        TestRequestStatus.engineering_testing.name,
        TestRequestStatus.test_queue.name,
        TestRequestStatus.pre_queue.name,
        TestRequestStatus.test_definition_inbox.name,
        TestRequestStatus.operations_inbox.name,
        TestRequestStatus.incoming_wip.name,
        TestRequestStatus.completed.name,
        TestRequestStatus.archived.name,
    ]
    status_case = case(
        {status: index for index, status in enumerate(status_order)},
        value=models.TestRequest.status,
    )
    test_requests = (
        models.TestRequest.query.join(
            models.test_request_material_associations, models.TestRequest.id == models.test_request_material_associations.c.test_request_id
        )
        .join(models.Wafer, models.Wafer.id == models.test_request_material_associations.c.wafer_id)
        .filter(models.Wafer.id == wafer.id)
        .filter(models.TestRequest.meta["form_data"]["test_type"].astext == "Wafer")
        .order_by(status_case)
    )

    return test_requests


def wafermap_form_view(wafer_id):
    """Render the wafermap form for HTMX"""
    wafer = models.Wafer.query.get_or_404(wafer_id)
    form = wafermap_form.get_form(wafer)
    return render_template("wafer/wafermap/form.html", form=form, obj=wafer)


def wafer_minimap(wafer_id):
    """Generates a minimap of a wafer as SVG"""
    scale = int(request.args.get("width", 100))

    arg = request.args.get("dies", "")
    selected_dies = [int(i) for i in arg.split(",")] if arg else []

    arg = request.args.get("die_coordinates", "")
    die_coordinates = [[int(i) for i in x.split(",")] for x in arg.split("_")] if arg else []

    response = minimap.render_wafer_minimap(wafer_id, scale, selected_dies=selected_dies, die_coordinates=die_coordinates)
    return response


def runfile_minimap():
    """Generates a minimap of a wafer as SVG"""
    scale = int(request.args.get("width", 100))

    arg = request.args.get("die_coordinates", "")
    die_coordinates = [[int(i) for i in x.split(",")] for x in arg.split("_")] if arg else []

    response = minimap.render_wafer_minimap(width=scale, die_coordinates=die_coordinates)
    return response


def wafer_qrlabel(wafer_id):
    """Render a QR code PDF"""
    wafer = models.Wafer.query.get(wafer_id)
    data = dict(Lot=wafer.lot.name)
    url = "https://maskhub.psiquantum.com" + links.link_url(wafer)
    pdf = qrlabel.render_pdf(wafer.name, wafer.id, data, url)
    filename = f"wafer_{wafer.id}.pdf"
    return send_file(pdf, as_attachment=True, download_name=filename, mimetype="document/pdf")


def wafer_metadata_upload():
    try:
        meta_df = pd.read_csv(request.files["wafer_meta"])
    except UnicodeDecodeError:
        request.files["wafer_meta"].stream.seek(0)
        meta_df = pd.read_csv(request.files["wafer_meta"], encoding="ISO-8859-1")

    try:
        meta_mapping = _get_wafer_meta_mapping(meta_df)
        updated_wafers = _update_meta_and_get_relevant_wafers(meta_mapping)
        leftover_wafers = set(meta_mapping.keys()) - set(updated_wafers)

        if leftover_wafers:
            if len(updated_wafers) == 0:
                message = "No meta was uploaded. None of the wafers are in the db."
                category = "warning"
            else:
                message = f"Meta was uploaded for some wafers, but not for these: {leftover_wafers}"
                category = "warning"
        else:
            message = "Successfully uploaded meta for all wafers!"
            category = "success"

    except Exception as err:
        message = "Failed to parse csv: " + str(err)
        leftover_wafers = ""
        category = "danger"

    flash(message, category)
    return ""


def _get_wafer_all_details_from_mes(ids: set[str], query: str) -> dict[str, str]:
    results = execute_mes_query(query, (tuple(ids),))
    if not results:
        return None
    results = {
        result["ContainerName"].strip(): tuple(value for key, value in result.items() if key != "ContainerName") for result in results
    }
    return results


def _update_meta_and_get_relevant_wafers(meta_mapping: dict):
    name_list = list(meta_mapping.keys())

    wafers = models.Wafer.query.filter(models.Wafer.name.in_(name_list)).all()

    if wafers:
        metas = {wafer.name: wafer.meta if wafer.meta else {} for wafer in wafers}

        for wafer_name, column_pairs in meta_mapping.items():
            if wafer_name in metas and column_pairs:
                for key, value in column_pairs.items():
                    if key and value != "N/A":
                        if not isinstance(value, bool):
                            try:
                                converted_value = float(value)
                                metas[wafer_name][key] = converted_value
                            except ValueError:
                                metas[wafer_name][key] = value
                        else:
                            metas[wafer_name][key] = value

        for wafer in wafers:
            wafer.meta = metas[wafer.name]
            flag_modified(wafer, "meta")
            models.db.session.add(wafer)

        models.db.session.commit()

        return set(metas.keys())

    return set()


def _get_wafer_meta_mapping(meta_df: pd.DataFrame) -> dict:
    try:
        meta_df = meta_df.set_index("wafer_id").fillna("N/A")
    except KeyError:
        meta_df = meta_df.set_index("Wafer ID").fillna("N/A")

    result_dict = meta_df.to_dict(orient="records")

    return {wafer_id.strip(): values for wafer_id, values in zip(meta_df.index, result_dict) if not pd.isna(wafer_id)}


def _get_heuristic_list_status(results: list[Optional[bool]]) -> str:
    if None in results:
        return "Undefined"
    else:
        total = sum(results)
        if total == len(results):
            return "Success"
        return "Failed"


def get_heuristic_result_report(wafer_id: int) -> pd.DataFrame:
    records = (
        models.Device.query.join(models.Cell)
        .join(models.Measurement)
        .join(models.Run)
        .join(models.HeuristicResult, isouter=True)
        .join(models.Die)
        .join(models.Wafer)
        .join(models.Lot)
        .filter(models.Wafer.id == wafer_id)
        .with_entities(
            models.Measurement.id,
            models.Run.id,
            models.Run.name,
            models.Cell.name,
            models.Device.x,
            models.Device.y,
            models.Die.id,
            models.Die.x,
            models.Die.y,
            models.Wafer.id,
            models.Wafer.name,
            models.Lot.id,
            models.Lot.name,
            models.HeuristicResult.success,
        )
        .all()
    )
    if not records:
        flash("Did not find any measurements for the wafer", category="warning")
        if request.referrer:
            return redirect(f"/wafers/{wafer_id}")
        else:
            return ""

    col_list = [
        "measurement_id",
        "run_id",
        "run_name",
        "device_name",
        "device_x",
        "device_y",
        "die_id",
        "die_x",
        "die_y",
        "wafer_id",
        "wafer_name",
        "lot_id",
        "lot_name",
        "heuristic_success",
    ]
    records_df = pd.DataFrame(records, columns=col_list)

    aggregated_df = records_df.groupby(col_list[:-1]).agg({"heuristic_success": list}).reset_index()
    aggregated_df["heuristic_pass_fail_report"] = aggregated_df.apply(lambda x: _get_heuristic_list_status(x.heuristic_success), axis=1)

    final_df = aggregated_df.drop(columns="heuristic_success").drop_duplicates()

    return send_file(
        io.BytesIO(final_df.to_csv(index=False).encode("utf-8")),
        as_attachment=True,
        download_name=f"heuristic_result_report-wafer-{wafer_id}.csv",
        mimetype="text/csv",
    )


def _show_expandable_list(field_name):
    target_index = request.args.get("target_index")
    expandable_list = _get_dynamic_field(field_name, target_index)

    return expandable_list.resize_and_render(request.args.get("action", None))


def _get_dynamic_field(field_name, index):
    form = _build_wafer_form(request.args, index=index)
    return getattr(form, field_name)


def _build_wafer_form(form_data, index):
    if isinstance(form_data, MultiDict):
        return WaferForm(formdata=form_data, index=index)
    return WaferForm(formdata=None, index=index, **form_data)
