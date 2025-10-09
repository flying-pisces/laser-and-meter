from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Cell(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a cell"""

    class Meta:
        model = models.Cell
        include_relationships = True
        exclude = ["gds"]
