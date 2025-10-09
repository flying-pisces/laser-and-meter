from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class TestRequestGroup(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a Test Request Group"""

    class Meta:
        model = models.TestRequestGroup
        include_relationships = True
