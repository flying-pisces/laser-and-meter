from flask_wtf import FlaskForm
from wtforms import DateTimeField, HiddenField, SelectField, StringField, SubmitField, validators

from maskhub.entities.metrology_request.utils import get_test_status_code_choices


class MetrologyStepEditForm(FlaskForm):
    """Update metrology step"""

    station_name = SelectField("Station name")
    recipe = StringField("Recipe", [validators.Length(max=256)])
    instruction = StringField("Instruction", [validators.Length(max=256)])
    notes = StringField("Notes", [validators.Length(max=256)])
    status_code = SelectField("Status Code", choices=get_test_status_code_choices())
    move_in = DateTimeField("Move in")
    start = DateTimeField("Check in")
    stop = DateTimeField("Check out")
    move_out = DateTimeField("Move out")
    submit = SubmitField("Submit")
    update_time = HiddenField()
    timezone = HiddenField()
