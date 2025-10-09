import sqlalchemy
from datetime import datetime, timezone
from flask import flash, redirect, render_template, request, url_for
from maskhub import counting, models
from maskhub.core.auth.startup import get_current_user
from maskhub.core.frontend import cards, crud, ModelBlueprints, tabs
from maskhub.core.frontend.filters import VALIDATION_LOT_ADMIN_LIST, DETECTOR_SR_TEAM
from maskhub.core.mail import build_email, send_email
from maskhub.entities.wafer_receive_request.crud import create_wafer_receive_request_from_form, edit_wafer_receive_request_from_form
from maskhub.entities.wafer_receive_request.forms import WaferReceiveRequestForm
from maskhub.entities.wafer_receive_request.update_wafer_slots import update_wafer_slots
from maskhub.entities.wafer_receive_request.mes import update_wafer_receive_request_in_mes, complete_wafer_receive_request_in_mes
from maskhub.mes.queries import execute_mes_query, container_all_details_query


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_url_rule(
            "/wafer_receive_requests/<int:wafer_receive_request_id>/update_wafer_slots",
            endpoint="wafer_receive_request_update_wafer_slots",
            view_func=update_wafer_slots,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/wafer_receive_requests/<int:wafer_receive_request_id>/complete",
            endpoint="wafer_receive_request_complete",
            view_func=complete_wafer_receive_request,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/wafer_receive_requests/<int:wafer_receive_request_id>/copy",
            endpoint="wafer_receive_request_copy",
            view_func=copy_wafer_receive_request,
            methods=["GET", "POST"],
        )
        bp.add_crud_class(WaferReceiveRequestCrud)


class WaferReceiveRequestCrud(crud.Crud):
    model = models.WaferReceiveRequest
    form = WaferReceiveRequestForm
    downloadable = False
    extra_buttons = "wafer_receive_request/extra_buttons.html"

    def new(self):
        form = self.form or request.form
        form = form()
        if request.method == "POST" and form.validate():
            try:
                obj = create_wafer_receive_request_from_form(form=form)
                update_wafer_receive_request_in_mes(obj)
                flash(f"Created {self.model_name} #{obj.id}")
                return redirect(self.url("overview", obj.id))
            except (LookupError, sqlalchemy.exc.IntegrityError) as e:
                models.db.session.rollback()
                flash(f"Error creating {self.model_name}", category="danger")
                flash(str(e), category="danger")
                return render_template(self.new_template, form=form, crud=self)
        return self.render_form_template_with_hidden_fields(form=form)

    def edit(self, obj, form, *args, **kwargs):
        try:
            old_validation_lot_id = obj.validation_lot_id
            wrr = edit_wafer_receive_request_from_form(form, obj)
            counting.delete_cached(models.WaferReceiveRequest, wrr.id, None)
            counting.delete_cached(models.ValidationLot, old_validation_lot_id, None)
            update_wafer_receive_request_in_mes(wrr)
            flash(f"Successfully edit {self.model_name} #{wrr.id}.")
            return redirect(self.url("overview", wrr.id))
        except (LookupError, sqlalchemy.exc.IntegrityError) as e:
            models.db.session.rollback()
            flash(f"Error editing {self.model_name}", category="danger")
            flash(str(e), category="danger")
            return render_template(self.new_template, form=self.form(**request.form), crud=self)

    def get_tabs(self):
        yield OverviewTab()
        yield EditTab(form=self.form)
        yield DeleteTab()


class OverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.Card(template="wafer_receive_request/received_notification.html")
        yield cards.Card(template="wafer_receive_request/overview.html")
        yield cards.Card(template="wafer_receive_request/display_mes_carriers.html", load=self.display_mes_details)
        yield cards.Card(
            template="wafer_receive_request/wafer_slot_update_view.html",
            load=self.wafer_slot_data,
        )

    def wafer_slot_data(self, wafer_receive_request: models.WaferReceiveRequest) -> dict:
        return dict(
            wafer_slot_mapping=sorted(
                [(wafer, wafer.slot) for wafer in wafer_receive_request.wafers], key=lambda x: x[1] if x[1] else 10000
            ),
        )

    def display_mes_details(self, wafer_receive_request: models.WaferReceiveRequest):
        wrr = models.WaferReceiveRequest.query.get_or_404(wafer_receive_request.id)
        wafer_ids = list(set([w.name for w in wrr.wafers]))
        container_id_carrier_dic = _get_wafer_all_details_from_mes(wafer_ids, container_all_details_query())
        non_carrier_containers = [wid for wid in wafer_ids if wid not in container_id_carrier_dic] if container_id_carrier_dic else []

        return dict(
            container_details_dic=container_id_carrier_dic,
            non_carrier_containers=non_carrier_containers,
            unique_container_ids=wafer_ids,
        )


