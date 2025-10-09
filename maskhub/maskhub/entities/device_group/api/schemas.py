from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class DeviceGroup(SQLAlchemyAutoSchema):
    class Meta:
        model = models.DeviceGroup
        include_relationships = True
