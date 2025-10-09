from enum import Enum
from flask_wtf import FlaskForm
from maskhub import models
from maskhub.forms import NoCsrfForm
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub.forms.json_field import JSONField
from wtforms import HiddenField, SubmitField, SelectField
from wtforms.validators import DataRequired


class DieDataSetStatus(Enum):
    measured = "Measured"
    re_measured = "Needs Re-measured"
    raw_data_completed = "Raw Data Completed"
    analysis_completed_non_por = "Analysis Completed (Non-POR)"
    analysis_completed_por = "Analysis Completed (POR)"


class DieDataSetStatusForm(FlaskForm):
    status = SelectField("Die Status", choices=[status.value for status in DieDataSetStatus])
    submit = SubmitField("Save")
    dataset_id = HiddenField()
    wafer_name = HiddenField()
    coordinates = HiddenField()


class BulkDieDataSetStatusForm(FlaskForm):
    die_ids = SelectFieldDropdown(label="Dies", multiple=True, validators=[DataRequired()])
    status = SelectField("Die Status", choices=[status.value for status in DieDataSetStatus], validators=[DataRequired()])
    dataset_id = HiddenField()
    parent_model = HiddenField()
    parent_model_id = HiddenField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.die_ids.choices = self._get_die_choices()

    def _get_die_choices(self):
        if self.parent_model.data == models.Wafer.model_name:
            query = self._get_die_ids_query()
            query = query.filter(models.Wafer.id == self.parent_model_id.data)
        elif self.parent_model.data == models.Lot.model_name:
            query = self._get_die_ids_query()
            query = query.filter(models.Lot.id == self.parent_model_id.data)
        dies = (
            query.with_entities(
                models.Die.id,
                models.Die.x,
                models.Die.y,
                models.Wafer.id.label("wafer_id"),
                models.Wafer.name.label("wafer_name"),
                models.measurement_dataset_association.c.status.label("status"),
            )
            .distinct()
            .all()
        )
        return [
            (
                die.id,
                f'Die #{die.id} ({die.x}, {die.y}) | Wafer #{die.wafer_id} "{die.wafer_name}"'
                f" | {die.status or DieDataSetStatus.measured.value}",
            )
            for die in dies
        ]

    def _get_die_ids_query(self):
        return (
            models.Die.query.join(models.Measurement, models.Measurement.die_id == models.Die.id)
            .join(models.measurement_dataset_association)
            .join(models.DataSet)
            .join(models.Wafer, models.Die.wafer_id == models.Wafer.id)
            .join(models.Lot, models.Wafer.lot_id == models.Lot.id)
            .filter(models.DataSet.id == self.dataset_id.data)
        )


class DrillDownAnalyzeDataForm(NoCsrfForm):
    function_name = SelectField(validate_choice=False)
    parameters = JSONField("Parameters")
    obj_id = HiddenField("")
    obj_name = HiddenField("")
    wafer_name = HiddenField("")
    die_x = HiddenField("")
    die_y = HiddenField("")
    dataset_id = HiddenField("")
    trigger = SubmitField("Trigger")
    cancel = SubmitField("Cancel")


class DrillDownBatchAnalyzeForm(FlaskForm):
    trigger_non_completed = SubmitField("Trigger non-completed")
    trigger_non_por = SubmitField("Trigger non-POR")
    trigger_por = SubmitField("Trigger all and override POR")
    cancel = SubmitField("Cancel")
