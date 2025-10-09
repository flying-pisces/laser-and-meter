from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.test_request_group.api import parsers, schemas
from maskhub.entities.test_request_group.api import test_request_group_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        crud.autocrud(
            api,
            models.TestRequestGroup,
            "Test requests grouped into test request group",
            parsers.testrequestgroup,
            schemas.TestRequestGroup,
            component=crud.Components.MULTI,
        )
        api.add_namespace(test_request_group_api, "/testrequestgroups")
