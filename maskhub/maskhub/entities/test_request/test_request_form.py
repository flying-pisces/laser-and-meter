from datetime import date, datetime
from typing import Any, Mapping

from flask import render_template, request
from flask_wtf import FlaskForm
from maskhub import models
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from werkzeug.datastructures import MultiDict
from wtforms import (
    DateField,
    HiddenField,
    FormField,
    SubmitField,
    SelectField,
    StringField,
    validators,
)
from wtforms.validators import Optional as OptionalValidator

from maskhub.forms import NoCsrfForm
from maskhub.entities.test_request import sub_forms
from maskhub.entities.test_request.configuration import get_test_request_mask, test_types
from maskhub.entities.test_request.test_request_definition import TestRequestMask


CUTOFF_DATE = date(2025, 7, 17)


class InitialTestRequestForm(NoCsrfForm):
    test_type = SelectField("Test Type", choices=test_types)
    mask_id = SelectField("Mask")
    submit = SubmitField("Next")

    def __init__(self, supported_tests: list[TestRequestMask], *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.mask_id.choices = [(mask.id, f"{mask.project_name} - {mask.name}") for mask in supported_tests]

    def render_form(self):
        return render_template("test_request/new.html", form=self)


class WaferTestRequestForm(FlaskForm):
    run_name = StringField("Request Name", description="Optional name for test request")
    test_type = HiddenField("Test Type")
    overview = FormField(sub_forms.TestOverviewForm)
    test_details = FormField(sub_forms.TestDetailsForm)
    material_details = FormField(sub_forms.TestMaterialForm)
    submit = SubmitField("Save")

    def __init__(self, mask: TestRequestMask, **form_data):
        super().__init__(**form_data)
        self.run_name.validators = [validators.length(max=100, message="Name is too long. Maximum 100 characters")]
        self.run_name.label.text = ""
        self.mask = mask
        self._update_subforms()

    def _update_subforms(self):
        self.overview.form.set_test_request(self.mask)
        self.test_details.form.set_test_request(self.mask)
        self.material_details.form.set_test_request(self.mask)

    @property
    def data(self):
        data = super().data

        del data["submit"]

        if isinstance(data["material_details"].get("arrival"), date):
            data["material_details"]["arrival"] = data["material_details"]["arrival"].strftime("%Y-%m-%d")

        if isinstance(data["overview"].get("needed_by_date"), date):
            data["overview"]["needed_by_date"] = data["overview"]["needed_by_date"].strftime("%Y-%m-%d")

        return data


class WRRWaferTestRequestForm(FlaskForm):
    run_name = StringField("Request Name", description="Optional name for test request")
    test_type = HiddenField("Test Type")
    overview = FormField(sub_forms.TestOverviewForm)
    test_details = FormField(sub_forms.TestDetailsForm)
    material_details = FormField(sub_forms.WRRTestMaterialForm)
    submit = SubmitField("Save")

    def __init__(self, mask: TestRequestMask, **form_data):
        super().__init__(**form_data)
        self.run_name.validators = [validators.length(max=100, message="Name is too long. Maximum 100 characters")]
        self.run_name.label.text = ""
        self.mask = mask
        self._update_subforms()

    def _update_subforms(self):
        self.overview.form.set_test_request(self.mask)
        self.test_details.form.set_test_request(self.mask)
        self.material_details.form.set_test_request(self.mask)

    @property
    def data(self):
        data = super().data

        del data["submit"]

        if data.get("material_details", {}).get("arrival", {}) and isinstance(data["material_details"]["arrival"], date):
            data["material_details"]["arrival"] = data["material_details"]["arrival"].strftime("%Y-%m-%d")
        elif (
            data.get("material_details", {}).get("validation_lot_id", {})
            and not isinstance(request.form, dict)
            and request.form.getlist("wafer_id")
        ):
            wrr = (
                models.WaferReceiveRequest.query.join(
                    models.ValidationLot, models.WaferReceiveRequest.validation_lot_id == models.ValidationLot.id
                )
                .join(models.Wafer, models.WaferReceiveRequest.id == models.Wafer.wafer_receive_request_id)
                .filter(models.ValidationLot.id == data.get("material_details", {}).get("validation_lot_id", {}))
                .filter(models.Wafer.name.in_(request.form.getlist("wafer_id")))
                .order_by(models.WaferReceiveRequest.estimated_arrival_date.desc())
                .first()
            )
            data["material_details"]["arrival"] = wrr.estimated_arrival_date.strftime("%Y-%m-%d")

        if isinstance(data["overview"].get("needed_by_date"), date):
            data["overview"]["needed_by_date"] = data["overview"]["needed_by_date"].strftime("%Y-%m-%d")

        return data


class DieTestRequestForm(WaferTestRequestForm):
    material_details = FormField(sub_forms.DieTestMaterialForm)
    test_details = FormField(sub_forms.DieTestDetailsForm)

    def __init__(self, mask, **form_data):
        super().__init__(mask, **form_data)


class WRRDieTestRequestForm(WRRWaferTestRequestForm):
    material_details = FormField(sub_forms.WRRDieTestMaterialForm)
    test_details = FormField(sub_forms.DieTestDetailsForm)

    def __init__(self, mask, **form_data):
        super().__init__(mask, **form_data)


class NoWaferMapTestRequestForm(WaferTestRequestForm):
    material_details = FormField(sub_forms.NoWaferMapTestMaterialForm)
    test_details = FormField(sub_forms.DieTestDetailsForm)

    def __init__(self, mask, **form_data):
        super().__init__(mask, **form_data)
        self.test_type.data = "Die"


class AggregatedViewFilterForm(FlaskForm):
    test_type = SelectFieldDropdown("Test Type", multiple=True)
    test_request_type = SelectFieldDropdown("Test Request Type", multiple=True)
    test_subtype = SelectFieldDropdown("Test Subtype", multiple=True)
    maskhub_status = SelectFieldDropdown("MaskHub Status", multiple=True)
    mask_name = SelectFieldDropdown("Mask Name", multiple=True)
    department = SelectFieldDropdown("Department", multiple=True)
    test_goal = SelectFieldDropdown("Test Goal", multiple=True)
    mes_current_step = SelectFieldDropdown("MES Status", multiple=True)
    hours_here = SelectFieldDropdown("Material Received", multiple=True)
    compatible_stations = SelectFieldDropdown("Compatible Stations", multiple=True)
    engineering_hold = SelectFieldDropdown("Engineering Hold", multiple=True)
    is_npi = SelectFieldDropdown("NPI", multiple=True)
    is_planned = SelectFieldDropdown("Planned", multiple=True)
    is_moved = SelectFieldDropdown("Moved", multiple=True)
    completion_start_date = DateField("Completed On or After", validators=[OptionalValidator()])
    completion_end_date = DateField("Completed On or Before", validators=[OptionalValidator()])
    update = submit = SubmitField("Update")

    def __init__(self, table_data, department_mapping, **form_data):
        super().__init__(**form_data)
        if self.completion_start_date.data:
            self.completion_start_date.data = datetime.strptime(self.completion_start_date.data, "%Y-%m-%d").date()
        else:
            self.completion_start_date.date = None

        if self.completion_end_date.data:
            self.completion_end_date.data = datetime.strptime(self.completion_end_date.data, "%Y-%m-%d").date()
        else:
            self.completion_end_date.date = None

        self.test_type.choices = list(set(d.get("test_type") for d in table_data))
        self.test_subtype.choices = list(set(d.get("test_subtype") for d in table_data))
        self.test_request_type.choices = list(set(d.get("test_request_type") for d in table_data))
        self.maskhub_status.choices = list(set(d.get("status") for d in table_data))
        self.mask_name.choices = list(set(d.get("mask_name")[0] for d in table_data))
        self.department.choices = list(set(department_mapping[d.get("department")] for d in table_data if d.get("department")))
        self.test_goal.choices = list(set(d.get("test_goal") for d in table_data))
        self.mes_current_step.choices = list(set(d.get("mes_current_step") for d in table_data))
        self.hours_here.choices = ["Received", "Not Received"]
        self.compatible_stations.choices = list(
            set(d.get("compatible_stations").split(",")[0] if d.get("compatible_stations") else "None" for d in table_data)
        )
        self.engineering_hold.choices = ["True", "False"]
        self.is_npi.choices = list(set(d.get("is_npi") for d in table_data))
        self.is_planned.choices = ["True", "False"]
        self.is_moved.choices = ["True", "False"]


def build_old_test_request_form(form_data):
    my_form_data = remap_form_data(form_data)

    mask_id = _get_mask_id(my_form_data)
    mask = get_test_request_mask(mask_id)

    form_class = _get_form(mask, my_form_data)

    if isinstance(my_form_data, MultiDict):
        return form_class(mask, formdata=my_form_data)

    _fix_arrival_date(my_form_data)
    return form_class(mask, formdata=None, **my_form_data)


def build_test_request_form(form_data: Mapping[str, Any]) -> WaferTestRequestForm:
    mask_id = _get_mask_id(form_data)
    mask = get_test_request_mask(mask_id)

    form_class = _get_form(mask, form_data)

    if isinstance(form_data, MultiDict):
        return form_class(mask, formdata=form_data)

    _fix_arrival_date(form_data)
    _fix_needed_by_date(form_data)
    if form_data and form_data.get("requestor"):
        return form_class(mask, formdata=None, **remap_form_data(form_data))

    return form_class(mask, formdata=None, **form_data)


def remap_form_data(form_data):
    out_form_data = {
        "overview": {},
        "test_details": {},
        "material_details": {},
        "test_type": form_data["test_type"],
    }
    out_form_data["overview"]["mask_id"] = form_data["material"]["mask_id"]
    out_form_data["overview"]["department"] = form_data["requestor"]["department"]
    out_form_data["overview"]["priority"] = form_data["requestor"]["priority"]
    out_form_data["overview"]["description"] = form_data["test_details"]["description"]
    out_form_data["test_details"] = form_data["test_details"]
    out_form_data["test_details"]["test_instructions"] = form_data["test_details"]["test_instructions"]
    out_form_data["material_details"]["arrival"] = datetime.strptime(form_data["shipping"]["arrival"], "%Y-%m-%d").date()
    out_form_data["material_details"]["tracking_id"] = form_data["shipping"]["tracking_id"]
    out_form_data["material_details"]["fab_id"] = form_data["material"]["fab_id"]
    out_form_data["material_details"]["lot_id"] = form_data["material"]["lot_id"]
    wafer_ids = ""
    for wafer in form_data["wafers"]["wafers"]:
        wafer_ids += wafer["wafer_id"] + ", "
    out_form_data["material_details"]["wafer_id"] = wafer_ids[:-2]
    if "dies" in form_data and "die_selection" in form_data["dies"]:
        out_form_data["material_details"]["die_selection"] = form_data["dies"]["die_selection"]
        out_form_data["material_details"]["dies"] = form_data["dies"]["dies"]
        out_form_data["material_details"]["die_size"] = form_data["dies"]["die_size"]
        out_form_data["material_details"]["die_offset"] = form_data["dies"]["die_offset"]
    if form_data["test_type"] == "Die":
        out_form_data["material_details"]["teg_mes_id"] = form_data["material"]["teg_mes_id"]

    return out_form_data


def _fix_arrival_date(form_data):
    try:
        if not isinstance(form_data["material_details"]["arrival"], date):
            form_data["material_details"]["arrival"] = datetime.strptime(form_data["material_details"]["arrival"], "%Y-%m-%d").date()
    except (KeyError, TypeError):
        return


def _fix_needed_by_date(form_data):
    try:
        if not isinstance(form_data["overview"]["needed_by_date"], date):
            form_data["overview"]["needed_by_date"] = datetime.strptime(form_data["overview"]["needed_by_date"], "%Y-%m-%d").date()
    except (KeyError, TypeError):
        return


def _get_mask_id(form_data):
    if "material" in form_data:
        return int(form_data["material"]["mask_id"])
    if "overview-mask_id" in form_data:
        return int(form_data["overview-mask_id"])
    if "material_details-mask_id" in form_data:
        return int(form_data["material_details-mask_id"])
    if "overview" in form_data:
        return int(form_data["overview"]["mask_id"])
    return int(form_data["material_details"]["mask_id"])


def _get_form(mask, form_data):
    if request.referrer and "edit" in request.referrer:
        test_request = models.TestRequest.query.get(request.referrer.split("/")[-2])
    else:
        if request.referrer and "new" not in request.referrer and "copy" not in request.url and "copy" not in request.referrer:
            try:
                test_request = models.TestRequest.query.get(request.referrer.split("/")[-1])
            except Exception:
                models.db.session.rollback()
                test_request = models.TestRequest.query.get(request.referrer.split("/")[-2])
        else:
            test_request = None
    if mask.testsite.wafer_shape is None:
        return NoWaferMapTestRequestForm
    elif test_request and test_request.created.date() < CUTOFF_DATE and form_data["test_type"] == "Wafer":
        return WaferTestRequestForm
    elif test_request and test_request.created.date() >= CUTOFF_DATE and form_data["test_type"] == "Wafer":
        return WRRWaferTestRequestForm
    elif (not test_request) and date.today() >= CUTOFF_DATE and form_data["test_type"] == "Wafer":
        return WRRWaferTestRequestForm
    elif test_request and test_request.created.date() < CUTOFF_DATE and form_data["test_type"] == "Die":
        return DieTestRequestForm
    elif test_request and test_request.created.date() >= CUTOFF_DATE and form_data["test_type"] == "Die":
        return WRRDieTestRequestForm
    elif (not test_request) and date.today() >= CUTOFF_DATE and form_data["test_type"] == "Die":
        return WRRDieTestRequestForm
    else:
        return DieTestRequestForm
