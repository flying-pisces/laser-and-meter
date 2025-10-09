from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Study(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a Study"""

    class Meta:
        model = models.Study
        include_relationships = True
