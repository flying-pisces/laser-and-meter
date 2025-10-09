from maskhub import models
from maskhub.core.frontend import crud, tabs, ModelBlueprints


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_crud_class(LabelCrud)


class LabelCrud(crud.Crud):
    """CRUD frontend for a label"""

    model = models.Label

    def name(self, obj):
        """Labels don't have a `name`"""
        return f"{obj.text}"

    def get_tabs(self):
        """Tabs for label view"""
        yield tabs.OverviewTab(templates=["label/actions.html"])
