from flask_wtf import FlaskForm
from wtforms import FormField
from maskhub.forms import NoCsrfForm
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub.forms.custom_fields.lookup import LookupField
from maskhub.forms.custom_fields.expandable_field_list import ExpandableFieldList, populate_expandable_lookup_fields
from maskhub import models, forms


GeneratedSubassemblyDefinitionForm = forms.get_form(models.SubassemblyDefinitionStandardTest)


class AddCompatibleStationForm(FlaskForm):
    compatible_stations = SelectFieldDropdown("Compatible Stations", multiple=True)

    def __init__(self, **formdata):
        super().__init__(**formdata)
        standard_test = models.SubassemblyDefinitionStandardTest.query.get(formdata.get("subassembly_definition_standard_test_id"))
        self.compatible_stations.choices = [(ts[0], ts[1]) for ts in models.
                                            TestStation.query.with_entities(models.TestStation.id, models.TestStation.name).all()]
        self.compatible_stations.data = [str(scs.id) for scs in standard_test.compatible_stations]


class SubassemblyDefinitionForm(NoCsrfForm):
    subassembly_definition_id = LookupField(
        "Subassembly Definition ID",
        models.SubassemblyDefinition,
        nullable=True,
    )


class CompatibleStationForm(NoCsrfForm):
    test_station_id = LookupField(
        "Test Station ID",
        models.TestStation,
        nullable=True,
    )


class SubassemblyDefinitionStandardTestForm(GeneratedSubassemblyDefinitionForm):
    subassembly_definition_id = ExpandableFieldList(
        FormField(SubassemblyDefinitionForm),
        loads_from="/subassemblydefinitionstandardtests/expandable/subassembly_definition_id",
    )
    test_station_id = ExpandableFieldList(
        FormField(CompatibleStationForm),
        label="Compatible Stations",
        loads_from="/subassemblydefinitionstandardtests/expandable/test_station_id",
    )

    def __init__(self, **form_data):
        super().__init__(**form_data)
        if form_data.get("obj"):
            populate_expandable_lookup_fields(self, form_data["obj"])
