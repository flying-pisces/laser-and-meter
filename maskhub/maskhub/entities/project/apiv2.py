from flask_restx import Namespace
from maskhub.core.api.v2 import crud
from maskhub.entities.project.api import parsers, schemas
from maskhub import models
from maskhub.core.api.v2 import ModelAPIv2

project_api = Namespace("projects", "Look after masks")


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(project_api, "/projects")
        crud.autocrud(
            api,
            models.Project,
            "Projects group together masks, measurements etc",
            parsers.project,
            schemas.Project,
        )
