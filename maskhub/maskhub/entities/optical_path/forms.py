from flask_wtf import FlaskForm
from markupsafe import Markup
from maskhub import models, forms
from maskhub.forms.custom_fields.expandable_field_list import ExpandableFieldList, populate_expandable_lookup_fields
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub.forms.custom_fields.lookup import LookupField
from maskhub.forms.json_field import JSONField
from maskhub.forms import NoCsrfForm
from wtforms.fields import IntegerField, SubmitField, FormField
from wtforms.validators import DataRequired


class AddSegmentForm(FlaskForm):
    optical_path_segment_id = SelectFieldDropdown("Optical Path Segment")
    order = IntegerField(
        "Order",
        validators=[DataRequired("Must provide order for segment.")],
        description="(Integer) Defines segment order along path from low to high.",
    )
    meta = JSONField("Meta", description="Metadata for this path segment")
    submit = SubmitField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.optical_path_segment_id.choices = [
            ((p.id, 1), Markup(f"{p.name} &mdash; {p.subdie.name}"))
            for p in models.Port.query.all()
        ] + [
            ((f.id, 0), Markup(f"{f.name} &mdash; {f.fau.name}"))
            for f in models.Fiber.query.all()
        ]


class SubassemblyDefinitionForm(NoCsrfForm):
    subassembly_definition_id = LookupField(
        "Subassembly Definition ID",
        models.SubassemblyDefinition,
        nullable=True,
    )


GeneratedOpticalPathForm = forms.get_form(models.OpticalPath)


class OpticalPathForm(GeneratedOpticalPathForm):
    subassembly_definition_id = ExpandableFieldList(
        FormField(SubassemblyDefinitionForm),
        loads_from="/opticalpaths/expandable/subassembly_definition_id",
    )

    def __init__(self, **formdata):
        super().__init__(**formdata)
        if formdata.get("obj"):
            populate_expandable_lookup_fields(self, formdata["obj"])
