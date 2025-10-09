from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class SpecLimit(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a spec limit"""

    class Meta:
        model = models.SpecLimit
