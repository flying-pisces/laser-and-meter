from flask_restx import Namespace
from flask.views import http_method_funcs
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token


READ_ROLES = [roles.SUPERADMIN, roles.ADMIN, roles.MEASUREMENT_ADMIN, roles.USER]
WRITE_ROLES = [roles.SUPERADMIN, roles.ADMIN, roles.MEASUREMENT_ADMIN]


class SecureNamespace(Namespace):
    """A namespace which requires API keys on all resources by defaults"""

    def add_resource(self, resource, *args, **kwargs):
        """Adds a resource"""
        for http_method in http_method_funcs:
            if hasattr(resource, http_method):
                func = getattr(resource, http_method)
                func = require_api_token(READ_ROLES)(func)
                func = self.doc(security="apikey")(func)
                setattr(resource, http_method, func)
        super().add_resource(resource, *args, **kwargs)
