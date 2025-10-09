from marshmallow import fields
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema


class Lot(SQLAlchemyAutoSchema):
    """Marshmallow schema for a lot"""

    id = fields.Int()
    name = fields.Str(required=True)
    description = fields.Str()
    meta = fields.Method("get_meta")
    timestamp = fields.DateTime()
    project_id = fields.Int()
    foundry = fields.Str()

    @staticmethod
    def get_meta(obj):
        return obj.meta
