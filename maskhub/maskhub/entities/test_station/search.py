from maskhub import heuristics, models
from maskhub.core.search import Search
from maskhub.entities.test_station.extra_search_data import (
    get_latest_heartbeats,
    get_latest_measurements,
    get_latest_spc_run
)


class Search(Search):
    """Search for teststations"""

    model = models.TestStation
    preview_template = "test_station/preview.html"
    live_update = True
    order_by = models.TestStation, "name", True
    placeholder = "e.g. CM300 status:running sort:last_updated+"
    extra_buttons = "test_station/search_buttons.html"
    default = "sort:last_updated-"

    def load_extra_data(self, teststations):
        """Loads a little extra information for rendering measurements"""
        return load_test_station_preview_data(teststations)


def load_test_station_preview_data(teststations):
    """Loads a little extra information for rendering measurements"""
    ids = [t.id for t in teststations]
    return dict(
        heuristic_table=heuristics.get_heuristic_table(),
        latest_measurements=get_latest_measurements(ids),
        latest_heartbeats=get_latest_heartbeats(ids),
        spc_latest_run=get_latest_spc_run(ids),
    )
