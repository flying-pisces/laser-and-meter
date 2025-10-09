import sqlalchemy
from flask import request, flash, redirect, render_template
from werkzeug.datastructures import MultiDict
from maskhub import models
from maskhub.core.frontend import crud, tabs, cards, ModelBlueprints
from maskhub.entities.test_station.search import load_test_station_preview_data
from maskhub.entities.test_station_group.forms import TestStationGroupForm
from maskhub.core.associations import associate_dependents_to_reference_model, get_object_ids_to_link


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule(
            "/teststationgroups/expandable/<field_name>",
            endpoint="test_station_group_expand_fieldlist",
            view_func=_show_expandable_list,
            methods=["GET"],
        )
        bp.add_crud_class(TestStationGroupCrud)


class TestStationGroupCrud(crud.Crud):
    """CRUD model for a test station groups"""

    model = models.TestStationGroup
    form = TestStationGroupForm

    def get_tabs(self):
        """Get all the tabs"""
        yield TestStationGroupOverviewTab()
        yield tabs.EditTab(form=self.form)
        yield tabs.DeleteTab()

    def new(self):
        form = self.form(**dict(request.form.items()))
        if request.method == "POST" and form.validate():
            obj = models.TestStationGroup(**{k: v for k, v in form.data.items() if k not in ["submit", "test_station_id", "csrf_token"]})
            models.db.session.add(obj)
            try:
                models.db.session.commit()
                flash(f"Created {self.model_name} #{obj.id}")
                associate_test_stations_to_group(obj)
                return redirect(self.url("overview", obj.id))
            except (LookupError, sqlalchemy.exc.IntegrityError) as e:
                models.db.session.rollback()
                flash(f"Error creating {self.model_name}")
                flash(str(e))
                return render_template(self.new_template, form=form, crud=self)
        return self.render_form_template_with_hidden_fields(form=form)

    def edit(self, obj, form, *args, **kwargs):
        try:
            for key, val in form.data.items():
                if hasattr(obj, key) and val and val != getattr(obj, key):
                    setattr(obj, key, val)
            models.db.session.add(obj)
            models.db.session.commit()
            flash(f"Updated {obj.model_name}: {obj.name}")
            associate_test_stations_to_group(obj)
            return redirect(self.url("overview", obj.id))
        except (LookupError, sqlalchemy.exc.IntegrityError) as e:
            models.db.session.rollback()
            flash(f"Error creating {self.model_name}")
            flash(str(e))
            return redirect(request.referrer)


class TestStationGroupOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.InfiniteScrollCard(
            models.TestStation,
            extra_data=self.load_extra_data,
            row_template="test_station/preview.html"
        )

    def load_extra_data(self, obj, rows):
        return load_test_station_preview_data(rows)


def _show_expandable_list(field_name):
    target_index = request.args.get("target_index")
    expandable_list = _get_dynamic_field(field_name, target_index)

    return expandable_list.resize_and_render(request.args.get("action", None))


def _get_dynamic_field(field_name, index):
    form = _build_test_request_group_form(request.args, index=index)
    return getattr(form, field_name)


def _build_test_request_group_form(form_data, index):
    if isinstance(form_data, MultiDict):
        return TestStationGroupForm(formdata=form_data, index=index)
    return TestStationGroupForm(formdata=None, index=index, **form_data)


def associate_test_stations_to_group(obj):
    association_rows = [{"dependent_model": models.TestStation, "dependent_ids": get_object_ids_to_link(models.TestStation)}]
    associate_dependents_to_reference_model(obj, association_rows)
