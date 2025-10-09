""" Renders a sitemap -- used for performance profiling """
from flask import jsonify, current_app


def init(bp):
    """Hook up the URL rule"""
    bp.add_url_rule("/sitemap", endpoint="sitemap", view_func=sitemap)


def sitemap():
    """Returns a list of routes as JSON"""
    routes = dict()
    for rule in current_app.url_map.iter_rules():
        routes[rule.endpoint] = dict(url=str(rule), methods=list(rule.methods))
    return jsonify(routes)
