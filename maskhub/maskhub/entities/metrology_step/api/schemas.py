from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class MetrologyStep(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a metrology step"""

    class Meta:
        model = models.MetrologyStep
