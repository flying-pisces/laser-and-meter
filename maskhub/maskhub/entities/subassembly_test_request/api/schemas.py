from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class SubassemblyTestRequest(SQLAlchemyAutoSchema):
    class Meta:
        model = models.SubassemblyTestRequest
