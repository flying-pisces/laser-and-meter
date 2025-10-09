from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from maskhub import models


class SubassemblyDefinitionStandardTest(SQLAlchemyAutoSchema):
    class Meta:
        model = models.SubassemblyDefinitionStandardTest
        include_relationships = True
