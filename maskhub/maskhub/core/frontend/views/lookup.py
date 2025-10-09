"""
Endpoints to help with the "lookup" feature
"""

from flask import request, render_template, current_app
from maskhub import models
from maskhub.core.search.constructor import QueryError
from maskhub.core.search import grammar

PAGE_SIZE = 20


def init(bp):
    """Add my URL rules to a blueprint"""
    bp.add_url_rule(
        "/lookup/<string:model_name>",
        endpoint="lookup",
        view_func=lookup
    )
    bp.add_url_rule(
        "/lookup/<string:model_name>/preview",
        endpoint="lookup_preview",
        view_func=lookup_preview,
    )
    bp.add_url_rule(
        "/lookup/<string:model_name>/scroll",
        endpoint="lookup_scroll",
        view_func=lookup_scroll,
    )


def lookup(model_name):
    """Renders the lookup function"""
    return lookup_page(model_name)


def lookup_scroll(model_name):
    """Renders a sub-page for infinite scroll"""
    return lookup_page(model_name, "lookup/table.html")


def lookup_page(
    model_name,
    template="lookup/search.html",
):
    """Search and infinite scroll are pretty much the same thing"""
    target_field = str(request.args.get("target_field"))
    search_string = str(request.args.get("search", ""))
    base_filter = grammar.parse(request.args.get("base_filter")) if request.args.get("base_filter") else None
    page = int(request.args.get("page", 1))
    search_context = current_app.search.get(model_name)
    try:
        options = search_context.parse_options(False, search=search_string)
        query_with_metadata = search_context.query_with_metadata(options)
        if base_filter:
            query_with_metadata["query"] = search_context.apply_filters(query_with_metadata["query"], base_filter[0])
        query = (
            query_with_metadata["query"].limit(PAGE_SIZE).offset(PAGE_SIZE * (page - 1))
        )
        items = query.all()
    except QueryError as e:
        return str(e)
    return render_template(
        template,
        search=search_context,
        target_field=target_field,
        model_name=model_name,
        base_filter=request.args.get("base_filter"),
        items=items,
        search_string=search_string,
        page=page,
        options=options,
    )


def lookup_preview(model_name):
    """Make a preview"""
    keys = list(request.args.keys())
    key = keys[0]
    model = models.lookup(model_name)
    changed = not request.headers.get("HX-Trigger-Name", "").endswith("-load")
    if model:
        value = request.args.get(key)
        obj_id = int(value) if value != "" else None
        if obj_id is not None:
            obj = model.query.get(obj_id)
            if obj:
                return render_template("lookup/link.html", obj=obj, changed=changed)
    return render_template("lookup/link.html", obj=None, changed=changed)
