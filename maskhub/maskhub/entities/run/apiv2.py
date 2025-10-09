from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.run.api import run_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(run_api, "/runs")
