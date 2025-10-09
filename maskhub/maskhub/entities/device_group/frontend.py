"""
Endpoints related to working with Devices
"""

from flask import request, current_app, flash, redirect, url_for
from maskhub import models, minimap, joins
from maskhub import counting
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.measurement.frontend import load_analysis_data
from sqlalchemy.orm import load_only
import json


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_crud_class(DeviceGroupCrud)

        bp.add_url_rule(
            "/devicegroup/<int:device_group_id>/minimap",
            endpoint="device_group_minimap",
            view_func=device_group_minimap,
        )

        bp.add_url_rule(
            "/devicegroup/<int:device_group_id>/add_devices",
            endpoint="device_group_add_devices",
            view_func=device_group_add_devices,
            methods=["POST"],
        )

        bp.add_url_rule(
            "/devicegroup/<int:device_group_id>/clear",
            endpoint="device_group_clear",
            view_func=device_group_clear,
            methods=["POST"],
        )


class DeviceGroupOverviewTab(tabs.OverviewTab):
    """Overview tab"""

    row_template = "device/preview.html"
    child_model = models.Device

    def get_cards(self):
        """Get all the cards"""
        yield cards.Card(template="device_group/actions.html")
        yield cards.Card(template="device_group/metadata.html", load=self.get_metadata)
        yield cards.InfiniteScrollCard(models.Device)

    def get_metadata(self, obj):
        """Load a summary of cell metadata"""
        query = joins.query(models.Cell, obj.model)
        query = query.filter(models.DeviceGroup.id == obj.id)
        query = query.options(load_only(models.Cell.name, models.Cell.meta))
        query = query.order_by(models.Cell.id)
        cells = query.all()
        keys = set(key for cell in cells for key in cell.meta.keys())
        cell_metadata_summary = {key: set(json.dumps(cell.meta[key]) for cell in cells if key in cell.meta) for key in keys}
        cell_metadata_summary = {key: [json.loads(v) for v in value] for key, value in cell_metadata_summary.items()}
        return dict(cell_metadata_summary=cell_metadata_summary)


class AnalysesScrollCard(cards.InfiniteScrollCard):
    name = "Device Group Analyses"

    def query(self, device_group):
        return get_latest_device_group_analysis_query(device_group)


class AnalysesTab(tabs.InfiniteScrollTab):
    target_model = models.Analysis

    def get_cards(self):
        yield AnalysesScrollCard(target_model=self.target_model)

    def count(self, device_group):
        return get_latest_device_group_analysis_query(device_group).count()


class DeviceGroupCrud(crud.Crud):
    """Crud class for device group"""

    model = models.DeviceGroup

    def get_tabs(self):
        """Some extra tabs"""
        yield DeviceGroupOverviewTab()
        yield tabs.InfiniteScrollTab(models.Measurement, load_analysis_data)
        yield AnalysesTab()
        yield tabs.EditTab()
        yield tabs.DeleteTab()


def get_latest_device_group_analysis_query(device_group: models.DeviceGroup):
    return models.Analysis.query.filter(models.Analysis.device_group_id == device_group.id).filter(models.Analysis.is_latest.is_(True))


def device_group_minimap(device_group_id):
    """Generates a minimap of a device group on a die"""
    width = int(request.args.get("width", 80))
    query = joins.query(models.Device, models.DeviceGroup)
    query = query.filter(models.DeviceGroup.id == device_group_id)
    query = query.options(load_only(models.Device.id))
    ids = [x.id for x in query.all()]
    response = minimap.render_device_minimap(ids, width)
    response.headers["Cache-Control"] = "max-age=604800"
    return response


def device_group_add_devices(device_group_id):
    """Add devices to a device group"""
    form = dict(**request.form)
    search_string = form.pop("search", "")
    s = current_app.search.get("device")
    options = s.parse_options(inline=False, search=search_string, **form)
    query_with_metadata = s.query_with_metadata(options)
    query = query_with_metadata["query"]
    query = query.enable_eagerloads(False)
    devices = query.options(load_only(models.Device.id))

    device_group = models.DeviceGroup.query.get(device_group_id)
    devices = [d for d in devices if d not in device_group.devices]
    device_group.devices.extend(devices)
    models.db.session.add(device_group)
    models.db.session.commit()
    counting.delete_cached(models.DeviceGroup, device_group_id, None)
    flash(f"Added {len(devices)} devices to {device_group.name}")
    return redirect(url_for("frontend.devicegroup", devicegroup_id=device_group_id))


def device_group_clear(device_group_id):
    """Completely clear the device group"""
    device_group = models.DeviceGroup.query.get(device_group_id)
    device_group.devices = []
    models.db.session.add(device_group)
    models.db.session.commit()
    counting.delete_cached(models.DeviceGroup, device_group_id, None)
    flash(f"Removed all devices from {device_group.name}")
    return redirect(url_for("frontend.devicegroup", devicegroup_id=device_group_id))
