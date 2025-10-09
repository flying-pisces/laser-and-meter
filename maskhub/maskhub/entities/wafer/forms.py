from wtforms import FormField
from maskhub import forms, models
from maskhub.forms import NoCsrfForm
from maskhub.forms.custom_fields.expandable_field_list import ExpandableFieldList, populate_expandable_lookup_fields
from maskhub.forms.custom_fields.lookup import LookupField


GeneratedWaferForm = forms.get_form(models.Wafer)


class ReferenceWaferForm(NoCsrfForm):
    reference_wafer_id = LookupField(
        "Reference Wafer ID",
        models.Wafer,
        nullable=True,
    )


class WaferForm(GeneratedWaferForm):
    reference_wafer_id = ExpandableFieldList(
        FormField(ReferenceWaferForm),
        loads_from="/wafers/expandable/reference_wafer_id",
    )

    def __init__(self, **form_data):
        super().__init__(**form_data)
        if form_data.get("obj"):
            populate_expandable_lookup_fields(self, form_data["obj"])
