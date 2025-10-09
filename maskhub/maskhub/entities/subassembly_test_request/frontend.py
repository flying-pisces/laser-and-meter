from datetime import datetime, timezone
from flask import flash, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError
from werkzeug.datastructures import MultiDict

from maskhub import models
from maskhub.core.auth.startup import get_current_user
from maskhub.core.frontend import cards, crud, ModelBlueprints, tabs
from maskhub.entities.run.extra_search_data import get_measurement_info
from maskhub.entities.subassembly_test_request.crud import (
    create_subassembly_test_request,
    edit_subassembly_test_request,
    make_subassembly_test_request_status_change,
)
from maskhub.entities.subassembly.mes_queries import get_current_workflow_steps
from maskhub.entities.subassembly_definition_standard_test.search import load_por_runfile_flag_data
from maskhub.entities.subassembly_test_request.enums import Statuses
from maskhub.entities.subassembly_test_request.forms import (
    SubassemblyTestRequestForm,
    SubassemblyTestRequestStatusForm,
    SubassemblyTestRequestRejectedReasonForm,
)
from maskhub.entities.subassembly.search import get_workflow_step_mapping
from maskhub.entities.subassembly_test_request.planning_board import get_planning_view, download_aggregated_view_report


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_url_rule(
            "/subassemblytestrequests/<int:subassembly_test_request_id>/copy",
            endpoint="copy_subassembly_test_request",
            view_func=copy_subassembly_test_request,
            methods=["GET", "POST"],
        )
        bp.add_url_rule(
            "/subassembly_test_request/expandable/<field_name>",
            endpoint="subassembly_test_request_expandable_field",
            view_func=_show_expandable_list,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/subassemblytestrequests/<int:subassembly_test_request_id>/approve",
            endpoint="approve_subassembly_test_request",
            view_func=approve_subassembly_test_request,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblytestrequests/<int:subassembly_test_request_id>/reject",
            endpoint="reject_subassembly_test_request",
            view_func=reject_subassembly_test_request,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblytestrequests/get_planning_view",
            endpoint="subassembly_test_request_get_planning_view",
            view_func=get_planning_view,
            methods=["GET", "POST"],
        )
        bp.add_url_rule(
            "/subassemblytestrequests/download_aggregated_view_report",
            endpoint="subassembly_test_request_download_aggregated_view_report",
            view_func=download_aggregated_view_report,
            methods=["GET"],
        )
        bp.add_crud_class(SubassemblyTestRequestCrud)


class SubassemblyTestRequestCrud(crud.Crud):
    model = models.SubassemblyTestRequest
    downloadable = False
    form = SubassemblyTestRequestForm
    extra_buttons = "subassembly_test_request/extra_buttons.html"

    def create_populated_object(self, form):
        subassembly_test_request = create_subassembly_test_request()
        return subassembly_test_request

    def new(self):
        form = self.form()
        if request.method == "POST" and form.validate():
            try:
                obj = self.create_populated_object(form)
                flash(f"Created new subassembly test request #{obj.id}.")
                return redirect(url_for(f"frontend.{obj.model_name}", **{f"{obj.model_name}_id": obj.id}))
            except Exception as e:
                models.db.session.rollback()
                flash(f"Error creating subassembly test request: {str(e)}")
                return render_template(self.new_template, form=form, crud=self)

        return self.render_form_template_with_hidden_fields(form=form)

    def edit(self, obj, form, *args, **kwargs):
        try:
            edit_subassembly_test_request(obj.id)
            return redirect(self.url("overview", obj.id))
        except (LookupError, IntegrityError) as e:
            models.db.session.rollback()
            flash(f"Error creating {self.model_name}")
            flash(str(e))
            return redirect(request.referrer)

    def get_tabs(self):
        yield SubassemblyTestRequestOverviewTab()
        yield tabs.InfiniteScrollTab(target_model=models.Subassembly, extra_data=get_workflow_step_mapping)
        yield SubassemblyRequestsInfiniteScrollTab()
        yield SubassemblyDefinitionStandardTestsInfiniteScrollTab(extra_data=load_por_runfile_flag_data)
        yield SubassemblyTestRequestStatusChangeInfiniteScrollTab()
        yield tabs.InfiniteScrollTab(target_model=models.Run, extra_data=get_measurement_info)
        yield tabs.EditTab(form=self.form)
        yield tabs.DeleteTab()


class SubassemblyTestRequestOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.Card("subassembly_test_request/rejected_reason_notify.html")
        yield cards.Card("subassembly_test_request/overview_card.html", load=self.load_rejected_reason_form)
        yield cards.Card(
            "subassembly_test_request/material_details.html", visibility_key="subassemblies", load=self.load_subassembly_workflow_steps
        )
        yield TestObjectiveEditCard()
        yield TestInstructionsEditCard()
        yield SubassemblyStatusEditCard()

    @staticmethod
    def load_rejected_reason_form(subassembly_test_request: models.SubassemblyTestRequest):
        rejected_reason = models.SubassemblyTestRequest.query.get(subassembly_test_request.id).rejected_reason
        return {
            "rejected_reason_form": SubassemblyTestRequestRejectedReasonForm,
            "rejected_reason": rejected_reason,
        }

    @staticmethod
    def load_subassembly_workflow_steps(subassembly_test_request: models.SubassemblyTestRequest):
        subassemblies = (
            models.Subassembly.query.join(models.subassembly_subassembly_test_request_association)
            .join(models.SubassemblyTestRequest)
            .filter(models.SubassemblyTestRequest.id == subassembly_test_request.id)
            .with_entities(models.Subassembly.name)
            .distinct()
            .all()
        )
        subassemblies = [s.name for s in subassemblies]
        results = get_current_workflow_steps(subassemblies)
        if results:
            return {"subassembly_workflow_step_mapping": {r["Subassembly"]: r["Current Workflow Step"] for r in results}}
        else:
            return {"subassembly_workflow_step_mapping": {s: None for s in subassemblies}}


class TestObjectiveEditCard(cards.MarkdownCard):
    name = "test_objective"
    title = "test objective"
    attribute = "test_objective"

    def set(self, obj, value):
        setattr(obj, self.attribute, value)
        if getattr(obj, "updated_maskhub_user_id", None):
            setattr(obj, "updated_maskhub_user_id", get_current_user().id)
        if getattr(obj, "updated_date", None):
            setattr(obj, "updated_date", datetime.now(tz=timezone.utc))
        models.db.session.add(obj)
        models.db.session.commit()
        make_subassembly_test_request_status_change(obj, "Updated test objective.")


class TestInstructionsEditCard(cards.MarkdownCard):
    name = "test_instructions"
    title = "test instructions"
    attribute = "test_instructions"

    def set(self, obj, value):
        setattr(obj, self.attribute, value)
        if getattr(obj, "updated_maskhub_user_id", None):
            setattr(obj, "updated_maskhub_user_id", get_current_user().id)
        if getattr(obj, "updated_date", None):
            setattr(obj, "updated_date", datetime.now(tz=timezone.utc))
        models.db.session.add(obj)
        models.db.session.commit()
        make_subassembly_test_request_status_change(obj, "Updated test instructions.")


class SubassemblyStatusEditCard(cards.FormCard):
    form = SubassemblyTestRequestStatusForm
    allow_post = True
    has_endpoint = True
    name = "subassembly_test_request_status_edit_card"
    template = "subassembly_test_request/status_edit_card.html"

    def get_form(self, subassembly_test_request: models.SubassemblyTestRequest):
        return self.form(status=subassembly_test_request.status)

    def action(self, subassembly_test_request: models.SubassemblyTestRequest, form, **kwargs):
        if subassembly_test_request.status == Statuses.to_review.value or subassembly_test_request.status == Statuses.rejected.value:  # noqa
            flash(
                "Only way to move from this status is for a member of the Subsystem Validation team to approve or reject your request.",  # noqa
                category="danger",
            )
        else:
            subassembly_test_request.status = form.status.data
            models.db.session.add(subassembly_test_request)
            models.db.session.flush()
            make_subassembly_test_request_status_change(subassembly_test_request, form.status.data)
            models.db.session.commit()
            flash(f"Updated status to {form.status.data}.")
        return redirect(url_for("frontend.subassemblytestrequest", subassemblytestrequest_id=subassembly_test_request.id))


