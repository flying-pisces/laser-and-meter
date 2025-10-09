from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.testsite.api import testsite_api, parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(testsite_api, "/testsites")
        crud.autocrud(
            api, models.Testsite, "Testsites", parsers.testsite, schemas.Testsite
        )
