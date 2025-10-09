from marshmallow import fields
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema


class Wafer(SQLAlchemyAutoSchema):
    """Marshmallow schema for a wafer"""

    id = fields.Int()
    name = fields.Str(required=True)
    description = fields.Str()
    meta = fields.Method("get_meta")
    lot_id = fields.Int()

    @staticmethod
    def get_meta(obj):
        return obj.meta