class SubassemblyRequestsInfiniteScrollTab(tabs.InfiniteScrollTab):
    title = "SAR's"
    target_model = models.SubassemblyRequest
    row_template = "subassembly_request/preview.html"


class SubassemblyDefinitionStandardTestsInfiniteScrollTab(tabs.InfiniteScrollTab):
    title = "Standard Tests"
    target_model = models.SubassemblyDefinitionStandardTest
    row_template = "subassembly_definition_standard_test/preview.html"


class SubassemblyTestRequestStatusChangeInfiniteScrollTab(tabs.InfiniteScrollTab):
    title = "Status Changes"
    target_model = models.SubassemblyTestRequestStatusChange
    row_template = "subassembly_test_request/status_changes.html"


def copy_subassembly_test_request(subassembly_test_request_id: int):
    subassembly_test_request = models.SubassemblyTestRequest.query.get_or_404(subassembly_test_request_id)
    form = SubassemblyTestRequestForm(obj=subassembly_test_request)
    form.need_by_date.data = None

    if form.validate_on_submit():
        try:
            new_subassembly_test_request = create_subassembly_test_request()
            make_subassembly_test_request_status_change(
                subassembly_test_request, f"Copied Standard Test to Standard Test #{new_subassembly_test_request.id}"
            )
            return redirect(url_for("frontend.subassemblytestrequest", subassemblytestrequest_id=new_subassembly_test_request.id))
        except Exception as e:
            flash(str(e), category="danger")
            return redirect(request.referrer)

    return render_template("crud/new.html", form=form, crud=subassembly_test_request)


def approve_subassembly_test_request(subassembly_test_request_id: int):
    try:
        subassembly_test_request = models.SubassemblyTestRequest.query.get_or_404(subassembly_test_request_id)
        subsystem_contact_id = get_current_user().id
        subassembly_test_request.subsystem_contact_id = subsystem_contact_id
        subassembly_test_request.updated_maskhub_user_id = subsystem_contact_id
        subassembly_test_request.updated_date = datetime.now(tz=timezone.utc)
        subassembly_test_request.status = Statuses.in_progress.value
        models.db.session.add(subassembly_test_request)
        models.db.session.flush()
        make_subassembly_test_request_status_change(subassembly_test_request, Statuses.in_progress.value)
        flash("The subassembly test request was approved and moved to the In-Progress status.")
    except Exception as e:
        flash(f"Failed to approve subassembly test request: {str(e)}", category="danger")
    return redirect(url_for("frontend.subassemblytestrequest", subassemblytestrequest_id=subassembly_test_request.id))


def reject_subassembly_test_request(subassembly_test_request_id: int):
    try:
        rejected_reason = request.form.get("rejected_reason")
        subassembly_test_request = models.SubassemblyTestRequest.query.get_or_404(subassembly_test_request_id)
        subsystem_contact_id = get_current_user().id
        subassembly_test_request.subsystem_contact_id = subsystem_contact_id
        subassembly_test_request.updated_maskhub_user_id = subsystem_contact_id
        subassembly_test_request.updated_date = datetime.now(tz=timezone.utc)
        subassembly_test_request.status = Statuses.rejected.value
        subassembly_test_request.rejected_reason = rejected_reason
        models.db.session.add(subassembly_test_request)
        models.db.session.flush()
        make_subassembly_test_request_status_change(subassembly_test_request, Statuses.rejected.value)
        flash("The subassembly test request was rejected and moved to the Rejected status.")
    except Exception as e:
        flash(f"Failed to reject subassembly test request: {str(e)}", category="danger")
    return redirect(url_for("frontend.subassemblytestrequest", subassemblytestrequest_id=subassembly_test_request.id))


def _show_expandable_list(field_name):
    target_index = request.args.get("target_index")
    expandable_list = _get_dynamic_field(field_name, target_index)

    return expandable_list.resize_and_render(request.args.get("action", None))


def _get_dynamic_field(field_name, index):
    form = _build_definition_form(request.args, index=index)
    return getattr(form, field_name)


def _build_definition_form(form_data, index):
    if isinstance(form_data, MultiDict):
        return SubassemblyTestRequestForm(formdata=form_data, index=index)
    return SubassemblyTestRequestForm(formdata=None, index=index, **form_data)
