import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from sqlalchemy import delete, func
from flask import request, send_file, session, redirect, render_template, flash, url_for, current_app, has_request_context
from flask_wtf import FlaskForm
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub.counting import delete_cached
from maskhub import jobs
from maskhub import models
from maskhub.core.frontend.filters import duration_hours
from maskhub.entities.run.extra_search_data import get_measurement_info
from maskhub.entities.standard_test.search import load_por_runfile_flag_data
from maskhub.entities.standard_test.runfile import get_test_runfile_duration, get_por_runfile
from maskhub.entities.measurement.frontend import load_analysis_data
from maskhub.testrunfile_autogen import generator
from maskhub.mes.queries import execute_mes_query
from maskhub.models import TestRequest
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.mes.queries import container_all_details_query
from maskhub.core.auth.startup import get_current_user
from maskhub.core.cloud_jobs.tracking import _get_lambda_user
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.storage import store_request_runfile
from maskhub.entities.test_request import notify
from maskhub.entities.test_request.configuration import (
    get_supported_tests,
    departments,
    fabs,
    get_unique_die_ids_in_material_details,
    get_unique_wafer_ids_in_material_details,
    get_standard_test_from_standard_device_list,
)
from maskhub.entities.test_request.mes import load_test_request_test_data_into_mes
from maskhub.entities.test_request.run_file import get_complete_runfile
from maskhub.entities.test_request.status_update import step_forward, set_status_on_mes
from maskhub.entities.test_request.sub_forms import (
    StatusForm,
    TestAndMeasurementForm,
    TestInstructionsForm,
    TestTimeForm,
    OPERATIONS_INBOX_TEST_TYPE,
    STORAGE_TEST_TYPE,
)
from maskhub.entities.test_request.test_request_definition import (
    DieSelection,
    CountDieSelection,
    get_die_selection,
    get_die_selection_for_request_view,
)
from maskhub.entities.test_request.test_request_form import (
    InitialTestRequestForm,
    build_test_request_form,
    build_old_test_request_form,
)
from maskhub.entities.test_request.wafermap_summaries.por_counts import (
    get_por_wafermap_summary_plot,
)
from maskhub.entities.test_request.wafermap_summaries.heuristic_performance import (
    get_heuristic_wafermap_summary_plot,
)
from maskhub.entities.test_request.configuration import (
    allowed_test_time_diff_hours,
    is_npi,
    get_standard_tests_for_test_request,
)
from maskhub.entities.test_request.planning_board import (
    get_planning_view,
    save_form_input,
    download_aggregated_view_report,
)
from maskhub.testrunfile_autogen.generator import INHERITED_MATERIAL_SHEET_HEADERS
from maskhub.entities.test_request.auto_completion import publish_dataset
from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy.exc import NoResultFound
from werkzeug.datastructures import ImmutableMultiDict


REQUIRED_MATERIAL_SUBMISSION_FIELDS = ["lot_id", "wafer_id", "tracking_id"]
NON_EDITABLE_STATUSES = [TestRequestStatus.test_queue.name, TestRequestStatus.testing_in_progress.name, TestRequestStatus.completed.name]


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_url_rule(
            "/testrequests/nested/<form_name>/<field_name>",
            view_func=show_nested_select,
            methods=["GET", "POST"],
        )
        bp.add_url_rule(
            "/testrequests/<testrequest_id>/runfile",
            view_func=download_runfile,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/testrequests/<testrequest_id>/runfile",
            view_func=upload_runfile,
            methods=["GET", "POST"],
        )
        bp.add_url_rule(
            "/testrequests/<testrequest_id>/status",
            view_func=update_status,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/testrequests/<testrequest_id>/operations_approval",
            view_func=set_operations_approval,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/testrequests/<testrequest_id>/test_approval",
            view_func=set_test_approval,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/testrequests/<testrequest_id>/copy",
            view_func=copy_test_request,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/testrequests/<testrequest_id>/test_instructions",
            view_func=set_test_instructions,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/testrequests/<testrequest_id>/set_test_priority",
            view_func=set_test_priority,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/testrequests/<testrequest_id>/set_needed_by_date",
            view_func=set_test_request_needed_by_date,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/testrequests/<int:testrequest_id>/generate_runfile",
            view_func=trigger_runfile_generation_job,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/testrequests/<int:testrequest_id>/display_mes_carriers",
            endpoint="display_mes_carriers",
            view_func=display_test_request_wafer_mes_carriers,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/testrequests/get_planning_view",
            endpoint="test_request_get_planning_view",
            view_func=get_planning_view,
            methods=["GET", "POST"],
        )
        bp.add_url_rule(
            "/testrequests/save_form_input",
            endpoint="test_request_save_form_input",
            view_func=save_form_input,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/testrequests/download_aggregated_view_report",
            endpoint="test_request_download_aggregated_view_report",
            view_func=download_aggregated_view_report,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/testrequests/<int:testrequest_id>/estimate_run_duration",
            endpoint="testrequest_estimate_runfile_test_duration",
            view_func=estimate_testrequest_test_duration,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/testrequests/<int:testrequest_id>/set_run_duration",
            endpoint="testrequest_set_runfile_test_duration",
            view_func=set_testrequest_test_duration,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/testrequests/estimate_test_time",
            endpoint="testrequest_estimate_test_duration",
            view_func=get_estimated_test_time,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/testrequests/get_wafers_based_on_validation_lot_id",
            endpoint="testrequest_get_wafers_based_on_validation_lot_id",
            view_func=get_wafers_based_on_validation_lot_id,
            methods=["GET", "POST"],
        )
        bp.add_url_rule(
            "/testrequests/<int:testrequest_id>/update_wafer_priorities_and_completion",
            endpoint="testrequest_update_wafer_priorities_and_completion",
            view_func=update_wafer_priorities_and_completion,
            methods=["POST"],
        )
        bp.add_crud_class(TestRequestCrud)


