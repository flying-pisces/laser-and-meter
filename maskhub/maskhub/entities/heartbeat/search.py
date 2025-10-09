from maskhub import models
from maskhub.core.search import Search
from sqlalchemy.orm import undefer


class Search(Search):
    """Search for heartbeats"""

    model = models.Heartbeat
    preview_template = "heartbeat/preview.html"
    live_update = True
    include_new_link = False
    default_filters = {str: models.TestStation.name}
    placeholder = "e.g. cm300 teststation.id=123 run.id=123"

    def apply_loading_strategies(self, query):
        """Heartbeat preview uses meta"""
        return query.options(undefer(models.Heartbeat.meta))
