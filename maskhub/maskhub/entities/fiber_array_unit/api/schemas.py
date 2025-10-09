from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class FiberArrayUnit(SQLAlchemyAutoSchema):
    class Meta:
        model = models.FiberArrayUnit
