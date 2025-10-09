from maskhub.core.api.v2 import ModelAPIv2, crud
from maskhub.entities.subassembly_definition_standard_test.api import parsers, schemas, subassembly_definition_standard_test_api
from maskhub import models


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(subassembly_definition_standard_test_api, "/subassemblydefinitionstandardtests")
        crud.autocrud(
            api,
            models.SubassemblyDefinitionStandardTest,
            "Subassembly Definition Standard Test",
            parsers.sad_standard_test,
            schemas.SubassemblyDefinitionStandardTest,
        )
