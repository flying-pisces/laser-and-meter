from flask import redirect, render_template, request
from maskhub import models
from maskhub import heuristics
from maskhub import forms, measurement_plots
from maskhub.core.frontend import cards, crud, tabs
from maskhub.forms.json_field import JSONField
from maskhub.frontend import formats
from wtforms import fields
from wtforms.validators import DataRequired


class HeuristicForm(forms.ModelForm):
    class Meta:
        model = models.Heuristic

    function = fields.SelectField("Function", choices=[(x.__name__, x.__name__) for x in heuristics.FUNCTIONS])
    parameters = JSONField("Parameters")
    criteria = JSONField("Matching criteria", validators=[DataRequired()])


def init(bp):
    """Create user-related stuff"""
    bp.add_crud_class(HeuristicCrud)
    bp.add_crud_class(HeuristicResultCrud)
    bp.add_url_rule("/heuristics/badge", endpoint="heuristics_badge", view_func=badge)
    bp.add_url_rule(
        "/heuristics/<int:heuristic_id>/copy",
        endpoint="copy_heuristic",
        view_func=copy_heuristic,
        methods=["GET", "POST"],
    )


class HeuristicOverviewTab(tabs.OverviewTab):
    """Overview tab for heuristics"""

    def get_cards(self):
        yield cards.Card("heuristic/actions.html")
        yield cards.Card("heuristic/code.html")
        yield cards.JSONCard("parameters", "Parameters")
        yield cards.JSONCard("criteria", "Matching criteria")
        yield HeuristicResultInfiniteScrollCard(models.HeuristicResult)


class HeuristicResultInfiniteScrollCard(cards.InfiniteScrollCard):
    """Results"""

    def query(self, obj):
        """Override this to set the query that will be infinite scrolled"""
        query = models.HeuristicResult.query
        query = query.enable_eagerloads(False)
        query = query.join(self.model)
        query = query.filter(self.model.id == obj.id)
        query = query.distinct()
        query = query.order_by(self.target_model.id.desc())
        return query


class HeuristicCrud(crud.Crud):
    """CRUD for heuristics"""

    model = models.Heuristic
    downloadable = False
    form = HeuristicForm
    extra_buttons = "heuristic/buttons.html"

    def new(self):
        new_form = HeuristicForm()

        if request.method == "POST" and new_form.validate_on_submit():
            return _create_and_redirect_to_heuristic(new_form.data)

        return render_template("crud/new.html", crud=models.Heuristic, form=new_form)

    def get_tabs(self):
        """Get the tabs"""
        yield HeuristicOverviewTab()
        yield tabs.EditTab(form=self.form)
        yield tabs.DeleteTab()


class MeasurementPlotCard(cards.Card):
    name = "graph"
    template = "heuristicresult/graph.html"
    has_endpoint = True

    def is_visible(self, obj, **kwargs):
        return formats.is_supported_type(obj.measurement.type)

    def load(self, obj, **kwargs):
        measurement = models.Measurement.query.get_or_404(obj.measurement.id)

        if measurement.type in measurement_plots.MEASUREMENT_TYPES:
            plotly_data = measurement_plots.get_measurement_plot(
                measurement,
                format="json",
            )
        else:
            plotly_data = None

        return dict(plotly_data=plotly_data)


class HeuristicResultOverviewTab(tabs.OverviewTab):
    """Overview tab for heuristic results"""

    def get_cards(self):
        yield cards.Card("heuristicresult/overview.html")
        yield cards.JSONCard("meta")
        yield cards.Card("heuristicresult/measurement.html")
        yield MeasurementPlotCard()


class HeuristicResultCrud(crud.Crud):
    """CRUD for heuristic results"""

    model = models.HeuristicResult

    def get_tabs(self):
        """Get the tabs"""
        yield HeuristicResultOverviewTab()
        yield tabs.DeleteTab()


def badge():
    """Renders the badge for HTMX"""
    measurement_id = request.args.get("measurement_id")
    measurement = models.Measurement.query.get_or_404(int(measurement_id))
    heuristic_summary = heuristics.get_computed_matching_heuristics(measurement, heuristics.get_heuristic_table())
    return render_template("heuristic/badge.html", obj=measurement, heuristic_summary=heuristic_summary)


def copy_heuristic(heuristic_id: int):
    heuristic = models.Heuristic.query.get_or_404(heuristic_id)
    form = HeuristicForm(obj=heuristic)

    if form.validate_on_submit():
        return _create_and_redirect_to_heuristic(form.data)

    return render_template("crud/new.html", form=form, crud=heuristic)


def _create_and_redirect_to_heuristic(form_data: dict):
    heuristic = models.Heuristic(
        name=form_data["name"],
        description=form_data["description"],
        message=form_data["message"],
        function=form_data["function"],
        criteria=form_data["criteria"],
        parameters=form_data["parameters"],
    )
    models.db.session.add(heuristic)
    models.db.session.commit()

    return redirect(f"/heuristics/{heuristic.id}")
