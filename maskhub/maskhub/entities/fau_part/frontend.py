from sqlalchemy import func
from maskhub import models, forms
from maskhub.core.auth.startup import get_current_user
from maskhub.core.frontend import crud, tabs, ModelBlueprints


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_crud_class(FauPartCrud)


class FauPartCrud(crud.Crud):
    form = forms.get_form(models.FauPart, additional_excludes={"maskhub_user_id", "updated_maskhub_user_id"})
    model = models.FauPart

    def get_tabs(self):
        """Generates all the tabs"""
        yield tabs.OverviewTab(templates=["fau_part/info.html"])
        yield tabs.EditTab(form=self.form)
        yield tabs.DeleteTab()

    def after_edit(self, obj, form=None):
        obj.updated_date = func.now()
        obj.updated_maskhub_user_id = get_current_user().id
        models.db.session.add(obj)
        models.db.session.commit()
