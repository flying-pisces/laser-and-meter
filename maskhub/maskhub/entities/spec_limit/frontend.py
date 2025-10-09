import json
from json.decoder import JSONDecodeError
import sqlalchemy
from sqlalchemy.orm import load_only
import pandas as pd
from flask import request, flash, redirect, url_for, render_template, abort
from flask_restx import reqparse

from maskhub import models
from maskhub.core.frontend import crud, tabs, cards, ModelBlueprints
from maskhub.core.auth.startup import get_current_user
from maskhub.core.configs import VERSION
from maskhub.entities.spec_limit.forms import SpecLimitNewForm, NewRevisionForm, ListStrategyForm
from maskhub.entities.spec_limit.hash import hash_spec_limit


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_crud_class(SpecLimitCrud)
        bp.add_url_rule(
            "/speclimits/nested/<field_name>",
            view_func=spec_limit_show_nested_select,
            methods=["GET", "POST"],
        )


class SpecLimitCrud(crud.Crud):
    """CRUD model for a spec limits"""

    model = models.SpecLimit
    form = SpecLimitNewForm

    def get_tabs(self):
        """Get all the tabs"""
        yield SpecLimitOverviewTab()
        yield RevisionsTab()
        yield SpecLimitResultScrollTab()
        yield tabs.DeleteTab()

    def new(self):
        """Create a new object"""
        form = self.form()
        if request.method == "POST":
            try:
                spec_limit = create_spec_limit(form.data)
                flash(f"Created {self.model_name} #{spec_limit.id}")
                return redirect(self.url("overview", spec_limit.id))
            except sqlalchemy.exc.IntegrityError as e:
                models.db.session.rollback()
                flash(f"Error creating {self.model_name}")
                flash(str(e))
                return render_template(self.new_template, form=form, crud=self)
        return self.render_form_template_with_hidden_fields(form=form)


class SpecLimitOverviewTab(tabs.OverviewTab):

    def get_cards(self):
        yield cards.Card(template="spec_limit/overview.html", load=self.extra_data)
        yield ListStrategyFormCard()
        yield BinLimitFormCard()

    def extra_data(self, obj):
        query = models.SpecLimit.query.filter(models.SpecLimit.is_latest)
        query = query.filter(models.SpecLimit.spec_id == obj.spec_id)
        query = query.filter(models.SpecLimit.analysis_function == obj.analysis_function)
        query = query.filter(models.SpecLimit.analysis_key == obj.analysis_key)
        query = query.filter(models.SpecLimit.thread_number == obj.thread_number)
        latest_revision = query.one_or_none()
        return {"latest_revision": latest_revision}


class SpecLimitResultScrollTab(tabs.InfiniteScrollTab):
    target_model = models.SpecLimitResult

    def get_cards(self):
        yield SpecLimitResultScrollCard(target_model=self.target_model)

    def count(self, obj):
        return spec_limit_result_all_revisions_query(obj).count()


class SpecLimitResultScrollCard(cards.InfiniteScrollCard):

    row_template = "speclimitresult/preview.html"

    def query(self, obj):
        return spec_limit_result_all_revisions_query(obj)


class ListStrategyFormCard(cards.FormCard):

    name = "list_strategy_edit_card"
    template = "spec_limit/form.html"
    form = ListStrategyForm

    def action(self, obj, form, **kwargs):
        obj.bin_list_strategy = form.bin_list_strategy.data
        models.db.session.add(obj)
        models.db.session.commit()
        flash("Updated list strategy", category="success")
        return redirect(url_for('frontend.speclimit', speclimit_id=obj.id))


class BinLimitFormCard(cards.FormCard):

    name = "spec_revision_edit_card"
    card_title = "Edit to create new Revision"
    form = NewRevisionForm

    def action(self, obj, form, **kwargs):
        return update_bin_limits(obj.id)


class RevisionsTab(tabs.InfiniteScrollTab):

    target_model = models.SpecLimit
    title = "Revisions"
    row_template = "spec_limit/preview.html"

    def get_cards(self):
        """Just one card, an infinitescrollcard"""
        yield RevisionsCard(
            self.target_model,
            self.load_extra_data,
            self.apply_loading_strategies,
            self.row_template,
        )

    def count(self, obj):
        return spec_limit_revision_query(obj).count()


class RevisionsCard(cards.InfiniteScrollCard):

    def query(self, obj):
        return spec_limit_revision_query(obj)


def spec_limit_revision_query(obj):
    query = models.SpecLimit.query.filter(models.SpecLimit.spec_id == obj.spec_id)
    query = query.filter(models.SpecLimit.thread_number == obj.thread_number)
    query = query.filter(models.SpecLimit.analysis_function == obj.analysis_function)
    query = query.filter(models.SpecLimit.analysis_key == obj.analysis_key)
    query = query.order_by(models.SpecLimit.revision.desc())
    return query


