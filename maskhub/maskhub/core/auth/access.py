"""
Access control for app endpoints.
"""

import re


class roles:
    SUPERADMIN = "maskhub_superadmin"
    ADMIN = "maskhub_admin"
    MEASUREMENT_ADMIN = "maskhub_measurement_admin"
    USER = "maskhub_user"


endpoints = {"/health": "public", "/prometheus_sd_config": "public", "/config": [roles.SUPERADMIN]}

wildcard_endpoints = {
    r"/(?:delete|edit)$": roles.ADMIN,
    r"^/(?:measurements|runs)/.*/(?:delete/edit)": roles.MEASUREMENT_ADMIN,
}

compiled_endpoints = [
    (re.compile(regex), role) for regex, role in wildcard_endpoints.items()
]
