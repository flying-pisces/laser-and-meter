from maskhub import models
from maskhub.core.frontend import crud, tabs, ModelBlueprints
from maskhub.entities.circuit.forms import CircuitForm


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_crud_class(CircuitCrud)


class CircuitCrud(crud.Crud):
    model = models.Circuit
    form = CircuitForm
    downloadable = False

    def get_tabs(self):
        """Generates all the tabs"""
        yield tabs.OverviewTab(templates=["circuit/overview.html"])
        yield tabs.BasicTab("metadata", "Metadata", icon="fas fa-tags")
        yield tabs.EditTab(form=self.form)
        yield tabs.DeleteTab()
