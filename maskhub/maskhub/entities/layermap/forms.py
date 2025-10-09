from flask_wtf import FlaskForm
from wtforms import (
    validators,
    StringField,
    SubmitField,
    FileField,
)


class LayermapSettingsForm(FlaskForm):
    """Modify layermap settings"""

    name = StringField(
        "Name",
        [validators.Length(min=1, max=100)],
        render_kw={"placeholder": "Layermap name"},
    )
    description = StringField(
        "Description", [], render_kw={"placeholder": "Layermap description"}
    )
    lyp_file = FileField("Klayout LYP File", [validators.Optional()])
    submit = SubmitField("Save")
