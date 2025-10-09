from maskhub import models
from maskhub.core.frontend import crud, tabs, cards, ModelBlueprints


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_crud_class(SpecLimitResultCrud)


class SpecLimitResultCrud(crud.Crud):
    """CRUD model for a spec limit results"""

    model = models.SpecLimitResult

    def get_tabs(self):
        """Get all the tabs"""
        yield SpecLimitResultOverviewTab()
        yield tabs.DeleteTab()


class SpecLimitResultOverviewTab(tabs.OverviewTab):

    def get_cards(self):
        yield cards.Card(template="speclimitresult/overview.html")
        yield cards.InfiniteScrollCard(
            target_model=models.Analysis,
            row_template="analysis/preview.html",
        )
