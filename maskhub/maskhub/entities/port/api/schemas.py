from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Port(SQLAlchemyAutoSchema):
    class Meta:
        model = models.Port
