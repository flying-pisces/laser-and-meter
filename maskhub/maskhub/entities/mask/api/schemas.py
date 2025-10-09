from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models
from maskhub.core.api.v2.utils import SkipNullMixin
from maskhub.entities.device.api.schemas import Device


class Mask(SQLAlchemyAutoSchema):
    class Meta:
        model = models.Mask
        exclude = ["screenshot"]
        include_fk = True


class MaskDevice(Device, SkipNullMixin):
    """Marshmallow schema to represent an device skipping null fields"""
