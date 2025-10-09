from flask import Blueprint
from flask_restx import Api
from maskhub.api.v2 import (
    heuristics,
    heuristicresults,
    poll,
)
from maskhub.core import import_classes_from_folder_submodules
from maskhub.core.api.v2 import ModelAPIv2

DESCRIPTION = "This is the currently supported version of Maskhub's HTTP API. \
        We are hoping to move to V3 soon."


def init_app(app, name):
    """Initialize the app"""
    blueprint = Blueprint(name, __name__)
    authorizations = {
        "apikey": {
            "type": "apiKey",
            "in": "header",
            "name": "X-API-KEY",
            "description": "Your private API-KEY found in the profile",
        }
    }
    api = Api(
        blueprint,
        version="2.0",
        title="MaskHub API",
        description=DESCRIPTION,
        authorizations=authorizations,
    )

    # Autocrud-only namespaces
    heuristics.init(api)
    heuristicresults.init(api)

    # Server polling namespace
    poll.init(api)

    import_classes_from_folder_submodules("maskhub/entities", "apiv2.py", "APIEndpoints")
    # Uses new MH way of automatically importing endpoints
    for subclass in ModelAPIv2.__subclasses__():
        subclass.init(api)

    # Finally Register the blueprint with the app
    app.register_blueprint(api.blueprint, url_prefix="/api/v2")
