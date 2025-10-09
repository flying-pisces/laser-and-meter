from maskhub.core.api.v2 import ModelAPIv2, crud
from maskhub.entities.subassembly_request.api import parsers, schemas
from maskhub import models


class APIEndpoints(ModelAPIv2):
    def init(api):
        crud.autocrud(
            api,
            models.SubassemblyRequest,
            "Subassembly Request",
            parsers.subassemblyrequest,
            schemas.SubassemblyRequest,
        )
