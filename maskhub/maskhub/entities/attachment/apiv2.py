from maskhub.core.api.v2 import ModelAPIv2
from maskhub.entities.attachment.api import attachments_api


class APIEndpoints(ModelAPIv2):
    def init(api):
        api.add_namespace(attachments_api, "/attachments")
