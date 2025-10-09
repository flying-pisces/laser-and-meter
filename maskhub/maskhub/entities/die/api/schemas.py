from marshmallow import fields
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema


class Die(SQLAlchemyAutoSchema):
    """Marshmallow schema for a die"""

    id = fields.Int()
    name = fields.Str(required=True)
    description = fields.Str()
    meta = fields.Method("get_meta")
    x = fields.Float()
    y = fields.Float()
    wafer_id = fields.Int()

    @staticmethod
    def get_meta(obj):
        return obj.meta
