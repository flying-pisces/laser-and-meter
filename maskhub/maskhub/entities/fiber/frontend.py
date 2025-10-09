from maskhub import models
from maskhub.core.frontend import crud, tabs, ModelBlueprints


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_crud_class(FiberCrud)


class FiberCrud(crud.Crud):

    model = models.Fiber

    def get_tabs(self):
        """Generates all the tabs"""
        yield tabs.OverviewTab(templates=["fiber/info.html"])
        yield tabs.EditTab()
        yield tabs.DeleteTab()
