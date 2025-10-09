from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class TestStationGroup(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a TestStation"""

    class Meta:
        model = models.TestStationGroup
