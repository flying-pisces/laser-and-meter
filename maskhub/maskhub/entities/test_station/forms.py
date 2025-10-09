from flask_wtf import FlaskForm
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub.mes.queries import (
    execute_mes_query,
    get_resource_status_codes,
)
from wtforms.fields import SubmitField, TextAreaField
from wtforms.validators import DataRequired


class MESTransactionsForm(FlaskForm):
    status_reason = SelectFieldDropdown("Status Reason", multiple=False, validators=[DataRequired()])
    comments = TextAreaField("Comments", validators=[DataRequired()])
    submit = SubmitField()

    def __init__(self, **form_data):
        super().__init__(**form_data)
        resource_status_code_results = execute_mes_query(get_resource_status_codes()) or []
        self.status_reason.choices = [""] + list(
            set([r["StatusReasonName"] for r in resource_status_code_results if r["ResourceStatusCodeName"] != "Productive"])
        )
