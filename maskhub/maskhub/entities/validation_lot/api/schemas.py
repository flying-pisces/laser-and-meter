from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class ValidationLot(SQLAlchemyAutoSchema):
    class Meta:
        model = models.ValidationLot
