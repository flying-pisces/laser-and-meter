from flask_wtf import FlaskForm
from itertools import chain
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub.entities.detector_reports.queries import get_tested_wafer_ids_for_datasets
from maskhub.entities.detector_reports.tng_rt_screening_report import DATASET_IDS
from wtforms.fields import SubmitField
from wtforms.validators import DataRequired


class TngRTscreeningReportForm(FlaskForm):
    wafer_ids = SelectFieldDropdown("Wafer IDs", validators=[DataRequired()], multiple=True)
    download = SubmitField("Download")

    def __init__(self, **form_data):
        super().__init__(**form_data)
        self.wafer_ids.choices = [
            (str(wafer_id), f"{wafer_name} (#{str(wafer_id)})")
            for wafer_id, wafer_name in get_tested_wafer_ids_for_datasets(list(set(chain(*DATASET_IDS.values())))).items()
        ]

    class Meta:
        csrf = False
