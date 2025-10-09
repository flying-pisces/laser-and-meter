from marshmallow_sqlalchemy import SQLAlchemyAutoSchema

from maskhub import models


class Circuit(SQLAlchemyAutoSchema):
    """Marshmallow schema for a circuit"""

    class Meta:
        model = models.Circuit
