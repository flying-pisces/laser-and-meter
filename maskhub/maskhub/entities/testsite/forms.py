from flask_wtf import FlaskForm
from maskhub import models
from maskhub.forms.custom_fields.lookup import LookupField
from maskhub.forms.json_field import JSONField
from wtforms import StringField, SubmitField
from wtforms.validators import (
    DataRequired,
    Optional,
    ValidationError,
)


def _validate_required_float_if_wafer_dies_are_selected(form, field):
    if form.wafer_dies.data and field.data is None:
        raise ValidationError(f"{field.label.text} is required when wafer dies are selected.")

    if field.data is not None:
        try:
            field.data = float(field.data)
        except ValueError:
            raise ValidationError(f"{field.label.text} must be a valid float.")
    else:
        field.data = None


def _is_float(element: any) -> bool:
    if element is None:
        return False
    try:
        float(element)
        return True
    except ValueError:
        return False


class TestsiteForm(FlaskForm):
    name = StringField("Name", validators=[DataRequired()])
    description = StringField("Description")
    project_id = LookupField("Project ID", models.Project, nullable=False)
    die_size_x = StringField("Die Step Size X (mm)", validators=[_validate_required_float_if_wafer_dies_are_selected])
    die_size_y = StringField("Die Step Size Y (mm)", validators=[_validate_required_float_if_wafer_dies_are_selected])
    die_offset_x = StringField("Die Offset X (mm)", validators=[_validate_required_float_if_wafer_dies_are_selected])
    die_offset_y = StringField("Die Offset Y (mm)", validators=[_validate_required_float_if_wafer_dies_are_selected])
    die_selection_presets = JSONField("Die Selection Presets")
    meta = JSONField("Meta")
    wafer_dies = JSONField("Selected Dies", validators=[Optional()])
    done = SubmitField("Done")

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)

        if self.wafer_dies.data:
            self.wafer_dies.data = self._prepopulate_wafer_dies(self.wafer_dies.data)

        if self.die_offset_x.data and _is_float(self.die_offset_x.data) and abs(float(self.die_offset_x.data)) <= 1:
            self.die_offset_x.data = float(self.die_offset_x.data) * float(self.die_size_x.data)

        if self.die_offset_y.data and _is_float(self.die_offset_y.data) and abs(float(self.die_offset_y.data)) <= 1:
            self.die_offset_y.data = float(self.die_offset_y.data) * float(self.die_size_y.data)

        self.wafer_dies.description = models.Testsite.wafer_dies.__doc__
        self.die_size_x.description = models.Testsite.die_size_x.__doc__
        self.die_size_y.description = models.Testsite.die_size_y.__doc__
        self.die_offset_x.description = models.Testsite.die_offset_x.__doc__
        self.die_offset_y.description = models.Testsite.die_offset_y.__doc__
        self.die_selection_presets.description = models.Testsite.die_selection_presets.__doc__
        self.meta.description = models.Testsite.meta.__doc__

    @staticmethod
    def _prepopulate_wafer_dies(wafer_dies_data):
        if isinstance(wafer_dies_data, list):
            return ",".join(f"{d['x']},{d['y']}" for d in wafer_dies_data)
        return wafer_dies_data or ""
