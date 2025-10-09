from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.subassembly.api import subassemblies_api, parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        crud.autocrud(
            api,
            models.Subassembly,
            "Subassembly",
            parsers.subassembly,
            schemas.Subassembly,
            namespace=subassemblies_api,
            include_delete=False,
        )
