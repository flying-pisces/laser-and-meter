from flask import request
from flask_wtf import FlaskForm
from maskhub import forms, models
from maskhub.entities.subassembly_definition.mes import get_mes_workflow_names
from maskhub.forms import NoCsrfForm
from maskhub.forms.custom_fields.lookup import LookupField
from maskhub.forms.custom_fields.expandable_field_list import ExpandableFieldList, populate_expandable_lookup_fields
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from wtforms import FormField, StringField, SubmitField
from maskhub.entities.subassembly_request.enums import Systems
from wtforms.fields.core import UnboundField
from wtforms.validators import DataRequired, ValidationError


GeneratedSubassemblyDefinitionForm = forms.get_form(
    models.SubassemblyDefinition,
    additional_excludes={
        "bom_name",
        "workflow_name",
        "approval_status",
        "reviewer_id",
        "review_timestamp",
        "creator_id",
        "purpose",
    },
)


class SubdieForm(NoCsrfForm):
    subdie_id = LookupField(
        "Subdie ID",
        models.Subdie,
        nullable=True,
    )
    quantity = StringField("Quantity")

    def validate_quantity(form, field):
        _validate_quantity(field, form.subdie_id)


class ReferenceSubassemblyDefinitionForm(NoCsrfForm):
    reference_subassembly_definition_id = LookupField(
        "Reference Subassembly Definition ID",
        models.SubassemblyDefinition,
        nullable=True,
    )
    quantity = StringField("Quantity")

    def validate_quantity(form, field):
        _validate_quantity(field, form.reference_subassembly_definition_id)


class FiberArrayUnitForm(NoCsrfForm):
    fiber_array_unit_id = LookupField(
        "Fiber Array Unit ID",
        models.FiberArrayUnit,
        nullable=True,
    )
    quantity = StringField("Quantity")

    def validate_quantity(form, field):
        _validate_quantity(field, form.fiber_array_unit_id)


class OpticalPathForm(NoCsrfForm):
    optical_path_id = LookupField(
        "Optical Path ID",
        models.OpticalPath,
        nullable=True,
    )


class SubassemblyDefinitionEditBOMNameForm(FlaskForm):
    bom_name = StringField("BOM Name")
    save = SubmitField("Save")

    def __init__(self, **formdata):
        super().__init__(**formdata)


class SubassemblyDefinitionEditWorkflowNameForm(FlaskForm):
    workflow_name = SelectFieldDropdown("Workflow", multiple=False)
    save = SubmitField("Save")

    def __init__(self, **formdata):
        super().__init__(**formdata)
        self.workflow_name.choices = [r["workflow_name"] for r in get_mes_workflow_names() if r and r["Status"] == "Active"]


class SubassemblyDefinitionPurposeForm(FlaskForm):
    purpose = SelectFieldDropdown("Purpose", validators=[DataRequired()])
    save = SubmitField("Save")

    def __init__(self, **form_data):
        super().__init__(**form_data)
        self.purpose.choices = [("", "")] + [(system.value, system.value) for system in Systems]


class SubassemblyDefinitionForm(GeneratedSubassemblyDefinitionForm):
    purpose = SelectFieldDropdown("Purpose", validators=[DataRequired()])
    optical_path_id = ExpandableFieldList(
        FormField(OpticalPathForm),
        loads_from="/subassemblydefinitions/expandable/optical_path_id",
    )

    def __init__(self, **form_data):
        super().__init__(**form_data)
        if form_data.get("obj"):
            populate_expandable_lookup_fields(self, form_data["obj"])
        self.purpose.choices = [("", "")] + [(system.value, system.value) for system in Systems]


class SubassemblyDefinitionPreApprovalForm(SubassemblyDefinitionForm):
    subdie_id = ExpandableFieldList(
        FormField(SubdieForm),
        loads_from="/subassemblydefinitions/expandable/subdie_id",
    )
    reference_subassembly_definition_id = ExpandableFieldList(
        FormField(ReferenceSubassemblyDefinitionForm),
        loads_from="/subassemblydefinitions/expandable/reference_subassembly_definition_id",
    )
    fiber_array_unit_id = ExpandableFieldList(
        FormField(FiberArrayUnitForm),
        loads_from="/subassemblydefinitions/expandable/fiber_array_unit_id",
    )


class AggregatedViewFilterForm(FlaskForm):
    status = SelectFieldDropdown("Status", multiple=True)
    mask = SelectFieldDropdown("Mask", multiple=True)
    workflow_name = SelectFieldDropdown("Workflow Name", multiple=True)
    bom_name = SelectFieldDropdown("BOM Name", multiple=True)
    purpose = SelectFieldDropdown("Purpose", multiple=True)
    designer = SelectFieldDropdown("Designer", multiple=True)
    update = submit = SubmitField("Update")

    def __init__(self, table_data, **form_data):
        super().__init__(**form_data)
        self.status.choices = ["To-Review", "In-Design", "Completed", "Rejected"]
        self.mask.choices = [
            i.name
            for i in models.Mask.query.join(models.Subdie)
            .join(models.subdie_subassembly_definition_association)
            .filter(models.subdie_subassembly_definition_association.c.subassembly_definition_id.in_([d["id"] for d in table_data]))
            .with_entities(models.Mask.name)
            .distinct()
            .all()
        ]
        self.workflow_name.choices = list(set(d.get("workflow_name") if d.get("workflow_name") else "None" for d in table_data))
        self.bom_name.choices = list(set(d.get("bom_name") if d.get("bom_name") else "None" for d in table_data))
        self.purpose.choices = list(set(d.get("purpose") for d in table_data))
        self.designer.choices = list(set(d.get("designer") if d.get("designer") else "None" for d in table_data))


class AddDesignerForm(FlaskForm):
    designer = SelectFieldDropdown("Designer", validators=[DataRequired()])

    def __init__(self, **formdata):
        super().__init__(**formdata)
        self.designer.choices = [
            (t[0], t[1]) for t in models.MaskhubUser.query.with_entities(models.MaskhubUser.id, models.MaskhubUser.name).all()
        ]


def _validate_quantity(field, primary_field):
    field_data = request.form.get(field.name) if request.form.get(field.name) is not None else field.data
    primary_field_data = request.form.get(primary_field.name) if request.form.get(primary_field.name) is not None else primary_field.data

    if not primary_field_data and (isinstance(field_data, UnboundField) or field_data == "" or field_data is None):
        pass
    elif primary_field_data and not field_data:
        raise ValidationError(f"If a {primary_field.label} is specified, you must also specify a quantity.")
    elif field_data and not primary_field_data:
        raise ValidationError(f"If a quantity is specified, you must also specify a {primary_field.label}.")
    else:
        try:
            field.data = int(field_data)
        except Exception:
            raise ValidationError("Quantity must be a valid integer")

        if field.data <= 0:
            raise ValidationError("Quantity must be a positive value.")
