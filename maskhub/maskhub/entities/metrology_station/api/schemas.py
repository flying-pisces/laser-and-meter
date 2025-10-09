from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class MetrologyStation(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a metrology station"""

    class Meta:
        model = models.MetrologyStation
