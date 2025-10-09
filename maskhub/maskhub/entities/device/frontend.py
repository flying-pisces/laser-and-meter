import io
import pandas as pd
from flask import (
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from maskhub import minimap, models
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.measurement.frontend import load_analysis_data
from typing import Optional


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule(
            "/devices/<device_id>/io_table",
            endpoint="device_io_table",
            view_func=device_io_table,
        )
        bp.add_url_rule("/devices/find", endpoint="device_find", view_func=device_find)
        bp.add_url_rule(
            "/devices/<device_id>/fullscreen",
            endpoint="device_fullscreen",
            view_func=device_fullscreen,
        )
        bp.add_url_rule(
            "/devices/<int:device_id>/minimap",
            endpoint="device_minimap",
            view_func=device_minimap,
        )
        bp.add_url_rule(
            "/devices/<int:device_id>/heuristic_report",
            endpoint="device_heuristic_report",
            view_func=get_heuristic_result_report,
            methods=["GET"],
        )
        bp.add_crud_class(DeviceCrud)


class GdsViewCard(cards.Card):
    """GDS viewer for a device"""

    name = "gds"
    template = "device/gds.html"

    def is_visible(self, obj, **kwargs):
        return obj.cell.mask.has_gds and obj.cell.mask.enable_gdsview


class DeviceOverviewTab(tabs.OverviewTab):
    """Define overview tab"""

    def get_cards(self):
        """Render the cards"""
        yield cards.Card(template="device/actions.html")
        yield cards.Card(template="device/metadata.html")
        yield GdsViewCard()


class AnalysesScrollCard(cards.InfiniteScrollCard):
    name = "Device Analyses"

    def query(self, device):
        return get_latest_device_analysis_query(device)


class AnalysesTab(tabs.InfiniteScrollTab):
    target_model = models.Analysis

    def get_cards(self):
        yield AnalysesScrollCard(target_model=self.target_model)

    def count(self, device):
        return get_latest_device_analysis_query(device).count()


class DeviceCrud(crud.Crud):
    """Crud class for devices, not quite vanilla"""

    model = models.Device
    obj_template = "device/view.html"
    metadata_template = "device/metadata.html"
    extra_buttons = "device/buttons.html"

    def name(self, obj):
        """Borrow the cells name for the name of the device"""
        x = f"{obj.x:.0f}" if obj.x is not None else "NaN"
        y = f"{obj.y:.0f}" if obj.y is not None else "Nan"
        if obj.x or obj.y:
            return f"{obj.cell.name} @ {x}, {y}"
        else:
            return f"{obj.cell.name}"

    def description(self, obj):
        """Borrow the cell description to describe the device"""
        return obj.cell.description

    def get_tabs(self):
        """Define tabs"""
        yield DeviceOverviewTab()
        yield tabs.InfiniteScrollTab(models.Measurement, load_analysis_data)
        yield tabs.InfiniteScrollTab(models.DeviceGroup, row_template="device_group/preview.html")
        yield AnalysesTab()
        yield tabs.EditTab()
        yield tabs.DeleteTab()


def get_latest_device_analysis_query(device: models.Device):
    return models.Analysis.query.filter(models.Analysis.device_id == device.id).filter(models.Analysis.is_latest.is_(True))


def device_fullscreen(device_id):
    """Fullscreen GDS viewer"""
    device = models.Device.query.get_or_404(device_id)
    return render_template("device/fullscreen.html", device=device)


def device_io_table(device_id):
    """Dynamically update the I/O table"""
    device = models.Device.query.get_or_404(device_id)
    io = current_app.metadata.flat_io(device)
    return render_template("device/io_table.html", device=device, device_io=io)


def device_find():
    """Find an device when all you have is the cell and the transform"""
    query = models.Device.query
    device_loader = models.db.Load(models.Device)
    device_loader.load_only("id", "x", "y", "cell_id")
    query = query.options(device_loader)
    query = query.join(models.Device.cell)
    query = query.join(models.Cell.mask)
    query = query.filter(models.Mask.id == int(request.args.get("mask_id")))
    query = query.filter(models.Cell.name == request.args.get("cell_name"))
    x = float(request.args.get("x"))
    y = float(request.args.get("y"))
    epsilon = 1
    condition = models.db.and_(
        models.Device.x <= x + epsilon,
        models.Device.x >= x - epsilon,
        models.Device.y <= y + epsilon,
        models.Device.y >= y - epsilon,
    )
    query = query.filter(condition)
    result = query.one_or_none()
    if result is not None:
        return redirect(url_for("frontend.device", device_id=result.id))

    # We couldn't find an device, let's look for a cell instead
    query = models.Cell.query
    query = query.filter(models.Mask.id == int(request.args.get("mask_id")))
    query = query.filter(models.Cell.name == request.args.get("cell_name"))
    result = query.first()
    if result is not None:
        return redirect(url_for("frontend.cell", cell_id=result.id, x=x, y=y))

    return abort(404)


def device_minimap(device_id):
    """Generates a minimap of a device on a die"""
    width = int(request.args.get("width", 80))
    return minimap.render_device_minimap([device_id], width)


def _get_heuristic_list_status(results: list[Optional[bool]]) -> str:
    if None in results:
        return "Undefined"
    else:
        total = sum(results)
        if total == len(results):
            return "Success"
        return "Failed"


def get_heuristic_result_report(device_id: int) -> pd.DataFrame:
    records = (
        models.Device.query.join(models.Cell)
        .join(models.Measurement)
        .join(models.Run)
        .join(models.HeuristicResult, isouter=True)
        .join(models.Die)
        .join(models.Wafer)
        .join(models.Lot)
        .filter(models.Device.id == device_id)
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
        flash("Did not find any measurements for the device", category="warning")
        if request.referrer:
            return redirect(f"/devices/{device_id}")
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

    aggregated_df = records_df.groupby(col_list[:-1]).agg({"heuristic_success": list}).reset_index()

    aggregated_df["heuristic_pass_fail_report"] = aggregated_df.apply(lambda x: _get_heuristic_list_status(x.heuristic_success), axis=1)

    final_df = aggregated_df.drop(columns="heuristic_success").drop_duplicates()

    return send_file(
        io.BytesIO(final_df.to_csv(index=False).encode("utf-8")),
        as_attachment=True,
        download_name=f"heuristic_result_report-device-{device_id}.csv",
        mimetype="text/csv",
    )
