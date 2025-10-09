import wtforms
from wtforms_alchemy import model_form_factory, ClassMap
from wtforms import validators, DateField
from flask_wtf import FlaskForm
from wtforms import fields
from wtforms.widgets import TextArea
from sqlalchemy import JSON, DateTime
from sqlalchemy.dialects.postgresql.json import JSONB
from maskhub import models
from maskhub.core.frontend import filters
from maskhub.forms.json_field import JSONField
from maskhub.forms.custom_fields.lookup import LookupField
from maskhub import joins
import datetime


IGNORE = {
    models.MaskhubUser: {"jwt"},
    models.Project: {"is_protected"},
    models.Testsite: {"die_map_submitted_to_mes", "has_die_map"},
    models.Mask: {
        "screenshot",
        "bbox",
        "width",
        "height",
        "top_cell_id",
        "has_gds",
        "has_json",
        "has_manifest",
        "has_device_locations",
        "has_study_file",
        "chip_map_submitted_to_mes",
        "has_circuit_screening_config",
        "enable_gdsview",
    },
    models.Cell: {"gds", "polygons", "bbox", "meta"},
    models.Device: {"bbox", "transform_relative", "transform_global"},
    models.DataSet: {"has_experiment_recipe"},
    models.Run: {
        "has_runfile",
        "target_merge_run",
        "test_quality_flags",
        "run_completed",
        "config",
        "calibration",
        "expected_measurement_count",
        "test_software_name",
        "test_software_version",
        "test_software_guid",
        "total_active_run_time",
        "expected_material_counts",
    },
    models.Measurement: {
        "meta",
        "test_meta",
        "idempotency_hash",
        "filename",
        "format",
        "size",
        "is_bad",
        "is_por",
        "start_time",
        "end_time",
    },
    models.Heuristic: {"function", "parameters"},
    models.HeuristicResult: {"meta"},
    models.Heartbeat: {"meta"},
    models.TestRequestGroup: {"user_id", "updated_user_id"},
    models.Chip: {"name", "maskhub_user_id", "updated_maskhub_user_id", "status"},
    models.SubassemblyDefinition: {"mes_last_changed_date", "priority", "designer_id"},
    models.SubassemblyRequest: {
        "maskhub_user_id",
        "updated_maskhub_user_id",
        "is_approved",
        "priority",
        "is_archived",
    },
    models.Subdie: {"analysis_configs", "fom_netlist", "bins", "standard_tests"},
    models.ValidationLot: {"maskhub_user_id", "updated_maskhub_user_id", "status"},
    models.Wafer: {"validation_lot_name"},
    models.WaferReceiveRequest: {"receiver_id", "maskhub_user_id", "updated_maskhub_user_id", "received_date"},
}

BaseModelForm = model_form_factory(FlaskForm)


def get_form(model, additional_excludes=set()):
    """Generate or find a form corresponding to some SQLAlchemy model"""

    exclude = list((IGNORE.get(model, set()) | additional_excludes) & set(c.name for c in model.__table__.columns))

    options = {
        "model": model,
        "exclude": exclude,
        "include_foreign_keys": True,
        "type_map": ClassMap(
            {
                JSON: JSONField,
                JSONB: JSONField,
                DateTime: DateFieldForced,
            }
        ),
    }

    # Insert "lookup" type fields for relations
    extras = {}
    if joins.GRAPH:
        for target in joins.GRAPH[model]:
            for rel in list(joins.GRAPH[model][target]):
                if rel.direction.name == "MANYTOONE":
                    for col in rel._join_condition.local_columns:
                        if col.name not in exclude:
                            extras[col.name] = LookupField(filters.desql(col.name), rel)

    Meta = type("Meta", (object,), options)
    Form = type(f"{model.__name__}Form", (ModelForm,), dict(Meta=Meta, **extras))
    return Form


class SQLForm(FlaskForm):
    """A form for arbitrary SQL"""

    query = wtforms.StringField("Query", [validators.DataRequired()], widget=TextArea())
    submit = wtforms.SubmitField("Submit")


class ModelForm(BaseModelForm):
    """Used for auto generation of forms from models"""

    submit = wtforms.SubmitField("Done")

    @classmethod
    def get_session(self):
        return models.db.session

    def __iter__(self):
        """Do some tweaking of the object model before we yield it out"""
        fields = list(super(ModelForm, self).__iter__())

        # Rename some stuff
        for field in fields:
            if field.id != "submit":
                field.label.text = filters.desql(field.label.text)

        # Add documentation
        model = self._wtforms_meta.model
        cols = model.__table__.columns
        for field in fields:
            if field.id in cols:
                if isinstance(field, DateField):
                    field.data = field.data.date() if isinstance(field.data, datetime.datetime) else field.data
                    field.format = ["%Y-%m-%d"]
                attr = getattr(model, field.id, None)
                field.description = attr.__doc__ if attr else None
                field.required = True
                if field.id == "name":
                    field.description = field.description.replace("the object", f"the {model.model_name}")

        for field in sorted(fields, key=self._field_ordering, reverse=True):
            yield field

    def _field_ordering(self, field):
        """Sets the default ordering of fields"""
        return dict(name=10, description=9, submit=-1).get(field.id, 0)


class NoCsrfForm(FlaskForm):
    class Meta:
        csrf = False


class DebugForm(FlaskForm):
    """Used to attach a measurement to a model"""

    name = fields.StringField("Name", [validators.DataRequired(), validators.Length(min=5)])
    submit = fields.SubmitField("Upload")


class DateFieldForced(DateField):
    def process_formdata(self, valuelist):
        if not valuelist:
            return

        date_str = " ".join(valuelist)
        self.format = "%Y-%m-%d"
        try:
            self.data = datetime.datetime.strptime(date_str, self.format).date()
            return
        except ValueError:
            self.data = None

        raise ValueError(self.gettext("Not a valid date value."))
