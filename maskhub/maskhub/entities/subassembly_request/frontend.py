from datetime import datetime, timezone
from flask import url_for, redirect, flash, request, render_template

from maskhub import counting, models
from maskhub.core.auth.startup import get_current_user
from maskhub.core.mail import build_email, send_email
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.core.frontend.filters import SUBASSEMBLY_REQUEST_ADMIN_LIST
from maskhub.entities.subassembly.search import get_workflow_step_mapping
from maskhub.entities.subassembly_request.forms import SubassemblyRequestForm, SubassemblyRequestSystemForm
from maskhub.entities.subassembly_request.mes import (
    decrease_subassembly_request_quantity,
    get_sar_material_list,
    push_subassembly_request_to_mes,
)
from maskhub.entities.subassembly_request.planning_board import get_planning_view, download_aggregated_view_report, save_priority
from maskhub.core.upsert import upsert
from sqlalchemy import delete
from werkzeug.datastructures import MultiDict


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_crud_class(SubassemblyRequestCrud)
        bp.add_url_rule(
            "/subassemblyrequests/<int:subassembly_request_id>/copy",
            endpoint="subassembly_request_copy",
            view_func=subassembly_request_copy,
            methods=["GET", "POST"],
        )
        bp.add_url_rule(
            "/subassemblyrequests/<int:subassembly_request_id>/approve",
            endpoint="subassembly_request_approve",
            view_func=subassembly_request_approve,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblyrequests/get_planning_view",
            endpoint="subassembly_request_get_planning_view",
            view_func=get_planning_view,
            methods=["GET", "POST"],
        )
        bp.add_url_rule(
            "/subassemblyrequests/download_aggregated_view_report",
            endpoint="subassembly_request_download_aggregated_view_report",
            view_func=download_aggregated_view_report,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/subassemblyrequests/save_priority",
            endpoint="subassembly_request_save_priority",
            view_func=save_priority,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblyrequests/<int:subassembly_request_id>/create_subassembly_test_request",
            endpoint="subassembly_request_create_subassembly_test_request",
            view_func=create_subassembly_test_request,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblyrequests/<int:subassembly_request_id>/mark_archive",
            endpoint="subassembly_request_mark_archive",
            view_func=mark_archive,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblyrequests/<int:subassembly_request_id>/mark_active",
            endpoint="subassembly_request_mark_active",
            view_func=mark_active,
            methods=["POST"],
        )


class SubassemblyRequestCrud(crud.Crud):
    model = models.SubassemblyRequest
    downloadable = False
    form = SubassemblyRequestForm
    extra_buttons = "subassembly_request/extra_buttons.html"

    def edit(self, obj, form, *args, **kwargs):
        form.populate_obj(obj)
        obj.updated_maskhub_user_id = get_current_user().id
        if obj.is_approved is True:
            if not all([obj.subassembly_definition.bom_name, obj.subassembly_definition.workflow_name]):
                flash("Request was approved, but no BOM name or workflow name is present. Will not push to MES.", category="warning")
            else:
                try:
                    quantity_reduced = 0
                    if len(obj.subassemblies) > obj.quantity:
                        quantity_reduced = len(obj.subassemblies) - obj.quantity
                        delete_subassemblies_from_mh(obj, len(obj.subassemblies), obj.quantity)
                        decrease_subassembly_request_quantity(obj, quantity_reduced)
                    elif obj.quantity > len(obj.subassemblies):
                        flash(
                            "Approved subassembly requests are locked. To increase the quantity, use the Copy button to make a new one.",
                            category="warning",
                        )
                        return redirect(self.url("overview", obj.id))
                    models.db.session.add(obj)
                    models.db.session.flush()
                    push_subassembly_request_to_mes(obj)
                    models.db.session.commit()
                    counting.delete_cached(models.SubassemblyRequest, obj.id, models.Subassembly)
                    flash("Pushed request and corresponding subassemblies to MES and Maskhub.")
                except Exception as e:
                    models.db.session.rollback()
                    flash(f"Failed to push request and corresponding subassemblies to MES: {str(e)}.", category="danger")
        else:
            models.db.session.add(obj)
            models.db.session.commit()
            flash(f"Updated {obj.model_name}: #{obj.id}.")

        return redirect(self.url("overview", obj.id))

    def get_tabs(self):
        yield SubassemblyRequestOverviewTab()
        yield tabs.InfiniteScrollTab(target_model=models.Subassembly, extra_data=get_workflow_step_mapping)
        yield SubassemblyRequestEditTab(form=SubassemblyRequestForm)
        yield tabs.DeleteTab()


class SubassemblyRequestOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.Card(template="subassembly_request/approval_notification.html", visibility_key="is_approved")
        yield cards.Card(template="subassembly_request/subassembly_definition_bom_notification.html")
        yield cards.Card(template="subassembly_request/subassembly_definition_workflow_notification.html")
        yield cards.Card(template="subassembly_request/info.html")
        yield SubassemblyRequestSystemEditCard()
        yield PostFabProcessingRequirementsCard()
        yield DieSelectionInstructionsCard()
        yield MaterialListCard("data")


class SubassemblyRequestSystemEditCard(cards.FormCard):
    form = SubassemblyRequestSystemForm
    allow_post = True
    has_endpoint = True
    name = "subassembly_request_system_edit_card"
    template = "subassembly_request/system_edit_form.html"

    def action(self, subassembly_request: models.SubassemblyRequest, form, **kwargs):
        subassembly_request.system = form.system.data
        models.db.session.add(subassembly_request)
        models.db.session.commit()
        flash("Updated subassembly request system.")
        return redirect(url_for("frontend.subassemblyrequest", subassemblyrequest_id=subassembly_request.id))


