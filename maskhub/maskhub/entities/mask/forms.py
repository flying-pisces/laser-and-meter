from flask_wtf import FlaskForm
from wtforms.widgets import TextArea
from wtforms import (
    validators,
    StringField,
    FloatField,
)
import json


class MaskManifestCreateDeviceForm(FlaskForm):
    """Create a new device"""

    name = StringField("Name", [validators.InputRequired()])
    x = FloatField("X Coordinate", [validators.Optional()])
    y = FloatField("Y Coordinate", [validators.Optional()])
    description = StringField("Description", [validators.Optional()])
    device_group = StringField("Device group", [validators.Optional()])
    metadata = StringField("Metadata", widget=TextArea())

    def validate_metadata(form, field):
        """Loads to JSON"""
        try:
            field.data = json.loads(field.data or "{}")
        except json.JSONDecodeError:
            raise validators.ValidationError("Invalid JSON")
