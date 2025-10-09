from wtforms import fields
from maskhub.forms.json_field import JSONField
from maskhub.forms import NoCsrfForm


class AnalyzeDataForm(NoCsrfForm):
    function_name = fields.SelectField(validate_choice=False)
    parameters = JSONField("Parameters", render_kw=dict(rows=20))
    obj_id = fields.HiddenField("")
    obj_name = fields.HiddenField("")
    trigger = fields.SubmitField("Trigger")
    cancel = fields.SubmitField("Cancel")
