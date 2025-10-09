from flask import Flask

from maskhub import models
from maskhub.core import logger
from maskhub.core.api import init_app as api_init
from maskhub.core.auth.startup import init_app as auth_init
from maskhub.core.frontend.startup import init_app as frontend_init
from maskhub.core.docs import init_app as docs_init
from maskhub.core.performance import init_app as performance_init
from maskhub.core.static_files import init_app as static_files_init
from maskhub.entities.cell.metadata import init_app as cell_metadata_init
from maskhub import counting
from maskhub import jobs
from maskhub import cache
from maskhub import heuristics
from maskhub.core import aws
from maskhub import naming
from maskhub import links
from maskhub import joins
from maskhub import highlight
from maskhub.core import configs
from maskhub.core import migrate
from maskhub.core import metrics
from werkzeug.middleware.proxy_fix import ProxyFix


def create_app():
    """
    Builds the app with a particular configuration - defaults to maskhub/core/configs/base.toml
    unless another file is specified in MASKHUB_CONFIG or SETTINGS_FILES_FOR_DYNACONF.
    """
    app = Flask(__name__)

    configs.init_app(app)
    static_files_init(app)
    logger.init_app(app)
    models.init_app(app)
    cache.init_app(app)
    aws.init_app(app)
    jobs.init_app(app)
    models.db.init_app(app)
    joins.init_app(app)
    links.init_app(app)
    counting.init_app(app)
    naming.init_app(app)
    heuristics.init_app(app)

    frontend_init(app)
    api_init(app)
    docs_init(app)
    performance_init(app)
    cell_metadata_init(app)

    auth_init(app)
    highlight.init_app(app)
    migrate.init_app(app)
    metrics.init_app(app)

    if app.config["BEHIND_PROXY"]:
        app.wsgi_app = ProxyFix(
            app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1
        )

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(port=3456)