def spec_limit_result_all_revisions_query(obj):
    all_revisions = [sl.id for sl in spec_limit_revision_query(obj).options(load_only(obj.model.id)).all()]
    return models.SpecLimitResult.query.filter(
        models.SpecLimitResult.spec_limit_id.in_(all_revisions)
    ).order_by(models.SpecLimitResult.timestamp.desc())


def spec_limit_show_nested_select(field_name):
    return _get_dynamic_field(field_name).render(request.args or request.form)


def _get_dynamic_field(field_name):
    form = SpecLimitNewForm(**request.args or request.form)
    return getattr(form, field_name)


def create_new_revision(obj, form):
    """Update an object"""
    new_form = SpecLimitNewForm(obj=obj, **form)
    if new_form.validate():
        obj_revision = models.SpecLimit()
        new_form.populate_obj(obj_revision)
        obj_revision.revision = obj.revision + 1
        obj_revision.thread_number = obj.thread_number
        obj_revision.is_latest = True
        obj_revision.hash = hash_spec_limit(obj_revision)
        obj_revision.user_id = get_current_user().id
        obj_revision.maskhub_version = VERSION

        obj.is_latest = None
        models.db.session.add(obj)
        models.db.session.commit()

        models.db.session.add(obj_revision)
        models.db.session.commit()
    else:
        raise ValueError(f"Form validation failed for {obj.model_name} {obj.name}: {new_form.errors}")
    if request.referrer and "api" not in request.referrer:
        flash(f"Created new revision {obj_revision.model_name}: {obj_revision.name}")
        return redirect(url_for('frontend.speclimit', speclimit_id=obj_revision.id))
    else:
        return obj_revision


def update_bin_limits(spec_limit_id):
    spec_limit = models.SpecLimit.query.get(spec_limit_id)
    bin_limits = json.loads(request.form.get("bin_limits"))
    criteria = json.loads(request.form.get("criteria"))
    if bin_limits == spec_limit.bin_limits and criteria == spec_limit.criteria:
        flash("Bin limits and Criteria didn't change, so a new spec limit version will not be created")
    else:
        try:
            return create_new_revision(spec_limit, request.form)
        except Exception as e:
            flash(str(e), category="danger")
    return redirect(url_for('frontend.speclimit', speclimit_id=spec_limit_id))


def refactor_series_to_spec_limit_dict(row: pd.Series):
    row = row.rename(lambda x: x.strip().lower().replace(" ", "_"))
    row["criteria"] = _get_row_criteria(row)
    row["bin_limits"] = json.loads(row["bin_limits"])
    row = row.to_dict()
    return row


def create_spec_limit(row):
    try:
        if isinstance(row, pd.Series):
            row = refactor_series_to_spec_limit_dict(row)
            form = SpecLimitNewForm(**row)
            form.criteria.data = form.criteria.data or {}
        elif isinstance(row, reqparse.ParseResult):
            form = SpecLimitNewForm(**row)
        else:
            form = SpecLimitNewForm(**row)
            form.analysis_function.data = request.form.getlist("analysis_function")[-1]
        form.validate()
        errors = {k: v for k, v in form.errors.items() if k not in ["analysis_function_type", "csrf_token"]}
        if errors:
            flash(f"Form validation failed: {form.errors}", category="danger")
            return redirect(request.referrer)

        spec_limit = models.SpecLimit()
        form.populate_obj(spec_limit)
        spec_limit.is_latest = True
        spec_limit.hash = hash_spec_limit(spec_limit)
        spec_limit.user_id = get_current_user().id
        spec_limit.maskhub_version = VERSION

        models.db.session.add(spec_limit)
        models.db.session.flush()
        spec_limit.thread_number = spec_limit.id

        models.db.session.add(spec_limit)
        models.db.session.commit()
        return spec_limit
    except sqlalchemy.exc.IntegrityError as e:
        models.db.session.rollback()
        if not request.referrer:
            abort(400, str(e))
        flash(str(e))
        return redirect(request.referrer)


def _get_row_criteria(row):
    used_columns = ["spec_name", "spec_id", "spec_description", "analysis_function", "analysis_key", "bin_limits"]
    criteria = row.drop(used_columns).dropna()
    criteria_dict = criteria.to_dict()
    for key, value in criteria_dict.items():
        try:
            if isinstance(value, str):
                criteria_dict[key] = json.loads(value)
        except JSONDecodeError:
            pass
    return criteria_dict
