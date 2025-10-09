from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Fiber(SQLAlchemyAutoSchema):
    class Meta:
        model = models.Fiber
