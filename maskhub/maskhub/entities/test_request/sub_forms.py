import json
import re
from typing import Optional, Type
from flask import has_request_context, request
from flask_wtf import FlaskForm
from wtforms import (
    StringField,
    DateField,
    HiddenField,
    IntegerField,
    TextAreaField,
    SelectField,
    SubmitField,
    ValidationError,
)
from wtforms.validators import DataRequired, Optional as OptionalValidator
from wtforms_alchemy import QuerySelectMultipleField

from maskhub import models
from maskhub.forms.custom_fields.lookup import LookupField
from maskhub.forms import NoCsrfForm
from maskhub.forms.custom_fields.select_field_dropdown import (
    NestedSelectField,
    SelectFieldDropdown,
)
from maskhub.forms.custom_fields.static_field import StaticInput
from maskhub.forms.validators import validate_comma_separated_floats, validate_positive
from maskhub.models import TestStation, StandardTest, DeviceGroup
from maskhub.entities.test_request.configuration import (
    fabs,
    departments,
    temperature_presets,
    default_temperature,
    standard_test_types,
    standard_test_goals,
    alphanumericish_chars,
    filter_to_alphanumericish_ids,
)
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request.test_request_definition import (
    TestDefinition,
    DieSelection,
    TestRequestMask,
)


OPERATIONS_INBOX_TEST_TYPE = "Ops Action Step"
STORAGE_TEST_TYPE = "Storage"
ONLY_ONE_OF_STANDARD_TEST_CUSTOM_DEVICE_GROUP_PERMITTED_MESSAGE = (
    "You can only choose to create a test request based on a stardard test or custom device groups - not both."
)


def _validate_lot_id_field(form, field):
    if field.data and not form.wafer_id.data:
        raise ValidationError("If Lot ID is provided, at least one Wafer ID must also be provided.")


def _validate_wafer_id_field(form, field):
    wafer_ids = field.data
    if wafer_ids and (not form.lot_id.data):
        raise ValidationError("If Wafer IDs are provided, the Lot ID must also be provided.")
    string_vals = [x.strip() for x in field.data.split(",")]
    if not all(len(i) <= 30 for i in string_vals):
        raise ValidationError("Wafer IDs cannot be greater than 30 characters.")
    alphanumericish_vals = filter_to_alphanumericish_ids(string_vals)
    if wafer_ids and len(alphanumericish_vals) != len(string_vals):
        raise ValidationError(f"Wafer IDs are not alphanumeric-ish. Allowed characters are [{alphanumericish_chars}].")  # noqa


def _validate_custom_device_list(form, field):
    if field.data and form.standard_device_list.data:
        raise ValidationError(ONLY_ONE_OF_STANDARD_TEST_CUSTOM_DEVICE_GROUP_PERMITTED_MESSAGE)


def _validate_standard_device_list(form, field):
    if field.data and form.custom_device_list.data:
        raise ValidationError(ONLY_ONE_OF_STANDARD_TEST_CUSTOM_DEVICE_GROUP_PERMITTED_MESSAGE)


