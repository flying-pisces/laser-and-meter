import pandas as pd
from flask import request, flash, redirect, url_for, abort
from maskhub import models
from maskhub.core.frontend import crud, tabs, cards, ModelBlueprints
from maskhub.entities.spec_limit.frontend import create_spec_limit


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule(
            "/specs/bulk_new",
            view_func=spec_bulk_new,
            endpoint="spec_bulk_new",
            methods=["POST"],
        )
        bp.add_crud_class(SpecCrud)


class SpecCrud(crud.Crud):
    """CRUD model for a specs"""

    model = models.Spec

    def get_tabs(self):
        """Get all the tabs"""
        yield SpecOverviewTab()
        yield tabs.InfiniteScrollTab(models.SpecLimit, row_template="spec_limit/preview.html")
        yield tabs.DeleteTab()


class SpecOverviewTab(tabs.OverviewTab):

    def get_cards(self):
        yield LatestSpecLimitCard(models.SpecLimit)


class LatestSpecLimitCard(cards.InfiniteScrollCard):

    title = "Latest Spec Limits"
    row_template = "spec_limit/preview.html"

    def query(self, obj):
        return super().query(obj).filter(self.target_model.is_latest)


def spec_bulk_new():
    try:
        spec_df = pd.read_csv(request.files["spec_bulk_new"])
    except UnicodeDecodeError:
        request.files["spec_bulk_new"].stream.seek(0)
        spec_df = pd.read_csv(request.files["spec_bulk_new"], encoding="ISO-8859-1")
    try:
        for i, row in spec_df.iterrows():
            spec = _get_or_create_spec(row["Spec Name"], row["Spec Description"])
            row["spec_id"] = spec.id
            create_spec_limit(row)
        message = "Succesfully uploaded nwe specs"
        category = "success"
    except Exception as e:
        message = "Failed to parse csv: " + str(e)
        category = "danger"
        if not request.referrer:
            abort(400, str(e))
    if request.referrer and "api" not in request.referrer:
        flash(message, category)
        return redirect(url_for('frontend.spec_search'))


def _get_or_create_spec(spec_name, spec_description):
    spec = models.Spec.query.filter(models.Spec.name == spec_name).one_or_none()
    if spec is not None:
        spec.description = spec_description
    else:
        spec = models.Spec(
            name=spec_name,
            description=spec_description,
        )
    models.db.session.add(spec)
    models.db.session.commit()
    return spec
