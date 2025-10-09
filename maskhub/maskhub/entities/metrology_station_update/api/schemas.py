from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class MetrologyStationUpdate(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a metrology station update"""

    class Meta:
        model = models.MetrologyStationUpdate
