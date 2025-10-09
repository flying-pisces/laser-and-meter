from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.entities.spec.api import specs_bulk_api, parsers, schemas


class APIEndpoints(ModelAPIv2):
    def init(api):
        crud.autocrud(
            api,
            models.Spec,
            "Specs",
            parsers.spec,
            schemas.Spec,
            namespace=specs_bulk_api,
            overwrite_namespace_name="analysis_spec"
        )
