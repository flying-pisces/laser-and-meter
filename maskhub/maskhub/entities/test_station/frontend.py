import io
import pandas as pd
from datetime import datetime
from flask import (
    render_template,
    send_file,
    flash,
    redirect,
    url_for,
    request,
)
from maskhub import models
from maskhub.analysis_functions import get_maaf_measurement_table
from maskhub.core.auth.startup import get_current_user
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.measurement.frontend import load_analysis_data
from maskhub.entities.run.extra_search_data import get_measurement_info
from maskhub.entities.test_station.utilization import get_utilization_table
from maskhub.entities.test_station.extra_search_data import get_latest_measurements
from maskhub.entities.test_station.forms import MESTransactionsForm
from maskhub.mes.api_calls import get_station_status_and_last_updated_contact, submit_mes_resource_status
from maskhub.mes.queries import get_resources_from_mes


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule(
            "/teststations/<test_station_id>/health",
            endpoint="test_station_health",
            view_func=health,
        )
        bp.add_url_rule(
            "/teststations/utilization",
            endpoint="test_station_utilization_global",
            view_func=utilization_global,
        )
        bp.add_url_rule(
            "/teststations/<test_station_id>/utilization/excel",
            endpoint="test_station_utilization_excel",
            view_func=utilization_excel,
        )
        bp.add_url_rule(
            "/teststations/<test_station_id>/mes_status",
            endpoint="test_station_mes_status",
            view_func=mes_status,
        )
        bp.add_url_rule(
            "/teststations/dashboard_body",
            endpoint="test_station_dashboard_body",
            view_func=test_station_dashboard_body,
        )
        bp.add_url_rule(
            "/teststations/dashboard",
            endpoint="test_station_dashboard",
            view_func=test_station_dashboard,
        )
        bp.add_url_rule(
            "/teststations/<int:test_station_id>/submit_mes_station_status",
            endpoint="test_station_submit_mes_station_status",
            view_func=submit_mes_station_status,
            methods=["POST"],
        )

        bp.add_crud_class(TestStationCrud)


class MESTransactionsCard(cards.Card):
    template = "test_station/mes_transactions.html"

    def is_visible(self, test_station: models.TestStation, **kwargs):
        return test_station.name in get_resources_from_mes()

    def load(self, test_station: models.TestStation):
        return dict(mes_status=mes_status(test_station.id), form=MESTransactionsForm())


class TestStationRecentMeasurementsCard(cards.LiveCard):
    name = "recent_measurement"
    template = "test_station/recent_measurements.html"

    def load(self, obj, **kwargs):
        measurements = obj.measurements[:20]
        maafs = get_maaf_measurement_table(measurements)
        return dict(measurements=measurements, maaf_table=maafs)


class TestStationStopCard(cards.Card):
    name = "stop"
    template = "test_station/stop.html"
    has_endpoint = True
    allow_post = True

    def is_visible(self, obj, *args, **kwargs):
        if not obj.last_updated:
            return False
        delta = datetime.now() - obj.last_updated
        return obj.status != "FINISHED" and delta.days > 1

    def post(self, obj, *args, **kwargs):
        obj.status = "FINISHED"
        obj.last_updated = datetime.now()
        models.db.session.add(obj)
        models.db.session.commit()
        flash(f"Manually stopped {obj.name}")
        return redirect(url_for("frontend.teststation", teststation_id=obj.id))


class TestStationOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.LiveCard("test_station/actions.html", name="overview")
        yield TestStationStopCard()
        yield MESTransactionsCard()
        yield TestStationRecentMeasurementsCard()


class TestStationUtilizationTab(tabs.Tab):
    name = "utilization"
    title = "Utilization"
    icon = "fas fa-procedures"

    def get_cards(self):
        """Get all the cards"""
        yield cards.Card(template="test_station/utilization_detail.html", load=self.load_table)

    def load_table(self, obj, **kwargs):
        """Load the table"""
        table = get_utilization_table(obj)

        # Figure out the maxima for graphing purposes
        maxima = dict(
            measurements=max(r["measurements"] for r in table),
            heartbeats=max(r["heartbeats"] for r in table),
            errors=max(r["errors"] for r in table),
        )
        return dict(table=table, maxima=maxima)


