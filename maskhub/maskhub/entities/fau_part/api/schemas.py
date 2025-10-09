from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class FauPart(SQLAlchemyAutoSchema):
    class Meta:
        model = models.FauPart
