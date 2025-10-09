from flask import request
from flask_wtf import FlaskForm
from wtforms.fields import SubmitField, TextAreaField

from maskhub import forms, models
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown


GeneratedSubdieForm = forms.get_form(models.Subdie)


class SubdieForm(GeneratedSubdieForm):
    pass


class SubdieScreeningForm(FlaskForm):
    standard_test_ids = SelectFieldDropdown(
        "Standard Tests",
        multiple=True,
    )
    analysis_configs = TextAreaField(
        "Analysis Configs",
        render_kw={
            "rows": 5,
        },
    )
    fom_netlist = TextAreaField(
        "Fom Netlist",
        render_kw={
            "rows": 15,
        },
    )
    bins = TextAreaField(
        "Bins",
        render_kw={
            "rows": 5,
        },
    )
    submit = SubmitField("Done")

    def __init__(self, **form_data):
        super().__init__(**form_data)
        if request.method == "GET":
            self.standard_test_ids.choices = [(str(st.id), st.name) for st in form_data["standard_test_choices"]]
            self.standard_test_ids.data = form_data["standard_test_ids_selection"]
