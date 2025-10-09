import datetime
from typing import Optional

import pytz
from flask import request, flash
from werkzeug.utils import redirect

from maskhub import models
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.metrology_request.utils import convert_local_to_utc, get_all_station_choices
from maskhub.entities.metrology_step.forms import MetrologyStepEditForm

PST = pytz.timezone("America/Los_Angeles")


def _datetime_utc_to_html(dt: Optional[datetime.datetime] = datetime.datetime.utcnow()):
    if dt is None:
        return None

    dt_string = (
        dt.replace(tzinfo=datetime.timezone.utc)
        .astimezone(PST)
        .isoformat(timespec="seconds")
    )
    return dt_string[:-6]  # Strip microseconds


def _html_to_datetime_utc(html_str, timezone_str):
    if not len(html_str):
        return None

    dt_str = datetime.datetime.fromisoformat(html_str)
    return convert_local_to_utc(dt_str, timezone_str)


def mark_material_as_bad(step_id):
    step = models.MetrologyStep.query.get_or_404(step_id)
    step.metrology_request.is_bad = True
    step.metrology_request.status = models.MetrologyTestStatusCode.completed.value
    models.db.session.add(step.metrology_request)
    models.db.session.commit()

    if request.referrer:
        flash(f"Marked MetrologyRequest #{step.metrology_request_id} as bad")
        return redirect(request.referrer)

    return ""


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_url_rule(
            "/metrologystep/mark_material_as_bad/<step_id>",
            endpoint="mark_material_as_bad",
            view_func=mark_material_as_bad,
            methods=["POST"]
        )
        bp.add_crud_class(MetrologyStep)


class EditCard(cards.EditCard):
    template = "metrologystep/edit.html"

    def load(self, obj: models.MetrologyStep):
        form = self.get_form(obj)
        current_time = _datetime_utc_to_html()
        move_in = _datetime_utc_to_html(obj.move_in)
        check_in = _datetime_utc_to_html(obj.start)
        check_out = _datetime_utc_to_html(obj.stop)
        move_out = _datetime_utc_to_html(obj.move_out)

        return dict(
            form=form,
            current_time=current_time,
            move_in=move_in,
            check_in=check_in,
            check_out=check_out,
            move_out=move_out,
        )

    def get_form(self, obj):
        form = MetrologyStepEditForm(obj=obj)
        form.station_name.choices = get_all_station_choices()
        return form

    def action(self, obj, form, **kwargs):
        timezone = request.form.get("timezone")
        new_values = {
            "station_name": request.form.get("station_name"),
            "recipe": request.form.get("recipe"),
            "instruction": request.form.get("instruction"),
            "notes": request.form.get("notes"),
            "status_code": request.form.get("status_code"),
            "move_in": _html_to_datetime_utc(
                request.form.get("move_in_time"), timezone
            ),
            "start": _html_to_datetime_utc(request.form.get("check_in_time"), timezone),
            "stop": _html_to_datetime_utc(request.form.get("check_out_time"), timezone),
            "move_out": _html_to_datetime_utc(
                request.form.get("move_out_time"), timezone
            ),
        }
        metrology_step = models.db.session.query(models.MetrologyStep).get(obj.id)

        for key, value in new_values.items():
            if hasattr(metrology_step, key):
                setattr(metrology_step, key, value)

        models.db.session.commit()

        flash(f"Updated {obj.model_name}: {obj.name}")

        if request.referrer:
            return redirect(self.crud.url("overview", obj.id))

        return ""


class EditTab(tabs.EditTab):
    def get_cards(self):
        yield EditCard()


class MetrologyStep(crud.Crud):
    model = models.MetrologyStep

    def get_tabs(self):
        yield tabs.OverviewTab(templates=["metrologystep/overview.html"])
        yield EditTab()
