import io
import pandas as pd
from flask import flash, redirect, request, send_file
from maskhub import minimap, models, links, joins
from maskhub.core import qrlabel
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.chip.search import get_screening_analysis_mapping
from maskhub.entities.measurement.frontend import load_analysis_data
from typing import Optional


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule(
            "/dies/<int:die_id>/minimap", endpoint="die_minimap", view_func=die_minimap
        )
        bp.add_url_rule(
            "/dies/<int:die_id>/qrlabel", endpoint="die_qrlabel", view_func=die_qrlabel
        )
        bp.add_url_rule(
            "/dies/<int:die_id>/heuristic_report",
            endpoint="die_heuristic_report",
            view_func=get_heuristic_result_report,
            methods=["GET"],
        )
        bp.add_crud_class(DieCrud)


class DieOverviewTab(tabs.OverviewTab):
    """An overview tab for dies"""

    def get_cards(self):
        """Get the cards"""
        yield cards.Card(template="die/actions.html", load=self.load)
        yield cards.InfiniteScrollCard(models.Measurement, load_analysis_data)

    def load(self, obj, **kwargs):
        """Figure out if there is a mask connected via measurements"""
        query = joins.query(models.Mask, self.model)
        query = query.filter(models.Die.id == obj.id)
        masks = query.all()
        return dict(masks=masks)


class DieCrud(crud.Crud):
    """
    CRUD for dies
    """

    model = models.Die
    extra_buttons = "die/buttons.html"

    def get_tabs(self):
        """Define tabs"""
        yield DieOverviewTab()
        yield tabs.BasicTab("metadata", "Metadata", icon="fas fa-tags")
        yield tabs.InfiniteScrollTab(models.Measurement, load_analysis_data)
        yield tabs.InfiniteScrollTab(models.HeuristicResult)
        yield tabs.InfiniteScrollTab(models.Chip, extra_data=get_screening_analysis_mapping)
        yield tabs.InfiniteScrollTab(models.Analysis)
        yield tabs.InfiniteScrollTab(models.SpecLimitResult)
        yield tabs.EditTab()
        yield tabs.DeleteTab()


def die_minimap(die_id):
    """Generates a minimap of a die as SVG"""
    scale = int(request.args.get("scale", 80))
    response = minimap.render_die_minimap(die_id, scale)
    response.headers["Cache-Control"] = "max-age=604800"
    return response


def die_qrlabel(die_id):
    """Render a QR code PDF"""
    die = models.Die.query.get(die_id)
    data = dict(
        Wafer=die.wafer.name, Lot=die.wafer.lot.name, X=str(die.x), Y=str(die.y)
    )
    url = "https://maskhub.psiquantum.com" + links.link_url(die)
    pdf = qrlabel.render_pdf(die.name, die.id, data, url)
    filename = f"die_{die.id}.pdf"
    return send_file(
        pdf, as_attachment=True, download_name=filename, mimetype="document/pdf"
    )


def _get_heuristic_list_status(results: list[Optional[bool]]) -> str:
    if None in results:
        return "Undefined"
    else:
        total = sum(results)
        if total == len(results):
            return "Success"
        return "Failed"


def get_heuristic_result_report(die_id: int) -> pd.DataFrame:
    records = (
        models.Device.query.join(models.Cell)
        .join(models.Measurement)
        .join(models.Run)
        .join(models.HeuristicResult, isouter=True)
        .join(models.Die)
        .join(models.Wafer)
        .join(models.Lot)
        .filter(models.Die.id == die_id)
        .with_entities(
            models.Measurement.id,
            models.Run.id,
            models.Run.name,
            models.Cell.name,
            models.Device.x,
            models.Device.y,
            models.Die.id,
            models.Die.x,
            models.Die.y,
            models.Wafer.id,
            models.Wafer.name,
            models.Lot.id,
            models.Lot.name,
            models.HeuristicResult.success,
        )
        .all()
    )
    if not records:
        flash("Did not find any measurements for the die", category="warning")
        if request.referrer:
            return redirect(f"/dies/{die_id}")
        else:
            return ""

    col_list = [
        "measurement_id",
        "run_id",
        "run_name",
        "device_name",
        "device_x",
        "device_y",
        "die_id",
        "die_x",
        "die_y",
        "wafer_id",
        "wafer_name",
        "lot_id",
        "lot_name",
        "heuristic_success",
    ]
    records_df = pd.DataFrame(records, columns=col_list)

    aggregated_df = (
        records_df.groupby(col_list[:-1]).agg({"heuristic_success": list}).reset_index()
    )
    aggregated_df["heuristic_pass_fail_report"] = aggregated_df.apply(
        lambda x: _get_heuristic_list_status(x.heuristic_success), axis=1
    )

    final_df = aggregated_df.drop(columns="heuristic_success").drop_duplicates()

    return send_file(
        io.BytesIO(final_df.to_csv(index=False).encode("utf-8")),
        as_attachment=True,
        download_name=f"heuristic_result_report-die-{die_id}.csv",
        mimetype="text/csv",
    )
