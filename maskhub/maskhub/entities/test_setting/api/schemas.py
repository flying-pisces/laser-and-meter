from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Testsetting(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a Test Setting"""

    class Meta:
        model = models.TestSetting
