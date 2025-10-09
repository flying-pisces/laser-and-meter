from marshmallow import fields
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema


class Run(SQLAlchemyAutoSchema):
    """Marshmallow schema for a run"""

    id = fields.Int()
    name = fields.Str(required=True)
    description = fields.Str()
    timestamp = fields.DateTime()
    project_id = fields.Int()
    config = fields.Method("get_config")
    calibration = fields.Method("get_calibration")
    is_bad = fields.Boolean()
    is_por = fields.Boolean()
    is_spc = fields.Boolean()
    has_runfile = fields.Boolean()
    expected_measurement_count = fields.Int()
    test_software_name = fields.Str()
    test_software_version = fields.Str()
    test_software_guid = fields.Str()
    test_request_id = fields.Int()
    subassembly_test_request_id = fields.Int()

    def get_config(self, obj):
        return obj.config

    def get_calibration(self, obj):
        return obj.calibration
