from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class HeuristicResult(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a heuristic result"""

    class Meta:
        model = models.HeuristicResult
        include_relationships = True
