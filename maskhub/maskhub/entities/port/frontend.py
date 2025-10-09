from maskhub import models
from maskhub.core.frontend import crud, tabs, ModelBlueprints


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_crud_class(PortCrud)


class PortCrud(crud.Crud):

    model = models.Port

    def get_tabs(self):
        """Generates all the tabs"""
        yield tabs.OverviewTab(templates=["port/info.html"])
        yield tabs.EditTab()
        yield tabs.DeleteTab()
