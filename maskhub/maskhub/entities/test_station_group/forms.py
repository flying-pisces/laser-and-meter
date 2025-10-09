from maskhub import forms, models
from maskhub.forms import NoCsrfForm
from maskhub.forms.custom_fields.lookup import LookupField
from maskhub.forms.custom_fields.expandable_field_list import ExpandableFieldList, populate_expandable_lookup_fields
from wtforms import FormField


GeneratedTestGroupForm = forms.get_form(models.TestStationGroup)


class TestStationForm(NoCsrfForm):
    test_station_id = LookupField(
        "Test Station ID",
        models.TestStation,
        nullable=True,
    )


class TestStationGroupForm(GeneratedTestGroupForm):
    test_station_id = ExpandableFieldList(
        FormField(TestStationForm),
        loads_from="/teststationgroups/expandable/test_station_id",
    )

    def __init__(self, **formdata):
        super().__init__(**formdata)
        if formdata.get("obj"):
            populate_expandable_lookup_fields(self, formdata["obj"])
