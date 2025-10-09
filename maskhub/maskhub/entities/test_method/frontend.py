from maskhub import models
from maskhub.forms import get_form
from maskhub.core.frontend import ModelBlueprints, crud, tabs, cards


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_crud_class(TestMethodCrud)


class TestMethodCrud(crud.Crud):
    model = models.TestMethod
    form = get_form(models.TestMethod, additional_excludes={"is_active", "description", "name"})

    def get_tabs(self):
        yield TestMethodOverviewTab()
        yield tabs.EditTab(form=self.form)


class TestMethodOverviewTab(tabs.OverviewTab):

    def get_cards(self):
        yield cards.Card("test_method/overview.html")
        yield cards.InfiniteScrollCard(models.TestSetting, row_template="test_setting/preview.html")
