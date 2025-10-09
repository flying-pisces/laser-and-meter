from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Subdie(SQLAlchemyAutoSchema):
    class Meta:
        model = models.Subdie
