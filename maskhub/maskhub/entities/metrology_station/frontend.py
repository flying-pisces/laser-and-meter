from collections import OrderedDict
import datetime
import pytz
import re

from flask import request, flash, url_for
from werkzeug.utils import redirect

from maskhub import models
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.metrology_station.forms import MetrologyStationEditForm
from maskhub.entities.metrology_station.kanban import set_bulk_move
from maskhub.entities.metrology_station.movement_endpoints import (
    start_test,
    finish_test,
    reset_test,
    move_out_test,
    move_in_test,
    save_notes,
)
from maskhub.entities.metrology_station.status import (
    maybe_update_station,
    record_update_from_station,
)


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_url_rule(
            "/metrologystation/move_in_test",
            endpoint="metrologystation_move_in_test",
            view_func=move_in_test,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/metrologystation/start_test",
            endpoint="metrologystation_start_test",
            view_func=start_test,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/metrologystation/finish_test",
            endpoint="metrologystation_finish_test",
            view_func=finish_test,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/metrologystation/reset_test",
            endpoint="metrologystation_reset_test",
            view_func=reset_test,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/metrologystation/move_out_test",
            endpoint="metrologystation_move_out_test",
            view_func=move_out_test,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/metrologystation/save_notes",
            endpoint="metrologystation_save_notes",
            view_func=save_notes,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/metrologystation/bulk_move/<metrology_station_id>",
            endpoint="metrologystation_bulk_move",
            view_func=set_bulk_move,
            methods=["GET", "POST"]
        )
        bp.add_crud_class(MetrologyStation)


def html_link_to_step(request_id, step_id):
    return f"""
<a href="{url_for('frontend.metrologyrequest', metrologyrequest_id=int(request_id), _anchor=str(int(step_id)))}">
    step {step_id}
</a>"""


def html_link_to_request(request_id):
    return f"""
<a href="{url_for('frontend.metrologyrequest', metrologyrequest_id=int(request_id))}">
    request {request_id}
</a>"""


def replace_with_links(status):
    matches = re.search(r"(MetrologyStep (\d+)) in (MetrologyRequest (\d+))", status)
    if matches is None:
        return status

    step, step_id, request_, request_id = matches.groups()
    new_step = html_link_to_step(request_id, step_id)
    new_request = html_link_to_request(request_id)

    return re.sub(request_, new_request, re.sub(step, new_step, status))


def get_station_name_of_next_step(current_step_id):
    association_current_step = (
        models.db.session
        .query(models.metrology_request_step_association)
        .filter(models.metrology_request_step_association.c.metrology_step_id == current_step_id)
        .one()
    )
    request_id = association_current_step.metrology_request_id
    next_step_number = association_current_step.step_number + 1
    association_next_step = (
        models.db.session
        .query(models.metrology_request_step_association)
        .filter(models.metrology_request_step_association.c.metrology_request_id == request_id)
        .filter(models.metrology_request_step_association.c.step_number == next_step_number)
        .one_or_none()
    )
    if not association_next_step:
        return "None listed"

    return (
        models.db.session
        .query(models.MetrologyStep)
        .get(association_next_step.metrology_step_id)
        .station_name
    )


def steps_per_status(metrologystation: models.MetrologyStation, statuses):
    all_steps_matching_station_and_request = (
        models.db.session.query(models.MetrologyStep)
        .join(models.metrology_request_step_association)
        .join(models.MetrologyRequest)
        .filter(models.MetrologyStep.station_name == metrologystation.name)
    )

    d = OrderedDict()
    for status in statuses:
        d[status] = tuple(
            all_steps_matching_station_and_request.filter(
                models.MetrologyStep.status_code == status,
                models.MetrologyRequest.is_bad.is_(False)
            )
            .order_by(
                models.MetrologyRequest.priority.asc(),
                models.MetrologyRequest.created.asc(),
            )
            .all()
        )
    return d


