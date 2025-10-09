from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Label(SQLAlchemyAutoSchema):
    class Meta:
        model = models.Label
        include_relationships = True
