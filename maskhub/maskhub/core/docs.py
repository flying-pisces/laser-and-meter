import os
from flask import current_app, Blueprint, send_file, render_template


def render_docs(path="/index.html"):
    if path.startswith("/"):
        path = path[1:]
    full_path = os.path.join(current_app.config["DOCS_ROOT"], path)
    try:
        return send_file(full_path)
    except FileNotFoundError:
        return render_template("docs_missing.html")


def init_app(app):
    """If the database is missing"""
    docs = Blueprint("docs", __name__)
    docs.add_url_rule("/", endpoint="index", view_func=render_docs)
    docs.add_url_rule("<path:path>", endpoint="any", view_func=render_docs)
    app.register_blueprint(docs, url_prefix="/docs")
