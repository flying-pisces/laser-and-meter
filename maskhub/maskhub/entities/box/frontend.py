from flask import request, flash, render_template, redirect
import sqlalchemy
from sqlalchemy.sql import func

from maskhub import models
from maskhub.entities.box.forms import BoxForm
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.core.auth.startup import get_current_user


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_crud_class(BoxCrud)


class BoxCrud(crud.Crud):
    model = models.Box
    form = BoxForm

    def get_tabs(self):
        yield BoxOverviewTab()
        yield tabs.EditTab(form=self.form)
        yield tabs.DeleteTab()

    def new(self):
        if request.method == "POST":
            return self._post_new()
        return self._get_new()

    def _post_new(self):
        """Create a new Box object and add the requested subassemblies"""
        form = self.form(formdata=request.form)
        obj = self.create_populated_object(form)
        obj.maskhub_user_id = get_current_user().id
        obj.updated_maskhub_user_id = get_current_user().id
        obj.subassemblies = [
            models.Subassembly.query.get(int(subassembly_id))
            for subassembly_id
            in request.form.getlist("subassemblys")
        ]
        models.db.session.add(obj)
        try:
            models.db.session.commit()
            flash(f"Created {self.model_name} #{obj.id}")
        except sqlalchemy.exc.IntegrityError as e:
            models.db.session.rollback()
            flash(f"Error creating {self.model_name}")
            flash(str(e))
            return render_template(self.new_template, form=form, crud=self)
        return redirect(self.url("overview", obj.id))

    def _get_new(self):
        form = self.form(formdata=request.form)
        return self.render_form_template_with_hidden_fields(form=form)

    def after_edit(self, obj, form=None):
        form = request.form
        obj.updated_maskhub_user_id = get_current_user().id
        obj.updated_date = func.now()
        if form.getlist("subassemblys"):
            form_subassemblies = [models.Subassembly.query.get(int(s_id)) for s_id in form.getlist("subassemblys")]
        else:
            form_subassemblies = []
        if form_subassemblies != obj.subassemblies:
            added_subassemblies = [b for b in form_subassemblies if b not in obj.subassemblies]
            removed_subassemblies = [b for b in obj.subassemblies if b not in form_subassemblies]
            obj.subassemblies = form_subassemblies
            flash(f"Added ({len(added_subassemblies)}) subassemblies to box and removed ({len(removed_subassemblies)}) subassemblies from box") # noqa
        models.db.session.add(obj)
        models.db.session.commit()


class BoxOverviewTab(tabs.OverviewTab):

    def get_cards(self):
        yield cards.Card("box/overview.html")
        yield cards.InfiniteScrollCard(models.Subassembly)