class TestRequestCrud(crud.Crud):
    model = models.TestRequest
    button_template = "test_request/buttons.html"
    downloadable = False

    def new(self):
        if request.method == "POST":
            return self._post_new()
        return self._get_new()

    def get_tabs(self):
        yield TestRequestOverviewTab()
        yield TestRequestWafermapSummaryTab()
        yield tabs.BasicTab(
            icon="fas fa-flag",
            title="Runfile report",
            name="trf_report",
            template="test_request/trf_report.html",
        )
        yield WaferPriorityCompletionTab()
        yield tabs.InfiniteScrollTab(models.Run, extra_data=get_measurement_info)
        yield tabs.InfiniteScrollTab(models.Measurement, load_analysis_data)
        yield tabs.InfiniteScrollTab(models.DataSet, row_template="data_set/preview.html")
        yield TestRequestEditTab()
        yield tabs.DeleteTab()

    def _get_new(self):
        if "test_type" not in request.args:
            return InitialTestRequestForm(get_supported_tests()).render_form()

        form = InitialTestRequestForm(get_supported_tests(), formdata=request.args)

        if not form.validate():
            return form.render_form()

        final_form = build_test_request_form(
            {
                "test_type": request.args["test_type"],
                "material": form.data,
            }
        )
        final_form.overview.form.name.data = session["user"]["preferred_username"]

        return self._show_new_form(final_form)

    def edit(self, test_request, form, *args, **kwargs):
        """Update an object"""
        test_request.meta = {
            "form_data": form.data,
        }
        test_request.updated = datetime.now(timezone.utc)
        test_request.description = form.data["overview"]["description"]
        test_request.test_instructions = form.data["test_details"]["test_instructions"]
        if form.data.get("material_details", {}) and form.data["material_details"].get("validation_lot_id"):
            validation_lot = models.ValidationLot.query.get(form.data["material_details"]["validation_lot_id"])
            if not validation_lot:
                raise LookupError("Could not find validation lot ID in database.")
            else:
                test_request.meta["form_data"]["material_details"]["lot_description"] = validation_lot.name
                flag_modified(test_request, "meta")
        else:
            validation_lot = None

        if request.form:
            db_wafer_ids, unique_wafer_names = get_db_wafer_ids_and_unique_wafer_names(request.form)
            if form.data.get("test_details", {}).get("test_goal"):
                test_request.test_goal = form.data.get("test_details", {}).get("test_goal")
            if db_wafer_ids:
                test_request.meta["form_data"]["material_details"]["db_wafer_ids"] = ",".join(db_wafer_ids)
            test_request.meta["form_data"]["material_details"]["wafer_id"] = ",".join(unique_wafer_names)
            flag_modified(test_request, "meta")
        else:
            unique_wafer_names = []

        if validation_lot and unique_wafer_names:
            if db_wafer_ids:
                lot_names = models.Lot.query.join(models.Wafer).filter(models.Wafer.id.in_(db_wafer_ids)).all()
                test_request.meta["form_data"]["material_details"]["lot_id"] = lot_names[0].name
                test_request.wafers = models.Wafer.query.filter(models.Wafer.id.in_(db_wafer_ids)).all()
            else:
                lot_names = [
                    wrr.vendor_lot_name
                    for wrr in validation_lot.wafer_receive_requests
                    for wafer in wrr.wafers
                    if wafer.name in unique_wafer_names
                ]
                test_request.meta["form_data"]["material_details"]["lot_id"] = lot_names[0]
            flag_modified(test_request, "meta")

        standard_test = get_standard_test_from_standard_device_list(form.data["test_details"]["standard_device_list"])
        previous_standard_tests = [st.id for st in test_request.standard_tests]
        if standard_test:
            test_request.standard_tests = get_standard_tests_for_test_request(standard_test.id)
            delete_cached(models.TestRequest, test_request.id, models.StandardTest)
            delete_cached(models.StandardTest, standard_test.id, models.TestRequest)
        else:
            test_request.standard_tests = []
            delete_cached(models.TestRequest, test_request.id, models.StandardTest)
            for st_id in previous_standard_tests:
                delete_cached(models.StandardTest, st_id, models.TestRequest)

        test_request.is_npi = is_npi(test_request)

        test_request.test_time = get_test_request_standard_test_por_test_duration(test_request)[0]
        if test_request.test_time != 0 and test_request.standard_tests[0].compatible_stations:
            test_request.compatible_stations = test_request.standard_tests[0].compatible_stations
            if not test_request.has_runfile:
                trigger_runfile_generation_job(test_request.id)
            update_status(test_request.id, TestRequestStatus.pre_queue.name)

        if form.data["overview"].get("needed_by_date"):
            test_request.needed_by_date = datetime.strptime(form.data["overview"]["needed_by_date"], "%Y-%m-%d").date()
        else:
            test_request.needed_by_date = None

        models.db.session.commit()
        flash(f"Updated {test_request.name}")
        delete_cached(models.TestRequest, test_request.id, None)
        return redirect(self.url("overview", test_request.id))

    def _post_new(self):
        # TODO: Remove - this is a nasty hack to pass form data via aclient on tests
        if request.form.get("flattened"):
            request.form = _unflatten_form_data(request.form)
        form = build_test_request_form(request.form)

        if not form.validate():
            flash(form.errors, category="danger")
            return self._show_new_form(form)

        test_request = self._create_test_request(form)
        load_test_request_test_data_into_mes(test_request)
        return redirect(f"/testrequests/{test_request.id}", code=302)

    @staticmethod
    def _show_new_form(form):
        return render_template("test_request/new_with_type.html", form=form, action="/testrequests/new")

    @staticmethod
    def _create_test_request(form):
        form_data = form.data

        if form_data.get("material"):
            test_request = TestRequest(
                requestor_id=get_current_user().id,
                mask_id=form_data["material"]["mask_id"],
                meta={
                    "form_data": form_data,
                },
                status=_get_status_based_on_test_type(form_data),
                description=form_data["test_details"].get("description"),
                test_instructions=form_data["test_details"]["test_instructions"],
            )
        else:
            if form_data["overview"]["priority"] == "High":
                priority = 75
            elif form_data["overview"]["priority"] == "Medium":
                priority = 50
            else:
                priority = 25

            if form_data.get("material_details", {}) and form_data["material_details"].get("validation_lot_id"):
                validation_lot = models.ValidationLot.query.get(form_data["material_details"]["validation_lot_id"])
                if not validation_lot:
                    raise LookupError("Could not find validation lot ID in database.")
                else:
                    form_data["material_details"]["lot_description"] = validation_lot.name
            db_wafer_ids = []
            unique_wafer_names = []
            db_wafers = []
            if request.form:
                db_wafer_ids, unique_wafer_names = get_db_wafer_ids_and_unique_wafer_names(request.form)
                if db_wafer_ids:
                    db_wafers = models.Wafer.query.filter(models.Wafer.id.in_(db_wafer_ids)).all()
            if form_data.get("material_details", {}).get("validation_lot_id", {}) and unique_wafer_names:
                form_data["material_details"]["wafer_id"] = ",".join(unique_wafer_names)
                if db_wafer_ids:
                    form_data["material_details"]["db_wafer_ids"] = ",".join(db_wafer_ids)
                    lot_names = models.Lot.query.join(models.Wafer).filter(models.Wafer.id.in_(db_wafer_ids)).all()
                    form_data["material_details"]["lot_id"] = lot_names[0].name
                    db_wafers = models.Wafer.query.filter(models.Wafer.id.in_(db_wafer_ids)).all()
                else:
                    lot_names = [
                        wrr.vendor_lot_name
                        for wrr in validation_lot.wafer_receive_requests
                        for wafer in wrr.wafers
                        if wafer.name in unique_wafer_names
                    ]
                    form_data["material_details"]["lot_id"] = lot_names[0]
                    db_wafers = []

            test_request = TestRequest(
                requestor_id=get_current_user().id,
                mask_id=form_data["overview"]["mask_id"],
                meta={
                    "form_data": form_data,
                },
                status=_get_status_based_on_test_type(form_data),
                description=form_data["overview"].get("description"),
                test_instructions=form_data["test_details"]["test_instructions"],
                priority=priority,
                test_goal=form_data.get("test_details", {}).get("test_goal"),
                needed_by_date=datetime.strptime(form_data["overview"]["needed_by_date"], "%Y-%m-%d").date()
                if form_data["overview"].get("needed_by_date")
                else None,
                wafers=db_wafers,
            )

        standard_test = get_standard_test_from_standard_device_list(form.data["test_details"]["standard_device_list"])
        if standard_test:
            test_request.standard_tests = get_standard_tests_for_test_request(standard_test.id)
        else:
            test_request.standard_tests = []

        test_request.is_npi = is_npi(test_request)

        test_request.test_time = get_test_request_standard_test_por_test_duration(test_request)[0]
        if test_request.test_time != 0 and test_request.standard_tests[0].compatible_stations:
            models.db.session.add(test_request)
            models.db.session.flush()
            test_request.compatible_stations = test_request.standard_tests[0].compatible_stations
            trigger_runfile_generation_job(test_request.id)
            update_status(test_request.id, TestRequestStatus.pre_queue.name)

        models.db.session.add(test_request)
        models.db.session.commit()
        notify.on_submit(test_request)

        return test_request