class EditTab(tabs.EditTab):
    def is_visible(self, wafer_receive_request: models.WaferReceiveRequest):
        if get_current_user().name in VALIDATION_LOT_ADMIN_LIST and not wafer_receive_request.received_date:
            return True
        return False


class DeleteTab(tabs.DeleteTab):
    def is_visible(self, wafer_receive_request: models.WaferReceiveRequest):
        if get_current_user().name in VALIDATION_LOT_ADMIN_LIST and not wafer_receive_request.received_date:
            return True
        return False


def copy_wafer_receive_request(wafer_receive_request_id: int):
    wafer_receive_request = models.WaferReceiveRequest.query.get_or_404(wafer_receive_request_id)
    form = WaferReceiveRequestForm(
        validation_lot_id=wafer_receive_request.validation_lot_id,
        vendor_lot_name=wafer_receive_request.vendor_lot_name,
        foundry=wafer_receive_request.foundry,
        tracking_id=wafer_receive_request.tracking_id,
        description=wafer_receive_request.description,
        estimated_arrival_date=wafer_receive_request.estimated_arrival_date,
    )
    form.wafer_names.process(formdata=None, data=",".join([w.name for w in wafer_receive_request.wafers]))
    if request.method == "POST" and form.validate():
        try:
            form = request.form
            new_wafer_receive_request = create_wafer_receive_request_from_form(form=form)
            update_wafer_receive_request_in_mes(new_wafer_receive_request)
            return redirect(url_for("frontend.waferreceiverequest", waferreceiverequest_id=new_wafer_receive_request.id))
        except Exception as e:
            flash(str(e), category="danger")
            return redirect(request.referrer)

    return render_template("crud/new.html", form=form, crud=wafer_receive_request)


def complete_wafer_receive_request(wafer_receive_request_id: int):
    try:
        wrr = models.WaferReceiveRequest.query.get_or_404(wafer_receive_request_id)

        current_date = datetime.now(timezone.utc)
        current_user_id = get_current_user().id
        if wrr.maskhub_user.name in DETECTOR_SR_TEAM:
            message = build_email(
                "Wafer Receive Request Completed – Action Required",
                (wrr.maskhub_user.username, "ebasora@psiquantum.com"),
                "wafer_receive_request/received_email.html",
                {"wafer_receive_request": wrr},
            )
        else:
            message = build_email(
                "Wafer Receive Request Completed – Action Required",
                ("photonics-all@psiquantum.com", "foundryengineering@psiquantum.com", wrr.maskhub_user.username, "ebasora@psiquantum.com"),
                "wafer_receive_request/received_email.html",
                {"wafer_receive_request": wrr},
            )
        wrr.updated_date = current_date
        wrr.updated_maskhub_user_id = current_user_id
        wrr.received_date = current_date
        wrr.receiver_id = current_user_id
        models.db.session.add(wrr)
        models.db.session.flush()
        complete_wafer_receive_request_in_mes(wrr, request.form.get("location"))
        send_email(message)
        models.db.session.commit()
        flash("Successfully received request!")
    except Exception as e:
        models.db.session.rollback()
        flash(f"Failed to receive request: {str(e)}", category="danger")
    return redirect(url_for("frontend.waferreceiverequest", waferreceiverequest_id=wafer_receive_request_id))


def _get_wafer_all_details_from_mes(ids: set[str], query: str) -> dict[str, str]:
    if not ids:
        return None
    results = execute_mes_query(query, (tuple(ids),))
    if not results:
        return None
    results = {
        result["ContainerName"].strip(): tuple(value for key, value in result.items() if key != "ContainerName") for result in results
    }
    return results
