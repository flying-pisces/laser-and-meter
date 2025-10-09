"""
Utility functions for joining, counting, and breadcrumb generation.
Atlas keeps a map of the models, which it uses to calculate things.
It is basically a home for abstractions over SQLAlchemy models.
TODO: let's refactor counting into its own location
"""

import os
import sys

import werkzeug.routing
from flask import render_template, url_for, current_app
from markupsafe import Markup

import maskhub
from maskhub import models
from maskhub.cache import cache

# TODO: generate paths automatically
# TODO: there are a couple other TODOs down below
# TODO: links are a mess

m = models
MODELS = [
    m.Project,
    m.Mask,
    m.Lot,
    m.Wafer,
    m.Die,
    m.DeviceGroup,
    m.Cell,
    m.CellReference,
    m.Measurement,
    m.Device,
    m.Run,
    m.Label,
    m.Layermap,
    m.MaskhubUser,
    m.Testsite,
    m.TestStation,
    m.Heartbeat,
    m.Heuristic,
    m.HeuristicResult,
]

IGNORE_CHILDREN = set([models.CellReference])


def model_to_name(model):
    """Represents a model as a string"""
    # TODO: it would be nice to replace this with model.__table__.__name__
    return model.__name__.lower()


def instance_to_name(instance):
    """Represents a model instance as a string"""
    return model_to_name(instance.__class__)


def name_to_model(name):
    """Looks up a model from a string"""
    return LOOKUP.get(name.lower())


LOOKUP = {model_to_name(model): model for model in MODELS}

PATHS = [
    [
        models.Project,
        models.Mask,
        models.Cell,
        models.Device,
        models.Measurement,
    ],  # noqa
    [
        models.Project,
        models.Mask,
        models.Cell,
        models.Device,
    ],
    [models.Project, models.Mask, models.Cell, models.Label],
    [models.Project, models.Mask, models.Cell, models.CellReference],
    [models.Project, models.Mask, models.DeviceGroup],
    [models.Project, models.Run, models.Measurement],
    [
        models.Project,
        models.Run,
    ],
    [
        models.Project,
        models.Lot,
        models.Wafer,
        models.Die,
        models.Measurement,
    ],
    [
        models.Project,
        models.Lot,
        models.Wafer,
        models.Die,
    ],
    [models.Layermap],
    [models.Testsite],
    [models.Measurement],
    [models.MaskhubUser],
    [models.TestStation, models.Heartbeat],
    [models.TestStation, models.Measurement],
    [models.Run, models.Measurement],
    [models.Heuristic, models.HeuristicResult],
    [models.Measurement],
    [models.Measurement],
]


def init_app(app):
    """Initialize on an app context"""
    app.add_template_global(sys.modules[__name__], "atlas")


def init_frontend(bp):
    """Adds a frontend endpoint for breadcrumbs"""
    # TODO: get rid of this, make synchronous
    bp.add_url_rule(
        "/breadcrumb/<model_name>/<int:id>",
        endpoint="breadcrumb",
        view_func=breadcrumb_view,
    )


def path_exists(source_class, target_class):
    """Generate a join path"""
    if isinstance(target_class, str):
        target_class = name_to_model(target_class)
    return any(p for p in PATHS if source_class in p and target_class in p)


def join_path(source_class, target_class):
    """Generate a join path"""
    if isinstance(target_class, str):
        target_class = name_to_model(target_class)

    # Choose the best path for counting along
    valid_paths = [p for p in PATHS if source_class in p and target_class in p]
    if valid_paths:
        valid_paths.sort(key=lambda p: p.index(target_class) - p.index(source_class))
        path = valid_paths[0]
    else:
        raise ValueError(f"No path from {source_class} to {target_class}")

    # Trim and reverse the path
    needs_distinct = False
    start = path.index(source_class)
    end = path.index(target_class)
    if start > end:
        needs_distinct = True
        start, end = end, start
    return list(reversed(path[start : end + 1])), needs_distinct