class TestRequestViewCard(cards.Card):
    name = "view"
    template = "test_request/view.html"
    has_endpoint = True
    allow_post = True


class MESMismatchStatusNotificationCard(cards.Card):
    name = "mes_mismatch_notify"
    template = "test_request/mes_mismatch_notify.html"

    def is_visible(self, testrequest: models.TestRequest, **kwargs):
        test_type = testrequest.meta.get("form_data", {}).get("test_details", {}).get("test_type")
        if test_type not in [OPERATIONS_INBOX_TEST_TYPE, STORAGE_TEST_TYPE]:
            return True
        return False

    def load(self, testrequest: models.TestRequest):
        mes_status = _get_mes_status(testrequest.id)
        return {"mes_status": mes_status}


class TestRequestOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield MESMismatchStatusNotificationCard()
        yield cards.MAAFJobsCard()
        yield TestRequestViewCard(load=self.load_additional_data_for_view)
        yield cards.InfiniteScrollCard(
            target_model=models.TestRequestGroup,
            row_template="test_request_group/preview.html",
        )
        yield cards.InfiniteScrollCard(
            target_model=models.StandardTest,
            row_template="standard_test/preview.html",
            extra_data=load_por_runfile_flag_data,
        )

    def load_additional_data_for_view(self, test_request):
        teststation = (
            models.TestStation.query.filter(models.TestStation.signal >= datetime.now(timezone.utc) - timedelta(minutes=5))
            .filter(models.TestStation.hostname == request.remote_addr)
            .one_or_none()
        )
        maskhub_user_id = get_current_user().id

        if not _has_form_data(test_request):
            return {
                "minimal_data": True,
                "hostname": teststation.hostname if teststation else None,
                "maskhub_user_id": maskhub_user_id,
            }

        form_data = test_request.meta["form_data"]
        status = TestRequestStatus[test_request.status]

        if form_data.get("material_details"):
            return {
                "minimal_data": False,
                "fabs": fabs,
                "departments": departments,
                "form_data": form_data,
                "teg_description": self._get_teg_description(form_data),
                "dies": self._get_dies(form_data["material_details"]),
                "die_selection": get_die_selection_for_request_view(form_data["material_details"]),
                "status": status,
                "status_form": StatusForm(status=status.name),
                "test_instructions_form": TestInstructionsForm(test_instructions=test_request.test_instructions),
                "test_and_measurement_form": TestAndMeasurementForm(
                    compatible_stations=test_request.compatible_stations,
                ),
                "test_time_form": TestTimeForm(),
                "test_temperatures": self._get_test_temperatures(form_data),
                "test_operator_whitelist": self.get_test_operator_whitelist(),
                "current_user": get_current_user(),
                "hostname": teststation.hostname if teststation else None,
                "maskhub_user_id": maskhub_user_id,
                "duration_out_of_spec": is_duration_mismatched(test_request),
                "standard_test_por_test_duration": get_test_request_standard_test_por_test_duration(test_request)[0],
                "standard_test_por_die_test_duration": get_test_request_standard_test_por_test_duration(test_request)[1],
            }
        else:
            return {
                "minimal_data": False,
                "fabs": fabs,
                "departments": departments,
                "form_data": form_data,
                "teg_description": self._get_teg_description(form_data),
                "dies": self._get_dies(form_data["dies"]),
                "die_selection": get_die_selection_for_request_view(form_data["dies"]),
                "status": status,
                "status_form": StatusForm(status=status.name),
                "test_instructions_form": TestInstructionsForm(test_instructions=test_request.test_instructions),
                "test_and_measurement_form": TestAndMeasurementForm(
                    compatible_stations=test_request.compatible_stations,
                ),
                "test_temperatures": self._get_test_temperatures(form_data),
                "hostname": teststation.hostname if teststation else None,
                "maskhub_user_id": maskhub_user_id,
                "test_time_form": TestTimeForm(),
                "test_operator_whitelist": self.get_test_operator_whitelist(),
            }

    @staticmethod
    def _get_dies(die_data):
        die_selection = get_die_selection(die_data)

        if isinstance(die_selection, CountDieSelection):
            return die_selection.name

        return f"{die_selection.name}: {die_selection.description}"

    @staticmethod
    def _get_test_temperatures(form_data):
        preset_temps = form_data["test_details"].get("preset_temperatures")
        custom_temps = form_data["test_details"].get("custom_temperatures")

        if custom_temps:
            custom_temps_list = [float(t) for t in custom_temps.split(",")]
        else:
            custom_temps_list = []

        return preset_temps + custom_temps_list if preset_temps or custom_temps_list else None

    @staticmethod
    def _get_teg_description(form_data):
        if form_data.get("material"):
            teg_mes_id = form_data["material"].get("teg_mes_id")
            mask_id = form_data["material"].get("mask_id")
        else:
            teg_mes_id = form_data["material_details"].get("teg_mes_id")
            mask_id = form_data["overview"].get("mask_id")

        subdies = models.Mask.query.get_or_404(mask_id).subdies

        for teg in subdies:
            if teg.mes_id == teg_mes_id:
                return f"{teg.name} ({teg_mes_id})"

        return "TEG not selected."

    @staticmethod
    def get_test_operator_whitelist():
        return [
            "Brennan Peterson",
            "Michael Nguyen",
            "Hannon Ayer",
            "Xinran Zhou",
            "Garrett Ross",
            "Onkar Puranik",
            "Mehdi Jadidi",
            "Chris Zuleeg",
            "Mayank Bansal",
            "Enrique Alameda-Basora",
            "Fake User",
        ]


