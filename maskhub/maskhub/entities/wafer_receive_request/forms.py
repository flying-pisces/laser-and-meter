from flask import request
from maskhub import forms, models
from maskhub.entities.wafer_receive_request.enums import Foundries
from maskhub.forms.custom_fields.lookup import LookupField
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from wtforms.fields import StringField
from wtforms.validators import DataRequired

GeneratedWaferReceiveRequestForm = forms.get_form(
    models.WaferReceiveRequest,
)


class WaferReceiveRequestForm(GeneratedWaferReceiveRequestForm):
    validation_lot_id = LookupField(
        "Validation Lot MaskHub ID",
        models.ValidationLot,
        nullable=False,
    )
    vendor_lot_name = StringField(
        "Vendor Lot ID",
        validators=[DataRequired()],
    )
    foundry = SelectFieldDropdown("Foundry", validators=[DataRequired()])
    wafer_names = StringField(
        "Wafer IDs",
        validators=[DataRequired()],
        description="Enter one or more Wafer IDs. Use commas to separate multiple values (e.g., 'W123, W124, W125').",
    )

    def __init__(self, **form_data):
        super().__init__(**form_data)
        self.foundry.choices = [("", "")] + [(foundry.value, foundry.value) for foundry in Foundries]
        self.wafer_names.data = self._get_wrr_wafers(**form_data) or request.form.get("wafer_names")

    def _get_wrr_wafers(self, **form_data):
        if form_data.get("obj"):
            return ", ".join(w.name for w in form_data["obj"].wafers)
        return ""
