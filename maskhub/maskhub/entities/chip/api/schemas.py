from marshmallow_sqlalchemy import SQLAlchemyAutoSchema

from maskhub import models


class Chip(SQLAlchemyAutoSchema):
    class Meta:
        model = models.Chip
        include_relationships = True
