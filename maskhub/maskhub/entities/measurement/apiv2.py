from maskhub import models
from maskhub.core.api.v2 import crud, ModelAPIv2
from maskhub.core.auth.access import roles
from maskhub.entities.measurement.api.v2 import (
    measurement_api,
    parsers,
    schemas
)


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(measurement_api, "/measurements")
        crud.autocrud(
            api,
            models.Measurement,
            "Measurements",
            parsers.measurement,
            schemas.Measurement,
            crud.Components.SINGLE,
            roles=[roles.MEASUREMENT_ADMIN, roles.ADMIN],
        )
