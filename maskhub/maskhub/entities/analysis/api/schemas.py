from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Analysis(SQLAlchemyAutoSchema):
    class Meta:
        model = models.Analysis
        include_relationships = False
