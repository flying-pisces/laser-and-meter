from flask_wtf import FlaskForm
from wtforms import DateTimeField, HiddenField, SelectField, StringField, SubmitField, validators

from maskhub import models


def _get_station_status_code_choices():
    return [(status, status) for status in models.MetrologyStationStatusCode.values()]


class MetrologyStationEditForm(FlaskForm):
    """Update metrology station status"""

    name = StringField("Station name", render_kw={"readonly": True})
    status_code = SelectField("Status Code", choices=_get_station_status_code_choices())
    status = StringField("Status", [validators.Length(max=256)])
    timestamp = DateTimeField("Timestamp")
    submit = SubmitField("Submit")
    update_time = HiddenField()
    timezone = HiddenField()
