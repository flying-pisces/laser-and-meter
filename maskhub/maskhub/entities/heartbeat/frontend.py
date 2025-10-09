from maskhub import models
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_crud_class(HeartbeatCrud)


class HeartbeatOverviewTab(tabs.OverviewTab):
    """Overview tab for heartbeats"""

    def get_cards(self):
        yield cards.Card("heartbeat/actions.html")


class HeartbeatCrud(crud.Crud):
    """CRUD for heartbeats"""

    model = models.Heartbeat

    def get_tabs(self):
        """Get the tabs"""
        yield HeartbeatOverviewTab()
        yield tabs.EditTab()
        yield tabs.DeleteTab()
