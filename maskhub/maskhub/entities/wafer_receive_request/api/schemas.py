from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class WaferReceiveRequest(SQLAlchemyAutoSchema):
    class Meta:
        model = models.WaferReceiveRequest