class TestRequestSubForm(FlaskForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.mask: Optional[TestRequestMask] = None

    def set_test_request(self, mask: TestRequestMask):
        self.mask = mask


class TestOverviewForm(TestRequestSubForm):
    mask_name = StringField("Mask", widget=StaticInput())
    mask_id = HiddenField()
    name = StringField("Name", widget=StaticInput())
    department = SelectField("Department", choices=list(departments.items()), validators=[DataRequired()])
    priority = SelectField(
        "Priority",
        choices=[
            "High",
            "Medium",
            "Low",
        ],
        default="Medium",
    )
    needed_by_date = DateField("Needed By", validators=[OptionalValidator()])
    description = TextAreaField("Description (Test Objective)")

    def set_test_request(self, mask: TestRequestMask):
        super().set_test_request(mask)
        self.mask_name.data = mask.name
        self.mask_id.data = mask.id


class TestDetailsForm(TestRequestSubForm):
    test_type = NestedSelectField("Test Type", "/testrequests/nested/test_details/test_type", forms={}, validators=[DataRequired()])
    test_subtype = HiddenField()
    test_goal = SelectField("Test Goal", choices=list([stg.test_goal for stg in standard_test_goals]), validators=[DataRequired()])
    standard_device_list = SelectFieldDropdown("Standard Test", validators=[_validate_standard_device_list])
    custom_device_list = SelectFieldDropdown("Custom (Additional) Device Groups", multiple=True, validators=[_validate_custom_device_list])
    test_instructions = TextAreaField("Test Instructions")

    def set_test_request(self, mask: TestRequestMask):
        super().set_test_request(mask)

        test_type_forms = {test.test_type: self._get_test_details_form(test) for test in standard_test_types}
        test_type_forms["Custom"] = CustomTestSubtypeForm
        test_type_forms[OPERATIONS_INBOX_TEST_TYPE] = CustomTestSubtypeForm
        self.test_type.update_forms(test_type_forms)
        standard_tests = StandardTest.query.filter(StandardTest.mask_id == mask.id).enable_eagerloads(False).all()
        if mask and standard_tests and len(standard_tests) > 0:
            self.standard_device_list.choices = [("", "Nothing selected")] + [
                (
                    f"{standard_test.name} (#{standard_test.id})",
                    f"{standard_test.name} (#{standard_test.id})",
                )
                for standard_test in standard_tests
            ]
        else:
            self.standard_device_list.choices = []
            self.standard_device_list.description = "No standard tests under mask"
        device_groups = DeviceGroup.query.filter(DeviceGroup.mask_id == mask.id).enable_eagerloads(False).all()
        available_devices = [(f"{group.name} (#{group.id})", f"{group.name} (#{group.id})") for group in device_groups]
        self.custom_device_list.choices = available_devices

    def _get_test_details_form(self, test_types: TestDefinition) -> Type[FlaskForm]:
        class TestSubtypeForm(NoCsrfForm):
            test_subtype = SelectField(
                "Test Subtype",
                choices=[""] + test_types.test_subtypes if len(test_types.test_subtypes) > 1 else test_types.test_subtypes,  # noqa
                validators=[DataRequired()],
            )

        return TestSubtypeForm


class TestMaterialForm(TestRequestSubForm):
    lot_description = StringField(
        "Validation Lot Name",
        description="Lot name as it appears in the validation plan",
        validators=[DataRequired("Please provide an exhaustive description for the lot")],
    )
    arrival = DateField(
        "Est. Arrival",
        description="Date in format YYYY-MM-DD",
        validators=[DataRequired("Must provide date in format YYYY-MM-DD")],
    )
    tracking_id = StringField("Tracking ID")
    fab_id = SelectField("Fab", choices=list(fabs.items()))
    lot_id = StringField(
        "Vendor Lot ID",
        validators=[
            _validate_lot_id_field,
        ],
    )
    wafer_id = StringField(
        "Wafer IDs",
        description="Comma-separated list of wafer ids (character limit of 30 per id)",
        validators=[_validate_wafer_id_field],
    )
    die_selection = SelectField("Dies to Test", validate_choice=False)
    die_size = HiddenField()
    die_offset = HiddenField()
    dies = HiddenField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def set_test_request(self, mask: TestRequestMask):
        wafer_shape = mask.testsite.wafer_shape

        if wafer_shape:
            self.die_size.data = json.dumps(wafer_shape.die_size.to_dict())
            self.die_offset.data = json.dumps(wafer_shape.die_offset.to_dict())
            self.dies.data = json.dumps([die.to_dict() for die in wafer_shape.dies])

            die_selection = self._get_die_selection(mask)

            self.die_selection.data = json.dumps(die_selection.to_ui_dict())
            self.die_selection.choices = self._get_choices(
                mask.testsite.die_selections
                + [
                    self._get_custom_die_selection(die_selection),
                ]
            )

    @staticmethod
    def _get_custom_die_selection(die_selection):
        if die_selection.name == "Custom":
            return die_selection

        return DieSelection(name="Custom", value=[])

    @staticmethod
    def _get_choices(options):
        return [(json.dumps(die_selection.to_ui_dict()), die_selection.name) for die_selection in options]

    def _get_die_selection(self, mask):
        if self.die_selection.data:
            return DieSelection.from_ui_dict(json.loads(self.die_selection.data))

        return mask.testsite.die_selections[0]


def get_validation_lot_base_filter():
    if has_request_context():
        if request.args.get("mask_id"):
            return f"mask_id={request.args.get('mask_id')}"
        elif request.referrer and "new" not in request.referrer:
            match = re.search(r"mask_id=([^&]+)", request.referrer)
            if match:
                return f"mask_id={match.group(1)}"
            try:
                return f"mask_id={models.TestRequest.query.get(request.referrer.split('/')[-1]).mask_id}"
            except Exception:
                models.db.session.rollback()
                return f"mask_id={models.TestRequest.query.get(request.referrer.split('/')[-2]).mask_id}"


class WRRTestMaterialForm(TestRequestSubForm):
    validation_lot_id = LookupField(
        "Validation Lot MaskHub ID",
        models.ValidationLot,
        description="MaskHub ID of the validation lot for the test request.",
        nullable=False,
        base_filter=get_validation_lot_base_filter,
    )
    wafer_id = SelectFieldDropdown(label="Wafer IDs", multiple=True)
    die_selection = SelectField("Dies to Test", validate_choice=False)
    die_size = HiddenField()
    die_offset = HiddenField()
    dies = HiddenField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def validate_validation_lot_id(self, field):
        if not models.ValidationLot.query.get(field.data):
            raise ValidationError("Could not find validation lot ID in database.")

    def validate_wafer_id(self, field):
        if not self.validation_lot_id.data:
            return

        form = request.form
        if isinstance(form, dict) and form.get("material_details"):
            db_wafer_ids = set(form.get("material_details", {}).get("db_wafer_ids", []))
        else:
            db_wafer_ids = set(request.form.getlist("wafer_id"))

        if not db_wafer_ids:
            return

        lot_names = models.Lot.query.join(models.Wafer).filter(models.Wafer.id.in_(db_wafer_ids)).all()
        if lot_names and len(lot_names) > 1:
            raise ValidationError("All wafers must belong to only one lot.")

    def set_test_request(self, mask: TestRequestMask):
        self.validation_lot_id.base_filter = f"mask_id={mask.id}"
        wafer_shape = mask.testsite.wafer_shape

        if wafer_shape:
            self.die_size.data = json.dumps(wafer_shape.die_size.to_dict())
            self.die_offset.data = json.dumps(wafer_shape.die_offset.to_dict())
            self.dies.data = json.dumps([die.to_dict() for die in wafer_shape.dies])

            die_selection = self._get_die_selection(mask)

            self.die_selection.data = json.dumps(die_selection.to_ui_dict())
            self.die_selection.choices = self._get_choices(
                mask.testsite.die_selections
                + [
                    self._get_custom_die_selection(die_selection),
                ]
            )

    @staticmethod
    def _get_custom_die_selection(die_selection):
        if die_selection.name == "Custom":
            return die_selection

        return DieSelection(name="Custom", value=[])

    @staticmethod
    def _get_choices(options):
        return [(json.dumps(die_selection.to_ui_dict()), die_selection.name) for die_selection in options]

    def _get_die_selection(self, mask):
        if self.die_selection.data:
            return DieSelection.from_ui_dict(json.loads(self.die_selection.data))

        return mask.testsite.die_selections[0]


class NoWaferMapTestMaterialForm(TestRequestSubForm):
    lot_description = StringField(
        "Validation Lot Name",
        description="Lot name as it appears in the validation plan",
        validators=[DataRequired("Please provide an exhaustive description for the lot")],
    )
    arrival = DateField(
        "Est. Arrival",
        description="Date in format YYYY-MM-DD",
        validators=[DataRequired("Must provide date in format YYYY-MM-DD")],
    )
    tracking_id = StringField("Tracking ID")
    fab_id = SelectField("Fab", choices=list(fabs.items()))
    lot_id = StringField(
        "Lot ID",
        description="Vendor Lot ID",
        validators=[
            _validate_lot_id_field,
        ],
    )
    wafer_id = StringField(
        "Wafer IDs",
        description="Comma-separated list of wafer ids (character limit of 30 per id)",
        validators=[
            _validate_wafer_id_field,
        ],
    )
    die_count = IntegerField(
        "Dies per Wafer",
        default=1,
        description="No wafer map under mask, please specify dies in description if needed.",
    )
    teg_mes_id = SelectField("Teg")

    def set_test_request(self, mask: TestRequestMask):
        self.teg_mes_id.choices = [(teg.mes_id, teg.description) for teg in mask.tegs]


class NoWaferMapWrrTestMaterialForm(TestRequestSubForm):
    validation_lot_id = LookupField(
        "Validation Lot MaskHub ID",
        models.ValidationLot,
        description="MaskHub ID of the validation lot for the test request.",
        nullable=False,
        base_filter=lambda: f"mask_id={request.args.get('mask_id') if has_request_context() and request.args.get('mask_id') else models.TestRequest.query.get(request.referrer.split('/')[-1]).mask_id}",  # noqa
    )
    wafer_id = SelectFieldDropdown(label="Wafer IDs", multiple=True)
    die_selection = SelectField("Dies to Test", validate_choice=False)
    die_size = HiddenField()
    die_offset = HiddenField()
    dies = HiddenField()
    die_count = IntegerField(
        "Dies per Wafer",
        default=1,
        description="No wafer map under mask, please specify dies in description if needed.",
    )
    teg_mes_id = SelectField("Teg")

    def set_test_request(self, mask: TestRequestMask):
        self.teg_mes_id.choices = [(teg.mes_id, teg.description) for teg in mask.tegs]


class DieTestMaterialForm(TestMaterialForm):
    teg_mes_id = SelectField("Teg")

    def set_test_request(self, mask: TestRequestMask):
        super().set_test_request(mask)
        self.teg_mes_id.choices = [(teg.mes_id, teg.description) for teg in mask.tegs]


class WRRDieTestMaterialForm(WRRTestMaterialForm):
    teg_mes_id = SelectField("Teg")

    def set_test_request(self, mask: TestRequestMask):
        super().set_test_request(mask)
        self.teg_mes_id.choices = [(teg.mes_id, teg.description) for teg in mask.tegs]


class DieTestDetailsForm(TestDetailsForm):
    preset_temperatures = SelectFieldDropdown(
        "Temperatures",
        choices=[(t, t) for t in temperature_presets],
        coerce=float,
        default=[default_temperature],
        multiple=True,
    )
    custom_temperatures = StringField(
        "Custom (Additional) Temperatures",
        description="Comma-separated list of floats (e.g. 3.7, 5, ...)",
        validators=[validate_comma_separated_floats],
    )
    test_instructions = TextAreaField("T&M Instructions")

    def set_test_request(self, mask: TestRequestMask):
        super().set_test_request(mask)


class CustomTestSubtypeForm(NoCsrfForm):
    test_subtype = StringField("Test Subtype", validators=[DataRequired()])


class StatusForm(NoCsrfForm):
    status = SelectField(choices=[(status.name, status.value) for status in TestRequestStatus])


class TestInstructionsForm(NoCsrfForm):
    test_instructions = TextAreaField("T&M Instructions")


class TestAndMeasurementForm(NoCsrfForm):
    compatible_stations = QuerySelectMultipleField(
        "Compatible Stations",
        get_label="name",
        query_factory=lambda: TestStation.query.order_by(TestStation.name.asc()).all(),
    )


class TestTimeForm(NoCsrfForm):
    hours = IntegerField("Hours", validators=[DataRequired(), validate_positive], default=0)
    minutes = IntegerField("Minutes", validators=[DataRequired(), validate_positive], default=0)
    seconds = IntegerField("Seconds", validators=[DataRequired(), validate_positive], default=0)


class MESSubmissionForm(FlaskForm):
    cancel = SubmitField("Cancel")
    confirm = SubmitField("Confirm")
