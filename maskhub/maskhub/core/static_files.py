from flask import url_for, request
from maskhub.core.configs import VERSION


def init_app(app):
    @app.after_request
    def add_cache_control_to_static_files(response):
        if request.path.startswith('/static') and response.status_code == 200:
            response.headers["Cache-Control"] = "max-age=31536000"
        return response

    app.add_template_global(get_static_file, "get_static_file")


def get_static_file(filename: str) -> str:
    """Generates a URL for static files with versioning."""
    return url_for("static", filename=filename, version=VERSION)
