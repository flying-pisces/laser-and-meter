from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Subassembly(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a Subassembly"""

    class Meta:
        model = models.Subassembly
        include_relationships = True
