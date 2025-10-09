from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Layermap(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a Layermap"""

    class Meta:
        model = models.Layermap
        include_relationships = True
