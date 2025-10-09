from maskhub import (
    forms,
    models
)
from maskhub.entities.subassembly_test_request.enums import (
    Priorities,
    Statuses
)
from maskhub.forms.custom_fields.expandable_field_list import (
    ExpandableFieldList,
    populate_expandable_lookup_fields
)
from maskhub.forms.custom_fields.lookup import LookupField
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from wtforms import FormField
from flask_wtf import FlaskForm
from wtforms.fields import (
    SubmitField,
    TextAreaField
)
from wtforms.validators import DataRequired


GeneratedSubassemblyTestRequestForm = forms.get_form(
    models.SubassemblyTestRequest,
    additional_excludes={
        "name",
        "maskhub_user_id",
        "updated_maskhub_user_id",
        "subsystem_contact_id",
        "status",
        "rejected_reason",
    }
)


class SubassemblyForm(forms.NoCsrfForm):
    subassembly_id = LookupField(
        "Subassembly ID",
        models.Subassembly,
        nullable=True,
    )


class SubassemblyDefinitionStandardTestForm(forms.NoCsrfForm):
    subassembly_definition_standard_test_id = LookupField(
        "Subassembly Definition Standard Test ID",
        models.SubassemblyDefinitionStandardTest,
        nullable=True,
    )


class SubassemblyTestRequestForm(GeneratedSubassemblyTestRequestForm):
    priority = SelectFieldDropdown("Priority", multiple=False, sort_alphabetically=False, validators=[DataRequired()])
    subassembly_definition_standard_test_id = ExpandableFieldList(
        FormField(SubassemblyDefinitionStandardTestForm),
        label="Subassembly Definition Standard Tests",
        loads_from="/subassembly_test_request/expandable/subassembly_definition_standard_test_id",
    )
    subassembly_id = ExpandableFieldList(
        FormField(SubassemblyForm),
        label="Subassemblies to Test",
        loads_from="/subassembly_test_request/expandable/subassembly_id",
    )

    def __init__(self, **form_data):
        super().__init__(**form_data)
        if form_data.get("obj"):
            populate_expandable_lookup_fields(self, form_data["obj"])
        self.priority.choices = [p.value for p in Priorities]


class SubassemblyTestRequestStatusForm(forms.FlaskForm):
    status = SelectFieldDropdown("Status", multiple=False, sort_alphabetically=False)
    save = SubmitField("Save")

    def __init__(self, **form_data):
        super().__init__(**form_data)
        self.status.choices = [s.value for s in Statuses]


class SubassemblyTestRequestRejectedReasonForm(forms.FlaskForm):
    rejected_reason = TextAreaField("Rejection Reason", validators=[DataRequired()])


class PlanningViewFilterForm(FlaskForm):
    priority = SelectFieldDropdown("Priority", multiple=True)
    status = SelectFieldDropdown("Status", multiple=True)
    subassembly_definition = SelectFieldDropdown("Subassembly Definition", multiple=True)
    subsystem_contact = SelectFieldDropdown("Subsystem Contact", multiple=True)
    update = submit = SubmitField("Update")

    def __init__(self, table_data, **form_data):
        super().__init__(**form_data)
        self.status.choices = list(
            set(d.get("status") if d.get("status") else "None" for d in table_data)
        )
        self.priority.choices = list(set(d.get("priority") if d.get("priority") else "None" for d in table_data))
        self.subassembly_definition.choices = list(
            set(d.get("subassembly_definition") if d.get("subassembly_definition") else "None" for d in table_data)
        )
        self.subsystem_contact.choices = list(
            set(d.get("subsystem_contact") if d.get("subsystem_contact") else "None" for d in table_data)
        )
