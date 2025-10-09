"""
This module is used for counting things.
It is used when we want to display e.g.
the number of measurments belonging to a wafer.
This can be a little slow to calculate,
and can slow down the frontend, so we cache it to Redis.

The trick is to invalidate the cache when the counts change.
That is done in a fairly brutal way here - for now at least.

The reason that this is not implemented using a normal @cache.memoize
decorator is that we do fancy things with cache invalidation
which are not supported by flask-cachify
"""

from flask import current_app, render_template, request, url_for
from markupsafe import Markup
from maskhub import joins, models
from sqlalchemy import event, func
from maskhub.core.search import constructor
import sys

IGNORE = {
    models.TestRequestStatusChange,
    models.MetrologyStep,
    models.MetrologyStationUpdate,
}


def init_app(app):
    """Initialize the app"""
    # Add a template global so we can call count_link in templates
    app.add_template_global(sys.modules[__name__], "counting")
    # Hook creation/deletion of models for cache invalidation
    for model in models.LOOKUP.values():
        if model not in IGNORE:
            event.listen(model, "after_insert", after_change)
            event.listen(model, "after_delete", after_change)


def init_frontend(bp):
    """Add my URL rules to a blueprint"""
    bp.add_url_rule("/count", endpoint="frontend.count", view_func=count_link_live)


def count_link_live():
    """Renders a count rate for HTMX"""
    parent_name = request.args.get("parent_class")
    parent_id = request.args.get("parent_id")
    child_name = request.args.get("child_class")
    model = models.lookup(parent_name)
    parent = model.query.get_or_404(parent_id)
    filters = request.args.get("filters")
    return "{:,}".format(get_count(parent, child_name, filters, blocking=True))


def after_change(mapper, connection, obj):
    """Invalidate the cache after insert/delete"""
    object_class = obj.__class__

    # Delete any keys that reference this object
    # Probably only relevant for object deletion
    delete_cached(object_class, obj.id, None)

    # Delete any keys that count children of this class
    delete_cached(None, None, object_class)


def construct_key(parent_class, parent_id, child_class, filters=""):
    """Construct the key"""
    pcn = "*" if parent_class is None else parent_class.model_name
    ccn = "*" if child_class is None else child_class.model_name
    parent_id = "*" if parent_id is None else parent_id
    return f"count_{pcn}_{parent_id}_{ccn}{'_' if filters else ''}{filters}"


def get_cached(parent_class, parent_id, child_class, filters):
    """Get a count out of the cache"""
    key = construct_key(parent_class, parent_id, child_class, filters)
    if current_app.redis.exists(key):
        return int(current_app.redis.get(key).decode("utf-8"))


def set_cached(parent_class, parent_id, child_class, filters, value):
    """Put a count into the cache"""
    key = construct_key(parent_class, parent_id, child_class, filters)
    current_app.redis.set(key, value)


def delete_cached(parent_class, parent_id, child_class):
    """Clear some keys - accepts None as wildcard"""
    key = construct_key(parent_class, parent_id, child_class)
    for k in current_app.redis.scan_iter(key, count=1000):
        current_app.redis.delete(k)


def get_count(source, child_class, filters, blocking=False):
    """Count the number of children that belong to source"""
    child_class = (
        models.lookup(child_class) if type(child_class) is str else child_class
    )
    source_class = source.__class__
    result = get_cached(source_class, source.id, child_class, filters)
    if result is not None:
        return result
    if blocking:
        return compute_count(source, child_class, filters)


def compute_count_query(query, child_class):
    """Count from a given query"""
    count_q = query.statement.with_only_columns(
        func.count(child_class.id.distinct())
    ).order_by(None)
    return query.session.execute(count_q).scalar()


def compute_count(source, child_class, filters):
    """Actually gets the count with a SQL query"""
    source_class = source.__class__
    query = joins.query(child_class, source_class)
    query = query.filter(source_class.id == source.id)
    filters_parsed, _ = constructor.parse_search_query(filters)
    for f in filters_parsed:
        query = query.filter(constructor.get_condition(f, child_class, []))
    result = compute_count_query(query, child_class)
    set_cached(source_class, source.id, child_class, filters, result)
    return result


def nonzero(source, child_class):
    """Quickly checks if something is nonzero"""
    source_class = source.__class__
    child_class = (
        models.lookup(child_class) if type(child_class) is str else child_class
    )
    query = joins.query(source_class, child_class)
    query = query.filter(source_class.id == source.id)
    count_q = query.statement.with_only_columns(child_class.id).order_by(None)
    count_q = count_q.limit(1)
    result = query.session.execute(count_q).one_or_none()
    return result is not None


def link(
    parent,
    child_class_name,
    filters="",
    blocking=False,
    icon=True,
    text=True,
    alternate_text=None,
    css_class="count-link",
    template="count_link.html",
):
    """Generate html with a count and a link to search"""
    child_class = models.lookup(child_class_name)
    count = get_count(parent, child_class, filters, blocking=blocking)
    parent_name = parent.model_name
    search = current_app.search.get(child_class_name)
    args = dict(search=f"{parent_name}.id:{parent.id} {filters}")
    search_url = search.search_url(**args) if search else "#"
    htmx_url = url_for(
        "frontend.count",
        parent_class=parent_name,
        parent_id=parent.id,
        child_class=child_class_name,
        filters=filters,
    )
    html = render_template(
        template,
        count=count,
        obj=parent,
        search_url=search_url,
        htmx_url=htmx_url,
        child_class_name=child_class_name,
        icon=icon,
        text=text,
        alternate_text=alternate_text,
        ready=count is not None,
        css_class=css_class,
    )
    return Markup(html)


def button(*args, **kwargs):
    """Same as link, just rendered as a button"""
    return link(*args, **kwargs, css_class="count-button")


def small_button(*args, **kwargs):
    """A smaller button, placed next to tabs"""
    return link(*args, **kwargs, css_class="count-button-small")


def tab_pill(*args, **kwargs):
    """A really small version"""
    return link(
        *args,
        icon=False,
        text=False,
        css_class="tab-count",
        template="count_tab_pill.html",
    )
