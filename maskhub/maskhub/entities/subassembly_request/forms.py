import pytz
from datetime import datetime, timedelta
from flask import current_app
from flask_wtf import FlaskForm
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub import forms, models
from maskhub.entities.subassembly_request.enums import SubassemblyProcess, Systems
from wtforms.validators import DataRequired
from wtforms import DateField, SubmitField


PST_NOW = datetime.now(pytz.timezone("America/Los_Angeles")).date()
LAMBDA_API_USER_ID_BY_ENV = {"staging": 32, "production": 141}
GeneratedSubassemblyRequestForm = forms.get_form(
    models.SubassemblyRequest,
    additional_excludes={"system", "ops_environment", "chip_selector_id"},
)


class SubassemblyRequestSystemForm(FlaskForm):
    system = SelectFieldDropdown("System", validators=[DataRequired()])
    save = SubmitField("Save")

    def __init__(self, **form_data):
        super().__init__(**form_data)
        self.system.choices = [("", "")] + [(system.value, system.value) for system in Systems]


class SubassemblyRequestForm(GeneratedSubassemblyRequestForm):
    system = SelectFieldDropdown("System", validators=[DataRequired()])
    subassembly_process = SelectFieldDropdown("Subassembly Process", validators=[DataRequired()])
    chip_selector_id = SelectFieldDropdown("Chip Selector", validators=[DataRequired()])

    def __init__(self, **form_data):
        super().__init__(**form_data)
        self.system.choices = [("", "")] + [(system.value, system.value) for system in Systems]
        self.subassembly_process.choices = [("", "")] + [(oe.value, oe.value) for oe in SubassemblyProcess]
        self.chip_selector_id.choices = [
            (
                LAMBDA_API_USER_ID_BY_ENV.get(current_app.config["ENVIRONMENT"], 1),
                "Auto",
            )
        ] + [
            (mh_user.id, mh_user.name)
            for mh_user in models.MaskhubUser.query.with_entities(models.MaskhubUser.id, models.MaskhubUser.name).all()
        ]


class PlanningViewFilterForm(FlaskForm):
    subassembly_definition_name = SelectFieldDropdown("Subassembly Definition Name", multiple=True)
    validation_lot_name = SelectFieldDropdown("Validation Lot Name", multiple=True)
    status = SelectFieldDropdown("Status", multiple=True)
    subassembly_process = SelectFieldDropdown("Subassembly Process", multiple=True)
    is_approved = SelectFieldDropdown("Approved", multiple=True)
    system = SelectFieldDropdown("System", multiple=True)
    is_archived = SelectFieldDropdown("Archived", multiple=True)
    on_hold = SelectFieldDropdown("On-Hold", multiple=True)
    completed_on_or_after_date = DateField("Completed On or After", validators=[DataRequired()])
    completed_on_or_before_date = DateField("Completed On or Before", validators=[DataRequired()])
    update = submit = SubmitField("Update")

    def __init__(self, table_data, **form_data):
        super().__init__(**form_data)
        if self.completed_on_or_after_date.data:
            self.completed_on_or_after_date.data = datetime.strptime(self.completed_on_or_after_date.data, "%Y-%m-%d").date()
        else:
            self.completed_on_or_after_date.data = PST_NOW - timedelta(days=7)

        if self.completed_on_or_before_date.data:
            self.completed_on_or_before_date.data = datetime.strptime(self.completed_on_or_before_date.data, "%Y-%m-%d").date()
        else:
            self.completed_on_or_before_date.data = PST_NOW

        self.subassembly_definition_name.choices = list(
            set(d.get("definition_name") if d.get("definition_name") else "None" for d in table_data)
        )
        self.validation_lot_name.choices = list(
            set(d.get("validation_lot_name") if d.get("validation_lot_name") else "None" for d in table_data)
        )
        self.status.choices = ["To-Do", "In Progress", "Completed"]
        self.subassembly_process.choices = list(set(d.get("process") for d in table_data))
        self.is_approved.choices = ["False", "True"]
        self.system.choices = list(set(d.get("system") if d.get("system") else "None" for d in table_data))
        self.is_archived.choices = ["False", "True"]
        self.on_hold.choices = list(set(d.get("on_hold") if d.get("on_hold") else False for d in table_data))
