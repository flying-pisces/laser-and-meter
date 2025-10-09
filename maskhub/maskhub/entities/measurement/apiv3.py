from maskhub.core.api.v3 import ModelAPIv3
from maskhub.entities.measurement.api.v3 import measurement_api


class APIEndpoints(ModelAPIv3):
    def init(api):
        api.add_namespace(measurement_api, "/measurements")