class SubassemblyRequestEditTab(tabs.EditTab):
    def is_visible(self, subassembly_request: models.SubassemblyRequest):
        if get_current_user().name in SUBASSEMBLY_REQUEST_ADMIN_LIST:
            return True
        return not subassembly_request.is_approved


class PostFabProcessingRequirementsCard(cards.MarkdownCard):
    name = "post_fab_processing_requirements"
    title = "post fab processing requirements"
    attribute = "post_fab_processing_requirements"


class DieSelectionInstructionsCard(cards.MarkdownCard):
    name = "die_selection_instructions"
    title = "die selection instructions"
    attribute = "die_selection_instructions"


class MaterialListCard(cards.JSONCard):
    name = "sar_material_list"
    title = "Material List"
    attribute = "sar_material_list"

    def is_visible(self, subassembly_request, **kwargs) -> bool:
        return True if get_sar_material_list(subassembly_request) else False

    def load(self, subassembly_request: models.SubassemblyRequest) -> dict:
        return dict(data=get_sar_material_list(subassembly_request))


def subassembly_request_copy(subassembly_request_id: int):
    subassembly_request = models.SubassemblyRequest.query.get_or_404(subassembly_request_id)
    form = SubassemblyRequestForm(obj=subassembly_request)

    if form.validate_on_submit():
        try:
            return _create_and_redirect_to_subassembly_request(form)
        except Exception as e:
            flash(str(e), category="danger")
            return redirect(request.referrer)

    return render_template("crud/new.html", form=form, crud=subassembly_request)


def subassembly_request_approve(subassembly_request_id: int):
    try:
        subassembly_request = models.SubassemblyRequest.query.get_or_404(subassembly_request_id)
        subassembly_request.is_approved = True
        subassembly_request.updated_date = datetime.now(tz=timezone.utc)
        push_subassembly_request_to_mes(subassembly_request)
        models.db.session.add(subassembly_request)
        models.db.session.commit()
        upsert_subassemblies_to_mh(subassembly_request)
        flash("Approved the subassembly request and created it on MES and Maskhub.")
        _notify_subassembly_build_request_ops(subassembly_request)

    except Exception as e:
        flash(f"There was a problem approving and pushing the request to MES: {str(e)}", category="warning")
    return redirect(url_for("frontend.subassemblyrequest", subassemblyrequest_id=subassembly_request.id))


def _create_and_redirect_to_subassembly_request(form):
    subassembly_request_columns = [column.name for column in models.SubassemblyRequest.__table__.columns]
    subassembly_request_data = {k: v for k, v in form.data.items() if k in subassembly_request_columns}
    subassembly_request = models.SubassemblyRequest(**subassembly_request_data)
    subassembly_request.maskhub_user_id = get_current_user().id
    subassembly_request.updated_maskhub_user_id = get_current_user().id
    models.db.session.add(subassembly_request)
    models.db.session.commit()

    return redirect(url_for("frontend.subassemblyrequest", subassemblyrequest_id=subassembly_request.id))


def _notify_subassembly_build_request_ops(subassembly_request: models.SubassemblyRequest):
    message = build_email(
        "New Subassembly Request Submitted – Action Required",
        ("subassembly_build_request_ops@psiquantum.com"),
        "subassembly_request/submission_email_alert.html",
        {"subassembly_request": subassembly_request},
    )
    send_email(message)


def upsert_subassemblies_to_mh(subassembly_request: models.SubassemblyRequest):
    if subassembly_request.quantity > 0:
        for i in range(1, subassembly_request.quantity + 1):
            upsert(
                models.Subassembly,
                (
                    {
                        "container_name": f"SA-SAR-{str(subassembly_request.id)}-{str(i)}",
                        "mes_last_changed_date": datetime.now(timezone.utc),
                        "last_changed_date": datetime.now(timezone.utc),
                        "subassembly_request_id": subassembly_request.id,
                    }
                ),
                "container_name",
                "subassembly_request_id",
            )


def delete_subassemblies_from_mh(subassembly_request: models.SubassemblyRequest, old_qty: int, new_qty: int):
    name_list = []
    if old_qty > 0:
        for i in range(new_qty + 1, old_qty + 1):
            name_list.append(f"SA-SAR-{str(subassembly_request.id)}-{str(i)}")
        delete_statement = delete(models.Subassembly).where(models.Subassembly.container_name.in_(name_list))
        models.db.session.execute(delete_statement)
        models.db.session.commit()


def create_subassembly_test_request(subassembly_request_id: int):
    subassemblies = [subassembly.id for subassembly in models.SubassemblyRequest.query.get(subassembly_request_id).subassemblies]
    subassembly_list = MultiDict([("subassembly_id", subassemblies), ("model_name", models.Subassembly.model_name)])
    return redirect(url_for("frontend.subassemblytestrequest_new", **subassembly_list))


def set_archive_status(subassembly_request_id: int, archive: bool):
    try:
        subassembly_request = models.SubassemblyRequest.query.get_or_404(subassembly_request_id)
        subassembly_request.is_archived = archive
        models.db.session.commit()

        status = "archived" if archive else "active"
        flash(f"Successfully marked subassembly request {subassembly_request_id} as {status}.")
    except Exception as e:
        status = "archived" if archive else "active"
        flash(f"There was an issue marking the subassembly request as {status}: {str(e)}.")

    return redirect(url_for("frontend.subassemblyrequest", subassemblyrequest_id=subassembly_request.id))


def mark_archive(subassembly_request_id: int):
    return set_archive_status(subassembly_request_id, True)


def mark_active(subassembly_request_id: int):
    return set_archive_status(subassembly_request_id, False)
