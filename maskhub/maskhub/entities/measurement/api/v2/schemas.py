from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Measurement(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a measurement"""

    class Meta:
        model = models.Measurement
        include_relationships = True
