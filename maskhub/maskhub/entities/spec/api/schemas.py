from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Spec(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a Spec"""

    class Meta:
        model = models.Spec