class TestRequestWafermapSummaryTab(tabs.Tab):
    name = "wafermap_summaries"
    title = "Wafermap Summaries"
    icon = "fas fa-table"

    def get_cards(self):
        yield HeuristicPerformanceWaferMapSummaryCard()
        yield PORWaferMapSummaryCard()


class HeuristicPerformanceWaferMapSummaryCard(cards.Card):
    template = "test_request/wafermap_summaries/heuristic_performance.html"

    def load(self, testrequest):
        return get_heuristic_wafermap_summary_plot(testrequest.id)


class PORWaferMapSummaryCard(cards.Card):
    template = "test_request/wafermap_summaries/por_counts.html"

    def load(self, testrequest):
        return get_por_wafermap_summary_plot(testrequest.id)


class WaferPriorityCompletionTab(tabs.Tab):
    title = "Wafers"
    name = "wafers"
    icon = "fas fa-circle"

    def get_cards(self):
        yield cards.Card(template="test_request/wafer_priority_completion_update.html", load=self.load_extra_data)

    def load_extra_data(self, test_request: models.TestRequest):
        wafer_mapping_query = (
            select(
                models.test_request_material_associations.c.wafer_id,
                models.test_request_material_associations.c.priority,
                models.test_request_material_associations.c.is_completed,
            )
            .where(models.test_request_material_associations.c.test_request_id == test_request.id)
            .order_by(models.test_request_material_associations.c.priority.asc())
            .distinct()
        )
        results = models.db.session.execute(wafer_mapping_query).fetchall()
        wafers = models.Wafer.query.filter(models.Wafer.id.in_([r[0] for r in results])).all()
        wafer_mapping = {wafer.id: wafer for wafer in wafers}
        wafer_mapping_final = [(wafer_mapping[wid], priority, completed) for wid, priority, completed in results]
        return dict(wafer_mapping=wafer_mapping_final)


class TestRequestEditTab(tabs.EditTab):
    def get_cards(self):
        yield TestRequestEditCard()


class TestRequestEditCard(cards.EditCard):
    name = "edit"

    def get_form(self, test_request):
        if request.form:
            # TODO: Remove - this is a nasty hack to pass form data via aclient on tests
            if request.form.get("flattened"):
                request.form = _unflatten_form_data(request.form)
            return build_test_request_form(request.form)
        elif not _has_form_data(test_request):
            return None

        form_data = test_request.meta["form_data"]

        return build_test_request_form(form_data)

    def action(self, obj, form, *args, **kwargs):
        """Test requests are special"""
        if obj.status in NON_EDITABLE_STATUSES:
            flash(
                f"Cannot edit test request in these statuses {', '.join(NON_EDITABLE_STATUSES)}. Change status to edit request.",  # noqa
                category="danger",
            )
            return redirect(url_for("frontend.testrequest", testrequest_id=obj.id))

        response = self.tab.crud.edit(test_request=obj, form=form, *args, **kwargs)
        load_test_request_test_data_into_mes(obj)
        return response

    def get_template(self, is_async, is_empty):
        return "test_request/edit.html"


class WaferSelectForm(FlaskForm):
    wafer_id = SelectFieldDropdown(
        label="Wafer IDs",
        choices=[],
        multiple=True,
        search=True,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)


def get_wafers_based_on_validation_lot_id():
    validation_lot_id = request.args.get("material_details-validation_lot_id") or request.form.get("material_details-validation_lot_id")
    new_form = WaferSelectForm()

    if validation_lot_id:
        validation_lot = models.ValidationLot.query.get(int(validation_lot_id))
        if validation_lot:
            wafer_choices = []
            for wrr in validation_lot.wafer_receive_requests:
                for wafer in wrr.wafers:
                    wafer_choices.append((wafer.id, f"Wafer: {wafer.name}, Lot: {wafer.lot.name}"))
            new_form.wafer_id.choices = wafer_choices
    if request.args.get("test_request_id"):
        test_request = models.TestRequest.query.get(request.args["test_request_id"])
    else:
        test_request = None
    if request.referrer and "copy" in request.referrer:
        test_request = models.TestRequest.query.get(request.referrer.split("/")[-2])
    if test_request:
        if test_request.meta["form_data"]["material_details"].get("db_wafer_ids"):
            selected_wafer_ids = test_request.meta["form_data"]["material_details"]["db_wafer_ids"].split(",")
            new_form.wafer_id.data = [wid for wid in selected_wafer_ids]
        elif len(test_request.meta["form_data"]["material_details"]["wafer_id"]) > 0:
            selected_wafer_ids = test_request.meta["form_data"]["material_details"]["wafer_id"].split(",")
            new_form.wafer_id.data = [
                str(w.id)
                for w in models.Wafer.query.join(models.WaferReceiveRequest)
                .join(models.ValidationLot)
                .filter(models.Wafer.name.in_(selected_wafer_ids))
                .with_entities(models.Wafer.id)
                .all()
            ]
    return render_template("test_request/wafer_choices_based_on_validation_lot_id.html", new_form=new_form)


def copy_test_request(testrequest_id):
    test_request = TestRequest.query.get_or_404(testrequest_id)
    if test_request.meta["form_data"].get("material"):
        form = build_old_test_request_form(test_request.meta["form_data"])
    else:
        form = build_test_request_form(test_request.meta["form_data"])
    form.overview.form.name.data = session["user"]["preferred_username"]
    return render_template("test_request/new_with_type.html", form=form, action="/testrequests/new")


