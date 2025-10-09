from maskhub import models
from maskhub.core.search import Search
from maskhub.entities.run.extra_search_data import get_extra_data_for_preview


class Search(Search):
    """Search for runs"""

    model = models.Run
    preview_template = "run/preview.html"
    order_by = models.Run, "timestamp", True
    placeholder = "e.g. sweep project:hulk is_bad=true \
timestamp>2021-01-01 timestamp<2022-01-01"
    extra_buttons = "run/search_buttons.html"
    default = "!debug"
    suggested_searches = {
        "Debug runs": "debug",
        "Runs with measurements": "measurement.id!=null",
    }

    def load_extra_data(self, items):
        """Efficiently figure out which runs have measurements"""
        return get_extra_data_for_preview([run.id for run in items])
