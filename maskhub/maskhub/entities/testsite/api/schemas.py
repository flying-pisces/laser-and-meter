from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Testsite(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a testsite"""

    class Meta:
        model = models.Testsite
        include_relationships = True
