import pytz

from flask import url_for

from werkzeug.datastructures import MultiDict

from maskhub import models
from maskhub.entities.metrology_station.forms import MetrologyStationEditForm
from maskhub.entities.metrology_station.frontend import EditCard, steps_per_status
from maskhub.entities.metrology_station.status import most_recent_station_status


def test_edit_form_submission(metrology_station, aclient, now):
    status_code = models.MetrologyStationStatusCode.productive.value

    data = MultiDict(
        {
            "name": metrology_station.name,
            "status_code": status_code,
            "timestamp": now,
            "submit": True,
            "update_time": now,
            "timezone": pytz.timezone("UTC"),
        }
    )

    form = MetrologyStationEditForm(data=data)

    # Client not posting which is why we need to then post the form directly
    aclient.post(
        url_for("frontend.metrologystation_edit", metrologystation_id=metrology_station.id),
        data=data,
    )
    EditCard().action(obj=metrology_station, form=form)

    station_status = most_recent_station_status(metrology_station)
    assert station_status is not None
    assert station_status.station == metrology_station
    assert station_status.status_code == status_code
    assert station_status.timestamp == now


def test_status_steps_doesnt_display_bad_material(metrology_request, metrology_step, metrology_station):
    metrology_request.is_bad = True

    steps = steps_per_status(metrology_station, [metrology_step.status_code])

    assert not steps[metrology_step.status_code]
