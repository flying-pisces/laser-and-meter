from datetime import datetime
from flask_wtf import FlaskForm
from wtforms import BooleanField, DateField, SelectField
from maskhub import models
from maskhub.core.auth.startup import get_current_user
from maskhub.forms.validators import validate_comma_separated_strings
from wtforms.fields import HiddenField, StringField, SubmitField, TextAreaField
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub.mes.queries import get_locations_from_mes, get_printers_from_mes, get_resources_from_mes
from dateutil.relativedelta import relativedelta
from wtforms.validators import DataRequired


class WaferDetailsForm(FlaskForm):
    wafer_ids = TextAreaField("Container Name(s)", validators=[validate_comma_separated_strings])
    back = SubmitField("Back")
    find = SubmitField("Find")


class CarrierDetailsForm(FlaskForm):
    carrier_names = TextAreaField("Carrier Name(s)", validators=[validate_comma_separated_strings])
    back = SubmitField("Back")
    find = SubmitField("Find")


class SetLocationForm(FlaskForm):
    location = SelectFieldDropdown(label="", choices=[])
    set = SubmitField("Set")
    valid_carrier_names = HiddenField()
    input_carrier_names = HiddenField()
    message = HiddenField()

    def __init__(self, **form_data):
        super().__init__(**form_data)
        self.location.choices = get_locations_from_mes()


class PrintLabel(FlaskForm):
    hpa_carrier = SubmitField("HPA Carrier")
    hpa_carrier_detail = SubmitField("HPA Carrier Detail")
    hpa_library = SubmitField("HPA Library")
    pqf_carrier = SubmitField("PQF Carrier")
    pqf_carrier_detail = SubmitField("PQF Carrier Detail")
    pqf_library = SubmitField("PQF Library")
    carrier_names = HiddenField()
    message = HiddenField()


class WaferTrackingForm(FlaskForm):
    previous_month_date = datetime.now() - relativedelta(months=1)
    from_date = DateField("From Date", default=previous_month_date)
    to_date = DateField("To Date", default=datetime.today)
    back = SubmitField("Back")
    find = SubmitField("Find")
    vendor_received_wafers = BooleanField("Received from Vendor", default=True)
    shipped_wafers = BooleanField("Shipped")
    received_wafers = BooleanField("Post-Shipped Received")


class ToolTransactionDatesForm(FlaskForm):
    start_date = DateField("Start Date", validators=[DataRequired()])
    end_date = DateField("End Date", validators=[DataRequired()])
    update = SubmitField("Update")

    class Meta:
        csrf = False


class LocationSettingForm(FlaskForm):
    material = TextAreaField("Material", validators=[DataRequired()])
    location = SelectFieldDropdown("Location", validators=[DataRequired()], multiple=False)
    comments = TextAreaField("Comments")
    submit = SubmitField("Submit")

    def __init__(self, **form_data):
        super().__init__(**form_data)
        self.location.choices = [""] + [l for l in get_locations_from_mes()]

    class Meta:
        csrf = False


class T0SAInventoryManagementForm(FlaskForm):
    product = TextAreaField("Product", validators=[DataRequired()])
    quantity_consumed = TextAreaField("Quantity Consumed", validators=[DataRequired()])
    submit = SubmitField("Submit")

    class Meta:
        csrf = False


class PQFMaterialMoves(FlaskForm):
    material = TextAreaField(validators=[DataRequired()])
    task = SelectField("Task", validators=[DataRequired()], choices=["Move In", "Move Out", "Carrier Move"])
    resource_name = SelectField("Resource", choices=[])
    location = SelectField("Location")
    path = StringField("Path", default="300MM-BTO-FLOW")
    submit = SubmitField("Submit")

    def __init__(self, **form_data):
        super().__init__(**form_data)
        locations = get_locations_from_mes()
        resources = get_resources_from_mes()
        self.location.choices = [""] + [l for l in locations if "PQF-MOD" in l and locations]
        self.resource_name.choices = [""] + [r for r in resources if "MBE" in r or "EFEM" in r and resources]

    class Meta:
        csrf = False


class PQFLotSplits(FlaskForm):
    material = TextAreaField(validators=[DataRequired()])
    resource_name = SelectField("Resource", choices=[], validators=[DataRequired()])
    film_type = SelectField("Film Type", choices=["", "BTO", "STO", "PRT", "OTH"], validators=[DataRequired()])
    lot_type = SelectField("Lot Type", choices=["", "Production", "Qualification", "Engineering"], validators=[DataRequired()])
    printer = SelectField("Printer", choices=[], validators=[DataRequired()])
    submit = SubmitField("Submit")

    def __init__(self, **form_data):
        super().__init__(**form_data)
        printers = get_printers_from_mes()
        resources = get_resources_from_mes()
        self.resource_name.choices = [""] + [r for r in resources if "MBE" in r or "EFEM" in r and resources]
        self.printer.choices = [""] + [p for p in printers if "PQF" in p and printers]

    class Meta:
        csrf = False


class MaterialCheckoutForm(FlaskForm):
    material = TextAreaField("Material", validators=[DataRequired()])
    user = SelectFieldDropdown("Checkout User", validators=[DataRequired()], multiple=False, sort_alphabetically=False)
    comments = TextAreaField("Comments", validators=[DataRequired()])
    submit = SubmitField("Submit")

    def __init__(self, **form_data):
        super().__init__(**form_data)
        current_user_id = get_current_user().id
        all_users = models.MaskhubUser.query.all()
        sorted_users = sorted(all_users, key=lambda user: user.id != current_user_id)
        self.user.choices = [(user.id, user.name) for user in sorted_users]

    class Meta:
        csrf = False