def update_status(testrequest_id, status=None):
    form = StatusForm(status=request.form["status"] if status is None else status)

    if not form.validate():
        return f"{form.status.data} is not a valid Test Request Status", 400

    new_status = TestRequestStatus[form.status.data]
    test_request = TestRequest.query.get_or_404(testrequest_id)
    test_time = float(request.form.get("test_time")) if request.form.get("test_time") else None

    set_status(test_request, new_status, test_time)
    return redirect(url_for("frontend.testrequest", testrequest_id=testrequest_id))


def set_status(test_request: models.TestRequest, new_status: TestRequestStatus, test_time=None):
    test_request.status = new_status.name
    test_request.updated = datetime.now(timezone.utc)

    compatible_stations = test_request.compatible_stations
    current_status = test_request.status

    if not test_request.is_npi:
        test_request.test_time = get_test_request_standard_test_por_test_duration(test_request)[0]

    if (
        (test_request.meta["form_data"]["test_type"] == "Wafer")
        and (new_status.name == TestRequestStatus.pre_queue.name or new_status.name == TestRequestStatus.test_queue.name)
        and (
            not compatible_stations
            or (test_time is None and test_request.test_time == 0 and not test_request.is_npi)
            or not (
                test_request.has_runfile
                or (test_request.standard_tests and (test_request.standard_tests[0] and get_por_runfile(test_request.standard_tests[0].id)))
            )
        )
    ):
        if has_request_context() and request.referrer:
            flash(
                "Uploading a good runfile, selecting compatible stations, and setting test time are required to move to queue.",
                category="danger",
            )

    elif (
        (test_request.meta["form_data"]["test_type"] == "Wafer")
        and (current_status == TestRequestStatus.pre_queue.name and new_status.name == TestRequestStatus.test_queue.name)
        or new_status == TestRequestStatus.test_queue.name
    ) and test_request.bad_runfile:
        if has_request_context() and request.referrer:
            flash(
                "Uploading a good runfile is required to move to queue from pre-queue.",
                category="danger",
            )

    else:
        if new_status.name == TestRequestStatus.completed.name:
            _populate_completed_fields(test_request)
            # promoting a dataset found
            publish_dataset(test_request, f"Completed Test Request Data #{test_request.id}")
        set_status_on_mes(test_request)
        models.db.session.commit()

    load_test_request_test_data_into_mes(test_request)
    if has_request_context() and request.referrer:
        flash(f"Updated status to {new_status.value}.")
        current_user = get_current_user()
    else:
        try:
            current_user = _get_lambda_user()
        except NoResultFound:
            current_user = get_current_user()
    notify.on_status_change(test_request, current_user)


def set_test_priority(testrequest_id):
    test_request = TestRequest.query.get_or_404(testrequest_id)
    if test_request.status in NON_EDITABLE_STATUSES:
        flash(
            f"Cannot edit test request in these statuses {', '.join(NON_EDITABLE_STATUSES)}. Change status to edit request.",  # noqa
            category="danger",
        )
        return redirect(url_for("frontend.testrequest", testrequest_id=test_request.id))
    test_request.priority = request.form.get("priority")
    test_request.updated = datetime.now(timezone.utc)

    models.db.session.add(test_request)
    models.db.session.commit()
    load_test_request_test_data_into_mes(test_request)

    flash(f"Updated test priority to {test_request.priority}.")
    return redirect(url_for("frontend.testrequest", testrequest_id=testrequest_id))


def set_test_request_needed_by_date(testrequest_id: int):
    test_request = TestRequest.query.get_or_404(testrequest_id)
    if test_request.status in NON_EDITABLE_STATUSES:
        flash(
            f"Cannot edit test request in these statuses {', '.join(NON_EDITABLE_STATUSES)}. Change status to edit request.",  # noqa
            category="danger",
        )
        return redirect(url_for("frontend.testrequest", testrequest_id=test_request.id))
    if not request.form.get("needed_by_date"):
        test_request.needed_by_date = None
    else:
        test_request.needed_by_date = datetime.strptime(request.form.get("needed_by_date"), "%Y-%m-%d")

    test_request.updated = datetime.now(timezone.utc)
    models.db.session.add(test_request)
    models.db.session.commit()
    load_test_request_test_data_into_mes(test_request)

    flash(f"Updated test required by date to {test_request.needed_by_date}.")
    return redirect(url_for("frontend.testrequest", testrequest_id=testrequest_id))


def set_test_instructions(testrequest_id):
    test_instructions = request.form["test_instructions"]
    test_request = TestRequest.query.get_or_404(testrequest_id)
    form_data = test_request.meta["form_data"]
    updated = datetime.now(timezone.utc)

    if form_data.get("overview"):
        form_data["test_details"]["test_instructions"] = test_instructions
    test_request.test_instructions = test_instructions

    key_val = {
        "test_instructions": test_instructions,
        "meta": {"form_data": form_data},
        "updated": updated,
    }
    TestRequest.query.filter(TestRequest.id == testrequest_id).update(key_val)
    models.db.session.commit()

    flash("Updated test instructions.")
    return redirect(url_for("frontend.testrequest", testrequest_id=testrequest_id))


def set_operations_approval(testrequest_id):
    user = get_current_user()
    test_request = TestRequest.query.get_or_404(testrequest_id)
    test_request.operations_contact_id = user.id

    if test_request.status == TestRequestStatus.operations_inbox.name:
        step_forward(test_request, TestRequestStatus.test_queue)
    else:
        test_request.updated = datetime.now(timezone.utc)
        models.db.session.commit()

    flash("You are now the Operations contact for this request.")
    return redirect(url_for("frontend.testrequest", testrequest_id=testrequest_id))


def download_runfile(testrequest_id):
    test_request = TestRequest.query.get_or_404(testrequest_id)
    testsite = test_request.mask.testsite.name
    if test_request.meta["form_data"].get("material"):
        lot_id = test_request.meta["form_data"]["material"]["lot_id"]
    else:
        lot_id = test_request.meta["form_data"]["material_details"]["lot_id"]
    test_type = test_request.meta["form_data"]["test_type"]

    return send_file(
        get_complete_runfile(test_request),
        mimetype="application/octet-stream",
        as_attachment=True,
        download_name=f"Runfile_TestRequest{test_request.id}_{testsite}_{lot_id}_{test_type}.xlsx",
    )


