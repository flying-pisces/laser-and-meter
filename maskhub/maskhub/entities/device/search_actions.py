from flask import render_template
from markupsafe import Markup


class Action(object):
    """An action"""

    def __init__(self, data):
        self.data = data

    def render(self, search_string, kwargs):
        kwargs = {k: v for k, v in kwargs.items() if k != "action"}
        return Markup(
            render_template(
                self.button_template,
                search_string=search_string,
                kwargs=kwargs,
                **self.data,
            )
        )


class DeviceGroupAddDevices(Action):
    """Used to add some devices to a device group"""

    title = "Search for devices to add"
    button_template = "device_group/add_devices_to_device_group_button.html"
    endpoint = "frontend.device_group.add_devices_to_device_group"
