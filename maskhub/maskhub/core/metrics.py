"""
This module exposes HTTP request performance metrics for Flask applications via the /metrics endpoint.
It tracks total request counts, durations, and their distribution into different buckets for Prometheus scraping.
"""

from prometheus_client import make_wsgi_app
from prometheus_client.utils import INF
from prometheus_flask_exporter import PrometheusMetrics, NO_PREFIX
from werkzeug.middleware.dispatcher import DispatcherMiddleware

buckets_s = (.01, .1, .5, 1.0, 3.0, 5.0, 10.0, 15.0, 20.0, 25.0, 50.0, 100.0, 200.0, 300.0, INF)


def init_app(app):
    PrometheusMetrics(
        app,
        excluded_paths=["/swaggerui/"],
        default_latency_as_histogram=True,
        defaults_prefix=NO_PREFIX,
        group_by="url_rule",
        buckets=buckets_s
    )
    app.wsgi_app = DispatcherMiddleware(app.wsgi_app, {
        '/metrics': make_wsgi_app()
    })
