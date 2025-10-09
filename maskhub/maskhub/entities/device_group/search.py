from maskhub import models
from maskhub.core.search import Search
from sqlalchemy.orm import selectinload


class Search(Search):
    model = models.DeviceGroup
    preview_template = "device_group/preview.html"
    placeholder = "e.g. ring mask:hulk !measurement.id=null"

    def apply_loading_strategies(self, query):
        """Heartbeat preview uses meta"""
        return query.options(selectinload(models.DeviceGroup.devices))

    def load_extra_data(self, items):
        """Helper for template rendering"""
        for item in items:
            item.has_descriptions = any(d.cell.description for d in item.devices)
        return dict()
