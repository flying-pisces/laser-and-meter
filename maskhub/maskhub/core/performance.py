import time
from flask import g
from sqlalchemy import event
from sqlalchemy.engine import Engine
import hashlib
import sys


def total_sql_time():
    """Get the total time burnt on SQL queries"""
    if all("end_time" in x for x in g.queries.values()):
        return sum(x["end_time"] - x["start_time"] for x in g.queries.values())
    return -1


def page_time():
    """Get the time to render the page"""
    return time.time_ns() - g.start_time


def query_hash(compiled):
    """Hash a query"""
    return hashlib.md5(compiled).hexdigest()


def init_app(app):
    """Hooks SQLAlchemy to record the number of queries"""
    if app.config["TESTING"] or not app.config["MONITOR_PERFORMANCE"]:
        return

    app.add_template_global(sys.modules[__name__], "performance")

    @app.before_request
    def before_request():
        g.start_time = time.time_ns()
        g.queries = {}

    @event.listens_for(Engine, "before_cursor_execute")
    def before_cursor_execute(
        conn, cursor, statement, parameters, context, executemany
    ):
        try:
            compiled = cursor.mogrify(statement, parameters)
            qh = query_hash(compiled)
            explain = f"EXPLAIN {compiled.decode('utf-8')}"
            if not hasattr(g, "queries"):
                g.queries = {}
            g.queries[qh] = dict(
                start_time=time.time_ns(),
                statement=statement,
                parameters=parameters,
                explain=explain,
            )
        except (AttributeError, TypeError):
            pass

    @event.listens_for(Engine, "after_cursor_execute")
    def after_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        try:
            compiled = cursor.mogrify(statement, parameters)
            qh = query_hash(compiled)
            g.queries[qh]["end_time"] = time.time_ns()
        except (AttributeError, TypeError):
            pass
