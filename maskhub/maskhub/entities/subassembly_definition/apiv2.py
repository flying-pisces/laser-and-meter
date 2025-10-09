from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.subassembly_definition.api import (
    parsers,
    schemas,
    subassemblydefinition_api,
)


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(subassemblydefinition_api, "/subassemblydefinitions")
        crud.autocrud(
            api,
            models.SubassemblyDefinition,
            "Design of a subassembly according to which subassemblies shall be built",
            parsers.subassemblydefinition,
            schemas.SubassemblyDefinition,
            include_delete=False,
        )
