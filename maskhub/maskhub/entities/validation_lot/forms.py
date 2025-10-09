from flask_wtf import FlaskForm
from maskhub import forms, models
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub.entities.validation_lot.enums import Statuses, WaferTypes
from wtforms.fields import StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired

GeneratedValidationLotForm = forms.get_form(
    models.ValidationLot,
)


class ValidationLotForm(GeneratedValidationLotForm):
    name = StringField("Validation Lot Name", validators=[DataRequired()])
    wafer_type = SelectFieldDropdown("Wafer Type", multiple=False, validators=[DataRequired()])

    def __init__(self, **form_data):
        super().__init__(**form_data)
        self.wafer_type.choices = [("", "")] + [(wafer_type.value, wafer_type.value) for wafer_type in WaferTypes]


class ValidationLotStatusForm(FlaskForm):
    status = SelectFieldDropdown("Status", multiple=False, validators=[DataRequired()])
    gated_reason = TextAreaField("Reason for gating")
    save = SubmitField("Save")

    def __init__(self, **formdata):
        super().__init__(**formdata)
        self.status.choices = [(status.value, status.value) for status in Statuses]
