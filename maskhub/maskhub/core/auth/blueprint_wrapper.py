"""
Module to inject authentication into views on the frontend
"""

from flask import Blueprint
from maskhub.core.auth.access import endpoints, compiled_endpoints
from maskhub.core.auth.startup import require_auth


class AuthBlueprint(Blueprint):
    """Injects authentication into blueprints"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def add_url_rule(self, rule, *args, **kwargs):
        """Add a URL rule to a blueprint, now with authentication"""
        view_func = None
        if len(args) > 1:
            view_func = args[1]
            args = tuple([args[0]] + list(args[2:]))
        elif "view_func" in kwargs:
            view_func = kwargs.pop("view_func")

        if view_func:
            _rule = rule.split("?")[0]
            if _rule in endpoints:
                if endpoints[_rule] == "public":
                    if view_func:
                        kwargs["view_func"] = view_func
                    return super().add_url_rule(rule, *args, **kwargs)
                else:
                    _view_func = require_auth(roles=[endpoints[_rule]])(view_func)
            else:
                _view_func = require_auth()(view_func)
                roles = []
                for regex, role in compiled_endpoints:
                    if regex.match(_rule):
                        roles.append(role)
                _view_func = require_auth(roles=roles)(view_func)
            kwargs["view_func"] = _view_func
        return super().add_url_rule(rule, *args, **kwargs)
