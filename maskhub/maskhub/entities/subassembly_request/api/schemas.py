from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class SubassemblyRequest(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a Subassembly Request"""

    class Meta:
        model = models.SubassemblyRequest
        include_relationships = True
