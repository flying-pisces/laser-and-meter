from maskhub import models
from maskhub.core.search import Search
from maskhub.entities.device import search_actions


class Search(Search):
    """Search for devices"""

    model = models.Device
    preview_template = "device/preview.html"
    include_new_link = False
    default_filters = {str: models.Cell.name}
    placeholder = "e.g. ring reso meta.radius>20 mask:abc cell.name:def"
    actions = {"device_group_add_devices": search_actions.DeviceGroupAddDevices}
