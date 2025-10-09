from marshmallow import fields
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Heartbeat(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a Heartbeat"""

    class Meta:
        model = models.Heartbeat
        include_relationships = True

    run_name = fields.Method("get_run_name")

    @staticmethod
    def get_run_name(obj):
        return obj.run.name if obj.run else None
