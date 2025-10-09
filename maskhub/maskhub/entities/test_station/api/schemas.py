from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class TestStation(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a TestStation"""

    class Meta:
        model = models.TestStation
        include_relationships = False
