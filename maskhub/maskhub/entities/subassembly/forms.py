from datetime import datetime
from flask_wtf import FlaskForm
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from wtforms import DateField, SubmitField
from wtforms.validators import Optional as OptionalValidator


class PlanningViewFilterForm(FlaskForm):
    subassembly_definition = SelectFieldDropdown("Subassembly Definition", multiple=True)
    subassembly_request = SelectFieldDropdown("Subassembly Request", multiple=True)
    subassembly_definition_purpose = SelectFieldDropdown("Subasembly Definition Purpose", multiple=True)
    subassembly_request_purpose = SelectFieldDropdown("Subasembly Request Purpose", multiple=True)
    build_status = SelectFieldDropdown("Build Status", multiple=True)
    workflow_group = SelectFieldDropdown("Workflow Group", multiple=True)
    workflow_name = SelectFieldDropdown("Workflow Name", multiple=True)
    workflow_step = SelectFieldDropdown("Workflow Step", multiple=True)
    is_archived = SelectFieldDropdown("Archived", multiple=True)
    include_history = SelectFieldDropdown("History", multiple=True)
    passed_specs = SelectFieldDropdown("Test Status", multiple=True)
    completion_start_date = DateField("Completed After", validators=[OptionalValidator()])
    completion_end_date = DateField("Completed Before", validators=[OptionalValidator()])
    moved_in_start_date = DateField("Moved In After", validators=[OptionalValidator()])
    moved_in_end_date = DateField("Moved In Before", validators=[OptionalValidator()])
    moved_out_start_date = DateField("Moved Out After", validators=[OptionalValidator()])
    moved_out_end_date = DateField("Moved Out Before", validators=[OptionalValidator()])
    update = submit = SubmitField("Update")

    def __init__(self, table_data, **form_data):
        super().__init__(**form_data)

        if self.completion_start_date.data:
            self.completion_start_date.data = datetime.strptime(self.completion_start_date.data, "%Y-%m-%d").date()
        else:
            self.completion_start_date.date = None

        if self.completion_end_date.data:
            self.completion_end_date.data = datetime.strptime(self.completion_end_date.data, "%Y-%m-%d").date()
        else:
            self.completion_end_date.date = None

        if self.moved_in_start_date.data:
            self.moved_in_start_date.data = datetime.strptime(self.moved_in_start_date.data, "%Y-%m-%d").date()
        else:
            self.moved_in_start_date.date = None

        if self.moved_in_end_date.data:
            self.moved_in_end_date.data = datetime.strptime(self.moved_in_end_date.data, "%Y-%m-%d").date()
        else:
            self.moved_in_end_date.date = None

        if self.moved_out_start_date.data:
            self.moved_out_start_date.data = datetime.strptime(self.moved_out_start_date.data, "%Y-%m-%d").date()
        else:
            self.moved_out_start_date.date = None

        if self.moved_out_end_date.data:
            self.moved_out_end_date.data = datetime.strptime(self.moved_out_end_date.data, "%Y-%m-%d").date()
        else:
            self.moved_out_end_date.date = None

        self.subassembly_definition.choices = list(
            set(d.get("subassembly_definition") if d.get("subassembly_definition") else "None" for d in table_data)
        )
        self.subassembly_request.choices = list(
            set(f"SAR-{d.get('subassembly_request_id')}" if d.get("subassembly_request_id") else "None" for d in table_data)
        )
        self.subassembly_definition_purpose.choices = list(
            set(d.get("subassembly_definition_purpose") if d.get("subassembly_definition_purpose") else "None" for d in table_data)
        )
        self.subassembly_request_purpose.choices = list(
            set(d.get("subassembly_request_purpose") if d.get("subassembly_request_purpose") else "None" for d in table_data)
        )
        self.workflow_group.choices = ["None", "PSIFAU Build", "Subassembly Build", "Subassembly Test", "Edge Coupling"]
        self.workflow_name.choices = list(set(d.get("workflow_name") if d.get("workflow_name") else "None" for d in table_data))
        self.workflow_step.choices = list(set(d.get("workflow_step") if d.get("workflow_step") else "None" for d in table_data))
        self.passed_specs.choices = ["Failed", "Passed", "None"]
        self.is_archived.choices = ["False", "True"]
        self.build_status.choices = ["in-progress", "completed"]
        self.include_history.choices = ["False", "True"]