def upload_runfile(testrequest_id):
    test_request = TestRequest.query.get_or_404(testrequest_id)
    delete_statement = delete(models.TestRequestRunFileValidator).where(models.TestRequestRunFileValidator.testrequest_id == testrequest_id)
    models.db.session.execute(delete_statement)
    models.db.session.commit()
    runfile = request.files["runfile"]

    store_request_runfile(test_request, runfile)

    runfile.seek(0)
    if test_request.meta:
        test_type = test_request.meta.get("form_data").get("test_type")
        test_subtype = test_request.meta.get("form_data").get("test_details").get("test_type")
        if test_type == "Wafer" and (test_subtype == "Optical" or test_subtype == "Electrical"):
            bad_runfile_flag = analyze_test_runfile(testrequest_id, runfile)
            test_request.bad_runfile = bad_runfile_flag
    test_request.has_runfile = True
    models.db.session.add(test_request)
    models.db.session.commit()

    if not test_request.test_time:
        try:
            if not test_request.is_npi:
                test_request.test_time = get_test_request_standard_test_por_test_duration(test_request)[0]
            else:
                runfile.seek(0)
                test_request.test_time = round(get_test_runfile_duration(runfile) / 3600, 2)
            models.db.session.add(test_request)
            models.db.session.commit()
            flash("Uploaded Runfile")
        except Exception as e:
            flash(f"Failed to estimate test duration. {str(e)}", category="danger")

    return redirect(url_for("frontend.testrequest", testrequest_id=testrequest_id))


def set_test_approval(testrequest_id):
    test_request = TestRequest.query.get_or_404(testrequest_id)
    if test_request.status in NON_EDITABLE_STATUSES:
        flash(
            f"Cannot edit test request in these statuses {', '.join(NON_EDITABLE_STATUSES)}. Change status to edit request.",  # noqa
            category="danger",
        )
        return redirect(url_for("frontend.testrequest", testrequest_id=test_request.id))
    compatible_stations = TestAndMeasurementForm(request.form).compatible_stations.data
    test_time = float(request.form.get("test_time")) if request.form.get("test_time") else None

    if not test_request.is_npi:
        test_request.test_time = get_test_request_standard_test_por_test_duration(test_request)[0]

    if test_request.meta["form_data"]["test_type"] == "Wafer" and (
        not compatible_stations
        or (test_time is None and test_request.test_time == 0 and not test_request.is_npi)
        or not test_request.has_runfile
    ):
        flash(
            "Uploading a good runfile, selecting compatible stations, and setting test time are required to move to queue.",
            category="danger",
        )
    else:
        test_request.compatible_stations = compatible_stations
        test_request.test_contact_id = get_current_user().id
        if test_time and test_request.is_npi:
            test_request.test_time = test_time
        if test_request.status == TestRequestStatus.test_definition_inbox.name:
            step_forward(test_request, TestRequestStatus.pre_queue)
        else:
            test_request.updated = datetime.now(timezone.utc)
            models.db.session.commit()

        load_test_request_test_data_into_mes(test_request)
        flash("Updated compatible stations and test time. You are now the T&M contact for this request.")
    return redirect(url_for("frontend.testrequest", testrequest_id=testrequest_id))


def show_nested_select(form_name, field_name):
    return _get_dynamic_field(form_name, field_name).render(request.args or request.form)


def trigger_runfile_generation_job(testrequest_id: int):
    job_type = models.CloudJobType.storage.value
    message, trigger_autogeneration_flag = _get_runfile_generation_message(testrequest_id)
    if not trigger_autogeneration_flag:
        flash(message, category="danger")
    else:
        message_body = dict(
            testrequest_id=int(testrequest_id),
            job_type=job_type,
            target_model=models.TestRequest.model_name,
        )
        jobs.enqueue_or_trigger(
            generate_request_runfile,
            name=f"Generate Runfile for Request {testrequest_id}",
            message_body=message_body,
        )
        if request.referrer and "standardtests" not in request.referrer:
            flash("Triggered autogeneration! You should see the job starting momentarily.")

            if "Yay" in message:
                flash(message, category="info")
            else:
                flash(message, category="warning")

    mask = models.TestRequest.query.get(testrequest_id).mask

    if request.referrer and "standardtests" not in request.referrer:
        if not mask or not (mask.home_device_id or mask.notch_angle_rotation or mask.mask_to_dft_rotation):
            flash(
                f"""One of the {",".join(INHERITED_MATERIAL_SHEET_HEADERS)} field
                is not set on Mask. [Required for Wafer tests] """,
                category="warning",
            )

    if request.referrer and "standardtests" not in request.referrer:
        return redirect(f"/testrequests/{testrequest_id}")


def generate_request_runfile(testrequest_id: int, job_id=None):
    jobs.set_progress(0, "Loading generator script", job_id)
    runfile_writer = generator.Request(testrequest_id)

    jobs.set_progress(33, "Writing to file location", job_id)
    runfile = runfile_writer.write()

    testrequest = models.TestRequest.query.get(testrequest_id)

    jobs.set_progress(67, "Triggering runfile analysis script", job_id)
    test_type = testrequest.meta["form_data"]["test_type"]
    test_subtype = testrequest.meta["form_data"]["test_details"]["test_type"]
    if test_type == "Wafer" and (test_subtype == "Optical" or test_subtype == "Electrical"):
        bad_runfile_flag = analyze_test_runfile(testrequest_id, runfile)
        testrequest.bad_runfile = bad_runfile_flag

    if not testrequest.test_time:
        jobs.set_progress(90, "Estimating runfile duration", job_id)
        try:
            if not testrequest.is_npi:
                testrequest.test_time = get_test_request_standard_test_por_test_duration(testrequest)[0]
            else:
                runfile.seek(0)
                testrequest.test_time = round(get_test_runfile_duration(runfile) / 3600, 2)
        except Exception:
            testrequest.test_time = 0
        models.db.session.add(testrequest)
        models.db.session.commit()

    jobs.set_progress(100, "Completed!", job_id)


def analyze_test_runfile(testrequest_id: int, runfile):
    bad_runfile_flag = False
    validation_report = []
    try:
        from psiqic.public.translation import translate

        _ = translate(runfile.read())
    except Exception as e:
        validation_report.append(repr(e))
    if validation_report:
        file = models.TestRequestRunFileValidator(
            testrequest_id=testrequest_id,
            report=validation_report,
        )
        bad_runfile_flag = True
        models.db.session.add(file)
    models.db.session.commit()

    if (not current_app.is_lambda_context) and request.referrer and "standardtests" not in request.referrer:
        flash("Test runfile analyzed. New report is under the Runfile")

    return bad_runfile_flag


