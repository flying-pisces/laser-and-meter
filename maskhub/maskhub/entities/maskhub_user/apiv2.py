from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.maskhub_user.api import user_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(user_api, "/users")
