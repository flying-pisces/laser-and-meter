from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class SubassemblyDefinition(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a Subassembly Definition"""

    class Meta:
        model = models.SubassemblyDefinition
        include_relationships = True