class TestStationCrud(crud.Crud):
    """CRUD model for a teststation"""

    model = models.TestStation
    downloadable = False

    def get_tabs(self):
        """Get all the tabs"""
        yield TestStationOverviewTab()
        yield TestStationUtilizationTab()
        yield tabs.InfiniteScrollTab(models.Measurement, load_analysis_data)
        yield tabs.InfiniteScrollTab(models.Heartbeat)
        yield tabs.InfiniteScrollTab(models.Run, extra_data=get_measurement_info)
        yield tabs.EditTab()
        yield tabs.DeleteTab()


def utilization_global():
    """Gets global utilization. Might be a bit slow"""
    return render_template(
        "test_station/utilization_global.html",
        teststations=models.TestStation.query.all(),
    )


def health(test_station_id):
    """Render a little health bar"""
    obj = models.TestStation.query.get_or_404(test_station_id)
    heartbeats = reversed(obj.heartbeats[:10])
    return render_template("test_station/health.html", heartbeats=heartbeats)


def utilization(test_station_id):
    """A view for looking at uptime"""
    obj = models.TestStation.query.get_or_404(test_station_id)
    table = get_utilization_table(obj)

    # Figure out the maxima for graphing purposes
    maxima = dict(
        measurements=max(r["measurements"] for r in table),
        heartbeats=max(r["heartbeats"] for r in table),
        errors=max(r["errors"] for r in table),
    )

    return render_template("test_station/utilization.html", obj=obj, table=table, maxima=maxima)


def utilization_excel(test_station_id):
    obj = models.TestStation.query.get_or_404(test_station_id)
    table = get_utilization_table(obj)
    output = io.BytesIO()

    df = pd.DataFrame(table)
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False)

    output.seek(0)
    return send_file(output, download_name=f"{obj.name}.xlsx", as_attachment=True)


def mes_status(test_station_id: int):
    teststation = models.TestStation.query.get_or_404(test_station_id)
    response = get_station_status_and_last_updated_contact(teststation.name)
    return response


def submit_mes_station_status(test_station_id: int):
    test_station = models.TestStation.query.get_or_404(test_station_id)
    form = request.form
    status_reason_name_to_status_code_mapping = {
        "ENG": "Engineering",
        "SBY": "Standby",
        "PRD": "Productive",
        "USH": "UnschDown",
        "SCH": "SchDown",
        "NSH": "NonScheduled",
    }
    status_reason = request.form.get("status_reason")
    params = {
        "ResourceName": test_station.name,
        "ResourceStatusCode": status_reason_name_to_status_code_mapping[status_reason.split("-")[0]],
        "ResourceStatusErrorCode": "NA",
        "ResourceStatusReason": status_reason,
        "SessionId": get_current_user().username.split("@")[0],
        "Username": get_current_user().username.split("@")[0],
        "Comments": form.get("comments"),
    }
    response = submit_mes_resource_status(params)
    if response.status_code == 200:
        flash("Successfully submitted transaction to MES!")
        return redirect(url_for("frontend.teststation", teststation_id=test_station.id))
    else:
        flash(f"There was an error submitting the MES transaction: {response.text}", category="danger")
        return redirect(url_for("frontend.teststation", teststation_id=test_station.id))


def _get_teststations(limit=20):
    q = models.db.session.query(models.TestStation)
    q = q.order_by(models.TestStation.last_updated.desc())
    q = q.limit(limit)
    return q.all()


def test_station_dashboard_body():
    limit = int(request.args.get("limit", 20))
    teststations = _get_teststations(limit)
    latest_measurements = get_latest_measurements(t.id for t in teststations)
    return render_template(
        "test_station/dashboard_body.html",
        teststations=teststations,
        latest_measurements=latest_measurements,
    )


def test_station_dashboard():
    teststations = _get_teststations(100)
    latest_measurements = get_latest_measurements(t.id for t in teststations)
    return render_template(
        "test_station/dashboard_standalone.html",
        teststations=teststations,
        latest_measurements=latest_measurements,
    )
