from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class StandardTest(SQLAlchemyAutoSchema):
    class Meta:
        model = models.StandardTest
        include_relationships = True
