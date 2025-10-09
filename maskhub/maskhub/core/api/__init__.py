from maskhub.core.api.v2.startup import init_app as apiv2_init
from maskhub.core.api.v3.startup import init_app as apiv3_init


def init_app(app):
    """Initializes both v2 and v3 APIs"""
    if app.config["DEFAULT_API_VERSION"] == 2:
        apiv2_init(app, "api")
        apiv3_init(app, "apiv3")
    else:
        apiv2_init(app, "apiv2")
        apiv3_init(app, "api")
