import datetime

from flask import render_template
from wtforms import (
    BooleanField,
    DateField,
    FormField,
    SelectField,
    StringField,
    validators,
)
from wtforms.widgets import DateInput

from maskhub import models, forms
from maskhub.entities.metrology_request.types import MaterialSizes, ProcessTypes
from maskhub.entities.metrology_request.utils import (
    get_all_stations,
    get_test_status_code_choices,
)
from maskhub.forms import JSONField, NoCsrfForm
from maskhub.forms.custom_fields.expandable_field_list import ExpandableFieldList
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub.forms.list_field import AddModulePathMethod, ListWidget, valid_list


NO_PROJECT = "---"


def _get_project_choices():
    projects = (
        models.db.session.query(models.Project.id, models.Project.name)
        .with_entities(models.Project.id, models.Project.name)
        .all()
    )
    return [(project.id, project.name) for project in projects]


def _get_priority_choices():
    return [
        (2, "Low"),
        (1, "Medium"),
        (0, "High"),
    ]


def _get_material_size_choices():
    return [(size, size) for size in MaterialSizes.values()]


def _get_process_type_choices():
    return [(value, value) for value in ProcessTypes.values()]


def _get_form():
    form = forms.get_form(
        models.MetrologyRequest,
        additional_excludes={
            "status_code",
            "requester_id",
            "program",
            "wafer_name",
            "chip",
            "meta",
        },
    )
    form.submit = None
    return form


class _WaferIdStr(AddModulePathMethod):
    def __init__(self, s: str):
        if not isinstance(s, str):
            raise RuntimeError(f"{s} is not a string")

        stripped = s.strip()
        if len(stripped) not in (10, 12):
            raise RuntimeError(
                f"Wafer ID {stripped} is {len(stripped)} characters long but must be 10 or 12"
            )

        self.value = stripped

    def __eq__(self, value):
        return self.value == value


class _ChipIdStr(AddModulePathMethod):
    def __init__(self, s: str):
        if not isinstance(s, str):
            raise RuntimeError(f"{s} is not a string")

        number = int(s)
        if number < 0:
            raise RuntimeError(f"Chip number {number} is negative but must be positive")

        self.value = number

    def __eq__(self, value):
        return self.value == value


_wafer_validation_kwargs = {"astype": _WaferIdStr.module_path(), "unique": True}
_chip_validation_kwargs = {"astype": _ChipIdStr.module_path(), "unique": True}


class SimpleMetrologyStepForm(NoCsrfForm):
    station_name = SelectField("Station name", render_kw={"style": "width:60%"})
    recipe = StringField(
        "Recipe", [validators.Length(max=256)], render_kw={"style": "width:100%"}
    )
    instruction = StringField(
        "Instruction", [validators.Length(max=256)], render_kw={"style": "width:100%"}
    )
    filenames = StringField("S3 Filepaths", render_kw={"style": "width:100%"})
    additional_fields = JSONField("Additional fields")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.station_name.choices = get_all_stations()


class MetrologyRequestForm(_get_form()):
    request_name = StringField(
        "Workflow",
        [validators.InputRequired()],
        description="Name of workflow",
        render_kw={"list": "metrology_workflows"},
    )
    wafer_ids = StringField(
        "Wafer IDs",
        [validators.InputRequired(), valid_list(*_wafer_validation_kwargs.values())],
        widget=ListWidget(**_wafer_validation_kwargs),
        description="Comma-separated list of wafer IDs",
    )
    chip_ids = StringField(
        "Chips",
        [valid_list(*_chip_validation_kwargs.values())],
        widget=ListWidget(**_chip_validation_kwargs),
        description="Comma-separated list of chip IDs. Leave blank if this is for wafers",
    )
    priority = SelectFieldDropdown(
        "Priority",
        [validators.InputRequired()],
        search=False,
        default=1,
        description="",
    )
    process_type = SelectFieldDropdown(
        "Process Type",
        [validators.InputRequired()],
    )
    material_size = SelectFieldDropdown(
        "Material Size",
        [validators.InputRequired()],
    )
    project_id = SelectFieldDropdown(
        "Project", description="Project associated with this set of wafers or chips"
    )
    program = StringField(
        "Program",
        render_kw={"list": "metrology_programs"},
        description="Program associated with this set of wafers or chips",
    )
    requested_completion_date = DateField(
        "Requested Completion Date",
        widget=DateInput(),
        validators=[validators.Optional()],
        render_kw={"min": datetime.datetime.now().strftime("%Y-%m-%d")},
    )
    status_code = SelectFieldDropdown(
        "Status Code",
        search=False,
        description="Test status code. LEAVE THIS ALONE UNDER NORMAL CIRCUMSTANCES",
    )
    is_bad = BooleanField("Material is Bad", render_kw={"class": "mb-5"})

    update_existing_metrology_requests = BooleanField(
        "Update existing Metrology Requests when possible",
        default=False,
    )
    update_existing_metrology_steps = BooleanField(
        "Update existing Metrology Steps when possible",
        default=False,
    )
    update_existing_metrology_data = BooleanField(
        "Update existing Metrology Data when possible",
        default=False,
    )

    # Keep steps last to keep main request fields separate from attached steps
    steps = ExpandableFieldList(
        FormField(SimpleMetrologyStepForm, render_kw={"width": "100%"}),
        loads_from="/metrologyrequest/expandable/steps",
    )

    def __init__(self, **formdata):
        super().__init__(**formdata)

        project_choices = _get_project_choices()
        UNUSED_PROJECT_ID = len(project_choices) + 10

        self.project_id.choices = [(UNUSED_PROJECT_ID, NO_PROJECT)] + project_choices
        self.priority.choices = _get_priority_choices()
        self.status_code.choices = get_test_status_code_choices()
        self.process_type.choices = _get_process_type_choices()
        self.material_size.choices = _get_material_size_choices()

    def render_form(self):
        return render_template("metrologyrequest/new.html", form=self)
