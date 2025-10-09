from marshmallow import fields
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema


class Project(SQLAlchemyAutoSchema):
    """Marshmallow schema for a project"""

    id = fields.Int()
    name = fields.Str(required=True)
    description = fields.Str()
    project_id = fields.Int()
    is_protected = fields.Bool()