class EditCard(cards.EditCard):
    template = "metrologystation/edit.html"

    def load(self, obj):
        now_no_tz = datetime.datetime.now(
            tz=pytz.timezone("America/Los_Angeles")
        ).isoformat(timespec="seconds")[:-6]
        return dict(
            form=self.get_form(obj),
            current_time=now_no_tz,
        )

    def get_form(self, obj):
        return MetrologyStationEditForm(obj=obj)

    def action(self, obj, form, **kwargs):
        timestamp = datetime.datetime.fromisoformat(request.form["update_time"])
        timezone = request.form.get("timezone")
        status_code = request.form.get("status_code")
        status = request.form.get("status")

        station_update = record_update_from_station(
            obj, status_code, status, timestamp, timezone
        )
        maybe_update_station(obj, station_update)
        models.db.session.commit()

        flash(f"Updated {obj.model_name}: {obj.name}")

        if request.referrer:
            return redirect(self.crud.url("overview", obj.id))

        return ""


class EditTab(tabs.EditTab):
    def get_cards(self):
        yield EditCard()


class TrackingOverview(cards.Card):
    pass


class TrackingCard(cards.Card):
    def load(self, metrologystation: models.MetrologyStation, **kwargs):
        statuses_to_display = (
            models.MetrologyTestStatusCode.completed.value,
            models.MetrologyTestStatusCode.in_progress.value,
            models.MetrologyTestStatusCode.ready.value,
        )

        return dict(
            all_statuses=models.MetrologyTestStatusCode,
            badges={
                models.MetrologyTestStatusCode.completed.value: "badge bg-success",
                models.MetrologyTestStatusCode.in_progress.value: "badge bg-primary",
                models.MetrologyTestStatusCode.ready.value: "badge bg-primary",
            },
            get_next_station=get_station_name_of_next_step,
            status_steps=steps_per_status(metrologystation, statuses_to_display),
        )


class QueueCard(cards.Card):
    def load(self, metrologystation: models.MetrologyStation, **kwargs):
        statuses_to_display = (
            models.MetrologyTestStatusCode.completed.value,
            models.MetrologyTestStatusCode.in_progress.value,
            models.MetrologyTestStatusCode.ready.value,
            models.MetrologyTestStatusCode.waiting_for_previous_test.value,
            models.MetrologyTestStatusCode.waiting_for_wafer_test.value,
        )

        return dict(
            all_statuses=models.MetrologyTestStatusCode,
            status_steps=steps_per_status(metrologystation, statuses_to_display),
        )


class SingleStepTab(tabs.Tab):
    name = "singlestep"
    title = "Single Step"
    icon = "fa fa-tasks"

    def get_cards(self):
        yield TrackingOverview(template="metrologystation/tracking_toplevel.html")
        yield TrackingCard(template="metrologystation/tracking_list.html")


class BulkStepTab(tabs.Tab):
    name = "bulkstep"
    title = "Bulk Step"
    icon = "fa fa-stream"

    def get_cards(self):
        yield TrackingOverview(template="metrologystation/tracking_toplevel.html")
        yield TrackingCard(template="metrologystation/tracking_kanban.html")


class QueueTab(tabs.Tab):
    name = "queue"
    title = "Queue"
    icon = "fa fa-list-ol"

    def get_cards(self):
        yield QueueCard(template="metrologystation/queuecard.html")


class HistoryInfiniteScrollCard(cards.InfiniteScrollCard):
    def __init__(self, target_model, **kwargs):
        super().__init__(target_model=target_model, **kwargs)
        self.title = "Recent Status Changes. Use the Edit tab to add new statuses"

    def load_extra_data(self, obj, rows):
        return dict(replace_with_links=replace_with_links)

    def query(self, obj):
        return (
            models.db.session.query(models.MetrologyStationUpdate)
            .filter(models.MetrologyStationUpdate.station_name == obj.name)
            .order_by(models.MetrologyStationUpdate.timestamp.desc())
        )


class HistoryTab(tabs.Tab):
    name = "history"
    title = "History"
    icon = "fa fa-receipt"

    def get_cards(self):
        yield HistoryInfiniteScrollCard(
            models.MetrologyStation,
            row_template="metrologystation/status_update_card.html",
        )


class MetrologyStation(crud.Crud):
    model = models.MetrologyStation
    extra_buttons = "metrologystation/buttons.html"

    def get_tabs(self):
        yield tabs.OverviewTab(templates=["metrologystation/overview.html"])
        yield EditTab()
        yield SingleStepTab()
        yield BulkStepTab()
        yield QueueTab()
        yield HistoryTab()
