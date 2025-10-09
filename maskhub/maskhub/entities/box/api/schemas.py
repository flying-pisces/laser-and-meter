from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Box(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a Box"""

    class Meta:
        model = models.Box
        include_relationships = True
