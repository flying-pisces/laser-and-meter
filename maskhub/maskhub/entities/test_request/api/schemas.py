from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class TestRequest(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a Test Request"""

    class Meta:
        model = models.TestRequest
        include_relationships = True
