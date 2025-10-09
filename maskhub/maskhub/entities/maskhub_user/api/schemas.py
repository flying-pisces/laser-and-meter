from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class User(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a MaskHub User"""

    class Meta:
        model = models.MaskhubUser
        include_relationships = False
