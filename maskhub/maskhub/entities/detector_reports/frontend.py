import traceback
from flask import flash, render_template, request
from maskhub.core.frontend import ModelBlueprints
from maskhub.entities.detector_reports.forms import TngRTscreeningReportForm
from maskhub.entities.detector_reports.tng_rt_screening_report import generate_report


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_url_rule(
            "/detector_reports/homepage",
            endpoint="detector_reports_homepage",
            view_func=homepage,
        )
        bp.add_url_rule(
            "/detector_reports/tng_rt_screening_report",
            endpoint="detector_reports_tng_rt_screening_report",
            view_func=run_tng_rt_screening_report,
            methods=["GET", "POST"],
        )


def homepage():
    return render_template("detector_reports/homepage.html")


def run_tng_rt_screening_report():
    form = TngRTscreeningReportForm()

    if request.method == "POST" and form.validate_on_submit():
        try:
            form = TngRTscreeningReportForm(**request.form)
            wafer_ids = [int(wid) for wid in form.wafer_ids.data]
            return generate_report(wafer_ids)
        except Exception:
            flash(traceback.format_exc(), category="danger")

    return render_template("detector_reports/tng_rt_screening_report_form.html", form=form)
