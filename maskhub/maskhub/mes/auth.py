"""
Authenticates client for MES services
"""
from flask import current_app
from requests.auth import HTTPBasicAuth


def get_basic_auth():
    basic = HTTPBasicAuth(
        current_app.config["MES_USER"], current_app.config["MES_PASSWORD"]
    )

    return basic
