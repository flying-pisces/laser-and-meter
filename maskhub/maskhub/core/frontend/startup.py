from maskhub.core import import_classes_from_folder_submodules, frontend
from maskhub.core.search.startup import init as search_init
from maskhub.core.frontend.filters import init_app as filters_init
from maskhub.core.frontend.views import health, homepage, lookup, profile, prometheus_sd_config, sitemap, sql, validate_json, validate_list


def init_app(app):
    """Initialize the frontend on the application object"""
    from maskhub import models, counting  # noqa
    from maskhub.frontend import (
        formats,
        heuristics,
        cloudjob,
        download,
        analysis,
    )
    from maskhub.mes import frontend as mes_frontend

    import_classes_from_folder_submodules("maskhub/entities", "frontend.py", "Blueprints")

    front = frontend.Frontend(app)

    # Uses new MH way of automatically importing blueprints
    for subclass in frontend.ModelBlueprints.__subclasses__():
        subclass.init(front)

    # Initialize frontends for various bits and pieces
    health.init(front)
    homepage.init(front)
    sitemap.init(front)
    lookup.init(front)
    profile.init(front)
    prometheus_sd_config.init(front)
    sql.init(front)
    validate_json.init(front)
    validate_list.init(front)
    counting.init_frontend(app)
    search_init(front)
    cloudjob.init(front)
    heuristics.init(front)
    download.init(front)
    analysis.init(front)
    mes_frontend.init(front)

    # Allow templates to reason about formats
    filters_init(app)
    formats.init_app(app)

    # Remove whitespaces
    app.jinja_env.trim_blocks = True
    app.jinja_env.lstrip_blocks = True

    # Finally register the blueprint
    app.register_blueprint(front.blueprint)