def display_test_request_wafer_mes_carriers(testrequest_id: int):
    testrequest = models.TestRequest.query.get_or_404(testrequest_id)
    meta = testrequest.meta.get("form_data")
    material_details = meta.get("material_details")
    if material_details:
        if meta.get("test_type") == "Die":
            unique_material_ids = get_unique_die_ids_in_material_details(material_details)
        else:
            unique_material_ids = get_unique_wafer_ids_in_material_details(material_details)
        container_id_carrier_dic = _get_details_for_wafers(unique_material_ids, container_all_details_query())
        non_carrier_containers = [wid for wid in unique_material_ids if wid not in container_id_carrier_dic]
        if meta.get("test_type") == "Die" and non_carrier_containers:
            wafer_id_no_gelpak_dic = _get_details_for_wafers(
                list(dict.fromkeys(w.split(".")[0] for w in non_carrier_containers)),
                container_all_details_query(),
            )
        else:
            wafer_id_no_gelpak_dic = {}
    else:
        container_id_carrier_dic = ""
        non_carrier_containers = ""

    return render_template(
        "test_request/display_mes_carriers.html",
        container_details_dic=container_id_carrier_dic,
        wafer_id_no_gelpak_dic=wafer_id_no_gelpak_dic,
        non_carrier_containers=non_carrier_containers,
        unique_container_ids=unique_material_ids,
    )


def _populate_completed_fields(test_request):
    data = (
        models.Measurement.query.filter(models.Measurement.run_id.in_([run.id for run in test_request.runs]))
        .with_entities(
            models.Measurement.start_time,
            models.Measurement.end_time,
            models.Measurement.teststation_id,
        )
        .all()
    )

    data_per_run = (
        models.Measurement.query.filter(models.Measurement.run_id.in_([run.id for run in test_request.runs]))
        .with_entities(
            models.Measurement.run_id,
            (func.max(models.Measurement.end_time) - func.min(models.Measurement.start_time)).label("total_active_run_time"),
        )
        .group_by(models.Measurement.run_id)
        .all()
    )

    if not data and not data_per_run:
        return

    start_times = [m.start_time for m in data]
    end_times = [m.end_time for m in data]

    if not all(start_times) or not all(end_times):
        return

    min_start_time = min(start_times)
    max_end_time = max(end_times)

    runs = {run.id: run for run in test_request.runs}

    test_request.total_active_run_time = 0

    runs_to_save = []
    for run_data in data_per_run:
        runs[run_data[0]].total_active_run_time = run_data[1].total_seconds()
        test_request.total_active_run_time += run_data[1].total_seconds()
        runs_to_save.append(runs[run_data[0]])

    models.db.session.add_all(runs_to_save)
    models.db.session.commit()

    test_request.completed_test_cycle_time = (max_end_time - min_start_time).total_seconds()


def _get_status_based_on_test_type(form_data: dict) -> str:
    test_type = form_data.get("test_details", {}).get("test_type")

    if test_type == OPERATIONS_INBOX_TEST_TYPE:
        return TestRequestStatus.operations_inbox.name

    if test_type == STORAGE_TEST_TYPE:
        return TestRequestStatus.incoming_wip.name

    return TestRequestStatus.test_definition_inbox.name


def _get_details_for_wafers(alphanumeric_wafer_ids: list[str], query: str) -> dict[str, str]:
    try:
        import pymssql

        conn = pymssql.connect(
            host=current_app.config.get("MES_DB_HOST"),
            user=current_app.config.get("MES_DB_USER"),
            password=current_app.config.get("MES_DB_PSW"),
            database=current_app.config.get("MES_DB_NAME"),
        )
    except Exception:
        return "Could not connect to MES database."

    with conn.cursor() as cur:
        if not alphanumeric_wafer_ids:
            cur.execute(query, (tuple({"VERYDUMMY3131"}),))
        else:
            cur.execute(
                query,
                (
                    tuple(
                        alphanumeric_wafer_ids,
                    ),
                ),
            )
        results = {i[0].strip(): i[1:] for i in cur.fetchall()}

    return results


def _get_dynamic_field(form_name, field_name):
    form = build_test_request_form(request.args or request.form)
    form.validate()

    sub_form = getattr(form, form_name)

    return getattr(sub_form, field_name)


def _has_form_data(test_request: TestRequest):
    return test_request.meta is not None and "form_data" in test_request.meta


def _flash_and_redirect(message: str, category: str, testrequest_id: int):
    flash(message=message, category=category)
    return redirect(f"/testrequests/{testrequest_id}")


def _unflatten_form_data(d, sep="."):
    result_dict = defaultdict(dict)
    for key, value in d.items():
        parts = key.split(sep)
        d = result_dict
        for part in parts[:-1]:
            d = d.setdefault(part, {})
        d[parts[-1]] = value
    return dict(result_dict)


def _get_runfile_generation_message(
    test_request_id: int,
) -> None | str:
    test_request = models.TestRequest.query.get_or_404(test_request_id)
    standard_test = generator.get_standard_test_from_request(test_request)
    trigger_autogeneration_flag = True

    if standard_test:
        standard_test_runfile_query = models.StandardTestRunFile.query.join(models.StandardTest).filter(
            models.StandardTest.id == standard_test.id
        )
        por_standard_test_runfile = standard_test_runfile_query.filter(models.StandardTestRunFile.is_por.is_(True)).one_or_none()
        if por_standard_test_runfile:
            message = "Yay! Found a POR runfile on standard test. Generating from standard test POR runfile"
        if not por_standard_test_runfile:
            runfile_count = standard_test_runfile_query.count()

        if not por_standard_test_runfile and (runfile_count == 0 or runfile_count > 1):
            trigger_autogeneration_flag = False
            message = f"No runfile found for standard test #{standard_test.id}. Not generating a test runfile."
        elif not por_standard_test_runfile and runfile_count == 1:
            message = f"No POR runfile found for standard test #{standard_test.id}. Autogenerating from standard test that's not POR."
    else:
        message = f"No standard test associated with the request #{test_request_id}. Autogenerating w/o standard test."

    return message, trigger_autogeneration_flag


def _get_mes_status(test_request_id: int):
    query = """
        SELECT DISTINCT
          CASE WHEN PH.psiMaskHubStatusName IS NULL AND PTO.psiTestRequestStatusStr IS NOT NULL
               THEN PTO.psiTestRequestStatusStr
               WHEN PH.psiMaskHubStatusName IS NOT NULL
               THEN PH.psiMaskHubStatusName
               WHEN PH.psiMaskHubStatusName IS NULL AND PTO.psiTestRequestStatusStr IS NULL
               THEN ''
          END AS psiTestRequestStatusStr
        FROM [cammes].psiTestRequest PTO
        LEFT JOIN [cammes].psiMaskHubStatus PH on PH.PsiMaskHubStatusId=PTO.psiMaskHubStatusId
        WHERE psiTestRequestName = %s
        """
    results = execute_mes_query(
        query,
        (
            str(
                test_request_id,
            )
        ),
    )
    if results:
        return results[0]["psiTestRequestStatusStr"]


