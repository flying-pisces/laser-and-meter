from maskhub import models
from maskhub.core.search import Search


class Search(Search):
    """Search for teststations"""

    model = models.TestStationGroup
    preview_template = "test_station_group/preview.html"
    order_by = models.TestStationGroup, "name", True
