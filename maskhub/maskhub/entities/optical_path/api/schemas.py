from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class OpticalPath(SQLAlchemyAutoSchema):
    class Meta:
        model = models.OpticalPath
        include_relationships = True
