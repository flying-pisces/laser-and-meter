from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.optical_path.api import opticalpath_api, parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(opticalpath_api, "/opticalpaths")
        crud.autocrud(
            api,
            models.OpticalPath,
            "Optical Path definition",
            parsers.optical_path,
            schemas.OpticalPath,
        )
