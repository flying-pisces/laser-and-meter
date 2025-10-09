from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class MetrologyRequest(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a metrology request"""

    class Meta:
        model = models.MetrologyRequest
