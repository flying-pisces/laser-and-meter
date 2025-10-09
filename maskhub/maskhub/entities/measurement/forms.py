from flask_wtf import FlaskForm
from wtforms import HiddenField, SubmitField
from wtforms.validators import DataRequired
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub import models


class AddMeasurementsToDataset(FlaskForm):
    dataset = SelectFieldDropdown("Dataset", validators=[DataRequired()])
    measurement_ids = HiddenField()
    submit = SubmitField("Done")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.dataset.choices = self._get_dataset_choices()

    @staticmethod
    def _get_dataset_choices():
        return [
            (str(dataset.id), f"{dataset.name} (# {str(dataset.id)})")
            for dataset in models.DataSet.query.with_entities(models.DataSet.id, models.DataSet.name).all()  # noqa
        ]