def filter_chain(path):
    """Generates a bunch of filters to link from source to target"""
    for i in range(0, len(path) - 1):
        pointer = path[i + 1].__name__.lower() + "_id"
        # TODO: let's get rid of this getattr
        # filters.append(relationship == parent)
        # parent_class_name = model_to_name(parent)
        # relationship = child.__mapper__.relationships[parent_class_name]
        yield getattr(path[i], pointer) == path[i + 1].id


def join(source_class, target_class):
    """Generate a join"""
    path, _ = join_path(source_class, target_class)
    query = models.db.session.query(path[0])
    for table in path[1:]:
        query = query.join(table)
    return query


def join_filters(source_class, target_class):
    """Generate a join"""
    path, needs_distinct = join_path(source_class, target_class)
    filters = list(filter_chain(path))
    return filters, needs_distinct


def path(target):
    """A path from the target to the top-level object"""
    target_class = target.__class__
    # Choose the best path for counting along
    try:
        path = next(p for p in PATHS if target_class in p)
    except StopIteration:
        raise Exception(f"No path to {target_class}")

    # Trim and reverse the path
    start = 0
    end = path.index(target_class)
    path = list(reversed(path[start : end + 1]))

    # Build the query
    query = models.db.session.query(*path)
    query = query.filter(target.__class__.id == target.id)
    for filt in filter_chain(path):
        query = query.filter(filt)

    output = query.first()
    if output is None:
        return [target]
    return [output] if isinstance(output, target_class) else output


def children(parent_class):
    """List all the unique models which are children of the parent"""
    children = []
    for path in PATHS:
        if parent_class in path:
            start = path.index(parent_class)
            for child in path[start + 1 :]:
                if child not in children and child not in IGNORE_CHILDREN:
                    children.append(child)
    return children


def breadcrumb(target, template="breadcrumb.html", **kwargs):
    """A breadcrumb trail to the target"""
    html = render_template(template, crumbs=list(reversed(path(target))), **kwargs)
    return Markup(html)


def link_url(target):
    """Get the URL for a target object"""
    class_name = instance_to_name(target)
    kwargs = {f"{class_name}_id": target.id}
    try:
        return url_for(f"frontend.{class_name}", **kwargs)
    except werkzeug.routing.BuildError:
        return "#"


def link(target, **kwargs):
    """Generate a link - render with some optional args"""
    if target is None:
        return Markup("&mdash;")

    url = link_url(target)
    class_name = instance_to_name(target)

    # TODO: this is not cool
    if class_name == "maskhubuser":
        name = getattr(target, "username", "Unnamed")
    elif class_name in ("measurement"):
        name = str(getattr(target, "id"))
    else:
        name = getattr(target, "name", "Untitled")

    template_name = f"{class_name}/link.html"
    template_file = os.path.normpath(
        os.path.join(maskhub.__path__[0], current_app.template_folder, template_name)
    )

    template = template_name if os.path.exists(template_file) else "link.html"

    rendered = render_template(template, name=name, url=url, obj=target, **kwargs)
    return Markup(rendered)


def code_link(cell, **kwargs):
    """Render a link to the code which generated some cell"""
    return Markup(
        render_template("code_link.html", cell=cell, mask=cell.mask, **kwargs)
    )


def new_link_url(target_name, parent=None):
    """URL for a link to create a new object"""
    kwargs = {}
    if parent:
        parent_name = instance_to_name(parent)
        kwargs[parent_name] = parent.id
    return url_for(f"frontend.{target_name}_new", **kwargs)


def new_link(target_name, parent=None):
    """Create a link to create a new object"""
    url = new_link_url(target_name, parent)
    return Markup(
        render_template("search/new_button.html", url=url, target_name=target_name)
    )


def icon(key, **kwargs):
    """Render an icon for an object"""
    icon = name_to_model(key).icon
    return Markup(render_template("icon.html", icon=icon, **kwargs))


@cache.memoize()
def breadcrumb_view(model_name, id):
    """
    Used by HTMX to do async breadcrumb generation
    and reduce the number of syncrhonous queries to render a search
    """
    model = name_to_model(model_name)
    obj = model.query.get_or_404(id)
    return breadcrumb(obj, template="search/breadcrumb.html")
