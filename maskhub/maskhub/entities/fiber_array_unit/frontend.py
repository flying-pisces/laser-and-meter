import sqlalchemy
from flask import flash, redirect, render_template, request
from maskhub import forms, models
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.fiber_array_unit.mes import update_fau_in_mes


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_crud_class(FiberArrayUnitCrud)


class FiberArrayUnitCrud(crud.Crud):
    model = models.FiberArrayUnit

    def new(self):
        form = self.form or forms.get_form(self.model)
        form = form()
        if request.method == "POST" and form.validate():
            obj = self.create_populated_object(form)
            obj.part_number = None if not obj.part_number else obj.part_number
            models.db.session.add(obj)
            try:
                models.db.session.commit()
                update_fau_in_mes(obj)
                return redirect(self.url("overview", obj.id))
            except (LookupError, sqlalchemy.exc.IntegrityError) as e:
                models.db.session.rollback()
                flash(f"Error creating {self.model_name}")
                flash(str(e))
                return render_template(self.new_template, form=form, crud=self)
        return self.render_form_template_with_hidden_fields(form=form)

    def edit(self, obj, form, *args, **kwargs):
        try:
            form.populate_obj(obj)
            obj.part_number = None if not obj.part_number else obj.part_number
            models.db.session.add(obj)
            models.db.session.commit()
            update_fau_in_mes(obj)
            flash(f"Updated {obj.model_name}: {obj.name}")
            return redirect(self.url("overview", obj.id))
        except (LookupError, sqlalchemy.exc.IntegrityError) as e:
            models.db.session.rollback()
            flash(f"Error creating {self.model_name}")
            flash(str(e))
            return redirect(request.referrer)

    def get_tabs(self):
        """Generates all the tabs"""
        yield FiberArrayUnitOverviewTab()
        yield tabs.InfiniteScrollTab(models.FauPart, row_template="fau_part/preview.html")
        yield tabs.EditTab()
        yield tabs.DeleteTab()


class FiberArrayUnitOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.Card("fiber_array_unit/info.html")
        yield cards.InfiniteScrollCard(models.Fiber)
