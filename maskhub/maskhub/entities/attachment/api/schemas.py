from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class Attachment(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent an Attachement"""

    class Meta:
        model = models.Attachment
