from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class MetrologyData(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent metrology data"""

    class Meta:
        model = models.MetrologyData
