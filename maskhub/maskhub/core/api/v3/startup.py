"""
All API methods are defined here.
"""

from flask import Blueprint
from flask_restx import Api
from maskhub.core import import_classes_from_folder_submodules
from maskhub.core.api.v3 import ModelAPIv3

DESCRIPTION = """**This is Maskhub's HTTP API**. \
You can use it to automate tasks in Maskhub using any programming language \
which speaks HTTP. V3 is still work in progress - treat with caution.

To get an API token, visit your [profile page](/profile).

To use the API from Python, use the \
[requests](https://docs.python-requests.org/en/latest/) library:

```
import requests
requests.get(
    "https://maskhub.psiquantum.com/api/v3/hello/world",
    headers={"X-API-KEY": <your api key>})
```

"""
AUTHORIZATIONS = {
    "apikey": {
        "type": "apiKey",
        "in": "header",
        "name": "X-API-KEY",
        "description": "Your private API-KEY found in the profile",
    }
}


def init_app(app, name):
    """Initialize the app"""
    blueprint = Blueprint(name, __name__)
    api = Api(
        blueprint,
        version="3.0",
        title="MaskHub API",
        description=DESCRIPTION,
        authorizations=AUTHORIZATIONS,
    )

    import_classes_from_folder_submodules("maskhub/entities", "apiv3.py", "APIEndpoints")

    # Uses new MH way of automatically importing endpoints
    for subclass in ModelAPIv3.__subclasses__():
        subclass.init(api)

    # Finally Register the blueprint with the app
    app.register_blueprint(api.blueprint, url_prefix="/api/v3")
