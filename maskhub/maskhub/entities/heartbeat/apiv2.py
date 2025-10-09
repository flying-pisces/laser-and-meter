from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.heartbeat.api import heartbeat_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(heartbeat_api, "/heartbeats")
