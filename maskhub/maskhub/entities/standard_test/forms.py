from flask_wtf import FlaskForm
from wtforms import IntegerField
from wtforms.validators import DataRequired
from sqlalchemy import select, and_

from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub import forms
from maskhub.forms.validators import validate_positive
from maskhub import models
from maskhub.models import DeviceGroup, StandardTest
from maskhub.entities.test_request.configuration import get_supported_tests
from maskhub.entities.test_request.enums import TestRequestStatus


# Start from the auto-generated form
GeneratedStandardTestForm = forms.get_form(
    StandardTest, additional_excludes={"mask_id"}
)


class StandardTestForm(GeneratedStandardTestForm):
    device_group_list = SelectFieldDropdown("Device Groups", multiple=True)

    def __init__(self, standard_test, **form_data):
        super().__init__(**form_data)
        self._pre_populate_form(standard_test)

    def _pre_populate_form(self, standard_test):
        self.name.data = standard_test.name
        self.description.data = standard_test.description
        device_groups = (
            DeviceGroup.query.filter(DeviceGroup.mask_id == standard_test.mask_id)
            .enable_eagerloads(False)
            .all()
        )
        if device_groups:
            self.device_group_list.choices = [
                (str(group.id), f"{group.name} #{group.id}") for group in device_groups
            ]
        self.device_group_list.data = [
            str(group.__dict__["id"]) for group in standard_test.device_groups
        ]


class StandardTestNewForm(GeneratedStandardTestForm):
    mask_names = SelectFieldDropdown("Mask")

    def __init__(self, **form_data):
        super().__init__(**form_data)
        self.mask_names.choices = [
            (mask.id, f"{mask.project_name} - {mask.name}")
            for mask in get_supported_tests()
        ]


class TestDurationForm(FlaskForm):
    hours = IntegerField("Hours", validators=[DataRequired(), validate_positive], default=0)
    minutes = IntegerField("Minutes", validators=[DataRequired(), validate_positive], default=0)
    seconds = IntegerField("Seconds", validators=[DataRequired(), validate_positive], default=0)


class SelectTestRequestForm(FlaskForm):
    test_requests = SelectFieldDropdown("Test Requests",  multiple=True, validators=[DataRequired()])

    def __init__(self, standardtest_id, **formdata):
        super().__init__(**formdata)
        query = (select(models.test_request_standard_test_association.c.test_request_id)
                 .join(
                 models.test_request_standard_test_association,
                 models.TestRequest.id == models.test_request_standard_test_association.c.test_request_id
                 )
                 .where(and_(models.test_request_standard_test_association.c.standard_test_id == standardtest_id,
                             models.TestRequest.status.not_in([TestRequestStatus.completed.name,
                                                               TestRequestStatus.archived.name]))))
        test_requests = models.db.session.execute(query).fetchall()
        self.test_requests.choices = [(id[0], f"Test Request #{id[0]}") for id in test_requests]


class AddCompatibleStationForm(FlaskForm):
    compatible_stations = SelectFieldDropdown("Compatible Stations",  multiple=True, validators=[DataRequired()])

    def __init__(self, **formdata):
        super().__init__(**formdata)
        standard_test = models.StandardTest.query.get(formdata.get("standard_test_id"))
        self.compatible_stations.choices = [(ts[0], ts[1]) for ts in models.
                                            TestStation.query.with_entities(models.TestStation.id, models.TestStation.name).all()]
        self.compatible_stations.data = [str(scs.id) for scs in standard_test.compatible_stations]
