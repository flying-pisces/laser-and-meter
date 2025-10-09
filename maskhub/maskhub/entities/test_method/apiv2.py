from maskhub.core.api.v2 import ModelAPIv2, crud
from maskhub.entities.test_method.api import parsers, schemas
from maskhub import models


class APIEndpoints(ModelAPIv2):
    def init(api):
        crud.autocrud(
            api,
            models.TestMethod,
            "Test Method defined for use in standard tests",
            parsers.test_method,
            schemas.Testmethod,
        )
