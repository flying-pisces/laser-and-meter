from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Heuristic(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a heuristic"""

    class Meta:
        model = models.Heuristic