def estimate_testrequest_test_duration(testrequest_id):
    testrequest = models.TestRequest.query.get(testrequest_id)
    if testrequest.status in NON_EDITABLE_STATUSES:
        flash(
            f"Cannot edit test request in these statuses {', '.join(NON_EDITABLE_STATUSES)}. Change status to edit request.",  # noqa
            category="danger",
        )
        return redirect(url_for("frontend.testrequest", testrequest_id=testrequest.id))

    try:
        runfile = get_complete_runfile(testrequest)
        testrequest.test_time = round(get_test_runfile_duration(runfile, die_level=False) / 3600, 2)
        models.db.session.add(testrequest)
        models.db.session.commit()
        flash("Re-estimated test request test duration")
    except Exception as e:
        flash(f"Failed to estimate test duration. {str(e)}", category="danger")
    return redirect(url_for("frontend.testrequest", testrequest_id=testrequest_id))


def set_testrequest_test_duration(testrequest_id):
    testrequest = models.TestRequest.query.get(testrequest_id)
    if testrequest.status in NON_EDITABLE_STATUSES:
        flash(
            f"Cannot edit test request in these statuses {', '.join(NON_EDITABLE_STATUSES)}. Change status to edit request.",  # noqa
            category="danger",
        )
        return redirect(url_for("frontend.testrequest", testrequest_id=testrequest.id))
    form = TestTimeForm(**request.form)
    if (form.hours.data or form.minutes.data or form.seconds.data) and (
        form.hours.data > 0 or form.minutes.data > 0 or form.seconds.data > 0
    ):
        testrequest.test_time = round(form.hours.data + form.minutes.data / 60 + form.seconds.data / 3600, 2)
        models.db.session.add(testrequest)
        models.db.session.commit()
        message = f"Manually set test test request test duration to {duration_hours(testrequest.test_time)}"
        flash(message)
    else:
        message = "Test Duration cannot be zero."
        flash(message, category="danger")
    return redirect(url_for("frontend.testrequest", testrequest_id=testrequest_id))


def get_test_request_standard_test_por_test_duration(testrequest: models.TestRequest):
    if testrequest.standard_tests:
        standardtest = testrequest.standard_tests[0]
        materials = testrequest.meta.get("form_data", {}).get("material_details", {})
        dies = get_die_selection(materials) if materials else DieSelection("Empty", [])
        wafer_ids = materials.get("wafer_id").split(",") if materials.get("wafer_id") else []
        por_runfile = (
            models.StandardTestRunFile.query.filter(models.StandardTestRunFile.standardtest_id == standardtest.id)
            .filter(models.StandardTestRunFile.is_por.is_(True))
            .first()
        )
        if por_runfile and por_runfile.test_duration:
            return por_runfile.test_duration * len(dies.value) * len(wafer_ids) / 3600, por_runfile.test_duration / 3600
    return 0, 0


def is_duration_mismatched(testrequest: models.TestRequest) -> bool:
    full_por_test_duration = get_test_request_standard_test_por_test_duration(testrequest)[0]
    if testrequest.test_time and abs(testrequest.test_time - full_por_test_duration) > allowed_test_time_diff_hours:
        return True
    return False


def get_estimated_test_time():
    form_die_selection = request.args.get("material_details-die_selection")
    form_standard_test = request.args.get("test_details-standard_device_list")
    if form_standard_test:
        try:
            die_count = len(json.loads(form_die_selection).get("value"))
            standardtest_id = int(form_standard_test.split("#")[1].strip(")"))
            por_runfile = models.StandardTestRunFile.query.filter(models.StandardTestRunFile.standardtest_id == standardtest_id)
            por_runfile = por_runfile.filter(models.StandardTestRunFile.is_por).first()
            return f"The test is <b>estimated</b> to take <b>{duration_hours(por_runfile.test_duration * die_count / 3600) or '0 seconds'}</b> per wafer."  # noqa
        except Exception:
            return "Estimation couldn't be made from standard test."
    return "Please choose a standard test and die selection to get an <b>estimated</b> test duration"


def get_db_wafer_ids_and_unique_wafer_names(form_data):
    wafer_names = []
    db_wafer_ids = []
    if isinstance(form_data, ImmutableMultiDict) and form_data.getlist("wafer_id"):
        db_wafer_ids = request.form.getlist("wafer_id")
        wafer_names = [w.name for w in models.Wafer.query.filter(models.Wafer.id.in_(db_wafer_ids)).with_entities(models.Wafer.name).all()]
    elif isinstance(form_data, dict) and form_data.get("material_details", {}).get("wafer_id"):
        wafer_names = form_data.get("material_details", {}).get("wafer_id")
        db_wafer_ids = form_data.get("material_details", {}).get("db_wafer_ids")
        if db_wafer_ids:
            db_wafer_ids = [int(wid) for wid in db_wafer_ids]
        if not isinstance(wafer_names, list):
            wafer_names = [w.strip() for w in wafer_names.split(",")]
    unique_wafer_names = list(set(wafer_names))
    return db_wafer_ids, unique_wafer_names


def update_wafer_priorities_and_completion(testrequest_id: int) -> None:
    form = request.form
    try:
        completions = extract_checkbox_values_from_list(form.getlist("is_completed"))
        wafer_ids = form.getlist("wafer_id")
        priorities = form.getlist("priority")
        wafer_priority_pairs = list(zip(completions, priorities, wafer_ids))
        sorted_priority_pairs = sorted(wafer_priority_pairs, key=lambda x: int(x[1]) if x[1] else 1000000)
        for idx, (is_c, _, wid) in enumerate(sorted_priority_pairs):
            update_query = (
                models.test_request_material_associations.update()
                .where(models.test_request_material_associations.c.test_request_id == testrequest_id)
                .where(models.test_request_material_associations.c.wafer_id == wid)
                .values(priority=idx + 1, is_completed=is_c, completion_date=func.now() if is_c else None)
            )
            models.db.session.execute(update_query)
        models.db.session.commit()
        flash("Updated wafer priorities and completion for the test request.")
    except Exception as e:
        flash(f"There was an error updating wafer priorities on the request: {str(e)}.", category="danger")
    return redirect(url_for("frontend.testrequest_wafers", testrequest_id=testrequest_id))


def extract_checkbox_values_from_list(lst):
    """To process the hidden values and checkboxes with a non-checked value in the update wafer priorities form"""
    result = []
    current = []
    for item in lst:
        if item == "f":
            if current:
                result.append(current)
            current = [item]
        else:
            current.append(item)
    if current:
        result.append(current)
    return [True if len(item) == 2 else None for item in result]
