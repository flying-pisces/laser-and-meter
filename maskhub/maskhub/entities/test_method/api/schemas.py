from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Testmethod(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a Test Method"""

    class Meta:
        model = models.TestMethod
