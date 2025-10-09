"""
Utility functions for linking to objects
"""

import sys
from flask import render_template, url_for
from markupsafe import Markup
import werkzeug.routing
from maskhub import models
from maskhub import joins

ICONS = {
    models.Project: "fas fa-home",
    models.Mask: "fas fa-square",
    models.Cell: "fa fa-microchip",
    models.Device: "fa fa-map-marker-alt",
    models.CellReference: "fas fa-link",
    models.Measurement: "fas fa-chart-bar",
    models.Lot: "fas fa-dollar-sign",
    models.Wafer: "fas fa-circle",
    models.Die: "fas fa-th-large",
    models.Run: "fas fa-play",
    models.DeviceGroup: "fa fa-flask",
    models.Label: "fas fa-plug",
    models.Layermap: "fas fa-layer-group",
    models.MaskhubUser: "fas fa-user",
    models.Testsite: "far fa-map",
    models.TestRequest: "fas fa-paperclip",
    models.TestStation: "fas fa-microscope",
    models.Heuristic: "fas fa-clipboard-list",
    models.HeuristicResult: "fas fa-clipboard-check",
    models.Heartbeat: "fas fa-heart",
    models.CloudJob: "fab fa-mixcloud",
    models.DataSet: "fas fa-database",
    models.Study: "fas fa-graduation-cap",
    models.Analysis: "fas fa-chart-line",
    models.MetrologyStation: "fas fa-microscope",
    models.MetrologyRequest: "fas fa-paperclip",
    models.MetrologyStep: "fas fa-list-ol",
    models.MetrologyStationUpdate: "fa fa-receipt",
    models.MetrologyData: "fa fa-link",
    models.TestSetting: "fas fa-bolt",
    models.StandardTest: "fa fa-paper-plane",
    models.StandardTestStatusChange: "fa fa-book",
    models.Subdie: "fa fa-sticky-note",
    models.FiberArrayUnit: "fas fa-bars",
    models.FauPart: "fas fa-ruler-vertical",
    models.Fiber: "fa fa-link",
    models.Port: "fa fa-plug",
    models.SubassemblyRequest: "bi bi-tools",
    models.SubassemblyDefinition: "bi bi-file-text-fill",
    models.Subassembly: "fa fa-hdd",
    models.OpticalPath: "fas fa-bezier-curve",
    models.Circuit: "fa fa-puzzle-piece",
    # TODO: Requests models should change to a checklist or something  - this icon should be reserved for attachments
    models.Attachment: "fas fa-paperclip",
    models.TestRequestGroup: "fa fa-layer-group",
    models.Box: "bi bi-box2-fill",
    models.Chip: "fa fa-vector-square",
    models.TestMethod: "fas fa-snowplow",
    models.SubassemblyTestRequest: "bi bi-clipboard-data-fill",
    models.SubassemblyTestRequestStatusChange: "fa fa-book",
    models.SubassemblyDefinitionStandardTest: "fa fa-paper-plane",
    models.SubassemblyDefinitionStandardTestStatusChange: "fa fa-book",
    models.TestStationGroup: "fas fa-charging-station",
    models.ValidationLot: "bi bi-dash-circle-dotted",
    models.ValidationLotStatusChange: "fa fa-book",
    models.WaferReceiveRequest: "fas fa-folder-open",
    models.Spec: "fas fa-pencil-ruler",
    models.SpecLimit: "fas fa-ruler",
    models.SpecLimitResult: "fas fa-spell-check"
}

TEMPLATES = {
    models.Die: "die/link.html",
    models.Heartbeat: "heartbeat/link.html",
    models.Device: "device/link.html",
    models.Label: "label/link.html",
    models.Measurement: "measurement/link.html",
    models.HeuristicResult: "heuristicresult/link.html",
}


OWNER_SYNONYMS = [
    "owner",
    "creator",
    "requestor",
    "requester",
    "user",
    "submittercreated_user",
    "maskhub_user",
]


def init_app(app):
    """Initialize on an app context"""
    app.add_template_global(sys.modules[__name__], "links")


def link_url(target, **kwargs):
    """Get the URL for a target object"""
    class_name = target.model_name
    id_key = {f"{class_name}_id": target.id}
    try:
        return url_for(f"frontend.{class_name}", **id_key, **kwargs)
    except (werkzeug.routing.BuildError, RuntimeError):
        return None


def link(target, **kwargs):
    """Generate a link - render with some optional args"""
    if target is None:
        return Markup("&mdash;")
    url = link_url(target)
    template = TEMPLATES.get(target.__class__, "link.html")
    rendered = render_template(template, obj=target, url=url, **kwargs)
    return Markup(rendered)


def new_link_url(target_name, parent=None):
    """URL for a link to create a new object"""
    kwargs = {}
    if parent:
        parent_name = parent.model_name
        kwargs[parent_name] = parent.id
    return url_for(f"frontend.{target_name}_new", **kwargs)


def new_link(target_name, parent=None, **kwargs):
    """Create a link to create a new object"""
    url = new_link_url(target_name, parent)
    return Markup(render_template("search/new_button.html", url=url, target_name=target_name, **kwargs))


def icon_class(key):
    """Get the icon class for a model"""
    model = models.lookup(key) if type(key) is str else key
    return ICONS.get(model, "fas fa-question-circle")


def icon(key, **kwargs):
    """Render an icon for an object"""
    icon = icon_class(key)
    return Markup(render_template("icon.html", icon=icon, **kwargs))


def breadcrumb(obj, page=None, include_obj=True):
    """Renders a breadcrumb for an object"""
    crumbs = joins.breadcrumb(obj)
    crumbs = crumbs if include_obj else crumbs[:-1]
    return Markup(render_template("breadcrumb.html", crumbs=crumbs))


def find_owner(obj):
    """Find the owner of an object"""
    has_owner_attr = False
    for item in OWNER_SYNONYMS:
        if hasattr(obj, item):
            has_owner_attr = True
            owner = getattr(obj, item)
            if isinstance(owner, models.MaskhubUser):
                return owner
    if obj.model == models.MaskhubUser:
        return obj
    if has_owner_attr:
        return "None"
    return None


def owner(obj, page=None):
    """Renders a link to the owner of the object"""
    return Markup(render_template("crud/owner.html", owner=find_owner(obj)))


def lookup(model_name, obj_id):
    """Lookup a link without having the object"""
    try:
        ids = list(obj_id)
        model = models.lookup(model_name)
        objects = model.query.filter(model.id.in_(ids)).all()
        return Markup(render_template("link_list.html", objects=objects))
    except TypeError:
        obj = models.lookup(model_name).query.get(obj_id)
        return link(obj)
    except Exception:
        return obj_id
